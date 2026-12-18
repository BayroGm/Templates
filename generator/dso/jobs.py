"""Plantillas de jobs (capacidades del generador).

Portadas sin cambios de formato desde scripts/cicd.py: mismos nombres de jobs, stages, needs,
rules y variables. Lo unico nuevo son las llamadas a D.* (log del job), que devuelven ""
cuando DSO_LOG_DECORATION=false; asi la salida es identica a la del generador anterior.
"""
import json
import os
import re
import subprocess
import sys

from . import decorate as D
from . import hooks as H
from . import includes as inc
from . import scripts as S

# ---------------------------------------------------------------------------- reglas

def rule_fragment(environment, branch, target_branch, trigger, ci):
    if target_branch != "":
        return f"""

# Rules para el deploy
.rules-standard:
  rules:
    - if: '$CI_PIPELINE_SOURCE == "pipeline"'
      when: always
    - if: ( $CI_PIPELINE_SOURCE == "{trigger}"  && $CI_COMMIT_BRANCH == "{branch}" ) || $CI_FORCE != null
    - if: ( $CI_PIPELINE_SOURCE != "web"  && $CI_PIPELINE_SOURCE != 'merge_request_event' ) && $CI_COMMIT_BRANCH == "{branch}"
  rules-manual:
    - if: ( $CI_PIPELINE_SOURCE == "{trigger}"  && $CI_COMMIT_BRANCH == "{branch}" ) || $CI_FORCE != null
      when: manual
    - if: ( $CI_PIPELINE_SOURCE != "web"  && $CI_PIPELINE_SOURCE != 'merge_request_event' ) && $CI_COMMIT_BRANCH == "{branch}"
      when: manual
  rules-mr:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"  && $CI_MERGE_REQUEST_SOURCE_BRANCH_NAME == "{branch}" && $CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "{target_branch}" '
      when: always
  rules-mr-manual:
    - if: '$CI_PIPELINE_SOURCE == "merge_request_event"  && $CI_MERGE_REQUEST_SOURCE_BRANCH_NAME == "{branch}" && $CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "{target_branch}" '
      when: manual

"""
    else:
        return f"""

# Rules para el deploy
.rules-standard:
  rules:
    - if: ( $CI_PIPELINE_SOURCE == "{trigger}"  && $CI_COMMIT_BRANCH == "{branch}" ) || $CI_FORCE != null
    - if: ( $CI_PIPELINE_SOURCE != "web"  && $CI_PIPELINE_SOURCE != 'merge_request_event' ) && $CI_COMMIT_BRANCH == "{branch}"
  rules-manual:
    - if: ( $CI_PIPELINE_SOURCE == "{trigger}"  && $CI_COMMIT_BRANCH == "{branch}" ) || $CI_FORCE != null
      when: manual
    - if: ( $CI_PIPELINE_SOURCE != "web"  && $CI_PIPELINE_SOURCE != 'merge_request_event' ) && $CI_COMMIT_BRANCH == "{branch}"
      when: manual

"""


def revision_config_json():
    return f"""
revision-config-json:
  stage: build
  image: quay.ocp.banorte.com/base/jq-git-oc:latest
  tags:
    - $RUNNER_DOCKER
  script: {D.init("Rama sin configuracion de CI-CD")}{D.note("warn", "Esta rama no tiene entrada en CONFIG_CICD")}
      - echo "NO APLICA CI-CD PARA LA RAMA $CI_COMMIT_BRANCH"
      - echo "Pongase en contacto con su ingeniero DevSecOps en caso de requerir configuar el CI-CD para esta rama"
  interruptible: true
  """


# ---------------------------------------------------------------------------- CI

def ci_script(ctx, tec_build, unit_test, deploy_artifacts):
    fragment_jobs_ci = ""
    ctx.event("info", "El anchor del build es :" + tec_build)
    if tec_build != "":
        fragment_jobs_ci = f"""

build:
  extends: .build-{tec_build}
  rules:
    - !reference [.rules-standard, rules]
"""
    if unit_test == "true":
        fragment_jobs_ci += f"""

unit-test:
  extends: .unit-test-{tec_build}
  rules:
    - !reference [.rules-standard, rules]

sonar:
  stage: test
  needs:
    - job: prepare
      optional: false
    - job: unit-test
      optional: false
  extends: .anchor-sonar
  allow_failure: true
  rules:
    - !reference [.rules-standard, rules]

sonar-report:
  stage: test
  needs:
    - job: sonar
      optional: false
    - job: unit-test
      optional: false
  extends: .anchor-sonar-report
  allow_failure: true
  rules:
    - !reference [.rules-standard, rules]

"""
        ctx.event("info", "Se agrega unit test")
    if deploy_artifacts == "true":
        fragment_jobs_ci += f"""

deploy-artifacts:
  extends: .deploy-{tec_build}
  rules:
    - !reference [.rules-standard, rules]
"""
        ctx.event("info", "Se agrega deploy artifacts")
    return fragment_jobs_ci


