#!/bin/sh
# Generic dynamic pipeline generator for GitLab CI/CD.
# Purpose:
#   - Generate many input combinations.
#   - For each case, create an input config file from a template.
#   - Execute any generator command, for example: python3 cicd.py.
#   - Collect generated YAML files into a reusable manifest.
#
# Requirements:
#   POSIX sh + standard Unix tools: sed, tr, wc, mkdir, cp, rm, test.
#   No jq, no Python libraries required by this script.
#
# Typical usage:
#   sh generate-pipelines.sh
#
# Main variables:
#   CASE_MATRIX                Semicolon-separated matrix definition.
#                              Format: KEY=value1,value2;KEY2=valueA,valueB
#                              Default: CI_TYPE=source-code,external-image,only-deploy;TEC_BUILD=mvn-quarkus,docker;TEST_BRANCH=dev,qa,main
#   GENERATOR_CMD              Command that generates the dynamic YAML. Default: python3 cicd.py
#   GENERATED_SOURCE_FILE      File produced by generator. Default: ci-cd-pipeline.yml
#   GENERATED_OUTPUT_DIR       Directory for generated YAML files. Default: generated-pipelines
#   MANIFEST_FILE              Manifest output. Default: pipeline-test-manifest.txt
#   INPUT_TEMPLATE_FILE        Optional template used to create input config.
#   INPUT_OUTPUT_FILE          Input file generated from template. Default: PipeJSON.json
#   CASE_LIMIT                 Optional max number of cases.
#
# Template placeholders:
#   Use {{KEY}} placeholders, for example {{CI_TYPE}}, {{TEC_BUILD}}, {{TEST_BRANCH}}.
#   They are replaced with values from CASE_MATRIX.
#
# If INPUT_TEMPLATE_FILE does not exist, this script creates a minimal PipeJSON.json
# compatible with common cicd.py style generators.

set -eu

log() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

CASE_MATRIX=${CASE_MATRIX:-"CI_TYPE=source-code,external-image,only-deploy;TEC_BUILD=mvn-quarkus,docker;TEST_BRANCH=dev,qa,main"}
GENERATOR_CMD=${GENERATOR_CMD:-"python3 cicd.py"}
GENERATED_SOURCE_FILE=${GENERATED_SOURCE_FILE:-"ci-cd-pipeline.yml"}
GENERATED_OUTPUT_DIR=${GENERATED_OUTPUT_DIR:-"generated-pipelines"}
MANIFEST_FILE=${MANIFEST_FILE:-"pipeline-test-manifest.txt"}
INPUT_TEMPLATE_FILE=${INPUT_TEMPLATE_FILE:-""}
INPUT_OUTPUT_FILE=${INPUT_OUTPUT_FILE:-"PipeJSON.json"}
CASE_LIMIT=${CASE_LIMIT:-""}
GENERATED_FILE_PREFIX=${GENERATED_FILE_PREFIX:-"ci-cd-pipeline"}
GENERATED_FILE_EXTENSION=${GENERATED_FILE_EXTENSION:-"yml"}

# Export defaults commonly used by CI/CD generators. Override them from GitLab variables if needed.
export CI_ONLY=${CI_ONLY:-${TEST_CI_ONLY:-true}}
export APPLY_SAST_SCA=${APPLY_SAST_SCA:-${TEST_APPLY_SAST_SCA:-false}}
export APPLY_SECRETS=${APPLY_SECRETS:-${TEST_APPLY_SECRETS:-false}}
export APPLY_CONTAINER=${APPLY_CONTAINER:-${TEST_APPLY_CONTAINER:-false}}
export APPLY_DAST=${APPLY_DAST:-${TEST_APPLY_DAST:-false}}
export RUN_CHILD_PIPELINE=${RUN_CHILD_PIPELINE:-false}

rm -rf "$GENERATED_OUTPUT_DIR"
mkdir -p "$GENERATED_OUTPUT_DIR"
: > "$MANIFEST_FILE"

# Convert matrix to lines: KEY=value1,value2
matrix_lines=$(printf '%s' "$CASE_MATRIX" | tr ';' '\n' | sed '/^[ ]*$/d')
[ -n "$matrix_lines" ] || die "CASE_MATRIX vacío"

# Recursive-ish cartesian product implemented using iterative expansion of pipe-separated assignments.
# Initial set contains one empty case.
cases_file=".cases.$$"
next_file=".cases_next.$$"
printf '\n' > "$cases_file"

