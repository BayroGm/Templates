
import json
import os
import sys
import re
import subprocess




# import requests

configuration_file = 'PipeJSON.json'


# Credenciales de texto que recibe cada job (salen de CONFIG_CICD).
IOS_VARS_POR_JOB = {
    "deploy": ["IOS_DIST_CERT_PASSWORD", "IOS_KEYCHAIN_PASSWORD"],
    "push-ipa": ["IOS_UPLOAD_APPLE_ID", "IOS_UPLOAD_APP_PASSWORD"],
}

_NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,40}[a-z0-9])?$")
_VALUES_RE = re.compile(r"^[A-Za-z0-9._-]+\.ya?ml$")


def _fail(msg):
    print(f"error iOS: {msg}")
    sys.exit(1)


def load_config_cicd(fallback_file="PipeJSON.json"):
    """Lee CONFIG_CICD (JSON en la variable, o ruta a un archivo si es tipo File).
    Si no existe la variable, usa el archivo de siempre. Nunca imprime el contenido."""
    raw = os.environ.get("CONFIG_CICD", "").strip()
    if raw:
        if not raw.lstrip().startswith(("{", "[")) and os.path.isfile(raw):
            with open(raw, "r", encoding="utf-8") as f:
                raw = f.read()
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            _fail(f"CONFIG_CICD no es un JSON valido (linea {e.lineno}, columna {e.colno})")
    with open(fallback_file, "r", encoding="utf-8") as f:
        return json.load(f)


def is_ios_pipeline(json_data):
    """True si la entrada de la rama actual es type: ios."""
    branch = os.environ.get("CI_COMMIT_BRANCH", "")
    cd = json_data.get("cd", [])
    if isinstance(cd, dict):
        cd = [cd]
    return any(e.get("type") == "ios" and e.get("branch") == branch for e in cd)


def _secret_var(key, value):
    # expand: false -> un "$" dentro de la contrasena no se interpreta como variable.
    # json.dumps produce una cadena entre comillas dobles valida en YAML.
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
            _fail(f"CONFIG_CICD no trae {k} para el cluster '{cluster.get('name', '')}'")
        if v.strip() in ("...", "<pendiente>") or v.strip().startswith("<"):
            _fail(f"{k} sigue con el valor de ejemplo en CONFIG_CICD")
        out += _secret_var(k, v)
    return out


def generate_ios_jobs(clusters):
    """Genera deploy-<name> y push-ipa. Recibe la lista 'clusters' de la entrada."""
    if not isinstance(clusters, list) or len(clusters) != 1:
        _fail("cada entrada type: ios necesita exactamente un cluster "
              "(push-ipa es un nombre fijo y no puede repetirse)")
    cluster = clusters[0]

    for v in ("RUNNER_IOS", "RUNNER_INTERNET_TAG"):
        if not os.environ.get(v, "").strip():
            _fail(f"falta la variable {v} en el grupo de GitLab")

    name = str(cluster.get("name", "")).strip()
    rama = os.environ.get("CI_COMMIT_BRANCH", "").strip()
    values = str(cluster.get("IOS_VALUES") or f"values-{rama}.yml").strip()
    if not _NAME_RE.match(name):
        _fail(f"name '{name}' no es valido: minusculas, numeros y guiones")
    if not _VALUES_RE.match(values):
        _fail(f"IOS_VALUES '{values}' no es valido: un nombre de archivo .yml o .yaml")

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


def enmascarar_ios(yaml_content):
    """Oculta las credenciales de iOS del YAML antes de imprimirlo en el log."""
    patron = re.compile(
        r'((?:IOS_[A-Z_]*PASSWORD|IOS_UPLOAD_APPLE_ID):\s*\n\s*value:\s*)"(?:[^"\\]|\\.)*"'
    )
    return patron.sub(r'\1"********************"', yaml_content)





TEMPLATES_REF = os.environ.get("CI_BRANCH_PREV", "").strip() or "main"

print(f"Templates CI REF = {TEMPLATES_REF}")


TEMPLATES_PROJECT = "devsecops/templates-ci"
TEMPLATES_REF = os.environ.get("CI_BRANCH_PREV", "").strip() or "main"

print(f"Usando templates desde rama/ref: {TEMPLATES_REF}")

def include_template(file_or_files, ref=None):
    """
    Genera includes de devsecops/templates-ci usando ref dinámico.
    Si CI_BRANCH_PREV viene vacío, usa main.
    """
    selected_ref = ref or TEMPLATES_REF

    if isinstance(file_or_files, list):
        files_yaml = ""
        for item in file_or_files:
            files_yaml += f"\n'{item}"

        return f"""
  - project: {TEMPLATES_PROJECT}
    ref: "{selected_ref}"
    file:{files_yaml}"""

    return f"""
  - project: {TEMPLATES_PROJECT}
    ref: "{selected_ref}"
    file: {file_or_files}"""


def generate_rule_fragment(environment, branch, target_branch, trigger, ci):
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

def verify_apply_project_factory():
    if os.environ.get('APPLY_PROJECT_FACTORY', '').lower() == 'true':
        return (
            "\n"
            "  - project: devsecops/templates-ci\n"
            "    file: /application/banorte/project-factory/gitlab-factory.yml\n"
        )
    return ""