def delete_features(ctx, flagD, target_branch_ft, image, clusters, branch, type_deploy, platform):
    fragment_jobs_delete_ft = ""
    if flagD:
        ctx.event("info", "Se agrega job de Debug images")
        job_delete_ft = ""
        for cluster in clusters:
            envs_definition = ""
            for key, value in cluster.items():
                envs_definition = f"{envs_definition}\n    {key}: {value}"
            job_delete_ft += f"""

delete-deployment-{branch}-{cluster.get("name","")}:
  stage: build
  variables:
    {envs_definition}
    GIT_STRATEGY: none
  retry: 2
  allow_failure: false
  needs:
    - job: prepare
      artifacts: true
      optional: false
    - job: debug-images
      artifacts: true
      optional: true
  rules:
    - !reference [.rules-standard, rules]
  image:
    name: {image}
    pull_policy: always
  tags:
    - {S.runner_tag(ctx, platform)}
  script: {D.init("Eliminar despliegue de rama feature")}
      - echo "Login a ambiente correspondiente"
      - CI_DEPLOY_NAME="$CI_DEPLOY_DEFAULT-$BRANCH_FT"
      - if [[ $KEEP_SOURCE_DEP == true ]]; then echo "SOURCE BRANCH diferente a rama Feature, se MANTIENE el despliegue"; exit 0; else echo "Se procede a la eliminacion del despliegue previo de $BRANCH_FT"; fi
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "Se procede a eliminar el despliegue"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K"
      {D.open("dso_delete", "Eliminar despliegue " + str(type_deploy))}{S.delete(ctx, type_deploy)}{D.close("dso_delete")} {D.after_script()}
  """
        fragment_jobs_delete_ft += job_delete_ft
    return fragment_jobs_delete_ft


# ---------------------------------------------------------------------------- CD: single-job

_HORARIO = """
  - |
      echo "🔒 Validación de horario de despliegue"

      export TZ=America/Mexico_City
      echo "Hora actual (México): $(date +%H:%M)"
      echo "Rama actual: $CI_COMMIT_BRANCH"

      # ✅ SOLO validar si es main y existe H_EJECUCION
      if [ "$CI_COMMIT_BRANCH" = "main" ] && [ -n "$H_EJECUCION" ]; then

        echo "⏰ Validando horario de ejecución ($H_EJECUCION)"

        # Validar formato HH:MM - HH:MM
        if ! echo "$H_EJECUCION" | grep -Eq '^[0-9]{2}:[0-9]{2}[[:space:]]*-[[:space:]]*[0-9]{2}:[0-9]{2}$'; then
          echo "🚫 Formato inválido de H_EJECUCION: '$H_EJECUCION'"
          echo "Formato esperado: HH:MM - HH:MM"
          exit 1
        fi

        NOW_MIN=$((10#$(date +%H) * 60 + 10#$(date +%M)))

        INICIO=$(echo "$H_EJECUCION" | cut -d'-' -f1 | tr -d ' ')
        FIN=$(echo "$H_EJECUCION" | cut -d'-' -f2 | tr -d ' ')

        INI_MIN=$((10#${INICIO%:*} * 60 + 10#${INICIO#*:}))
        FIN_MIN=$((10#${FIN%:*} * 60 + 10#${FIN#*:}))

        if [ "$INI_MIN" -le "$FIN_MIN" ]; then
          # Rango normal (ej. 09:00 - 18:00)
          if [ "$NOW_MIN" -lt "$INI_MIN" ] || [ "$NOW_MIN" -gt "$FIN_MIN" ]; then
            echo "🚫 Fuera del horario permitido ($H_EJECUCION)"
            exit 1
          fi
        else
          if [ "$NOW_MIN" -lt "$INI_MIN" ] && [ "$NOW_MIN" -gt "$FIN_MIN" ]; then
            echo "🚫 Fuera del horario permitido ($H_EJECUCION)"
            exit 1
          fi
        fi

        echo "✅ Horario permitido para despliegue"

      else
        echo "ℹ️ Validación de horario omitida (no es main o no existe H_EJECUCION)"
      fi

      echo "🚀 Iniciando despliegue..."
"""


