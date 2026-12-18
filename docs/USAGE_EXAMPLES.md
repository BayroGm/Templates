# Ejemplos de Uso - Arquitectura Refactorizada

## Tabla de Contenidos

1. [Configuración Básica](#configuración-básica)
2. [Agregar Nueva Tecnología](#agregar-nueva-tecnología)
3. [Agregar Nueva Plataforma](#agregar-nueva-plataforma)
4. [Agregar Nuevo Tipo de Despliegue](#agregar-nuevo-tipo-de-despliegue)
5. [Casos de Uso Complejos](#casos-de-uso-complejos)
6. [Troubleshooting](#troubleshooting)

---

## Configuración Básica

### Estructura de Directorios

```
project/
├── scripts/
│   ├── cicd.py (antiguo)
│   └── cicd_refactored.py (nuevo)
├── config/
│   ├── technologies.json
│   ├── platforms.json
│   └── deployments.json
├── docs/
│   ├── REFACTORING_GUIDE.md
│   └── USAGE_EXAMPLES.md
└── PipeJSON.json (configuración del proyecto)
```

### Archivo PipeJSON.json Básico

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "source-code",
      "technology": {
        "name": "mvn-quarkus",
        "build_image": "buildah"
      },
      "apply_unit_test": true,
      "apply_sast_sca": true,
      "apply_container": true,
      "apply_dast": false,
      "deployment": {
        "type": "helm",
        "platform": "ocp",
        "clusters": [
          {
            "name": "prod",
            "environment": "production",
            "variables": {
              "NAMESPACE": "my-app",
              "HELM_RELEASE": "my-release",
              "HELM_CHART": "./helm/my-app"
            }
          }
        ]
      }
    }
  ]
}
```

### Ejecutar el Script

```bash
# Opción 1: Usar archivo de configuración por defecto
python3 scripts/cicd_refactored.py

# Opción 2: Especificar archivo de configuración
export CONFIG_CICD="custom-config.json"
python3 scripts/cicd_refactored.py

# Opción 3: En GitLab CI (como trigger job)
script:
  - python3 scripts/cicd_refactored.py
  - cat ci-cd-pipeline.yml
```

---

## Agregar Nueva Tecnología

### Caso 1: Agregar Go

#### Paso 1: Actualizar `config/technologies.json`

```json
{
  "technologies": {
    "go": {
      "name": "go",
      "display_name": "Go",
      "build_image": "buildah",
      "supports_unit_test": true,
      "supports_artifacts": true,
      "anchors": [
        "/application/anchors/go/go-package.yml",
        "/application/anchors/go/go-test.yml",
        "/application/anchors/go/go-deploy.yml"
      ]
    }
  }
}
```

#### Paso 2: Actualizar `cicd_refactored.py`

```python
class TechnologyIncludeProvider(IncludeProvider):
    TECHNOLOGY_ANCHORS = {
        # ... tecnologías existentes ...
        "go": [
            "/application/anchors/go/go-package.yml",
            "/application/anchors/go/go-test.yml",
            "/application/anchors/go/go-deploy.yml"
        ],
    }
```

#### Paso 3: Usar en PipeJSON.json

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "source-code",
      "technology": {
        "name": "go",
        "build_image": "buildah"
      },
      "apply_unit_test": true,
      "apply_sast_sca": true,
      "deployment": {
        "type": "helm",
        "platform": "ocp",
        "clusters": [
          {
            "name": "prod",
            "environment": "production",
            "variables": {
              "NAMESPACE": "go-app"
            }
          }
        ]
      }
    }
  ]
}
```

#### Resultado: Pipeline Generado

```yaml
stages:
  - build
  - test
  - deploy

include:
  - project: devsecops/templates-ci
    file: /general/gitlab/variables-power.yml
  - project: devsecops/templates-ci
    file: /general/gitlab/prepare.yml
  - project: devsecops/templates-ci
    file: /general/gitlab/default-rules.yml
  - project: devsecops/templates-ci
    file: /application/anchors/go/go-package.yml
  - project: devsecops/templates-ci
    file: /application/anchors/go/go-test.yml
  - project: devsecops/templates-ci
    file: /application/anchors/go/go-deploy.yml
  - project: devsecops/templates-ci
    file: /security/checkmarx/checkmarx.yml
  - project: devsecops/templates-ci
    file: /security/checkmarx/checkmarx-anchor.yml
  - project: devsecops/templates-ci
    file: /application/anchors/helm/helm-deploy.yml
  - project: devsecops/templates-ci
    file: /application/anchors/helm/helm-rollback.yml
  - project: devsecops/templates-ci
    file: /general/openshift/login.yml

build:
  extends: .build-go
  rules:
    - !reference [.rules-standard, rules]

unit-test:
  extends: .unit-test-go
  rules:
    - !reference [.rules-standard, rules]

sonar:
  stage: test
  needs:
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
      optional: true
    - job: unit-test
      optional: false
  extends: .anchor-sonar-report
  allow_failure: true
  rules:
    - !reference [.rules-standard, rules]

deploy-prod:
  stage: deploy
  environment:
    name: production/prod
    action: start
  variables:
    NAMESPACE: go-app
    GIT_STRATEGY: clone
  interruptible: true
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
  image:
    name: $DEPLOY_IMAGE
    pull_policy: always
  tags:
    - $RUNNER_DEPLOY
  script:
    - echo "Iniciando despliegue en prod"
    - !reference [.helm-deploy, script]
  rules:
    - !reference [.rules-standard, rules]
```

---

## Agregar Nueva Plataforma

### Caso 2: Agregar Kubernetes Nativo

#### Paso 1: Actualizar `config/platforms.json`

```json
{
  "platforms": {
    "kubernetes": {
      "name": "kubernetes",
      "display_name": "Kubernetes Nativo",
      "login_anchor": ".k8s-login",
      "runner_tag": "$RUNNER_DOCKER",
      "anchors": [
        "/cloud/kubernetes/k8s-login.yml",
        "/cloud/kubernetes/k8s-get-ingress.yml"
      ]
    }
  }
}
```

#### Paso 2: Actualizar `cicd_refactored.py`

```python
class PlatformIncludeProvider(IncludeProvider):
    PLATFORM_ANCHORS = {
        # ... plataformas existentes ...
        "kubernetes": [
            "/cloud/kubernetes/k8s-login.yml",
            "/cloud/kubernetes/k8s-get-ingress.yml"
        ],
    }

class PipelineGenerator:
    def _get_platform_config(self, platform_name: str) -> PlatformConfig:
        platform_configs = {
            # ... plataformas existentes ...
            "kubernetes": PlatformConfig(
                name="kubernetes",
                login_anchor=".k8s-login",
                post_deploy_anchor=".k8s-get-ingress",
                runner_tag="$RUNNER_DOCKER"
            ),
        }
```

#### Paso 3: Usar en PipeJSON.json

```json
{
  "cd": [
    {
      "branch": "develop",
      "ci": "source-code",
      "technology": {
        "name": "npm-react",
        "build_image": "buildah"
      },
      "apply_unit_test": true,
      "apply_sast_sca": true,
      "deployment": {
        "type": "helm",
        "platform": "kubernetes",
        "clusters": [
          {
            "name": "staging",
            "environment": "staging",
            "variables": {
              "KUBECONFIG": "/etc/kubeconfig/staging",
              "NAMESPACE": "react-app-staging"
            }
          }
        ]
      }
    }
  ]
}
```

---

## Agregar Nuevo Tipo de Despliegue

### Caso 3: Agregar Kustomize

#### Paso 1: Actualizar `config/deployments.json`

```json
{
  "deployments": {
    "kustomize": {
      "name": "kustomize",
      "display_name": "Kustomize",
      "supports_blue_green": false,
      "supports_canary": false,
      "anchors": [
        "/application/anchors/kustomize/kustomize-build.yml",
        "/application/anchors/kustomize/kustomize-apply.yml"
      ]
    }
  }
}
```

#### Paso 2: Actualizar `cicd_refactored.py`

```python
class DeploymentIncludeProvider(IncludeProvider):
    DEPLOYMENT_ANCHORS = {
        # ... despliegues existentes ...
        "kustomize": [
            "/application/anchors/kustomize/kustomize-build.yml",
            "/application/anchors/kustomize/kustomize-apply.yml"
        ],
    }
```

#### Paso 3: Usar en PipeJSON.json

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "config-files",
      "apply_sast_sca": true,
      "deployment": {
        "type": "kustomize",
        "platform": "kubernetes",
        "clusters": [
          {
            "name": "prod",
            "environment": "production",
            "variables": {
              "KUSTOMIZE_DIR": "./kustomize/overlays/prod",
              "NAMESPACE": "production"
            }
          }
        ]
      }
    }
  ]
}
```

---

## Casos de Uso Complejos

### Caso 4: Multi-Rama con Diferentes Configuraciones

```json
{
  "cd": [
    {
      "branch": "develop",
      "ci": "source-code",
      "technology": {
        "name": "mvn-quarkus",
        "build_image": "buildah"
      },
      "apply_unit_test": true,
      "apply_sast_sca": true,
      "apply_container": true,
      "apply_dast": false,
      "deployment": {
        "type": "helm",
        "platform": "ocp",
        "clusters": [
          {
            "name": "dev",
            "environment": "development",
            "variables": {
              "NAMESPACE": "my-app-dev",
              "REPLICAS": "1",
              "RESOURCES_LIMIT_CPU": "500m"
            }
          }
        ]
      }
    },
    {
      "branch": "main",
      "ci": "source-code",
      "technology": {
        "name": "mvn-quarkus",
        "build_image": "buildah"
      },
      "apply_unit_test": true,
      "apply_sast_sca": true,
      "apply_container": true,
      "apply_dast": true,
      "deployment": {
        "type": "helm",
        "platform": "ocp",
        "strategy": "blue-green",
        "clusters": [
          {
            "name": "prod",
            "environment": "production",
            "variables": {
              "NAMESPACE": "my-app-prod",
              "REPLICAS": "3",
              "RESOURCES_LIMIT_CPU": "2000m",
              "RESOURCES_LIMIT_MEMORY": "2Gi"
            }
          },
          {
            "name": "prod-dr",
            "environment": "production-dr",
            "variables": {
              "NAMESPACE": "my-app-prod-dr",
              "REPLICAS": "2",
              "RESOURCES_LIMIT_CPU": "1000m"
            }
          }
        ]
      }
    },
    {
      "branch": "golden-image-refresh",
      "ci": "source-code",
      "technology": {
        "name": "mvn-quarkus",
        "build_image": "buildah"
      },
      "apply_unit_test": true,
      "apply_sast_sca": true,
      "apply_container": true,
      "apply_dast": false,
      "deployment": {
        "type": "helm",
        "platform": "ocp",
        "clusters": [
          {
            "name": "prod",
            "environment": "production",
            "variables": {
              "NAMESPACE": "my-app-prod"
            }
          }
        ]
      }
    }
  ]
}
```

### Caso 5: Múltiples Tecnologías en el Mismo Proyecto

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "source-code",
      "technology": {
        "name": "mvn-quarkus",
        "build_image": "buildah"
      },
      "apply_unit_test": true,
      "apply_sast_sca": true,
      "deployment": {
        "type": "helm",
        "platform": "ocp",
        "clusters": [
          {
            "name": "backend-prod",
            "environment": "production",
            "variables": {
              "NAMESPACE": "backend-prod"
            }
          }
        ]
      }
    },
    {
      "branch": "main",
      "ci": "source-code",
      "technology": {
        "name": "npm-react",
        "build_image": "buildah"
      },
      "apply_unit_test": true,
      "apply_sast_sca": true,
      "deployment": {
        "type": "helm",
        "platform": "ocp",
        "clusters": [
          {
            "name": "frontend-prod",
            "environment": "production",
            "variables": {
              "NAMESPACE": "frontend-prod"
            }
          }
        ]
      }
    }
  ]
}
```

