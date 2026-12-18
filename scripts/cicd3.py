import json, os, sys, re

# ==========================================
# 1. TABLAS DE CONFIGURACIÓN (MAPEO TOTAL)
# ==========================================

BUILD_MAP = {
    "mvn-quarkus":    ["/application/anchors/mvn/maven-package.yml", "/application/anchors/mvn/maven-test.yml", "/application/anchors/mvn/maven-deploy.yml"],
    "mvn-quarkus-nt": ["/application/anchors/mvn/maven-package.yml", "/application/anchors/mvn/maven-test.yml", "/application/anchors/mvn/maven-deploy.yml"],
    "mvn-java":       ["/application/anchors/mvn/maven-package.yml", "/application/anchors/mvn/maven-test.yml", "/application/anchors/mvn/maven-deploy.yml"],
    "mvn-spring-nt":  ["/application/anchors/mvn/maven-package.yml", "/application/anchors/mvn/maven-test.yml", "/application/anchors/mvn/maven-deploy.yml"],
    "gradle-java":    ["/application/anchors/gradle/gradle-package.yml", "/application/anchors/gradle/gradle-test.yml", "/application/anchors/gradle/gradle-deploy.yml"],
    "npm":            ["/application/anchors/npm/npm-package.yml", "/application/anchors/npm/npm-test.yml", "/application/anchors/npm/npm-deploy.yml"],
    "npm-react":      ["/application/anchors/npm/npm-package.yml", "/application/anchors/npm/npm-test.yml", "/application/anchors/npm/npm-deploy.yml"],
    "npm-angular":    ["/application/anchors/npm/npm-package.yml", "/application/anchors/npm/npm-test.yml", "/application/anchors/npm/npm-deploy.yml"],
    "npm-express":    ["/application/anchors/npm/npm-package.yml", "/application/anchors/npm/npm-test.yml", "/application/anchors/npm/npm-deploy.yml"],
    "npm-vue":        ["/application/anchors/npm/npm-package.yml", "/application/anchors/npm/npm-test.yml", "/application/anchors/npm/npm-deploy.yml"],
    "python":         ["/application/anchors/python/python_anchor.yml"],
    "nuget-dotnet":   ["/application/anchors/nuget/nuget-package.yml", "/application/anchors/nuget/nuget-test.yml", "/application/anchors/nuget/nuget-deploy.yml"],
    "docker":         ["/application/anchors/docker_anchor.yml"],
    "nginx":          ["/application/anchors/nginx_anchor.yml"],
    "flutter":        ["/application/anchors/flutter/flutter-package.yml", "/application/anchors/flutter/flutter-test.yml", "/application/anchors/flutter/flutter-deploy.yml"],
    "ace":            ["/application/anchors/ibm/mca_anchor.yml"],
    "external-image": ["/security/externo-interno-din.yml", "/security/anchors-pipe/externo-interno-anchor.yml"]
}

DEPLOY_MAP = {
    "helm": ["/application/anchors/helm/helm-deploy.yml", "/application/anchors/helm/helm-rollback.yml", "/application/anchors/helm/helm-uninstall.yml"],
    "ansible": ["/application/anchors/ansible/job-template-launch.yml"],
    "azure-function": ["/cloud/azure/azure-anchors.yml"],
    "azure-logic": ["/cloud/azure/azure-anchors.yml"],
    "azure-container": ["/cloud/azure/azure-anchors.yml"],
    "azure-function-ts": ["/cloud/azure/azure-anchors.yml"],
    "newapp": ["/general/quay/master.yml", "/general/openshift/master.yml"],
    "mlops-gcp": ["/cloud/gcp/mlops/upload-gcp.yml"],
    "cloud-run": ["/cloud/gcp/compute/cloud-run.yml"],
    "cloud-function": ["/cloud/gcp/compute/cloud-function.yml"],
    "ace": ["/application/anchors/helm/helm-deploy.yml", "/application/anchors/helm/helm-rollback.yml", "/application/anchors/helm/helm-uninstall.yml", "/application/anchors/ibm/mca_anchor.yml"],
    "oc-apply": ["/general/openshift/anchors/oc-apply.yml"]
}

PLATFORM_MAP = {
    "gcp": ["/cloud/gcp/gcp-login.yml"],
    "ibm": ["/cloud/ibm/ibm-login.yml", "/cloud/ibm/ibm-get-ingress.yml"],
    "ocp": ["/general/openshift/login.yml", "/general/openshift/anchors/oc-identify-bg.yml", "/general/openshift/anchors/oc-get-route-din.yml"],
    "azure": ["/cloud/azure/azure-login.yml"]
}

# --- MAPEOS DE LOGICA DE SCRIPT (AZURE, GCP, OCP) ---
SCRIPT_MAP = {
    "azure-function-ts": ["echo 'Azure Deploy Function NodeJs TypeScript'", "!reference [.az-fa-generales, script]"],
    "azure-container": ["echo 'Azure Deploy Container'", "!reference [.deploy-az, script]"],
    "azure-logic": ["echo 'Azure Deploy Logic'", "!reference [.deploy_logic_app_standard, script]"],
    "helm": ["echo 'Deploy con Helm'", "!reference [.deploy-helm, script]"],
    "oc-apply": ["echo 'OC Apply Resources'", "!reference [.oc-apply, script]"],
    "cloud-run": ["echo 'GCP Cloud Run Deploy'", "!reference [.gcp-cloud-run, script]"]
}

