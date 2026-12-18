#!/bin/sh
# Generic GitLab dynamic pipeline runner.
# Purpose:
#   - Read a manifest produced by generate-pipelines.sh.
#   - Commit generated YAML files to the same GitLab project.
#   - Trigger one real pipeline per YAML using GitLab API.
#   - Poll each pipeline until it finishes.
#   - Fail this job if any generated pipeline fails.
#
# Requirements:
#   POSIX sh + curl + sed + tr + date.
#   No jq and no Python libraries required.
#
# Manifest format expected:
#   case_id<TAB>case_assignments<TAB>local_file
#
# Required GitLab variables:
#   CI_API_V4_URL
#   CI_PROJECT_ID
#   CI_COMMIT_REF_NAME
#   CI_PIPELINE_ID
#   ACCESS_TOKEN      Token with api/write_repository permissions.
#
# Optional variables:
#   CI_TEST_TRIGGER_TOKEN Uses trigger token endpoint if present.
#   TEST_TARGET_REF       Ref for child pipelines. Default CI_COMMIT_REF_NAME.
#   GENERATED_PIPELINES_DIR Repository path prefix. Default .gitlab/generated-pipelines.
#   MANIFEST_FILE         Default pipeline-test-manifest.txt.
#   PIPELINE_TIMEOUT_SECONDS Default 3600.
#   PIPELINE_POLL_INTERVAL_SECONDS Default 15.
#   RUN_MODE              sequential or parallel-trigger-sequential-wait. Default sequential.

set -eu

log() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

require_var() {
  var_name="$1"
  eval "var_value=\${$var_name:-}"
  [ -n "$var_value" ] || die "Variable requerida no definida: $var_name"
}

urlencode() {
  # Minimal URL encoding for project IDs/paths if needed.
  # Numeric CI_PROJECT_ID does not require encoding, but this keeps script reusable.
  value="$1"
  printf '%s' "$value" | sed 's/%/%25/g; s#/#%2F#g; s/ /%20/g'
}

json_escape_file_content() {
  # Escapes a whole file to be embedded as JSON string.
  # Preserves newlines as \n.
  sed 's/\/\\/g; s/"/\"/g; s/$/\n/' "$1" | tr -d '\n'
}

json_get_value() {
  key="$1"
  sed -n "s/.*\"$key\"[ ]*:[ ]*\"\{0,1\}\([^\",}]*\)\"\{0,1\}.*/\1/p" | head -n 1
}

api_post_json() {
  path="$1"
  payload_file="$2"
  curl -sS -k \
    --request POST \
    --header "PRIVATE-TOKEN: $ACCESS_TOKEN" \
    --header "Content-Type: application/json" \
    --data-binary "@$payload_file" \
    "$CI_API_V4_URL$path"
}

api_get() {
  path="$1"
  curl -sS -k \
    --header "PRIVATE-TOKEN: $ACCESS_TOKEN" \
    "$CI_API_V4_URL$path"
}

commit_one_file() {
  source_file="$1"
  repo_file="$2"
  action="$3"

  content=$(json_escape_file_content "$source_file")
  payload_file=".commit-payload.$$"

  cat > "$payload_file" <<EOF
{
  "branch": "$TARGET_REF",
  "commit_message": "test(ci): generated pipeline file from parent $CI_PIPELINE_ID [skip ci]",
  "actions": [
    {
      "action": "$action",
      "file_path": "$repo_file",
      "content": "$content"
    }
  ]
}
EOF

  response=$(api_post_json "/projects/$PROJECT_ID_URL/repository/commits" "$payload_file" || true)
  rm -f "$payload_file"
  printf '%s' "$response"
}

commit_file_create_or_update() {
  source_file="$1"
  repo_file="$2"

  log "Committing $source_file -> $repo_file"
  response=$(commit_one_file "$source_file" "$repo_file" "create")
  commit_id=$(printf '%s' "$response" | json_get_value id)

  if [ -n "$commit_id" ]; then
    return 0
  fi

  log "Create no exitoso, intentando update para $repo_file"
  response=$(commit_one_file "$source_file" "$repo_file" "update")
  commit_id=$(printf '%s' "$response" | json_get_value id)

  [ -n "$commit_id" ] || die "No se pudo commitear $repo_file. Respuesta: $response"
}

trigger_pipeline() {
  case_id="$1"
  case_assignments="$2"
  repo_file="$3"

  if [ -n "${CI_TEST_TRIGGER_TOKEN:-}" ]; then
    response=$(curl -sS -k \
      --request POST \
      --form "token=$CI_TEST_TRIGGER_TOKEN" \
      --form "ref=$TARGET_REF" \
      --form "variables[RUN_CHILD_PIPELINE]=true" \
      --form "variables[DYNAMIC_PIPELINE_FILE]=$repo_file" \
      --form "variables[PARENT_PIPELINE_ID]=$CI_PIPELINE_ID" \
      --form "variables[CHILD_CASE_ID]=$case_id" \
      --form "variables[CHILD_CASE_ASSIGNMENTS]=$case_assignments" \
      --form "variables[SIMULATOR_CHILD]=true" \
      "$CI_API_V4_URL/projects/$PROJECT_ID_URL/trigger/pipeline")
  else
    response=$(curl -sS -k \
      --request POST \
      --header "PRIVATE-TOKEN: $ACCESS_TOKEN" \
      --form "ref=$TARGET_REF" \
      --form "variables[RUN_CHILD_PIPELINE]=true" \
      --form "variables[DYNAMIC_PIPELINE_FILE]=$repo_file" \
      --form "variables[PARENT_PIPELINE_ID]=$CI_PIPELINE_ID" \
      --form "variables[CHILD_CASE_ID]=$case_id" \
      --form "variables[CHILD_CASE_ASSIGNMENTS]=$case_assignments" \
      --form "variables[SIMULATOR_CHILD]=true" \
      "$CI_API_V4_URL/projects/$PROJECT_ID_URL/pipeline")
  fi

  pipeline_id=$(printf '%s' "$response" | json_get_value id)
  [ -n "$pipeline_id" ] || die "No se pudo obtener pipeline_id para caso $case_id. Respuesta: $response"
  printf '%s' "$pipeline_id"
}