### Caso 6: Despliegue en Múltiples Plataformas

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "source-code",
      "technology": {
        "name": "npm",
        "build_image": "buildah"
      },
      "apply_unit_test": true,
      "apply_sast_sca": true,
      "deployment": {
        "type": "cloud-run",
        "platform": "gcp",
        "clusters": [
          {
            "name": "us-central1",
            "environment": "production",
            "variables": {
              "GCP_PROJECT": "my-project",
              "GCP_REGION": "us-central1",
              "SERVICE_NAME": "my-app"
            }
          },
          {
            "name": "europe-west1",
            "environment": "production-eu",
            "variables": {
              "GCP_PROJECT": "my-project",
              "GCP_REGION": "europe-west1",
              "SERVICE_NAME": "my-app"
            }
          }
        ]
      }
    }
  ]
}
```

---

## Troubleshooting

### Problema 1: "Tecnología no encontrada"

**Error:**
```
WARNING - Tecnología no encontrada: rust
```

**Solución:**
1. Verificar que `rust` está en `config/technologies.json`
2. Verificar que está en `TechnologyIncludeProvider.TECHNOLOGY_ANCHORS`
3. Ejecutar con logging: `python3 scripts/cicd_refactored.py 2>&1 | grep -i rust`

### Problema 2: "Plataforma no encontrada"

**Error:**
```
WARNING - Plataforma no encontrada: aws
```

**Solución:**
1. Verificar que `aws` está en `config/platforms.json`
2. Verificar que está en `PlatformIncludeProvider.PLATFORM_ANCHORS`
3. Verificar que está en `PipelineGenerator._get_platform_config()`

### Problema 3: Configuración Inválida

**Error:**
```
ERROR - Configuración inválida para rama: main
```

**Solución:**
1. Validar JSON: `python3 -m json.tool PipeJSON.json`
2. Verificar que `branch` y `ci` están presentes
3. Verificar que `technology` tiene `name` y `build_image`
4. Verificar que `deployment` tiene `type` y `platform`

### Problema 4: Archivo de Configuración No Encontrado

**Error:**
```
ERROR - Archivo de configuración no encontrado: PipeJSON.json
```

**Solución:**
```bash
# Verificar que el archivo existe
ls -la PipeJSON.json