# Generate CI
def generate_ci_from_json(json_data):
    cd_env = json_data.get("cd", [])
    valid_branch = False
    yaml_output = f"""
stages:
  - build
  - test
  - deploy
  - cloud-functions
  - workflow
  - store-procedure

# default:
#  after_script:
#    - !reference [.ai-diagnostics, after_script]
include:
#  - project: devsecops/templates-ci
#     file: /general/gitlab/ai-diagnostics.yml

    """

    target_branch_ft = ""
    cd_mode = ""
    type_deploy_ft = ""
    platform_ft = ""
    image_ft =  ""
    clusters_ft = ""
    brach_ft = ""


    for envs in cd_env:
        deployft = envs.get("deploy-ft", "false")
        if (deployft == "true"):
            global flagDelete
            flagDelete = True
            target_branch_ft = envs.get("target-branch", "null")
            cd_mode = envs.get("cd-mode", "single-job")
            type_deploy_ft = envs.get("type", "")
            platform_ft = envs.get("platform", "")
            image_ft =  envs.get("image", "")
            clusters_ft = envs.get("clusters",[])
            brach_ft = "feature"



    for envs in cd_env:
        branch = envs.get("branch", "")
        ci = envs.get("ci", "")
        build_image = envs.get("build-image", "buildah")
        deployft = envs.get("deploy-ft", "false")
        includes = ""

           
        if ((branch == os.environ.get('CI_COMMIT_BRANCH')) or ((branch in os.environ.get('CI_COMMIT_BRANCH')) and (deployft == "true"))) and ((ci == "source-code") or (ci == "external-image") or (ci == "tag-image")  or (ci == "deploy-dast") or (ci == "mirror") or (ci == "cicd-no-scan") or (ci == "vertex-ai") or (ci == "white-box") or (ci == "white-box-no-build") or (ci == "config-files") or (ci == "iac") or (ci == "build-container") or (ci == "only-deploy")):
            if (ci == "source-code"):
                global flag_dast
                flag_dast = True
                tec_build = os.environ.get('TEC_BUILD', 'no_apply')
                unit_test = os.environ.get('APPLY_UNIT_TEST', '')
                deploy_artifacts = os.environ.get('APPLY_DEPLOY_ARTIFACTS', '')

                if (tec_build != "no_apply"):
                    includes += f"""
 """        
                    includes += add_includes_general_jobs(ci, build_image) 
                    includes += add_includes_by_security_scanning(ci)
                    includes += add_includes_for_package_manager(tec_build)
                    includes += "\n"
                    if (os.environ.get('CI_ONLY','false') != "true"):
                      includes += "REPLACE_DEPLOY" # Generar un texto que se remplazara en base al despliegue

                    fragment_jobs = generate_job_delete_features(flagDelete, target_branch_ft, image_ft, clusters_ft, brach_ft, type_deploy_ft, platform_ft)
                    fragment_jobs += generate_ci_script(tec_build, unit_test, deploy_artifacts)
                else:
                  print("Framework/Tecnología no encontrada")
                  sys.exit(1) 

                yaml_output += includes + fragment_jobs
            elif (ci == "external-image"):
              print("Hello Word!")
              flag_dast = True
              tec_build = os.environ.get('TEC_BUILD', 'no_apply')

              if (tec_build != "no_apply"):
                  includes += f"""
"""        
                  includes += add_includes_general_jobs(ci, build_image) 
                  includes += add_includes_by_security_scanning(ci)
                  includes += add_includes_for_package_manager(tec_build)
                  includes += "\n"
                  if (os.environ.get('CI_ONLY','false') != "true"):
                    includes += "REPLACE_DEPLOY" # Generar un texto que se remplazara en base al despliegue

                  fragment_jobs = generate_job_delete_features(flagDelete, target_branch_ft, image_ft, clusters_ft, brach_ft, type_deploy_ft, platform_ft)
              else:
                print("Framework/Tecnología no encontrada")
                sys.exit(1) 

              yaml_output += includes + fragment_jobs
            elif (ci == "tag-image"):     
              print("Hello Word!")
              includes = f"""
  - project: devsecops/templates-ci
    file: """
              includes += include_template('/general/gitlab/prepare.yml')
              includes += include_template('/general/podman/push-images-environments.yml')
              includes += include_template('/general/gitlab/default-rules.yml')
              includes += include_template('/general/quay/credentials.yml')
              includes += verify_apply_project_factory()
              includes += "\n"
              if (os.environ.get('CI_ONLY','false') != "true"):
                includes += "REPLACE_DEPLOY"
              yaml_output += includes
            elif (ci == "deploy-dast"):
              includes += f"""
 """ 
              includes += include_template('/general/gitlab/prepare.yml')
              includes += verify_apply_project_factory()
              includes += include_template('/general/gitlab/default-rules.yml')
              includes += add_includes_by_security_scanning(ci)
              includes += "\n"
              if (os.environ.get('CI_ONLY','false') != "true"):
                includes += "REPLACE_DEPLOY"
              yaml_output += includes
              flag_dast = True
            elif (ci == "only-deploy"):
              includes += f"""
 """ 
              includes += include_template('/general/gitlab/prepare.yml')
              includes += verify_apply_project_factory()
              includes += include_template('/general/gitlab/default-rules.yml')
              includes += "\n"
              if (os.environ.get('CI_ONLY','false') != "true"):
                includes += "REPLACE_DEPLOY"
              yaml_output += includes
              flag_dast = False
            elif (ci == "cicd-no-scan"):
                tec_build = os.environ.get('TEC_BUILD', 'no_apply')
                unit_test = os.environ.get('APPLY_UNIT_TEST', '')
                deploy_artifacts = os.environ.get('APPLY_DEPLOY_ARTIFACTS', '')

                if (tec_build != "no_apply"):
                    includes += f"""
"""        
                    includes += add_includes_general_jobs(ci, build_image) 
                    includes += add_includes_for_package_manager(tec_build)
                    includes += "\n"
                    if (os.environ.get('CI_ONLY','false') != "true"):
                      includes += "REPLACE_DEPLOY" # Generar un texto que se remplazara en base al despliegue

                    fragment_jobs = generate_ci_script(tec_build, unit_test, deploy_artifacts)
                else:
                  print("Framework/Tecnología no encontrada")
                  sys.exit(1) 

                yaml_output += includes + fragment_jobs          
            elif (ci == "white-box"):
                flag_dast = False
                tec_build = os.environ.get('TEC_BUILD', 'no_apply')
                unit_test = os.environ.get('APPLY_UNIT_TEST', '')
                deploy_artifacts = os.environ.get('APPLY_DEPLOY_ARTIFACTS', '')

                if (tec_build != "no_apply"):
                    includes += f"""
"""       
                    includes += add_includes_general_jobs(ci, build_image) 
                    includes += add_includes_by_security_scanning(ci)
                    includes += add_includes_for_package_manager(tec_build)
                    includes += "\n"
                    if (os.environ.get('CI_ONLY','false') != "true"):
                      includes += "REPLACE_DEPLOY" # Generar un texto que se remplazara en base al despliegue

                    fragment_jobs = generate_job_delete_features(flagDelete, target_branch_ft, image_ft, clusters_ft, brach_ft, type_deploy_ft, platform_ft)
                    fragment_jobs += generate_ci_script(tec_build, unit_test, deploy_artifacts)
                else:
                  print("Framework/Tecnología no encontrada")
                  sys.exit(1) 

                yaml_output += includes + fragment_jobs
            elif (ci == "white-box-no-build"):
                flag_dast = True
                tec_build = os.environ.get('TEC_BUILD', 'no_apply')
                unit_test = os.environ.get('APPLY_UNIT_TEST', '')
                deploy_artifacts = os.environ.get('APPLY_DEPLOY_ARTIFACTS', '')

                if (tec_build != "no_apply"):
                    includes += f"""
 """        
                    includes += add_includes_general_jobs(ci, build_image) 
                    includes += add_includes_by_security_scanning(ci)
                    includes += "\n"
                    if (os.environ.get('CI_ONLY','false') != "true"):
                      includes += "REPLACE_DEPLOY" # Generar un texto que se remplazara en base al despliegue
                    # fragment_jobs = generate_job_delete_features(flagDelete, target_branch_ft, image_ft, clusters_ft, brach_ft, type_deploy_ft, platform_ft)
                else:
                  print("Framework/Tecnología no encontrada")
                  sys.exit(1) 

                yaml_output += includes

            elif (ci == "vertex-ai"):
                flag_dast = False
                tec_build = os.environ.get('TEC_BUILD', 'no_apply')
                unit_test = os.environ.get('APPLY_UNIT_TEST', '')
                deploy_artifacts = os.environ.get('APPLY_DEPLOY_ARTIFACTS', '')

                if (tec_build != "no_apply"):
                    includes += f"""
 """        
                    includes += add_includes_general_jobs(ci, build_image) 
                    includes += add_includes_by_security_scanning(ci)
                    includes += add_includes_for_package_manager(tec_build)
                    includes += "\n"
                    if (os.environ.get('CI_ONLY','false') != "true"):
                      includes += "REPLACE_DEPLOY" # Generar un texto que se remplazara en base al despliegue

                    fragment_jobs = generate_job_delete_features(flagDelete, target_branch_ft, image_ft, clusters_ft, brach_ft, type_deploy_ft, platform_ft)
                    fragment_jobs += generate_ci_script(tec_build, unit_test, deploy_artifacts)
                else:
                  print("Framework/Tecnología no encontrada")
                  sys.exit(1) 

                yaml_output += includes + fragment_jobs
            elif (ci == "build-container"):
                flag_dast = False
                tec_build = os.environ.get('TEC_BUILD', 'no_apply')
                unit_test = os.environ.get('APPLY_UNIT_TEST', '')
                deploy_artifacts = os.environ.get('APPLY_DEPLOY_ARTIFACTS', '')

                if (tec_build != "no_apply"):
                    includes += f"""
 """        
                    includes += add_includes_general_jobs(ci, build_image) 
                    includes += add_includes_by_security_scanning(ci)
                    includes += add_includes_for_package_manager(tec_build)
                    includes += "\n"
                    if (os.environ.get('CI_ONLY','false') != "true"):
                      includes += "REPLACE_DEPLOY" # Generar un texto que se remplazara en base al despliegue

                    fragment_jobs = generate_job_delete_features(flagDelete, target_branch_ft, image_ft, clusters_ft, brach_ft, type_deploy_ft, platform_ft)
                    fragment_jobs += generate_ci_script(tec_build, unit_test, deploy_artifacts)
                else:
                  print("Framework/Tecnología no encontrada")
                  sys.exit(1) 

                yaml_output += includes + fragment_jobs
            elif (ci == "config-files") or (ci == "iac"):    
              print("Archivos de configuración kubernetes o IaC")
              if (os.environ.get('APPLY_DAST','false') == "true"):
                flag_dast = True 
              includes += f"""
 """  
              includes += add_includes_general_jobs(ci, build_image) 
              includes += add_includes_by_security_scanning(ci)
              includes += "\n"
              if (os.environ.get('CI_ONLY','false') != "true"):
                includes += "REPLACE_DEPLOY"
              yaml_output += includes
            valid_branch = True
        elif (branch == os.environ.get('CI_COMMIT_BRANCH')):
            includes += f"""
 """ 
            includes += include_template('/general/gitlab/prepare.yml')
            
            includes += verify_apply_project_factory()
            includes += "\n"
            if (os.environ.get('CI_ONLY','false') != "true"):
              includes += "REPLACE_DEPLOY"
            yaml_output += includes
            valid_branch = True

    if (not valid_branch):
        job_default = f"""
revision-config-json:
  stage: build
  image: quay.ocp.banorte.com/base/jq-git-oc:latest
  tags:
    - $RUNNER_DOCKER 
  script: 
      - echo "NO APLICA CI-CD PARA LA RAMA $CI_COMMIT_BRANCH"
      - echo "Pongase en contacto con su ingeniero DevSecOps en caso de requerir configuar el CI-CD para esta rama"
  interruptible: true
  """
        yaml_output += job_default


  
    return yaml_output