def deploy_job(ctx, image, cluster, branch, environment, type_deploy, type_run, platform, path_trigger_project):
    envs_definition = ""
    for key, value in cluster.items():
        envs_definition = f"{envs_definition}\n    {key}: {value}"

    job_deploy = f"""

deploy-{cluster.get("name","")}:
  stage: deploy
  environment:
    name: {environment}/{cluster.get("name","")}
    action: start
  variables:
    CLUSTER_NAME: "{cluster.get('name','')}"
    {envs_definition}
    GIT_STRATEGY: clone
  interruptible: true
  when: {type_run}
  needs:
    - job: envs-vars
      artifacts: true
      optional: true
    - job: prepare
      artifacts: true
      optional: false
    - job: build-image
      artifacts: true
      optional: true
    - job: push-image
      artifacts: true
      optional: true
    - job: release
      artifacts: true
      optional: true
    - job: check-vulnerabilities
      artifacts: false
      optional: true
    - job: push-cuarentena-prod
      artifacts: true
      optional: true
    - pipeline: $PARENT_PIPELINE_ID
      job: Assembling   """

    if S.behavior(ctx, type_deploy, "deploy_job") == "trigger":
        job_deploy = f"""
{job_deploy}
  trigger:
    project: {path_trigger_project}
    branch: {branch}
    """
    else:
        title = f"Deploy {type_deploy or 'sin tipo'} en {platform or 'sin plataforma'} - {cluster.get('name', '')}"
        job_deploy = f"""\
{job_deploy}
  artifacts:
    paths:
      - pipe-rollback.yml
      - pipe-rollout-*.yml
    expire_in: 24 week
    reports:
      dotenv: build.env
  image:
    name: {image}
    pull_policy: always
    # entrypoint: [""]
  tags:
    - $RUNNER_DEPLOY
  before_script:{D.init(title, indent=2)}{_HORARIO}
  script:
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env1[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env1\\r\\e[0K"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      {D.open("dso_deploy", "Despliegue " + str(type_deploy))}{S.deploy(ctx, type_deploy, platform)}{D.close("dso_deploy")}
      {D.open("dso_after", "Post-despliegue " + str(platform), collapsed=True)}{S.after(ctx, platform)}{D.close("dso_after")}
      {D.open("dso_rollout", "Rollout", collapsed=True)}{S.rollout_dynamic(ctx, type_deploy, platform)}{D.close("dso_rollout")}{D.note("ok", "Despliegue terminado")} {D.after_script()}"""

        if S.behavior(ctx, type_deploy, "deploy_rules") == "yaml-directory-changes":
            job_deploy = f"""
{job_deploy}
  rules:
    - changes:
        - $YAML_DIRECTORY/**/*
        """
        else:
            job_deploy = f"""
{job_deploy}
  rules:
    - !reference [.rules-standard, rules]
    """
    return job_deploy


# ---------------------------------------------------------------------------- CD: multi-job

def _context_setup_needs(anchor):
    context_setup_fragment = f"- job: prepare-config-context\n      artifacts: true\n      optional: true"
    return context_setup_fragment if anchor in ["cloud-function", "workflow", "store-procedure"] else ""


def multi_jobs(ctx, cluster, branch, environment, type_deploy, type_run, platform, cd_anchors, cd_execution_flow):
    fragment_jobs_cd = ""
    fragment_needs = ""
    anchors = cd_anchors.split(',')

    envs_definition = ""
    for key, value in cluster.items():
        envs_definition = f"{envs_definition}\n    {key}: {value}"

    for i, anchor in enumerate(anchors):
        if cd_execution_flow == "sequential":
            if i > 0:
                previous_job = anchors[i - 1]
                fragment_needs += f"- job: {previous_job}-{cluster.get('name','')}\n      artifacts: true\n      optional: true"

        fragment_needs += _context_setup_needs(anchor)

        fragment_jobs_cd += f"""
{anchor}-{cluster.get("name","")}:
  extends: .{anchor}
  environment:
    name: {environment}/{cluster.get("name","")}
    action: start
  variables:
    {envs_definition}
  when: {type_run}
  before_script:{D.init(f"Multi-job {anchor} - {cluster.get('name', '')}")}
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env1[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env1\\r\\e[0K"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
  needs:
    - job: prepare
      artifacts: true
      optional: false
    - job: build-image
      artifacts: true
      optional: true
    - job: push-image
      artifacts: true
      optional: true
    - job: release
      artifacts: true
      optional: true
    - job: check-vulnerabilities
      artifacts: false
      optional: true
    - job: push-cuarentena-prod
      artifacts: true
      optional: true
    - pipeline: $PARENT_PIPELINE_ID
      job: Assembling
    {fragment_needs}"""

        if S.behavior(ctx, type_deploy, "multijob_rules") == "storage-dir-changes":
            fragment_jobs_cd = f"""
{fragment_jobs_cd}
  rules:
    - changes:
        - $STORAGE_DIR_LOCAL/**/*
        """
        else:
            fragment_jobs_cd = f"""
{fragment_jobs_cd}
  rules:
    - !reference [.rules-standard, rules]
    """
    return fragment_jobs_cd


