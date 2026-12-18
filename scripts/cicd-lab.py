
import json
import os
import sys
import re

# import requests

configuration_file = 'PipeJSON.json'

with open(configuration_file, 'r') as file:
    data = json.load(file)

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


# Generate CI
def generate_ci_from_json(json_data):
    cd_env = json_data.get("cd", [])
    valid_branch = False
    yaml_output = f"""
stages:
  - build
  - test
  - deploy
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
include: """        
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
include: """        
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
include:  
  - project: devsecops/templates-ci
    file: """
              includes += f"\n{'      - /general/gitlab/prepare.yml'}"
              includes += f"\n{'      - /general/podman/push-images-environments.yml'}"
              includes += f"\n{'      - /general/gitlab/default-rules.yml'}"
              includes += f"\n{'      - /general/quay/credentials.yml'}"
              includes += "\n"
              if (os.environ.get('CI_ONLY','false') != "true"):
                includes += "REPLACE_DEPLOY"
              yaml_output += includes
            elif (ci == "deploy-dast"):
              includes += f"""
include: """ 
              includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/prepare.yml'}"
              includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/default-rules.yml'}"
              includes += add_includes_by_security_scanning(ci)
              includes += "\n"
              if (os.environ.get('CI_ONLY','false') != "true"):
                includes += "REPLACE_DEPLOY"
              yaml_output += includes
              flag_dast = True
            elif (ci == "only-deploy"):
              includes += f"""
include: """ 
              includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/prepare.yml'}"
              includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/default-rules.yml'}"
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
include: """        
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
include: """       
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
include: """        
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
include: """        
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
include: """        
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
include: """  
              includes += add_includes_general_jobs(ci, build_image) 
              includes += add_includes_by_security_scanning(ci)
              includes += "\n"
              if (os.environ.get('CI_ONLY','false') != "true"):
                includes += "REPLACE_DEPLOY"
              yaml_output += includes
            valid_branch = True
        elif (branch == os.environ.get('CI_COMMIT_BRANCH')):
            includes += f"""
include: """ 
            includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/prepare.yml'}"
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
  includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/variables-power-test.yml'}"
  includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/automerge-lab.yml'}"
  includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    ref: main'}\n{'    file: /general/gitlab/commit-file.yml'}"
  includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/prepare_appsettings_azure.yml'}"
  # includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/sanity-api.yml'}"  
  includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/megalinter/mega-linter.yml'}"
  includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/sonarqube/sonar.yml'}"
  includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/prepare.yml'}"      
  includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/gitlab/default-rules.yml'}"
  if (ci != "config-files") and (ci != "iac") and (ci != "white-box") and (ci != "white-box-no-build") and (ci != "external-image"):
    includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/quay/credentials.yml'}"
    includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/podman/push-image-anchor.yml'}"
    
    includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/quay/delete-anchor.yml'}"
    if (build_image == "podman"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/podman/build-image-shell.yml'}"
    elif(build_image == "no-build"): 
        includes += f"\n{'  # No Aplica BuildImage '}"
    else:
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /general/podman/build-image.yml'}"
  if (ci != "cicd-no-scan"):
    includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/check-vulnerabilities.yml'} \n"
  return includes

def add_includes_by_security_scanning(ci):
  includes="" 
  if (os.environ.get('APPLY_SAST_SCA') == "true"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/checkmarx/checkmarx.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/checkmarx/checkmarx-anchor.yml'}"
      # if (os.environ.get('SCA_DISABLE', '') == "true") and (os.environ.get('SAST_DISABLE', '') == "true"):
      #   includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/no-scanning-sast-sca.yml'} \n"
      # elif (os.environ.get('SAST_DISABLE', '') == "true"):
      #   includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/no-scanning-sast.yml'} \n"
  else:
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/no-scanning-sast-sca.yml'} \n"

  if (os.environ.get('APPLY_SECRETS') == "true"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/secrets/detect-secrets.yml'}"
  if (os.environ.get('APPLY_CONTAINER') == "true"):
      if (os.environ.get('CONTAINER_SCAN', 'clair') == "clair"):
        includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/clair/clair.yml'}"
      else:
        includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/tenable/tenable.yml'}"

  if (os.environ.get('APPLY_CONTAINER') == "false") and ( ci != "external-image") and ( ci != "deploy-dast"):
      if (os.environ.get('APPLY_DAST') == "false"):
        if (os.environ.get('SAST_DISABLE', '') == "true"):
          includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/no-scanning-dast-container-sast.yml'} \n"
        else:
          includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/no-scanning-dast-container.yml'} \n"
      else:
        includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/no-scanning-container.yml'} \n"  
  elif (os.environ.get('APPLY_DAST') == "false") and ( ci != "external-image"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/no-scanning-dast.yml'} \n"

  return includes

def add_includes_for_package_manager(tec_build):
  includes="" # Config by manager package
  if ((tec_build == "mvn-quarkus") or (tec_build == "mvn-quarkus-nt") or (tec_build == "mvn-java") or (tec_build == "mvn-spring-nt")):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/mvn/maven-package.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/mvn/maven-test.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/mvn/maven-deploy.yml'}"
  elif(tec_build == "npm" or tec_build == "npm-react" or tec_build ==  "npm-angular" or tec_build == "npm-express" or tec_build == "npm-vue" ):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/npm/npm-package.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/npm/npm-test.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/npm/npm-deploy.yml'}"  
  elif (tec_build == "nuget-dotnet"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/nuget/nuget-package.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/nuget/nuget-test.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/nuget/nuget-deploy.yml'}"
  elif (tec_build == "gradle-java"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/gradle/gradle-package.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/gradle/gradle-test.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/gradle/gradle-deploy.yml'}"
  elif (tec_build == "nginx"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/nginx_anchor.yml'}"
  elif (tec_build == "ace"):
     includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/ibm/mca_anchor.yml'}"
  elif (tec_build == "docker"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/docker_anchor.yml'}"
  elif (tec_build == "python"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/python/python_anchor.yml'}"
  elif (tec_build == "flutter"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/flutter/flutter-package.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/flutter/flutter-test.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /application/anchors/flutter/flutter-deploy.yml'}"
  elif (tec_build == "external-image"):
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/externo-interno-din.yml'}"
      includes += f"\n{'  - project: devsecops/templates-ci'}\n{'    file: /security/anchors-pipe/externo-interno-anchor.yml'}"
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
    fragment_jobs_delete_ft += f"""
  
debug-images:
  stage: build
  extends: .debug-images
  variables:
    TARGET_BRANCH_FT: {target_branch_ft}
    # NAMESPACE: application
    # REPOSITORY: test-cicd-quarkus-demo
    # TAG: v1.0.0-staging
  artifacts:
    reports:
      dotenv: build.env
  rules:
    - !reference [.rules-standard, rules] 

"""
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
          
          for cluster in envs.get("clusters",[]):
              if (deployment_strategy == "blue-green" ):
                print("blue-green strategy ")
                yaml_output += generate_deploy_strategy_job(image, cluster, os.environ.get('CI_COMMIT_BRANCH'), type_deploy, platform, environment,envs.get("target-branch", ""), envs.get("trigger", ""), ci, deployment_strategy, resource_strategy)
                # yaml_output += generate_deploy_strategy_job(image, cluster, os.environ.get('CI_COMMIT_BRANCH'), environment, type_deploy, platform, path_trigger_project)
              elif (deployment_strategy == "canary"):
                print("canary strategy ")
                yaml_output += generate_deploy_strategy_job_canary(image, cluster, os.environ.get('CI_COMMIT_BRANCH'), type_deploy, platform, environment,envs.get("target-branch", ""), envs.get("trigger", ""), ci, deployment_strategy, resource_strategy,envs.get("canary-steps",[]))
              elif (ci == "iac"):
                print("IaC")
                yaml_output += generate_iac_jobs(image, cluster, os.environ.get('CI_COMMIT_BRANCH'), type_deploy, type_run, platform)
              elif (cd_mode == "multi-job"):
                print("CD con multiples jobs")
                yaml_output += generate_deploy_multi_jobs(cluster, os.environ.get('CI_COMMIT_BRANCH'), environment, type_deploy, type_run, platform, cd_anchors, cd_execution_flow)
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
          if (type_deploy != "mlops-gcp") and not (deployment_strategy) and (platform != "NA") and (ci != "iac") and (cd_mode != "multi-job"):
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
    includes += f"\n{'      - /application/anchors/helm/helm-deploy-lab.yml'}"
    includes += f"\n{'      - /application/anchors/helm/helm-rollback.yml'}"
    includes += f"\n{'      - /application/anchors/helm/helm-rollout.yml'}"
    includes += f"\n{'      - /application/anchors/helm/helm-uninstall.yml'}"
    includes += f"\n{'      - /general/gitlab/commit-file.yml'}"
    #En desarrollo rollout
    #includes += f"\n{'      - /application/anchors/helm/helm-uninstall.yml'}"
  elif( type_deploy == "ansible" ):
    includes += f"\n{'      - /application/anchors/ansible/job-template-launch.yml'}" 
  elif(type_deploy == "azure-function" or type_deploy == "azure-logic" or type_deploy == "azure-container" or type_deploy == "azure-function-ts" or type_deploy == "azure-webapp"):
    # Incluir el anchor
    includes += f"\n{'      - /cloud/azure/azure-anchors.yml'}" 
  elif(type_deploy == "newapp" ):
    includes += f"\n{'      - /general/quay/master.yml'}"
    includes += f"\n{'      - /general/openshift/master.yml'}"
  elif(type_deploy == "mlops-gcp" ):
    includes += f"\n{'      - /cloud/gcp/mlops/upload-gcp.yml'}"
    # includes += f"\n{'      - /cloud/gcp/mlops/push-image-anchor.yml'}"
    # includes += f"\n{'      - /cloud/gcp/mlops/trigger-dag-anchor.yml'}"
  elif(type_deploy == "cloud-run" ):
    includes += f"\n{'      - /cloud/gcp/compute/cloud-run.yml'}"
  elif(type_deploy == "cloud-function" ):
    includes += f"\n{'      - /cloud/gcp/compute/cloud-function.yml'}"
  elif(type_deploy == "container-image-gcp" ):
    includes += f"\n{'      - /cloud/gcp/artifact-registry/container-image.yml'}"
  elif(type_deploy == "vertex-ai-pipelines" ):
    includes += f"\n{'      - /cloud/gcp/ai/vertex-ai-pipeline.yml'}"
  elif(type_deploy == "dataflow" ):
    includes += f"\n{'      - /cloud/gcp/data-processing/dataflow.yml'}"
  elif(type_deploy == "cloud-storage" ):
    includes += f"\n{'      - /cloud/gcp/storage/cloud-storage.yml'}"
  elif(type_deploy == "firestore" ):
    includes += f"\n{'      - /cloud/gcp/storage/firestore.yml'}"
  elif(type_deploy == "conv-agents" ):
    includes += f"\n{'      - /cloud/gcp/ai/conv-agents.yml'}"
  elif(type_deploy == "datapower" ):
    includes += f"\n{'      - /application/anchors/ibm/datapower.yml'}"  
  elif(type_deploy == "ace" ):
    includes += f"\n{'      - /general/gitlab/commit-file.yml'}"
    includes += f"\n{'      - /application/anchors/helm/helm-deploy-lab.yml'}"
    includes += f"\n{'      - /application/anchors/helm/helm-rollback.yml'}"
    includes += f"\n{'      - /application/anchors/helm/helm-uninstall.yml'}"
    # incluir para hacer el BUILD
    includes += f"\n{'      - /application/anchors/ibm/mca_anchor.yml'}"    
  elif(type_deploy == "oc-apply" ):
    includes += f"\n{'      - /general/openshift/anchors/oc-apply.yml'}" 
  
  if(os.environ.get('APPLY_DAST') == "true") and (flag_dast) and not (cancel_dast):
    if (os.environ.get('DAST_REMOTE') == "true"):
      includes += f"\n{'      - /security/appscan/dast_remote.yml'}"
      includes += f"\n{'      - /security/appscan/dast_remote_anchor.yml'}"
      includes += f"\n{'      - /security/check-vulnerabilities-dast.yml'}"
    else:
      includes += f"\n{'      - /security/appscan/dast_aut.yml'}"
      includes += f"\n{'      - /security/check-vulnerabilities-dast.yml'}"
  return includes

def add_includes_by_platform(platform):
  includes = f"""
  - project: devsecops/templates-ci
    file: """
  if(platform == "gcp" ):
    includes += f"\n{'      - /cloud/gcp/gcp-login.yml'}"
  elif(platform == "ibm" ):
    includes += f"\n{'      - /cloud/ibm/ibm-login.yml'}"
    includes += f"\n{'      - /cloud/ibm/ibm-get-ingress.yml'}"
  elif(platform == "ocp" ):
    includes += f"\n{'      - /general/openshift/login.yml'}"
    includes += f"\n{'      - /general/openshift/anchors/oc-identify-bg.yml'}"
    includes += f"\n{'      - /general/openshift/anchors/oc-identify-canary.yml'}"
    includes += f"\n{'      - /general/openshift/anchors/oc-get-route-din.yml'}"
    includes += f"\n{'      - /general/openshift/anchors/oc-canary.yml'}"

  return includes

# Por eliminar
# def generate_upload_gcp_job(cluster, image):
#   envs_definition = ""
  
#   for key, value in cluster.items():
#       # envs_definition += f"    \"{key}\": \"{value}\" \n"
#       envs_definition = f"{envs_definition}\n    {key}: {value}"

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
  return context_setup_fragment if anchor == "cloud-function" else ""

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
   return """
      - echo "Generando rollout dinámico 2"
      - curl -o rollout.py -k -H "PRIVATE-TOKEN $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/general%2Fgitlab%2Frollout.py/raw?ref=main"
      - python3 rollout.py "$REVISION" "$DEPLOYMENT_NAME" "$OC_NAMESPACE" "$OPENSHIFT_SERVER" "$OC_DEPLOYMENT_TYPE" "$OPENSHIFT_TOKEN" "$CLUSTER_NAME"
  """

def generate_k6_job():
    return """
k6-performance:
  when: manual
  stage: deploy
  image: quay.ocp.banorte.com/golden/python-38:latest
  script:
    - echo "Descargando script k6.py"
    - curl -o k6.py -k -H "PRIVATE-TOKEN $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/general%2Fgitlab%2Fk6.py/raw?ref=main"
    - echo "Ejecutando k6.py (modo discover)"
    - python3 k6.py "$CI_PROJECT_NAME" "$CI_COMMIT_REF_NAME" "$CI_ENVIRONMENT_NAME" "$CI_PIPELINE_ID"
  artifacts:
    paths:
      - k6-child.yml
"""
def generate_k6_child_trigger():
    return """
k6-child-trigger:
  stage: deploy
  needs:
    - job: k6-performance
      artifacts: true
      optional: false
  trigger:
    include:
      - artifact: k6-child.yml
        job: k6-performance
  allow_failure: true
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
      - echo "PROTOTIPO DEPLOY CANARY"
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
      {generate_identify_script(type_deploy, platform, cluster.get('name',''), deployment_strategy)}
      {generate_deploy_script(type_deploy, platform)} 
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

def generate_identify_script(type_deploy, platform, name,deploymentstrategy):
    
    identify_script = ""
    if deploymentstrategy == "canary":
      identify_script += f"""
      - echo "Identify deploy en canary"
      - !reference [.oc-identify-canary, script]
      - sed -i "s|jk|$DEPLOY_PREV|g" "pipe-canary-{name}.yml"
      - echo "Cambios EXITOSOS" """
      return f"{identify_script}"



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


def generate_deploy_strategy_job_canary(image, cluster, branch, type_deploy, platform, environment,target_branch, trigger, ci, deployment_strategy, resource_strategy,canarysteps):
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
      for step in (canarysteps or []):
  # Estructura del job de deploy canary
        pipe_bluegreen += f"""
deploy-{cluster.get("name","")}-canary-{step}:
  stage: deploy
  when: manual
  variables:
  {envs_definition}
    GIT_STRATEGY: clone
    DEPLOYMENT_STRATEGY: {deployment_strategy}
    RESOURCE_STRATEGY: {resource_strategy}
    CANARY_WEIGHT: {step}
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
      - echo "PROTOTIPO DEPLOY CANARY"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      - !reference [.canary-route-patch, script]
  artifacts:
    reports:
      dotenv: build.env
    expire_in: never  


          
rollback-{cluster.get("name","")}-canary:
  stage: rollback
  variables:
    {envs_definition}
    GIT_STRATEGY: clone
    DEPLOYMENT_STRATEGY: {deployment_strategy}
    RESOURCE_STRATEGY: {resource_strategy}
    CANARY_WEIGHT: {step}
  retry: 1
  allow_failure: false
  needs:
    - pipeline: $PARENT_PIPELINE_ID
      job: prepare
  image: 
    name: {image}
    pull_policy: always
  when: manual
  tags:
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO DEPLOY canary"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      - !reference [.canary-route-rollback-patch, script] 

promote-{cluster.get("name","")}-canary:
  stage: rollback
  variables:
    {envs_definition}
    GIT_STRATEGY: clone
    DEPLOYMENT_STRATEGY: {deployment_strategy}
    RESOURCE_STRATEGY: {resource_strategy}
    CANARY_WEIGHT: {step}
  retry: 1
  allow_failure: false
  needs:
    - pipeline: $PARENT_PIPELINE_ID
      job: prepare
  image: 
    name: {image}
    pull_policy: always
  when: manual
  tags:
    - {assign_runner_deploy(platform)}
  script: 
      - echo "Login a ambiente correspondiente"
      {generate_login_script(platform)} 
      - echo "PROTOTIPO DEPLOY canary"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      - !reference [.canary-route-promote-patch, script] 



          """

      pipe_bluegreen += generate_rule_fragment(environment, branch, target_branch, trigger, ci)

      name_yml = f"pipe-canary-{cluster.get('name','')}.yml"
      with open(name_yml, "w") as file:
          file.write(pipe_bluegreen)

          trigger_bluegreen = f"""

identify-{cluster.get("name","")}-canary:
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
      - echo "PROTOTIPO IDENTIFY canary"
      - echo -e "\\e[0Ksection_start:`date +%s`:var_env[collapsed=true]\\r\\e[0KENVIRONMENT ";
      - env
      - echo -e "\\e[0Ksection_end:`date +%s`:var_env\\r\\e[0K" 
      {generate_identify_script(type_deploy, platform, cluster.get('name',''), deployment_strategy)}
      {generate_deploy_script(type_deploy, platform)} 
  artifacts:
    paths:
      - "*.yml"
    reports:
      dotenv: build.env
    expire_in: never  



trigger-{cluster.get("name","")}-canary:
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
    - job: identify-{cluster.get("name","")}-canary
      artifacts: true
      optional: false
  trigger:
    include:
      - artifact: pipe-canary-{cluster.get("name","")}.yml
        job: identify-{cluster.get("name","")}-canary
  variables:
    CMD_RELEASE_NAME: $CI_DEPLOY_NAME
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
"""

  return jobs_iac

def add_includes_by_iac(type_deploy):
  includes = f"""
  - project: devsecops/templates-ci
    file: """
  if(type_deploy == "terraform" ):
    includes += f"\n{'      - /cloud/terraform/terraform.yml'}"

  return includes


global flag_dast
flag_dast = False
flagDelete = False
print("\n Variable flag_dast = "+str(flag_dast)+"\n")
yaml_ci = generate_ci_from_json(data)
print("\n Variable flag_dast after CI = "+str(flag_dast)+"\n")
yaml_ci_cd = generate_cd_from_json(data, yaml_ci)
print("\n YAML generation complete. Check cd-pipeline.yml y ci-pipeline.yml \n")

yaml_ci_cd += generate_k6_job()
yaml_ci_cd += generate_k6_child_trigger()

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