def add_includes_general_jobs(ci, build_image):  
  includes = ""
  # includes += include_template('/general/gitlab/ai-diagnostics.yml'}"
  includes += include_template('/general/gitlab/variables-power.yml')
  includes += include_template('/general/gitlab/automerge.yml')
  includes += include_template('/general/gitlab/commit-file.yml')
  includes += include_template('/general/gitlab/prepare_appsettings_azure.yml')
  # includes += include_template('/general/gitlab/sanity-api.yml'}"  
  # includes += include_template('/general/megalinter/mega-linter.yml')
  includes += include_template('/general/sonarqube/sonar.yml')
  includes += include_template('/general/gitlab/prepare.yml')
  includes += verify_apply_project_factory()  
  includes += include_template('/general/gitlab/default-rules.yml')
  if (ci != "config-files") and (ci != "iac") and (ci != "white-box") and (ci != "white-box-no-build") and (ci != "external-image"):
    includes += include_template('/general/quay/credentials.yml')
    includes += include_template('/general/podman/push-image-anchor.yml')
    
    includes += include_template('/general/quay/delete-anchor.yml')
    if (build_image == "podman"):
      includes += include_template('/general/podman/build-image-shell.yml')
    elif(build_image == "no-build"): 
        includes += f"\n{'  # No Aplica BuildImage '}"
    else:
      includes += include_template('/general/podman/build-image.yml')
  if ci not in ("cicd-no-scan"):
    includes += include_template('/security/check-vulnerabilities.yml')
  return includes

def add_includes_by_security_scanning(ci):
  includes="" 
  if (os.environ.get('APPLY_SAST_SCA') == "true"):
      includes += include_template('/security/checkmarx/checkmarx.yml')
      includes += include_template('/security/checkmarx/checkmarx-anchor.yml')
      # if (os.environ.get('SCA_DISABLE', '') == "true") and (os.environ.get('SAST_DISABLE', '') == "true"):
      #   includes += include_template('/security/no-scanning-sast-sca.yml'} \n"
      # elif (os.environ.get('SAST_DISABLE', '') == "true"):
      #   includes += include_template('/security/no-scanning-sast.yml'} \n"
  else:
    if ci != "iac":
      includes += include_template('/security/no-scanning-sast-sca.yml')

  if (os.environ.get('APPLY_SECRETS') == "true"):
      includes += include_template('/security/secrets/detect-secrets.yml')
  if (os.environ.get('APPLY_CONTAINER') == "true"):
      if (os.environ.get('CONTAINER_SCAN', 'clair') == "clair"):
        includes += include_template('/security/clair/clair.yml')
      else:
        includes += include_template('/security/tenable/tenable.yml')

  if (os.environ.get('APPLY_CONTAINER') == "false") and ( ci != "external-image") and ( ci != "deploy-dast"):
      if (os.environ.get('APPLY_DAST') == "false"):
        if (os.environ.get('SAST_DISABLE', '') == "true"):
          includes += include_template('/security/no-scanning-dast-container-sast.yml')
        else:
          includes += include_template('/security/no-scanning-dast-container.yml')
      else:
        includes += include_template('/security/no-scanning-container.yml')
  elif (os.environ.get('APPLY_DAST') == "false") and ( ci != "external-image"):
      includes += include_template('/security/no-scanning-dast.yml')

  return includes

def add_includes_for_package_manager(tec_build):
  includes="" # Config by manager package
  if ((tec_build == "mvn-quarkus") or (tec_build == "mvn-quarkus-nt") or (tec_build == "mvn-java") or (tec_build == "mvn-spring-nt")):
      includes += include_template('/application/anchors/mvn/maven-package.yml')
      includes += include_template('/application/anchors/mvn/maven-test.yml')
      includes += include_template('/application/anchors/mvn/maven-deploy.yml')
      includes += include_template('/application/anchors/mulesoft/mulesoft-deploy.yml')
  elif(tec_build == "npm" or tec_build == "npm-react" or tec_build ==  "npm-angular" or tec_build == "npm-express" or tec_build == "npm-vue" ):
      includes += include_template('/application/anchors/npm/npm-package.yml')
      includes += include_template('/application/anchors/npm/npm-test.yml')
      includes += include_template('/application/anchors/npm/npm-deploy.yml')
  elif(tec_build == "pnpm" or tec_build == "pnpm-react" or tec_build ==  "pnpm-angular" or tec_build == "pnpm-express" or tec_build == "pnpm-vue"):
      includes += include_template('/application/anchors/npm/pnpm-deploy.yml')   
      includes += include_template('/application/anchors/npm/pnpm-package.yml')
      includes += include_template('/application/anchors/npm/pnpm-test.yml')
  elif (tec_build == "nuget-dotnet"):
      includes += include_template('/application/anchors/nuget/nuget-package.yml')
      includes += include_template('/application/anchors/nuget/nuget-test.yml')
      includes += include_template('/application/anchors/nuget/nuget-deploy.yml')
  elif (tec_build == "gradle-java"):
      includes += include_template('/application/anchors/gradle/gradle-package.yml')
      includes += include_template('/application/anchors/gradle/gradle-test.yml')
      includes += include_template('/application/anchors/gradle/gradle-deploy.yml')
  elif (tec_build == "nginx"):
      includes += include_template('/application/anchors/nginx_anchor.yml')
  elif (tec_build == "ace"):
     includes += include_template('/application/anchors/ibm/mca_anchor.yml')
  elif (tec_build == "docker"):
      includes += include_template('/application/anchors/docker_anchor.yml')
  elif (tec_build == "python"):
      includes += include_template('/application/anchors/python/python_anchor.yml')
  elif (tec_build == "flutter"):
      includes += include_template('/application/anchors/flutter/flutter-package.yml')
      includes += include_template('/application/anchors/flutter/flutter-test.yml')
      includes += include_template('/application/anchors/flutter/flutter-deploy.yml')
  elif (tec_build == "external-image"):
      includes += include_template('/security/externo-interno-din.yml')
      includes += include_template('/security/anchors-pipe/externo-interno-anchor.yml')
  return includes

def generate_ci_script(tec_build, unit_test, deploy_artifacts):
  #Inicializar la variable
  fragment_jobs_ci = ""

  print("El anchor del build es :"+tec_build)
  if(tec_build != ""):
    fragment_jobs_ci = f"""

build:
  extends: .build-{tec_build}
  rules:
    - !reference [.rules-standard, rules]
""" 
  if (unit_test == "true"):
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
    print("Se agrega unit test")
  if (deploy_artifacts == "true"):
    fragment_jobs_ci += f"""

deploy-artifacts:
  extends: .deploy-{tec_build}
  rules:
    - !reference [.rules-standard, rules]
"""
    print("Se agrega deploy artifacts")

  return fragment_jobs_ci