def multi_jobs_v2(ctx, cluster, branch, environment, type_deploy, type_run, platform, cd_anchors, cd_execution_flow):
    fragment_jobs_cd = ""
    anchor = cluster.get("anchor", "cloud-function")
    anchors = [anchor]
    deploy_items = []

    if anchor == "cloud-function":
        base_dir = "cloud-functions"
        commit_sha = os.environ.get("CI_COMMIT_SHA", "HEAD")

        if not os.path.isdir(base_dir):
            ctx.event("warn", f"No existe el directorio '{base_dir}'. No se generarán jobs de Cloud Functions.")
            return ""

        try:
            changed_files = subprocess.check_output(
                ["git", "show", "--name-only", "--pretty=", commit_sha],
                universal_newlines=True
            ).splitlines()
        except subprocess.CalledProcessError as error:
            ctx.event("warn", f"No fue posible obtener los archivos modificados del commit {commit_sha}: {error}")
            changed_files = []

        changed_files = {
            file_path.strip().replace("\\", "/")
            for file_path in changed_files
            if file_path.strip()
        }
        ctx.event("info", "Archivos modificados del commit: " + str(sorted(changed_files)))

        for root, dirs, files in os.walk(base_dir):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            py_files = [f for f in files if f.lower().endswith(".py")]
            if not py_files:
                continue
            source_dir = root.replace("\\", "/")
            relative_path = os.path.relpath(root, base_dir).replace("\\", "/")
            if relative_path == ".":
                continue
            function_was_modified = any(
                changed_file == source_dir or changed_file.startswith(source_dir + "/")
                for changed_file in changed_files
            )
            if not function_was_modified:
                ctx.event("info", f"SKIP Cloud Function: {source_dir}")
                continue
            function_name = os.path.basename(root)
            job_name = relative_path.replace("/", "-")
            ctx.event("info", f"JOB Cloud Function: {source_dir}")
            deploy_items.append({
                "job_name": job_name,
                "variables": {
                    "FUNCTION_NAME": function_name,
                    "SOURCE_DIR": source_dir,
                    "ENTRY_POINT": function_name
                }
            })

    elif anchor == "workflow":
        base_dir = "workflows"
        if not os.path.isdir(base_dir):
            ctx.event("warn", f"No existe el directorio '{base_dir}'. No se generarán jobs de Workflows.")
            return ""
        for entry in sorted(os.scandir(base_dir), key=lambda x: x.name):
            if not entry.is_file() or not entry.name.lower().endswith((".yaml", ".yml")):
                continue
            workflow_name = os.path.splitext(entry.name)[0]
            deploy_items.append({
                "job_name": workflow_name,
                "variables": {
                    "WORKFLOW_NAME": workflow_name,
                    "WORKFLOW_FILE": f"{base_dir}/{entry.name}",
                    "SOURCE_FILE": f"{base_dir}/{entry.name}"
                }
            })

    elif anchor == "store-procedure":
        base_dir = "store-procedures"
        commit_sha = os.environ.get("CI_COMMIT_SHA")
        changed_files = subprocess.check_output(
            ["git", "show", "--name-only", "--pretty=", commit_sha],
            universal_newlines=True
        ).splitlines()
        for root, _, files in os.walk(base_dir):
            for file_name in sorted(files):
                if not file_name.lower().endswith(".sql"):
                    continue
                source_file = os.path.join(root, file_name).replace("\\", "/")
                if source_file not in changed_files:
                    ctx.event("info", f"SKIP {source_file}")
                    continue
                relative_folder = os.path.relpath(root, base_dir).replace("\\", "/")
                sp_name = os.path.splitext(file_name)[0]
                job_name = f"{relative_folder}-{sp_name}".replace("/", "-")
                deploy_items.append({
                    "job_name": job_name,
                    "variables": {
                        "SP_NAME": sp_name,
                        "SP_FOLDER": relative_folder,
                        "SOURCE_FILE": source_file
                    }
                })
    else:
        deploy_items.append({"job_name": cluster.get("name", ""), "variables": {}})

    if not deploy_items:
        return ""

    for item_index, item in enumerate(deploy_items):
        deploy_name = item["job_name"]
        for anchor_index, anchor in enumerate(anchors):
            fragment_needs = ""
            if cd_execution_flow == "sequential":
                if item_index > 0:
                    previous_name = deploy_items[item_index - 1]["job_name"]
                    fragment_needs += f"""
    - job: {anchor}-{previous_name}
      artifacts: true
      optional: true
"""
            context_needs = _context_setup_needs(anchor)
            if context_needs:
                fragment_needs += f"""
    {context_needs}
"""
            envs_definition = ""
            for key, value in cluster.items():
                envs_definition += f"\n    {key}: {value}"
            for key, value in item["variables"].items():
                envs_definition += f'\n    {key}: "{value}"'

            fragment_jobs_cd += f"""
{deploy_name}:
  extends: .{anchor}
  environment:
    name: {environment}/{deploy_name}
    action: start
  variables:{envs_definition}
  when: {type_run}
  before_script:{D.init(f"{anchor} - {deploy_name}")}
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env1[collapsed=true]\\r\\e[0KENVIRONMENT"
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env1\\r\\e[0K"
      # {S.login(ctx, platform)}
  needs:
    - job: prepare
      artifacts: true
      optional: false
    - job: build-image
      artifacts: true
      optional: true
    - job: push-image
      artifacts: true
      optional: true
    - job: release
      artifacts: true
      optional: true
    - job: check-vulnerabilities
      artifacts: false
      optional: true
    - job: push-cuarentena-prod
      artifacts: true
      optional: true
    - pipeline: $PARENT_PIPELINE_ID
      job: Assembling
{fragment_needs}
"""
            if S.behavior(ctx, type_deploy, "multijob_rules") == "storage-dir-changes":
                fragment_jobs_cd += """
  rules:
    - changes:
        - $STORAGE_DIR_LOCAL/**/*
"""
            else:
                fragment_jobs_cd += f"""
  rules:
    - !reference [.rules-standard, rules]
"""
    return fragment_jobs_cd