# Especificar ruta completa
export CONFIG_CICD="/path/to/PipeJSON.json"
python3 scripts/cicd_refactored.py
```

### Problema 5: Includes Duplicados

**Síntoma:** El YAML generado tiene includes duplicados

**Solución:**
1. Verificar que no hay duplicados en `config/technologies.json`
2. Verificar que no hay duplicados en `TechnologyIncludeProvider.TECHNOLOGY_ANCHORS`
3. Limpiar caché: `rm -f ci-cd-pipeline.yml`
4. Regenerar: `python3 scripts/cicd_refactored.py`

---

## Validación de Salida

### Verificar que el YAML es válido

```bash
# Opción 1: Usar yamllint
yamllint ci-cd-pipeline.yml

# Opción 2: Usar python
python3 -c "import yaml; yaml.safe_load(open('ci-cd-pipeline.yml'))"

# Opción 3: Usar GitLab CI
git push origin feature-branch
# GitLab validará automáticamente el YAML
```

### Comparar con el antiguo script

```bash
# Generar con script antiguo
python3 scripts/cicd.py
mv ci-cd-pipeline.yml ci-cd-pipeline-old.yml

# Generar con script nuevo
python3 scripts/cicd_refactored.py

# Comparar
diff -u ci-cd-pipeline-old.yml ci-cd-pipeline.yml
```

---

## Conclusión

La arquitectura refactorizada permite:

✅ Agregar nuevas tecnologías sin modificar código Python  
✅ Agregar nuevas plataformas sin modificar código Python  
✅ Agregar nuevos tipos de despliegue sin modificar código Python  
✅ Mantener configuración centralizada en JSON  
✅ Validar configuración automáticamente  
✅ Generar pipelines complejos de forma simple  

Para más información, consulta [REFACTORING_GUIDE.md](REFACTORING_GUIDE.md).