def generate_job_delete_features(flagD, target_branch_ft, image, clusters, branch, type_deploy, platform,):
  fragment_jobs_delete_ft = ""

  if (flagD):

    print("Se agrega job de Debug images")

    job_delete_ft = ""
    for cluster in clusters:

      envs_definition = ""
      for key, value in cluster.items():
          # envs_definition += f"    \"{key}\": \"{value}\" \n"
          envs_definition = f"{envs_definition}\n    {key}: {value}"

      # Estructura del job de Delete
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
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      - CI_DEPLOY_NAME="$CI_DEPLOY_DEFAULT-$BRANCH_FT"
      - if [[ $KEEP_SOURCE_DEP == true ]]; then echo "SOURCE BRANCH diferente a rama Feature, se MANTIENE el despliegue"; exit 0; else echo "Se procede a la eliminacion del despliegue previo de $BRANCH_FT"; fi
      {generate_login_script(platform)} 
      - echo "Se procede a eliminar el despliegue"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K"      
      {generate_delete_script(type_deploy)} 
  """

    fragment_jobs_delete_ft += job_delete_ft

  return fragment_jobs_delete_ft


# Generate CD
def generate_cd_from_json(json_data, yaml_ci):
    global flag_dast
    cd_env = json_data.get("cd", [])
    yaml_output = yaml_ci
    for envs in cd_env:
        
        environment = envs.get("environment", "")
        ci = envs.get("ci", "")
        branch = envs.get("branch", "")
        deployft = envs.get("deploy-ft", "false")
        cd_mode = envs.get("cd-mode", "single-job")
        cd_anchors = envs.get("cd-anchors", "")
        cd_execution_flow = envs.get("cd-execution-flow", "sequential")
        type_deploy = envs.get("type", "")
        type_run = envs.get("type-run", "on_success")
        platform = envs.get("platform", "")
        deployment_strategy = envs.get("deployment-strategy", "")
        resource_strategy = envs.get("resource-strategy", "route")
        image =  envs.get("image", "")
        path_trigger_project = envs.get("trigger-project","")
        if ((branch == os.environ.get('CI_COMMIT_BRANCH')) or ((branch in os.environ.get('CI_COMMIT_BRANCH')) and (deployft == "true"))) and (os.environ.get('CI_ONLY','false') != "true"):
          
          include_deploy=add_includes_by_type_deploy(type_deploy, False)
          include_deploy+=add_includes_by_platform(platform)
          if (ci == "iac"):
            include_deploy+=add_includes_by_iac(type_deploy)
          yaml_output = yaml_output.replace( "REPLACE_DEPLOY",include_deploy)

          if type_deploy == "ios":
              yaml_output += generate_ios_jobs(envs.get("clusters", []))
              yaml_output += generate_rule_fragment(environment, os.environ.get('CI_COMMIT_BRANCH'), envs.get("target-branch", ""), envs.get("trigger", ""), ci)
              break   # sin rollback, rollout, delete, DAST ni check-cd

          for cluster in envs.get("clusters",[]):
              if (deployment_strategy == "blue-green"):
                print("blue-green strategy ")
                yaml_output += generate_deploy_strategy_job(image, cluster, os.environ.get('CI_COMMIT_BRANCH'), type_deploy, platform, environment,envs.get("target-branch", ""), envs.get("trigger", ""), ci, deployment_strategy, resource_strategy)
                # yaml_output += generate_deploy_strategy_job(image, cluster, os.environ.get('CI_COMMIT_BRANCH'), environment, type_deploy, platform, path_trigger_project)
              elif (ci == "iac"):
                print("IaC")
                yaml_output += generate_iac_jobs(image, cluster, os.environ.get('CI_COMMIT_BRANCH'), type_deploy, type_run, platform)
              elif (cd_mode == "multi-job"):
                print("CD con multiples jobs")
                yaml_output += generate_deploy_multi_jobs(cluster, os.environ.get('CI_COMMIT_BRANCH'), environment, type_deploy, type_run, platform, cd_anchors, cd_execution_flow)
              elif (cd_mode == "multi-job-v2"):
                print("CD con multiples jobs")
                yaml_output += generate_deploy_multi_jobsv2(cluster, os.environ.get('CI_COMMIT_BRANCH'), environment, type_deploy, type_run, platform, cd_anchors, cd_execution_flow)
                            
              else:
                # if (type_deploy == "mlops-gcp"):
                #   yaml_output += generate_upload_gcp_job(cluster, image) 
                # else:
                #   yaml_output += generate_deploy_job(image, cluster, os.environ.get('CI_COMMIT_BRANCH'), environment, type_deploy, platform, path_trigger_project)
                if ((platform == "NA") and (type_deploy == "mlops-gcp")) or (platform != "NA"):
                  yaml_output += generate_deploy_job(image, cluster, os.environ.get('CI_COMMIT_BRANCH'), environment, type_deploy, type_run, platform, path_trigger_project)
          if(os.environ.get('APPLY_DAST') == "true") and (flag_dast) and (branch != "golden-image-refresh"):
              yaml_output += generate_job_dast(envs.get("clusters",[]), branch, cd_mode, cd_anchors, type_deploy)
              yaml_output += generate_job_delete(image, envs.get("clusters",[]), os.environ.get('CI_COMMIT_BRANCH'), type_deploy, platform, path_trigger_project)
          # flag_dast = False
          if (type_deploy != "mlops-gcp") and not (deployment_strategy) and (platform != "NA") and (ci != "iac") and (cd_mode != "multi-job") and (cd_mode != "multi-job-v2"):
            yaml_output += generate_job_rollback(image, envs.get("clusters",[]), os.environ.get('CI_COMMIT_BRANCH'), type_deploy, platform, environment,envs.get("target-branch", ""), envs.get("trigger", ""), ci)
          yaml_output += generate_rule_fragment(environment, os.environ.get('CI_COMMIT_BRANCH'), envs.get("target-branch", ""), envs.get("trigger", ""), ci)

          break # se rompe el ciclo para evitar despliegues simultaneos al mismo ambiente
        elif ((branch == os.environ.get('CI_COMMIT_BRANCH')) or ((branch in os.environ.get('CI_COMMIT_BRANCH')) and (deployft == "true"))):
          yaml_output += generate_rule_fragment(environment, os.environ.get('CI_COMMIT_BRANCH'), envs.get("target-branch", ""), envs.get("trigger", ""), ci)
          break # se rompe el ciclo para evitar despliegues simultaneos al mismo ambiente
    return yaml_output

# Incluir el archivo YAML donde está los JOBS para desplegar etc...
def add_includes_by_type_deploy(type_deploy, cancel_dast):
  includes = f"""
  - project: devsecops/templates-ci
    file: """  
  if(type_deploy == "helm" ):
    # includes += f"\n{'      - /general/openshift/login.yml'}"
    includes += include_template('/general/gitlab/commit-file.yml')
    includes += include_template('/application/anchors/helm/helm-deploy.yml')
    includes += include_template('/application/anchors/helm/helm-rollback.yml')
    includes += include_template('/application/anchors/helm/helm-rollout.yml')
    includes += include_template('/application/anchors/helm/helm-uninstall.yml')
    #En desarrollo rollout
    #includes += include_template('/application/anchors/helm/helm-uninstall.yml')
  elif( type_deploy == "ansible" ):
    includes += include_template('/application/anchors/ansible/job-template-launch.yml') 
  elif(type_deploy == "azure-function" or type_deploy == "azure-logic" or type_deploy == "azure-container" or type_deploy == "azure-function-ts" or type_deploy == "azure-webapp"):
    # Incluir el anchor
    includes += include_template('/cloud/azure/azure-anchors.yml') 
  elif(type_deploy == "newapp" ):
    includes += include_template('/general/quay/master.yml')
    includes += include_template('/general/openshift/master.yml')
  elif(type_deploy == "mlops-gcp" ):
    includes += include_template('/cloud/gcp/mlops/upload-gcp.yml')
    # includes += include_template('/cloud/gcp/mlops/push-image-anchor.yml')
    # includes += include_template('/cloud/gcp/mlops/trigger-dag-anchor.yml')
  elif(type_deploy == "gcp"):
    includes += include_template('/cloud/gcp/compute/cloud-function.yml')
    includes += include_template('/cloud/gcp/compute/workflow.yml')
    includes += include_template('/cloud/gcp/compute/store-procedure.yml')
  elif(type_deploy == "cloud-run" ):
    includes += include_template('/cloud/gcp/compute/cloud-run.yml')
  elif(type_deploy == "cloud-function" ):
    includes += include_template('/cloud/gcp/compute/cloud-function.yml')
  elif(type_deploy == "container-image-gcp" ):
    includes += include_template('/cloud/gcp/artifact-registry/container-image.yml')
  elif(type_deploy == "vertex-ai-pipelines" ):
    includes += include_template('/cloud/gcp/ai/vertex-ai-pipeline.yml')
  elif(type_deploy == "dataflow" ):
    includes += include_template('/cloud/gcp/data-processing/dataflow.yml')
  elif(type_deploy == "cloud-storage" ):
    includes += include_template('/cloud/gcp/storage/cloud-storage.yml')
  elif(type_deploy == "firestore" ):
    includes += include_template('/cloud/gcp/storage/firestore.yml')
  elif(type_deploy == "conv-agents" ):
    includes += include_template('/cloud/gcp/ai/conv-agents.yml')
  elif(type_deploy == "datapower" ):
    includes += include_template('/application/anchors/ibm/datapower.yml')  
  elif(type_deploy == "ace" ):
    includes += include_template('/general/gitlab/commit-file.yml')
    includes += include_template('/application/anchors/helm/helm-deploy.yml')
    includes += include_template('/application/anchors/helm/helm-rollback.yml')
    includes += include_template('/application/anchors/helm/helm-uninstall.yml')
    # incluir para hacer el BUILD
    includes += include_template('/application/anchors/ibm/mca_anchor.yml')    
  elif(type_deploy == "oc-apply" ):
    includes += include_template('/general/openshift/anchors/oc-apply.yml') 
  elif(type_deploy == "ios"):
    includes += include_template('/application/anchors/ios/ios-anchors.yml')
  else:
    print("No se aplica ningun despliegue, no se especifico type-deploy")

  if(os.environ.get('APPLY_DAST') == "true") and (flag_dast) and not (cancel_dast):
    if (os.environ.get('DAST_REMOTE') == "true"):
      includes += include_template('/security/appscan/dast_remote.yml')
      includes += include_template('/security/appscan/dast_remote_anchor.yml')
      includes += include_template('/security/check-vulnerabilities-dast.yml')
    else:
      includes += include_template('/security/appscan/dast_aut.yml')
      includes += include_template('/security/check-vulnerabilities-dast.yml')
  return includes

def add_includes_by_platform(platform):
  includes = f"""
  - project: devsecops/templates-ci
    file: """
  if(platform == "gcp" ):
    includes += include_template('/cloud/gcp/gcp-login.yml')
  elif(platform == "ibm" ):
    includes += include_template('/cloud/ibm/ibm-login.yml')
    includes += include_template('/cloud/ibm/ibm-get-ingress.yml')
  elif(platform == "ocp" ):
    includes += include_template('/general/openshift/login.yml')
    includes += include_template('/general/openshift/anchors/oc-identify-bg.yml')
    includes += include_template('/general/openshift/anchors/oc-get-route-din.yml')

  return includes

# Por eliminar
# def generate_upload_gcp_job(cluster, image):
#   envs_definition = ""
  
#   for key, value in cluster.items():
#       # envs_definition += f"    \"{key}\": \"{value}\" \n"
#       envs_definition = f"{envs_definition}\n    {key}: {value)

# # Struct del job de Deploy
#   job_push = f"""