# ---------------------------------------------------------------------------- DAST / delete

def dast_job(ctx, clusters, branch, cd_mode, cd_anchors, type_deploy):
    needs_definition = ""
    for cluster in clusters:
        if cd_mode == "multi-job":
            anchors = cd_anchors.split(',')
            for anchor in anchors:
                needs_definition = f"{needs_definition}\n    - job: {anchor}-{cluster.get('name','')}\n      optional: true\n      artifacts: true"
        if os.environ.get('IGNORE_NEEDS_DEPLOY', 'false') == "false":
            needs_definition = f"{needs_definition}\n    - job: deploy-{cluster.get('name','')}\n      optional: true\n      artifacts: true"
            needs_definition = f"{needs_definition}\n    - job: trigger-{cluster.get('name','')}-bluegreen\n      optional: true\n      artifacts: true"

    job = f"""
check-cd:
  stage: deploy
  image: quay.ocp.banorte.com/base/jq-git-oc:latest
  tags:
    - $RUNNER_DOCKER
  needs:
{needs_definition}
  script: {D.init("Verificacion de despliegues")}
      - echo "Despliegue(s) realizado correctamente" {D.note("ok", "Despliegues verificados")}
  rules:
    - !reference [.rules-standard, rules]
"""
    return job


def delete_job(ctx, image, clusters, branch, type_deploy, platform, path_trigger_project):
    job_delete = ""
    for cluster in clusters:
        envs_definition = ""
        for key, value in cluster.items():
            envs_definition = f"{envs_definition}\n    {key}: {value}"
        job_delete += f"""

delete-deployment-{cluster.get("name","")}:
  stage: .post
  variables:
    {envs_definition}
    GIT_STRATEGY: none
  retry: 1
  allow_failure: false
  needs:
    - job: prepare
      artifacts: true
      optional: false
    - job: check-vulnerabilities-dast
      artifacts: true
      optional: true
  when: on_failure
  rules:
    - !reference [.rules-standard, rules]
  image: {image}
  tags:
    - {S.runner_tag(ctx, platform)}
  script: {D.init("Eliminar despliegue por falla de DAST")}
      - echo "Login a ambiente correspondiente"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "Se procede a eliminar el despliegue"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K"
      {D.open("dso_delete", "Eliminar despliegue " + str(type_deploy))}{S.delete(ctx, type_deploy)}{D.close("dso_delete")} {D.after_script()}
  """
    return job_delete


# ---------------------------------------------------------------------------- rollback / rollout

def rollback(ctx, image, clusters, branch, type_deploy, platform, environment, target_branch, trigger, ci):
    needs_definition = ""
    pipe_rollback = f"""
stages:
  - deploy

include: """

    pipe_rollout = f"""
  stages:
    - deploy

  include: """

    pipe_rollback += inc.type_deploy(ctx, type_deploy, True)
    pipe_rollback += inc.platform(ctx, platform)
    pipe_rollback += H.includes(ctx)

    for cluster in clusters:
        if os.environ.get('IGNORE_NEEDS_DEPLOY', 'false') == "false":
            needs_definition = f"{needs_definition}\n    - job: deploy-{cluster.get('name','')}\n      optional: true\n      artifacts: true"

        envs_definition = ""
        for key, value in cluster.items():
            envs_definition += f"    {key}: {value}\n"

        pipe_rollback += f"""
rollback-{cluster.get("name","")}:
  stage: deploy
  variables:
{envs_definition}    GIT_STRATEGY: none
  retry: 1
  allow_failure: false
  needs:
    - job: prepare
      artifacts: true
      optional: true
    - job: deploy-{cluster.get("name","")}
      artifacts: true
      optional: true
  image: {image}
  when: manual
  tags:
    - {S.runner_tag(ctx, platform)}
  script: {D.init("Rollback " + str(cluster.get("name", "")))}
      - echo "Login a ambiente correspondiente"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "PROTOTIPO ROLLBACK"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K"
      {D.open("dso_rollback", "Rollback " + str(type_deploy))}{S.rollback(ctx, type_deploy)}{D.close("dso_rollback")}{D.after_script()}

"""

    ctx.write_file("pipe-rollback.yml", pipe_rollback + D.hidden_job() + H.footer())
    ctx.write_file("pipe-rollout.yml", pipe_rollout)

    merge_rollouts_job = f"""
rollout-assembler:
  stage: deploy
  image: quay.ocp.banorte.com/base/jq-git-oc:latest
  needs:
    - job: prepare
      artifacts: true
      optional: false
{needs_definition}
  script:{D.init("Ensamblar rollouts", indent=4)}
    - |
        TMP_FILE="rollout-all.tmp"
        cat > "$TMP_FILE" <<'EOF'
        include:
        - project: 'devsecops/templates-ci'
          ref: 'main'
          file: '/general/openshift/login.yml'
        stages:
        - deploy
        EOF
        for f in pipe-rollout-*.yml; do
        [ -f "$f" ] || continue
        [ "$f" = "pipe-rollout-all.yml" ] && continue
        printf '\\n' >> "$TMP_FILE"
        cat "$f" >> "$TMP_FILE"
        done
        mv "$TMP_FILE" pipe-rollout-all.yml


  artifacts:
    paths:
      - pipe-rollout-all.yml
      - pipe-rollback.yml
      - build.env
    reports:
      dotenv: build.env
    expire_in: 24 week

"""

    trigger_rollback = f"""
  {merge_rollouts_job}

trigger-rollout:
  stage: deploy
  needs:
    - job: rollout-assembler
      artifacts: true
      optional: false
  trigger:
    include:
      - artifact: pipe-rollout-all.yml
        job: rollout-assembler
  variables:
    PARENT_PIPELINE_ID: $CI_PIPELINE_ID
    CI_DEPLOY_NAME: $CI_DEPLOY_NAME
    OC_DEPLOY_NAME: $CI_DEPLOY_NAME

trigger-rollback:
  stage: deploy
  needs:
    - job: rollout-assembler
      artifacts: true
      optional: false
  trigger:
    include:
      - artifact: pipe-rollback.yml
        job: rollout-assembler
  variables:
    PARENT_PIPELINE_ID: $CI_PIPELINE_ID
    CI_DEPLOY_NAME: $CI_DEPLOY_NAME
    OC_DEPLOY_NAME: $CI_DEPLOY_NAME
"""
    return trigger_rollback