class PipelineOrchestrator:
    def __init__(self):
        self.branch = os.environ.get('CI_COMMIT_BRANCH', 'dev')
        self.tec = os.environ.get('TEC_BUILD', 'nginx')
        self.config = self._load_context()

    def _load_context(self):
        with open('PipeJSON.json') as f:
            data = json.load(f)
        return next((e for e in data['cd'] if e['branch'] == self.branch or (e.get('deploy-ft') == "true" and e['branch'] in self.branch)), None)

    def get_includes(self):
        conf = self.config
        # Componentes base indispensables
        inc = {"/general/gitlab/prepare.yml", "/general/gitlab/default-rules.yml"}
        
        # Lógica de contenedores
        if conf.get('ci') != "white-box":
            inc.update(["/general/quay/credentials.yml", "/general/podman/push-image-anchor.yml", "/general/quay/delete-anchor.yml", "/general/podman/build-image.yml", "/security/check-vulnerabilities.yml"])

        # Seguridad
        inc.update(["/security/no-scanning-sast-sca.yml", "/security/secrets/detect-secrets.yml", "/security/clair/clair.yml"])
        
        # Mapeos dinámicos
        inc.update(BUILD_MAP.get(self.tec, []))
        inc.update(DEPLOY_MAP.get(conf.get('type'), []))
        inc.update(PLATFORM_MAP.get(conf.get('platform', '').lower(), []))
        
        return sorted([f if f.startswith('/') else f"/{f}" for f in inc])

    def assemble(self):
        conf = self.config
        type_deploy = conf.get('type')
        platform = conf.get('platform', '').lower()
        strategy = conf.get('deployment-strategy')
        img_tools = conf.get('image', 'quay.ocp.banorte.com/base/jq-git-oc:latest')

        # 1. HEADER E INCLUDES
        output = "stages:\n  - build\n  - test\n  - deploy\n\ninclude:"
        for f in self.get_includes():
            output += f"\n  - project: 'devsecops/templates-ci'\n    file: '{f}'"

        # 2. JOBS DE VALIDACIÓN Y BUILD
        output += f"""

check-cd:
  stage: .pre
  script: [ "echo Validando config para {self.branch}" ]
  rules: [ !reference [.rules-standard, rules] ]

debug-images:
  stage: .pre
  script: [ "echo TEC_BUILD: {self.tec}", "echo PLATFORM: {platform}" ]
  rules: [ !reference [.rules-standard, rules] ]

build:
  extends: .build-{self.tec}
  needs: ["check-cd"]
  rules: [ !reference [.rules-standard, rules] ]

build-image:
  extends: .build-image
  needs: ["build"]
  rules: [ !reference [.rules-standard, rules] ]
"""

        # 3. JOBS DE DESPLIEGUE POR CLUSTER (OCP BLUE-GREEN O MULTI-PLATAFORMA)
        for cluster in conf.get('clusters', []):
            v = "\n".join([f"    {k}: \"{val}\"" for k, val in cluster.items()])
            c_name = cluster['name']
            
            # --- CASO ESPECIAL: OCP BLUE-GREEN ---
            if strategy == "blue-green" and platform == "ocp":
                output += f"""
identify-{c_name}-bg:
  stage: deploy
  image: {img_tools}
  tags: ["$RUNNER_DOCKER"]
  variables:
{v}
  needs: ["build-image"]
  script: 
      - echo "Login OCP"
      - !reference [.oc-login, before_script]  
      - echo "Identify deploy Blue-Green"
      - !reference [.oc-identify-bg, script]
      - sed -i "s|ROLLBACKBLUEGREEN|$DEPLOY_PREV|g" "pipe-bluegreen-{c_name}.yml"
      - sed -i "s|BLUEGREEN|$DEPLOY_ACTUAL|g" "pipe-bluegreen-{c_name}.yml"
  artifacts:
    paths: ["pipe-bluegreen-{c_name}.yml"]

trigger-{c_name}-bg:
  stage: deploy
  needs: ["identify-{c_name}-bg"]
  trigger:
    include:
      - artifact: pipe-bluegreen-{c_name}.yml
        job: identify-{c_name}-bg
  rules: [ !reference [.rules-standard, rules] ]
"""
            # --- CASO ESTÁNDAR (AZURE, GCP, IBM, HELM) ---
            else:
                script_list = SCRIPT_MAP.get(type_deploy, SCRIPT_MAP["helm"])
                formatted_scripts = "\n".join([f"    - {s}" for s in script_list])
                
                output += f"""
deploy-{c_name}:
  stage: deploy
  variables:
{v}
  needs: ["build-image"]
  script:
{formatted_scripts}
  rules: [ !reference [.rules-standard, rules] ]
"""

        # 4. REGLAS GLOBALES
        output += f"""
.rules-standard:
  rules:
    - if: ( $CI_PIPELINE_SOURCE == "{conf.get('trigger', 'push')}"  && $CI_COMMIT_BRANCH == "{self.branch}" ) || $CI_FORCE != null
"""
        return output

if __name__ == "__main__":
    engine = PipelineOrchestrator()
    with open("ci-cd-pipeline.yml", "w") as f:
        f.write(engine.assemble())
    print("✅ ci-cd-pipeline.yml generado con éxito.")