# upload-gcp:
#   stage: deploy
#   image:
#     name: {image}
#     # entrypoint: [""]
#   variables:
#     {envs_definition}
#     GIT_STRATEGY: none
#   interruptible: true
#   needs:
#     - job: prepare
#       artifacts: true
#       optional: false
#     - job: build-image
#       artifacts: true
#       optional: true
#     - job: check-vulnerabilities
#       artifacts: true
#       optional: true
#   tags:
#     - $RUNNER_DOCKER
#   before_script:
#       - echo -e "\\e[0Ksection_start:`date +%s`:var_env1[collapsed=true]\\r\\e[0KENVIRONMENT ";
#       - env
#       - echo -e "\\e[0Ksection_end:`date +%s`:var_env1\\r\\e[0K" 
#       - !reference [.upload-gcp, before_script]
#   script:    
#       - !reference [.upload-gcp, script]
#   rules:
#     - !reference [.rules-standard, rules]  """

#   return job_push

def generate_deploy_job(image, cluster, branch, environment, type_deploy, type_run, platform, path_trigger_project):
  envs_definition = ""

  
  
  for key, value in cluster.items():
      # envs_definition += f"    \"{key}\": \"{value}\" \n"
      envs_definition = f"{envs_definition}\n    {key}: {value}"