# ---------------------------------------------------------------------------- blue-green

def deploy_strategy(ctx, image, cluster, branch, type_deploy, platform, environment, target_branch, trigger, ci,
                    deployment_strategy, resource_strategy):
    pipe_bluegreen = f"""
stages:
  - deploy
  - active
  - rollback

include: """

    pipe_bluegreen += inc.type_deploy(ctx, type_deploy, True)
    pipe_bluegreen += inc.platform(ctx, platform)
    pipe_bluegreen += H.includes(ctx)

    envs_definition = ""
    for key, value in cluster.items():
        envs_definition = f"{envs_definition}\n    {key}: {value}"

    name = cluster.get("name", "")
    pipe_bluegreen += f"""

deploy-{cluster.get("name","")}-BLUEGREEN:
  stage: deploy
  variables:
    {envs_definition}
    GIT_STRATEGY: clone
    DEPLOYMENT_STRATEGY: {deployment_strategy}
    RESOURCE_STRATEGY: {resource_strategy}
    WEIGHT_BLUE: 50
    WEIGHT_GREEN: 50
  retry: 2
  allow_failure: false
  needs:
    - job: prepare
      artifacts: true
      optional: true
    - pipeline: $PARENT_PIPELINE_ID
      job: prepare
  image:
    name: {image}
    pull_policy: always
  tags:
    - {S.runner_tag(ctx, platform)}
  script: {D.init("Deploy blue-green " + str(name))}
      - echo "Login a ambiente correspondiente"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "PROTOTIPO DEPLOY BLUE-GREEN"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K"
      {D.open("dso_deploy", "Despliegue " + str(type_deploy))}{S.deploy(ctx, type_deploy, platform)}{D.close("dso_deploy")} {D.after_script()}



active-{cluster.get("name","")}-BLUEGREEN:
  stage: active
  variables:
    {envs_definition}
    GIT_STRATEGY: none
    DEPLOYMENT_STRATEGY: {deployment_strategy}
    RESOURCE_STRATEGY: {resource_strategy}
    WEIGHT_BLUE: 0
    WEIGHT_GREEN: 100
  retry: 2
  allow_failure: false
  environment:
    name: {cluster.get("name","")}
  needs:
    - pipeline: $PARENT_PIPELINE_ID
      job: prepare
    - job: deploy-{cluster.get("name","")}-blue
      artifacts: true
      optional: true
    - job: deploy-{cluster.get("name","")}-green
      artifacts: true
      optional: true
  image: {image}
  when: manual
  tags:
    - {S.runner_tag(ctx, platform)}
  script: {D.init("Activar blue-green " + str(name))}
      - echo "Login a ambiente correspondiente"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "PROTOTIPO ACTIVE BLUE-GREEN"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K"
      {D.open("dso_vanity", "Activar trafico")}{S.vanity(ctx, type_deploy)}{D.close("dso_vanity")}    {D.after_script()}

  """

    pipe_bluegreen += f"""

rollback-{cluster.get("name","")}-ROLLBACKBLUEGREEN:
  stage: rollback
  variables:
    {envs_definition}
    GIT_STRATEGY: none
    DEPLOYMENT_STRATEGY: {deployment_strategy}
    RESOURCE_STRATEGY: {resource_strategy}
  retry: 1
  allow_failure: false
  needs:
    - pipeline: $PARENT_PIPELINE_ID
      job: prepare
    - job: active-{cluster.get("name","")}-blue
      artifacts: true
      optional: true
    - job: active-{cluster.get("name","")}-green
      artifacts: true
      optional: true
  image:
    name: {image}
    pull_policy: always
  when: manual
  tags:
    - {S.runner_tag(ctx, platform)}
  script: {D.init("Rollback blue-green " + str(name))}
      - echo "Login a ambiente correspondiente"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "PROTOTIPO ROLLBACK BLUE-GREEN"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K"
      {D.open("dso_vanity", "Regresar trafico")}{S.vanity(ctx, type_deploy)}{D.close("dso_vanity")}    {D.after_script()}

  """

    pipe_bluegreen += rule_fragment(environment, branch, target_branch, trigger, ci)

    name_yml = f"pipe-bluegreen-{cluster.get('name','')}.yml"
    ctx.write_file(name_yml, pipe_bluegreen + D.hidden_job() + H.footer())

    trigger_bluegreen = f"""

identify-{cluster.get("name","")}-bluegreen:
  stage: deploy
  variables:
    {envs_definition}
    GIT_STRATEGY: none
    DEPLOYMENT_STRATEGY: {deployment_strategy}
    RESOURCE_STRATEGY: {resource_strategy}
  retry: 1
  allow_failure: false
  needs:
    - job: prepare
      artifacts: true
      optional: true
    - job: build-image
      artifacts: true
      optional: true
    - job: push-image
      artifacts: true
      optional: true
    - job: release
      artifacts: true
      optional: true
    - job: check-vulnerabilities
      artifacts: false
      optional: true
    - pipeline: $PARENT_PIPELINE_ID
      job: Assembling
  image:
    name: {image}
    pull_policy: always
  tags:
    - {S.runner_tag(ctx, platform)}
  script: {D.init("Identificar color activo " + str(name))}
      - echo "Login a ambiente correspondiente"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "PROTOTIPO IDENTIFY BLUE-GREEN"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K"
      {D.open("dso_identify", "Identificar blue o green")}{S.identify(ctx, type_deploy, platform, cluster.get('name',''))}{D.close("dso_identify")} {D.after_script()}
  artifacts:
    paths:
      - "*.yml"
    reports:
      dotenv: build.env
    expire_in: never



trigger-{cluster.get("name","")}-bluegreen:
  stage: deploy
  needs:
    - job: prepare
      artifacts: true
      optional: false
    - job: build-image
      artifacts: true
      optional: true
    - job: push-image
      artifacts: true
      optional: true
    - job: release
      artifacts: true
      optional: true
    - job: identify-{cluster.get("name","")}-bluegreen
      artifacts: true
      optional: false
  trigger:
    include:
      - artifact: pipe-bluegreen-{cluster.get("name","")}.yml
        job: identify-{cluster.get("name","")}-bluegreen
  variables:
    PARENT_PIPELINE_ID: $CI_PIPELINE_ID
    CI_DEPLOY_NAME: $CI_DEPLOY_NAME
    OC_DEPLOY_NAME: $CI_DEPLOY_NAME
    DEPLOY_ACTUAL: $DEPLOY_ACTUAL
    DEPLOY_PREV: $DEPLOY_PREV
    CI_REGISTRY_IMAG_QUAY: $CI_REGISTRY_IMAG_QUAY
    IMAGE_BLUE: $IMAGE_BLUE
    IMAGE_GREEN: $IMAGE_GREEN
"""
    return trigger_bluegreen