printf '%s\n' "$matrix_lines" | while IFS='=' read -r key values; do
  [ -n "$key" ] || die "Llave vacía en CASE_MATRIX"
  [ -n "$values" ] || die "Valores vacíos para $key en CASE_MATRIX"
  : > "$next_file"
  value_lines=$(printf '%s' "$values" | tr ',' '\n')
  while IFS= read -r existing; do
    printf '%s\n' "$value_lines" | while IFS= read -r value; do
      [ -n "$value" ] || continue
      if [ -n "$existing" ]; then
        printf '%s|%s=%s\n' "$existing" "$key" "$value" >> "$next_file"
      else
        printf '%s=%s\n' "$key" "$value" >> "$next_file"
      fi
    done
  done < "$cases_file"
  cp "$next_file" "$cases_file"
done

# The while pipeline above may run in a subshell in some sh implementations.
# Rebuild deterministically if the file remained empty.
if [ ! -s "$cases_file" ]; then
  die "No se pudieron generar combinaciones desde CASE_MATRIX"
fi

counter=1
while IFS= read -r case_line; do
  [ -n "$case_line" ] || continue
  if [ -n "$CASE_LIMIT" ] && [ "$counter" -gt "$CASE_LIMIT" ]; then
    break
  fi

  log ""
  log "=== Generando caso $counter: $case_line ==="

  # Export variables from case_line.
  # shellcheck disable=SC2046
  OLD_IFS=$IFS
  IFS='|'
  for pair in $case_line; do
    key=$(printf '%s' "$pair" | sed 's/=.*//')
    value=$(printf '%s' "$pair" | sed 's/^[^=]*=//')
    # Basic safe env var name validation.
    case "$key" in
      *[!A-Za-z0-9_]*|'') die "Nombre de variable inválido: $key" ;;
    esac
    eval "export $key=\$value"
  done
  IFS=$OLD_IFS

  # Backward-compatible aliases for existing cicd.py scripts.
  export CI_TYPE=${CI_TYPE:-${ci:-}}
  export TEC_BUILD=${TEC_BUILD:-${tec_build:-}}
  export TEST_BRANCH=${TEST_BRANCH:-${branch:-}}
  export CI_COMMIT_BRANCH=${CI_COMMIT_BRANCH:-$TEST_BRANCH}

  if [ -n "$INPUT_TEMPLATE_FILE" ] && [ -f "$INPUT_TEMPLATE_FILE" ]; then
    cp "$INPUT_TEMPLATE_FILE" "$INPUT_OUTPUT_FILE"
    OLD_IFS=$IFS
    IFS='|'
    for pair in $case_line; do
      key=$(printf '%s' "$pair" | sed 's/=.*//')
      value=$(printf '%s' "$pair" | sed 's/^[^=]*=//')
      escaped_value=$(printf '%s' "$value" | sed 's/[\/&]/\\&/g')
      sed "s/{{${key}}}/${escaped_value}/g" "$INPUT_OUTPUT_FILE" > "$INPUT_OUTPUT_FILE.tmp"
      mv "$INPUT_OUTPUT_FILE.tmp" "$INPUT_OUTPUT_FILE"
    done
    IFS=$OLD_IFS
  else
    # Default minimal input for cicd.py-like generators.
    cat > "$INPUT_OUTPUT_FILE" <<EOF
{
  "cd":[
    {
      "branch":"${TEST_BRANCH:-dev}",
      "ci":"${CI_TYPE:-source-code}",
      "build-image":"${BUILD_IMAGE:-buildah}",
      "deploy-ft":"false",
      "cd-mode":"${CD_MODE:-single-job}",
      "type":"${TYPE_DEPLOY:-helm}",
      "platform":"${PLATFORM:-ocp}",
      "image":"${IMAGE:-}",
      "clusters":[]
    }
  ]
}
EOF
  fi

  rm -f "$GENERATED_SOURCE_FILE"
  # Execute generator command. Intentionally not quoted as one string to support commands with args.
  # Example: GENERATOR_CMD="python3 cicd.py"
  sh -c "$GENERATOR_CMD"

  [ -s "$GENERATED_SOURCE_FILE" ] || die "El generador no produjo $GENERATED_SOURCE_FILE para caso $counter"

  output_file="$GENERATED_OUTPUT_DIR/${GENERATED_FILE_PREFIX}-${counter}.${GENERATED_FILE_EXTENSION}"
  cp "$GENERATED_SOURCE_FILE" "$output_file"

  # Manifest format, tab-separated:
  # case_id<TAB>case_assignments<TAB>local_file
  printf '%s\t%s\t%s\n' "$counter" "$case_line" "$output_file" >> "$MANIFEST_FILE"

  counter=$((counter + 1))
done < "$cases_file"

rm -f "$cases_file" "$next_file"

total=$(wc -l < "$MANIFEST_FILE" | tr -d ' ')
log ""
log "✅ Generados $total YAML dinámicos en $GENERATED_OUTPUT_DIR"
log "✅ Manifest:$MANIFEST_FILE"