# Struct del job de Deploy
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


  if type_deploy == "trigger":
    job_deploy = f"""
{job_deploy}
  trigger:
    project: {path_trigger_project}
    branch: {branch}
    """
  else:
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
  before_script:
  - |
      echo "🔒 Validación de horario de despliegue"

      export TZ=America/Mexico_City
      echo "Hora actual (México): $(date +%H:%M)"
      echo "Rama actual: $CI_COMMIT_BRANCH"

      # ✅ SOLO validar si es main y existe H_EJECUCION
      if [ "$CI_COMMIT_BRANCH" = "main" ] && [ -n "$H_EJECUCION" ]; then

        echo "⏰ Validando horario de ejecución ($H_EJECUCION)"

        # Validar formato HH:MM - HH:MM
        if ! echo "$H_EJECUCION" | grep -Eq '^[0-9]{{2}}:[0-9]{{2}}[[:space:]]*-[[:space:]]*[0-9]{{2}}:[0-9]{{2}}$'; then
          echo "🚫 Formato inválido de H_EJECUCION: '$H_EJECUCION'"
          echo "Formato esperado: HH:MM - HH:MM"
          exit 1
        fi

        NOW_MIN=$((10#$(date +%H) * 60 + 10#$(date +%M)))

        INICIO=$(echo "$H_EJECUCION" | cut -d'-' -f1 | tr -d ' ')
        FIN=$(echo "$H_EJECUCION" | cut -d'-' -f2 | tr -d ' ')

        INI_MIN=$((10#${{INICIO%:*}} * 60 + 10#${{INICIO#*:}}))
        FIN_MIN=$((10#${{FIN%:*}} * 60 + 10#${{FIN#*:}}))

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

  script:    
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env1[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env1\\r\\e[0K" 
      {generate_login_script(platform)} 
      {generate_deploy_script(type_deploy, platform)}
      {generate_after_script(platform)} 
      {generate_rollout_dynamic_script(type_deploy, platform)} """
       
    if type_deploy == "oc-apply":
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
def assign_runner_deploy(platform):
   
    tag_runner = ""
    if platform == "ibm":
      tag_runner = "$RUNNER_IBM"
    else:
      tag_runner = "$RUNNER_DOCKER"
    
    return tag_runner
  
def context_setup_needs(anchor):
    context_setup_fragment = f"- job: prepare-config-context\n      artifacts: true\n      optional: true"
    return context_setup_fragment if anchor in ["cloud-function", "workflow", "store-procedure"] else ""

def generate_deploy_multi_jobs(cluster, branch, environment, type_deploy, type_run, platform, cd_anchors, cd_execution_flow):
  #Inicializar la variable
  fragment_jobs_cd = ""
  fragment_needs = ""
  # Separar anchors ingresados
  anchors = cd_anchors.split(',')

  # Concatenar variables para los jobs
  envs_definition = ""
  for key, value in cluster.items():
      # envs_definition += f"    \"{key}\": \"{value}\" \n"
      envs_definition = f"{envs_definition}\n    {key}: {value}"

  for i, anchor in enumerate(anchors):
  # for anchor in anchors:

    # Se genera seccion needs dinámicamente
    if cd_execution_flow == "sequential":
      if i > 0:
        previous_job = anchors[i - 1]
        fragment_needs += f"- job: {previous_job}-{cluster.get('name','')}\n      artifacts: true\n      optional: true"
    
    fragment_needs += context_setup_needs(anchor)
    
    fragment_jobs_cd += f"""
{anchor}-{cluster.get("name","")}:
  extends: .{anchor}
  environment:
    name: {environment}/{cluster.get("name","")}
    action: start
  variables:
    {envs_definition}
  when: {type_run}
  before_script:
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env1[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env1\\r\\e[0K" 
      {generate_login_script(platform)} 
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

    if type_deploy == "cloud-storage":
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

import os

def generate_deploy_multi_jobsv2(
    cluster,
    branch,
    environment,
    type_deploy,
    type_run,
    platform,
    cd_anchors,
    cd_execution_flow
):
    fragment_jobs_cd = ""
    anchor = cluster.get("anchor", "cloud-function")
    anchors = [anchor]
    deploy_items = []

    if anchor == "cloud-function":
        base_dir = "cloud-functions"
        commit_sha = os.environ.get("CI_COMMIT_SHA", "HEAD")

        if not os.path.isdir(base_dir):
            print(
                f"No existe el directorio '{base_dir}'. "
                "No se generarán jobs de Cloud Functions."
            )
            return ""

        # Archivos modificados únicamente en el commit actual.
        # Funciona aunque CI_COMMIT_BEFORE_SHA venga en ceros.
        try:
            changed_files = subprocess.check_output(
                [
                    "git",
                    "show",
                    "--name-only",
                    "--pretty=",
                    commit_sha
                ],
                universal_newlines=True
            ).splitlines()

        except subprocess.CalledProcessError as error:
            print(
                f"No fue posible obtener los archivos modificados "
                f"del commit {commit_sha}: {error}"
            )
            changed_files = []

        changed_files = {
            file_path.strip().replace("\\", "/")
            for file_path in changed_files
            if file_path.strip()
        }

        print("Archivos modificados del commit:")
        print(sorted(changed_files))

        # Recorre dinámicamente todos los niveles dentro de cloud-functions.
        for root, dirs, files in os.walk(base_dir):

            # Ignorar carpetas ocultas y cachés.
            dirs[:] = [
                directory
                for directory in dirs
                if not directory.startswith(".")
                and directory != "__pycache__"
            ]

            # Considerar Cloud Function una carpeta que contiene archivos .py.
            py_files = [
                file_name
                for file_name in files
                if file_name.lower().endswith(".py")
            ]

            if not py_files:
                continue

            source_dir = root.replace("\\", "/")

            relative_path = os.path.relpath(
                root,
                base_dir
            ).replace("\\", "/")

            # Evitar considerar cloud-functions/ como una función.
            if relative_path == ".":
                continue

            # Verifica si algún archivo modificado pertenece a esta función.
            function_was_modified = any(
                changed_file == source_dir
                or changed_file.startswith(source_dir + "/")
                for changed_file in changed_files
            )

            if not function_was_modified:
                print(f"SKIP Cloud Function: {source_dir}")
                continue

            function_name = os.path.basename(root)

            # Convierte la ruta completa en un nombre válido y único.
            job_name = relative_path.replace("/", "-")

            print(f"JOB Cloud Function: {source_dir}")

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
            print(
                f"No existe el directorio '{base_dir}'. "
                "No se generarán jobs de Workflows."
            )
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

    # NUEVO BLOQUE PARA STORED PROCEDURES
    elif anchor == "store-procedure":
        base_dir = "store-procedures"

        commit_sha = os.environ.get("CI_COMMIT_SHA")

        changed_files = subprocess.check_output(
            [
                "git",
                "show",
                "--name-only",
                "--pretty=",
                commit_sha
            ],
            universal_newlines=True
        ).splitlines()
        for root, _, files in os.walk(base_dir):

            for file_name in sorted(files):

                if not file_name.lower().endswith(".sql"):
                    continue

                source_file = os.path.join(
                    root,
                    file_name
                ).replace("\\", "/")

                # 👇 FILTRO
                if source_file not in changed_files:
                    print(f"SKIP {source_file}")
                    continue

                relative_folder = os.path.relpath(
                    root,
                    base_dir
                ).replace("\\", "/")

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
        deploy_items.append({
            "job_name": cluster.get("name", ""),
            "variables": {}
        })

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
            # Asumo que context_setup_needs y generate_login_script 
            # están definidas en otra parte de tu script
            context_needs = context_setup_needs(anchor) if 'context_setup_needs' in globals() else ""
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
  before_script:
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env1[collapsed=true]\\r\\e[0KENVIRONMENT"
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env1\\r\\e[0K"
      # {generate_login_script(platform) if 'generate_login_script' in globals() else ""}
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

            if type_deploy == "cloud-storage":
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

def generate_deploy_script(type_deploy, platform):
    
    fragment_script = ""
    if type_deploy == "newapp":
      fragment_script += f"""
      - echo "NewApp Ocp Deploy"
      - !reference [.OcNewApp, script]
      """     
      # URL_GITLAB_CI_YAML = f"""{os.environ.get('CI_SERVER_URL')}/devsecops/templates-ci/-/raw/main/general/openshift/environments/deploy-parallel.yml"""
      # deploy_children = requests.get(URL_GITLAB_CI_YAML, verify=False)
      # with open("pipeline-down-stream.yml", "wb") as file:
      #   file.write(deploy_children.content)

    elif type_deploy == "mulesoft" and (platform != "NA"):
          fragment_script += f"""
          - echo "mulesoft Deploy"
          - !reference [.deploy-cloudhub, script] 
          """

    elif type_deploy == "helm" and (platform != "NA"):
      fragment_script += f"""
      - echo "Helm Deploy"
      - !reference [.deploy-helm, script] 
      """


    elif type_deploy == "helm" and (platform == "NA"):
      fragment_script += f"""
      - echo "NO HAY AMBIENTE DE DESPLIEGUE"
      """

    elif type_deploy == "azure-function" and (platform != "NA"):
      fragment_script += f"""
      - echo "Azure Deploy FunctionApp NodeJs"
      - !reference [.az-publish-function, script] 
      """

    elif type_deploy == "azure-function-ts" and (platform != "NA"):
      fragment_script += f"""
      - echo "Azure Deploy Function  NodeJs TypeScript"
      - !reference [.az-fa-generales, script] 
      """
    elif type_deploy == "azure-webapp" and (platform != "NA"):
      fragment_script += f"""
      - echo "Azure Deploy webapp "
      - !reference [.deploy_webapp, script]
      """

    elif type_deploy == "azure-container" and (platform != "NA"):
      fragment_script += f"""
      - echo "Azure Deploy Container "
      - !reference [.deploy-az, script] 
      """

    elif type_deploy == "azure-logic" and (platform != "NA"):
      fragment_script += f"""
      - echo "Azure Deploy Logic"
      - !reference [.deploy_logic_app_standard, script] 
      """

    elif type_deploy == "ansible" and (platform != "NA"):
      fragment_script += f"""
      - echo "Ansible Deploy"
      - !reference [.deploy-ansible, script] 
      """

    elif (type_deploy == "mlops-gcp") and (platform == "NA"):
      fragment_script += f"""
      - echo "NO HAY AMBIENTE DE DESPLIEGUE"
      """

    elif (type_deploy == "mlops-gcp") and (platform == "gcp"):
      fragment_script += f"""
      - echo "Trigger DAG"
      - !reference [.trigger-dag, script] 
      """

    elif (type_deploy == "mlops-gcp") and (platform == "gcp-artifact"):
      fragment_script += f"""
      - echo "PUSH correspondiente GCP" 
      - !reference [.upload-gcp, script]
      """

    elif type_deploy == "datapower" and (platform != "NA"):
      fragment_script += f"""
      - echo "Datapower Update File"
      - !reference [.dp-update, script] 
      """

    elif type_deploy == "ace" and (platform != "NA"):
      fragment_script += f"""
      - echo "Ace Prepare, Para variables del despliegue"
      - !reference [.prepare-override, script] 
      """
      fragment_script += f"""
      - echo "Helm Deploy"
      - !reference [.deploy-helm, script] 
      """

    elif type_deploy == "oc-apply":
      fragment_script += f"""
      - echo "OC APPLY"
      - !reference [.oc-apply, script] """

    else:
      #Caso default
      fragment_script += f""" 
      - echo "DEFAULT" """   

    fragment_platform = ""
    if platform == "bash":
      fragment_platform += f""" 
      - echo "Exec Bash" """       # APLICAR CARPETA (SCRIPTS)
      
    elif platform == "database":
      fragment_platform += f""" 
      - echo "DB" """       # APLICAR CARPETA (SCRIPTS)

    elif platform == "kubernetes":
      fragment_platform += f""" 
      - echo "Kubernetes" """  # APLICAR CARPETA  (MANIFEST)
    
    return f"{fragment_script}\n{fragment_platform}"

def generate_job_dast(clusters, branch, cd_mode, cd_anchors, type_deploy):
  needs_definition = ""

  for cluster in clusters:

    if (cd_mode == "multi-job"):
      # Separar anchors ingresados
      anchors = cd_anchors.split(',')
      for anchor in anchors:
        # Se genera seccion needs dinámicamente
        needs_definition = f"{needs_definition}\n    - job: {anchor}-{cluster.get('name','')}\n      optional: true\n      artifacts: true"

    if (os.environ.get('IGNORE_NEEDS_DEPLOY','false') == "false"):
      # needs_definition += f"    - job: deploy-{branch}-{cluster.get('name','')}\n      optional: true\n      artifacts: true\n"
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
  script: 
      - echo "Despliegue(s) realizado correctamente" 
  rules:
    - !reference [.rules-standard, rules] 
"""

  return job

def generate_job_delete(image, clusters, branch, type_deploy, platform, path_trigger_project):
  job_delete = ""
  for cluster in clusters:

    envs_definition = ""
    for key, value in cluster.items():
        # envs_definition += f"    \"{key}\": \"{value}\" \n"
        envs_definition = f"{envs_definition}\n    {key}: {value}"

    # Estructura del job de Delete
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
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "Se procede a eliminar el despliegue"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K"      
      {generate_delete_script(type_deploy)} 
  """

  return job_delete

def generate_login_script(platform):
    
    login_platform = ""
    if platform == "ocp":
      login_platform += f"""
      - echo "Login OCP"
      - !reference [.oc-login, before_script] """
      
    elif platform == "gcp":
      login_platform += f""" 
      - echo "Login GCP" 
      - !reference [.gcp-login, before_script] """

    elif platform == "mulesoft":
          login_platform += f""" 
          - echo "Login mulesoft" 
          - !reference [.check-cloudhub, script] """

    elif platform == "azure":
      login_platform += f""" 
      - echo "Login Azure" 
      - !reference [.az-login, before_script] """

    elif platform == "gcp-artifact":
      login_platform += f""" 
      - echo "Login correspondiente GCP" 
      - !reference [.upload-gcp, before_script] """

    elif platform == "ibm":
      login_platform += f""" 
      - echo "Login IBM" 
      - !reference [.ibm-login, before_script] """

    else:
      #Caso default
      login_platform += f""" 
      - echo "Login kubernetes" """
    
    return f"{login_platform}"

def generate_after_script(platform):
    
    after_script = ""
    if platform == "ocp":
      after_script += f"""
      - !reference [.oc-get-route, script]"""
      
    # elif platform == "gcp":
    #   after_script += f""" 
    #   - !reference [.gcp-get-ingress, script] """

    elif platform == "ibm":
      after_script += f""" 
      - !reference [.ibm-get-ingress, script] """

    else:
      #Caso default
      after_script += f""" 
      - echo "caso default" """
    
    return f"{after_script}"


def generate_delete_script(type_deploy):
    
    delete_script = ""
    if type_deploy == "newapp":
      delete_script += f"""
      - echo "Delete deploy en OCP"
      - !reference [.oc-delete, script]
      - echo "$OC_DEPLOY_NAME DEPLOY DELETE" """
      
    elif type_deploy == "helm":
      delete_script += f""" 
      - echo "Delete deploy con helm" 
      - !reference [.uninstall-helm, script]"""

    elif type_deploy == "kubectl":
      delete_script += f""" 
      - echo "Delete deploy con kubectl" """

    elif type_deploy == "cloud-run":
      delete_script += f""" 
      - echo "Delete cloud run service con sdk" 
      - !reference [.delete-cr-service, script]"""

    else:
      #Caso default
      delete_script += f""" 
      - echo "Delete deploy con ..." """
    
    return f"{delete_script}"

def generate_job_rollback(image, clusters, branch, type_deploy, platform, environment,target_branch, trigger, ci):
  needs_definition = ""  
  pipe_rollback  = f"""
stages:
  - deploy

include: """
    
  pipe_rollout  = f"""
  stages:
    - deploy
  
  include: """
    
  pipe_rollback+=add_includes_by_type_deploy(type_deploy, True)
  pipe_rollback+=add_includes_by_platform(platform)

#   pipe_rollback  += f"""
  
# pipeline-start:
#   stage: deploy
#   image:
#     name: quay.ocp.banorte.com/base/jq-git-oc:latest
#   script:
#     - echo "Pipeline listo para ejecutar rollbacks"
#    """
  
  # pipe_rollout+=add_includes_by_type_deploy(type_deploy, True)
  # pipe_rollout+=add_includes_by_platform(platform)


  for cluster in clusters:

    if (os.environ.get('IGNORE_NEEDS_DEPLOY','false') == "false"):
      needs_definition = f"{needs_definition}\n    - job: deploy-{cluster.get('name','')}\n      optional: true\n      artifacts: true"

    envs_definition = ""
    for key, value in cluster.items():
        # envs_definition += f"    \"{key}\": \"{value}\" \n"
        envs_definition += f"    {key}: {value}\n"

    # Estructura del job de Rollback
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
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO ROLLBACK"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      {generate_rollback_script(type_deploy)}

"""

#     pipe_rollout += f"""

# rollout-{cluster.get("name","")}:
#   stage: deploy
#   variables:
#     {envs_definition}
#     GIT_STRATEGY: none
#   retry: 1
#   allow_failure: false
#   needs:
#     - job: prepare
#       artifacts: true
#       optional: true
#   image: {image}
#   when: manual
#   tags:
#     - {assign_runner_deploy(platform)}
#   script: 
#       - echo "Login a ambiente correspondiente"
#       {generate_login_script(platform)} 
#       - echo "PROTOTIPO rollout"
#       - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
#       - env
#       - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
#       {generate_rollback_script(type_deploy)}     

#   """

  # pipe_rollback += generate_rule_fragment(environment, branch, target_branch, trigger, ci)

  # pipe_rollout += generate_rule_fragment(environment, branch, target_branch, trigger, ci)

  with open("pipe-rollback.yml", "w") as file:
    file.write(pipe_rollback)

  with open("pipe-rollout.yml", "w") as file:
    file.write(pipe_rollout) 

  merge_rollouts_job = f"""
rollout-assembler:
  stage: deploy
  image: quay.ocp.banorte.com/base/jq-git-oc:latest
  needs:
    - job: prepare
      artifacts: true
      optional: false
{needs_definition}
  script:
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

def generate_rollback_script(type_deploy):
  
  rollback_script = ""
  if type_deploy == "newapp":
    rollback_script += f"""
    - echo "Rollback deploy en OCP"
    - !reference [.oc-rollback, script]
    - echo "$OC_DEPLOY_NAME Rollback success" """
    
  elif type_deploy == "helm":
    rollback_script += f""" 
      - echo "Rollback deploy con helm" 
      - !reference [.helm-rollback, script] 
      - echo "Rollback success"   """

  elif type_deploy == "kubectl":
    rollback_script += f""" 
      - echo "Rollback deploy con kubectl" """

  else:
    #Caso default
    rollback_script += f""" 
      - echo "Rollback deploy con ..." """
  
  return f"{rollback_script}"

def is_dynamic_rollout_enabled():
  return os.environ.get("DYNAMIC_ROLLOUT_ENABLED", "false").lower() == "true"

def generate_rollout_dynamic_script(type_deploy, platform):
  if type_deploy == "helm":
   return """
      - echo "Generando rollout dinámico"
      - curl -o rollout.py -k -H "PRIVATE-TOKEN $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/general%2Fgitlab%2Frollout.py/raw?ref=main"
      - python3 rollout.py "$REVISION" "$DEPLOYMENT_NAME" "$OC_NAMESPACE" "$OPENSHIFT_SERVER" "$OC_DEPLOYMENT_TYPE" "$OPENSHIFT_TOKEN" "$CLUSTER_NAME"
  """
  else:
    job_content = f"""
Rollout-NA:
  stage: deploy
  when: manual
  allow_failure: true
  image:
    name: quay.ocp.banorte.com/base/jq-git-oc:latest
  script:
    - 'echo "No Aplica Rollout'
      """

    with open("pipe-rollout-NA.yml", "w", encoding="utf-8") as f:
      f.write(job_content)
      return """
      - echo "NO APLICA ROLLOUT"
          """
  







def generate_vanity_script(type_deploy):
    
    vanity_script = ""
    if type_deploy == "newapp":
      vanity_script += f"""
      - echo "NewApp Vanity Create"
      # - !reference [.OcNewApp, script]
      """    
    elif type_deploy == "helm":
      vanity_script += f"""
      - echo "Helm Vanity Create"
      - !reference [.deploy-vanity-helm, script] 
      """
    else:
      #Caso default
      vanity_script += f""" 
      - echo "DEFAULT" """   
    
    return f"{vanity_script}"

# Job de Despliegue Blugreen/Canary
# Las variabels interesante son : type_deploy
# DEPLOYMENT_STRATEGY (blue-green, canary)
# RESOURCE_STRATEGY eso puede ser: route, service
def generate_deploy_strategy_job(image, cluster, branch, type_deploy, platform, environment,target_branch, trigger, ci, deployment_strategy, resource_strategy):
  pipe_bluegreen  = f"""
stages:
  - deploy
  - active
  - rollback
 
include: """

  
  pipe_bluegreen+=add_includes_by_type_deploy(type_deploy, True)
  pipe_bluegreen+=add_includes_by_platform(platform)


  envs_definition = ""
  for key, value in cluster.items():
      # envs_definition += f"    \"{key}\": \"{value}\" \n"
      envs_definition = f"{envs_definition}\n    {key}: {value}"

  # Estructura del job de deploy BLUE-GREEN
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
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO DEPLOY BLUE-GREEN"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      {generate_deploy_script(type_deploy, platform)} 


  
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
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO ACTIVE BLUE-GREEN"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      {generate_vanity_script(type_deploy)}    

  """


  # ITERA EN BASEA LOS PARAMETROS DEL CANARY, Cambiar entre Bluee/Green en base a la variable $DEPLOY_ACTUAL < Contiene cual es la nueva versión
  # Estructura del job de rollback BLUE-GREEN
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
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO ROLLBACK BLUE-GREEN"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      {generate_vanity_script(type_deploy)}    

  """

  pipe_bluegreen += generate_rule_fragment(environment, branch, target_branch, trigger, ci)

  name_yml = f"pipe-bluegreen-{cluster.get('name','')}.yml"
  with open(name_yml, "w") as file:
    file.write(pipe_bluegreen)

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
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO IDENTIFY BLUE-GREEN"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      {generate_identify_script(type_deploy, platform, cluster.get('name',''))} 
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

def generate_identify_script(type_deploy, platform, name):
    
    identify_script = ""
    if platform == "ocp":
      identify_script += f"""
      - echo "Identify deploy en OCP"
      - !reference [.oc-identify-bg, script]
      - sed -i "s|ROLLBACKBLUEGREEN|$DEPLOY_PREV|g" "pipe-bluegreen-{name}.yml"
      - sed -i "s|BLUEGREEN|$DEPLOY_ACTUAL|g" "pipe-bluegreen-{name}.yml"
      - echo "Cambios EXITOSOS" """
      
    elif platform == "ibm":
      identify_script += f"""
      - echo "Identify deploy en IBM"
      - !reference [.oc-identify-bg, script]
      - sed -i "s|ROLLBACKBLUEGREEN|$DEPLOY_PREV|g" "pipe-bluegreen-{name}.yml"
      - sed -i "s|BLUEGREEN|$DEPLOY_ACTUAL|g" "pipe-bluegreen-{name}.yml"
      - echo "Cambios EXITOSOS" """

    else:
      #Caso default
      identify_script += f""" 
      - echo "Identify script con ..." """
    
    return f"{identify_script}"





def generate_iac_jobs(image, cluster, branch, type_deploy, type_run, platform):


  envs_definition = ""
  for key, value in cluster.items():
      envs_definition = f"{envs_definition}\n    {key}: {value}"

  # if (type_deploy == "terraform"):
  #   print("Se generan jobs de terraform")
  # else:
  #    print("Colocar las demas tecnologias de IaC")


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
    - {assign_runner_deploy(platform)}
  script:
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO IAC"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      - !reference [.{type_deploy}-preview, script]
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
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO IAC"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      - !reference [.{type_deploy}-apply, script]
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
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO IAC"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      - !reference [.{type_deploy}-destroy, script]
  artifacts:
    reports:
      dotenv: build.env 
    expire_in: never   
    
  rules:
    - when: never

"""

  return jobs_iac

def add_includes_by_iac(type_deploy):
  includes = f"""
  - project: devsecops/templates-ci
    file: """
  if(type_deploy == "terraform" ):
    includes += include_template('/cloud/terraform/terraform.yml')

  return includes


global flag_dast
flag_dast = False
flagDelete = False
print("\n Variable flag_dast = "+str(flag_dast)+"\n")
data = load_config_cicd(configuration_file)
yaml_ci = generate_ci_from_json(data)
print("\n Variable flag_dast after CI = "+str(flag_dast)+"\n")
yaml_ci_cd = generate_cd_from_json(data, yaml_ci)
print("\n YAML generation complete. Check cd-pipeline.yml y ci-pipeline.yml \n")

with open("ci-cd-pipeline.yml", "w") as file:
    file.write(yaml_ci_cd)

def enmascarar_tokens_sensibles(yaml_content: str) -> str:
    """
    Busca patrones de tokens largos (como los JWT) en el contenido YAML
    y los reemplaza con una cadena enmascarada.

    Args:
        yaml_content: La cadena de texto que contiene el código YAML.

    Returns:
        La cadena YAML con los tokens enmascarados.
    """
    # Expresión regular para buscar el patrón del token JWT incrustado
    # Este patrón busca cadenas muy largas que contienen letras, números,
    # guiones bajos y puntos, y que parecen tokens base64.
    # El patrón se enfoca en el valor asignado a una variable, por ejemplo:
    # (OPENSHIFT_TOKEN|OTRO_SECRETO):\s*(\S+)
    # y captura el valor, que es lo que queremos reemplazar.

    # 1. Patrón para el valor del token (cadena larga con punto y muchos caracteres)
    # Buscamos una cadena de al menos 100 caracteres con alfanuméricos, guiones y puntos
    # para ser lo suficientemente genéricos pero evitar capturar URLs o paths cortos.
    # El patrón \S+ es más sencillo: busca cualquier cadena sin espacios.
    # Sin embargo, enfocarse en la estructura del JWT (tres partes separadas por puntos) es más preciso.

    # Patrón más específico para tokens largos:
    # \b: Limita la búsqueda a palabras completas
    # [A-Za-z0-9-_=]+\.[A-Za-z0-9-_=]+\.[A-Za-z0-9-_=]+: busca tres partes separadas por punto
    #                                                    (característico de un JWT)
    
    # Vamos a usar una expresión que detecte el patrón de tu token:
    # Es una cadena muy larga con letras, números, guiones bajos, guiones y puntos.
    
    # 2. Reemplazar la cadena de valor (asumiendo que es una cadena continua muy larga)
    
    # Buscar el valor DESPUÉS de una clave conocida (como se ve en tu ejemplo)
    patron_variable = re.compile(
        r'(OPENSHIFT_TOKEN):\s*(\S{100,})',  # Busca "OPENSHIFT_TOKEN:", seguido de cualquier cosa (mínimo 100 caracteres)
        re.MULTILINE | re.IGNORECASE
    )
    
    # Reemplazar el valor por la máscara. Usamos \1 para conservar la clave (Ej: OPENSHIFT_TOKEN:)
    yaml_enmascarado = patron_variable.sub(r'\1: ********************', yaml_content)

    return yaml_enmascarado



print(enmascarar_tokens_sensibles(yaml_ci_cd))

# Generate html by yaml
# def generate_html_code(code_text, code_class, output_file):
#     with open(output_file, 'w') as file:
#       file.write('''<!DOCTYPE html>
#       <html lang="en">
#       <head>
#           <meta charset="UTF-8">
#           <meta name="viewport" content="width=device-width, initial-scale=1.0">
#           <title>Highlighted Code</title>
#           <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.3.1/styles/default.min.css">
#           <script src="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.3.1/highlight.min.js"></script>
#       </head>
#       <body>
#       ''')
#       file.write(f'<pre><code class="{code_class}">\n')
#       file.write(code_text)
#       file.write('\n</code></pre>\n')
#       file.write('''<script>hljs.highlightAll();</script>
# </body>
# </html>''')
# generate_html_code(yaml_ci_cd, 'yaml', 'pipeline.html')


# Generate pdf by html
options = {
   'page-size': 'Letter',
   'margin-top': '2cm',
   'margin-right': '2cm',
   'margin-bottom': '2cm',
   'margin-left': '2cm'
}
# pdfkit.from_file('pipeline.html', 'pipeline.pdf', options=options)
# HTML('pipeline.html').write_pdf('pipeline.pdf')