# ---------------------------------------------------------------------------- IaC

def iac_jobs(ctx, image, cluster, branch, type_deploy, type_run, platform):
    envs_definition = ""
    for key, value in cluster.items():
        envs_definition = f"{envs_definition}\n    {key}: {value}"

    name = cluster.get("name", "")
    jobs_iac = f"""

{type_deploy}-preview-{cluster.get("name","")}:
  stage: deploy
  variables:
    {envs_definition}
    GIT_STRATEGY: clone
  retry: 2
  allow_failure: false
  needs:
    - job: prepare
      artifacts: true
      optional: true
    - job: check-vulnerabilities
      artifacts: false
      optional: true
    - job: envs-vars
      artifacts: true
  image:
    name: {image}
    pull_policy: always
  tags:
    - {S.runner_tag(ctx, platform)}
  script:{D.init(f"IaC preview {type_deploy} - {name}")}
      - echo "Login a ambiente correspondiente"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "PROTOTIPO IAC"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" {D.open("dso_iac", "Preview " + str(type_deploy))}
      - !reference [.{type_deploy}-preview, script]{D.close("dso_iac")}{D.after_script()}
  artifacts:
    reports:
      dotenv: build.env
    expire_in: never



{type_deploy}-apply-{cluster.get("name","")}:
  stage: deploy
  variables:
    {envs_definition}
    GIT_STRATEGY: clone
  retry: 2
  allow_failure: false
  needs:
    - job: prepare
      artifacts: true
      optional: true
    - job: check-vulnerabilities
      artifacts: false
      optional: true
    - job: {type_deploy}-preview-{cluster.get("name","")}
      artifacts: true
      optional: false
    - job: envs-vars
      artifacts: true
  image:
    name: {image}
    pull_policy: always
  tags:
    - {S.runner_tag(ctx, platform)}
  script: {D.init(f"IaC apply {type_deploy} - {name}")}
      - echo "Login a ambiente correspondiente"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "PROTOTIPO IAC"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" {D.open("dso_iac", "Apply " + str(type_deploy))}
      - !reference [.{type_deploy}-apply, script]{D.close("dso_iac")}{D.after_script()}
  artifacts:
    when: always
    paths:
      - terraform/**/*.tf
    reports:
      dotenv: build.env
    expire_in: never



{type_deploy}-destroy-{cluster.get("name","")}:
  stage: deploy
  variables:
    {envs_definition}
    GIT_STRATEGY: clone
  retry: 2
  allow_failure: false
  when: {type_run}
  needs:
    - job: prepare
      artifacts: true
      optional: true
    - job: check-vulnerabilities
      artifacts: false
      optional: true
    - job: {type_deploy}-preview-{cluster.get("name","")}
      artifacts: true
      optional: false
    - job: {type_deploy}-apply-{cluster.get("name","")}
      artifacts: true
      optional: false
    - job: envs-vars
      artifacts: true
  image:
    name: {image}
    pull_policy: always
  tags:
    - {S.runner_tag(ctx, platform)}
  script: {D.init(f"IaC destroy {type_deploy} - {name}")}
      - echo "Login a ambiente correspondiente"
      {D.open("dso_login", "Login " + str(platform))}{S.login(ctx, platform)}{D.close("dso_login")}
      - echo "PROTOTIPO IAC"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" {D.open("dso_iac", "Destroy " + str(type_deploy))}
      - !reference [.{type_deploy}-destroy, script]{D.close("dso_iac")}{D.after_script()}
  artifacts:
    reports:
      dotenv: build.env
    expire_in: never

  rules:
    - when: never

"""
    return jobs_iac