wait_pipeline() {
  pipeline_id="$1"
  case_id="$2"
  start=$(date +%s)
  last_status=""

  while :; do
    now=$(date +%s)
    elapsed=$((now - start))

    if [ "$elapsed" -ge "$PIPELINE_TIMEOUT_SECONDS" ]; then
      log "pipeline_id=$pipeline_id case=$case_id status=timeout"
      return 1
    fi

    response=$(api_get "/projects/$PROJECT_ID_URL/pipelines/$pipeline_id")
    status=$(printf '%s' "$response" | json_get_value status)
    [ -n "$status" ] || status="unknown"

    if [ "$status" != "$last_status" ]; then
      log "pipeline_id=$pipeline_id case=$case_id status=$status"
      last_status="$status"
    fi

    case "$status" in
      success)
        return 0
        ;;
      failed|canceled|skipped|manual)
        return 1
        ;;
      *)
        sleep "$PIPELINE_POLL_INTERVAL_SECONDS"
        ;;
    esac
  done
}

require_var CI_API_V4_URL
require_var CI_PROJECT_ID
require_var CI_COMMIT_REF_NAME
require_var CI_PIPELINE_ID
require_var ACCESS_TOKEN

MANIFEST_FILE=${MANIFEST_FILE:-"pipeline-test-manifest.txt"}
GENERATED_PIPELINES_DIR=${GENERATED_PIPELINES_DIR:-".gitlab/generated-pipelines"}
TARGET_REF=${TEST_TARGET_REF:-$CI_COMMIT_REF_NAME}
PIPELINE_TIMEOUT_SECONDS=${PIPELINE_TIMEOUT_SECONDS:-3600}
PIPELINE_POLL_INTERVAL_SECONDS=${PIPELINE_POLL_INTERVAL_SECONDS:-15}
RUN_MODE=${RUN_MODE:-"sequential"}
PROJECT_ID_URL=$(urlencode "$CI_PROJECT_ID")
TARGET_REPO_DIR="${GENERATED_PIPELINES_DIR%/}/$CI_PIPELINE_ID"
RESULTS_FILE=${RESULTS_FILE:-"pipeline-test-results.txt"}
: > "$RESULTS_FILE"

[ -f "$MANIFEST_FILE" ] || die "No existe manifest: $MANIFEST_FILE"

failures=0
triggered_file=".triggered-pipelines.$$"
: > "$triggered_file"

trigger_case() {
  case_id="$1"
  case_assignments="$2"
  local_file="$3"

  [ -s "$local_file" ] || die "Archivo local no existe o está vacío: $local_file"

  extension=$(printf '%s' "$local_file" | sed 's/^.*\.//')
  repo_file="$TARGET_REPO_DIR/ci-cd-pipeline-$case_id.$extension"

  commit_file_create_or_update "$local_file" "$repo_file"
  pipeline_id=$(trigger_pipeline "$case_id" "$case_assignments" "$repo_file")
  log "🚀 Caso $case_id disparado pipeline_id=$pipeline_id file=$repo_file"
  printf '%s\t%s\t%s\t%s\n' "$case_id" "$case_assignments" "$repo_file" "$pipeline_id" >> "$triggered_file"
}

if [ "$RUN_MODE" = "parallel-trigger-sequential-wait" ]; then
  while IFS='	' read -r case_id case_assignments local_file; do
    [ -n "$case_id" ] || continue
    trigger_case "$case_id" "$case_assignments" "$local_file"
  done < "$MANIFEST_FILE"

  while IFS='	' read -r case_id case_assignments repo_file pipeline_id; do
    if wait_pipeline "$pipeline_id" "$case_id"; then
      printf '%s|%s|%s|success\n' "$case_id" "$pipeline_id" "$repo_file" >> "$RESULTS_FILE"
    else
      printf '%s|%s|%s|failed\n' "$case_id" "$pipeline_id" "$repo_file" >> "$RESULTS_FILE"
      failures=$((failures + 1))
    fi
  done < "$triggered_file"
else
  while IFS='	' read -r case_id case_assignments local_file; do
    [ -n "$case_id" ] || continue
    trigger_case "$case_id" "$case_assignments" "$local_file"
    last_trigger=$(tail -n 1 "$triggered_file")
    pipeline_id=$(printf '%s' "$last_trigger" | cut -f4)
    repo_file=$(printf '%s' "$last_trigger" | cut -f3)

    if wait_pipeline "$pipeline_id" "$case_id"; then
      printf '%s|%s|%s|success\n' "$case_id" "$pipeline_id" "$repo_file" >> "$RESULTS_FILE"
    else
      printf '%s|%s|%s|failed\n' "$case_id" "$pipeline_id" "$repo_file" >> "$RESULTS_FILE"
      failures=$((failures + 1))
    fi
  done < "$MANIFEST_FILE"
fi

rm -f "$triggered_file"

log ""
log "Resultados:"
cat "$RESULTS_FILE"

if [ "$failures" -gt 0 ]; then
  die "Fallaron $failures pipeline(s) generado(s)"
fi

log "✅ Todos los pipelines generados terminaron en success"