# ---------------------------------------------------------------------------- iOS

IOS_VARS_POR_JOB = {
    "deploy": ["IOS_DIST_CERT_PASSWORD", "IOS_KEYCHAIN_PASSWORD"],
    "push-ipa": ["IOS_UPLOAD_APPLE_ID", "IOS_UPLOAD_APP_PASSWORD"],
}
_NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,40}[a-z0-9])?$")
_VALUES_RE = re.compile(r"^[A-Za-z0-9._-]+\.ya?ml$")


class ConfigError(Exception):
    """Error de configuracion (CONFIG_CICD o variables). Sale con codigo 1, como antes."""

    def __init__(self, message, check=None):
        super().__init__(message)
        self.check = check or []


def _ios_fail(msg):
    raise ConfigError(f"error iOS: {msg}",
                      ["La entrada type: ios de CONFIG_CICD y sus credenciales",
                       "Las variables RUNNER_IOS y RUNNER_INTERNET_TAG del grupo"])


def _secret_var(key, value):
    return (
        f"  {key}:\n"
        f"    value: {json.dumps(value)}\n"
        f"    expand: false\n"
    )


def _vars_block(cluster, job):
    out = ""
    for k in IOS_VARS_POR_JOB[job]:
        v = cluster.get(k)
        if not isinstance(v, str) or not v.strip():
            _ios_fail(f"CONFIG_CICD no trae {k} para el cluster '{cluster.get('name', '')}'")
        if v.strip() in ("...", "<pendiente>") or v.strip().startswith("<"):
            _ios_fail(f"{k} sigue con el valor de ejemplo en CONFIG_CICD")
        out += _secret_var(k, v)
    return out


def ios_jobs(clusters):
    if not isinstance(clusters, list) or len(clusters) != 1:
        _ios_fail("cada entrada type: ios necesita exactamente un cluster "
                  "(push-ipa es un nombre fijo y no puede repetirse)")
    cluster = clusters[0]
    for v in ("RUNNER_IOS", "RUNNER_INTERNET_TAG"):
        if not os.environ.get(v, "").strip():
            _ios_fail(f"falta la variable {v} en el grupo de GitLab")
    name = str(cluster.get("name", "")).strip()
    rama = os.environ.get("CI_COMMIT_BRANCH", "").strip()
    values = str(cluster.get("IOS_VALUES") or f"values-{rama}.yml").strip()
    if not _NAME_RE.match(name):
        _ios_fail(f"name '{name}' no es valido: minusculas, numeros y guiones")
    if not _VALUES_RE.match(values):
        _ios_fail(f"IOS_VALUES '{values}' no es valido: un nombre de archivo .yml o .yaml")

    return f"""
deploy-{name}:
 extends: .ios-deploy
 stage: deploy
 allow_failure: true
 variables:
  IOS_VALUES: {json.dumps(values)}
{_vars_block(cluster, "deploy")} needs:
 - job: prepare
   artifacts: true
   optional: false
 rules:
 - !reference [.rules-standard, rules-manual]

push-ipa:
 extends: .ios-push-ipa
 stage: deploy
 allow_failure: true
 variables:
  IOS_VALUES: {json.dumps(values)}
{_vars_block(cluster, "push-ipa")} needs:
 - job: prepare
   artifacts: true
   optional: false
 - job: deploy-{name}
   artifacts: true
 rules:
 - !reference [.rules-standard, rules-manual]
"""


__all__ = [n for n in dir() if not n.startswith("__")] + ["sys"]
