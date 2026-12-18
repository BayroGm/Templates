# Templates CI - Sistema de Pipelines Dinámicos para GitLab

## 📋 Tabla de Contenidos

- [Descripción General](#descripción-general)
- [Arquitectura del Sistema](#arquitectura-del-sistema)
- [Compliance Framework](#compliance-framework)
- [Script cicd.py - Generador Dinámico](#script-cicdpy---generador-dinámico)
- [Estructura del Proyecto](#estructura-del-proyecto)
- [Configuración y Uso](#configuración-y-uso)
- [Ejemplos de Uso](#ejemplos-de-uso)
- [Estándares y Convenciones](#estándares-y-convenciones)

---

## 📖 Descripción General

**templates-ci** es un sistema centralizado de plantillas YAML para GitLab CI/CD que permite generar pipelines dinámicos mediante el uso de **Compliance Framework**. Este proyecto proporciona una forma estandarizada y reutilizable de implementar CI/CD en todos los proyectos de la organización.

### Características Principales

- ✅ **Generación Dinámica de Pipelines**: Basado en configuración JSON
- ✅ **Compliance Framework v2**: Aplicación automática de políticas de CI/CD
- ✅ **Escaneos de Seguridad Integrados**: SAST, SCA, DAST, Container Scanning
- ✅ **Multi-Plataforma**: Soporte para OpenShift, GCP, Azure, IBM Cloud
- ✅ **Multi-Tecnología**: Java, Node.js, .NET, Python, Flutter, y más
- ✅ **Estrategias de Despliegue**: Blue-Green, Canary, Rolling Updates

---

## 🏗️ Arquitectura del Sistema

### Flujo de Ejecución

```mermaid
graph TD
    A[Proyecto con Compliance Framework] --> B[framework/framework-base.yml]
    B --> C[Job: Assembling]
    C --> D[scripts/cicd.py]
    D --> E[Lee CONFIG_CICD JSON]
    E --> F[Genera ci-cd-pipeline.yml]
    F --> G[Ejecuta Pipeline Dinámico]
    G --> H[Jobs de Build/Test]
    G --> I[Jobs de Security]
    G --> J[Jobs de Deploy]
```

### Componentes Clave

1. **Compliance Framework** (`framework/framework-base.yml`)
   - Se aplica automáticamente a proyectos configurados
   - Ejecuta el job `Assembling` que genera el pipeline

2. **Script Generador** (`scripts/cicd.py`)
   - Procesa la configuración JSON
   - Genera el archivo YAML del pipeline
   - Aplica reglas y lógica de negocio

3. **Templates Reutilizables** (carpetas `application/`, `security/`, etc.)
   - Anchors y jobs predefinidos
   - Incluidos dinámicamente según configuración

---

## 🔐 Compliance Framework

### ¿Qué es el Compliance Framework?

El Compliance Framework de GitLab permite aplicar automáticamente configuraciones de CI/CD a proyectos sin necesidad de modificar su `.gitlab-ci.yml`.

### Archivo: `framework/framework-base.yml`

Este archivo contiene el job `Assembling` que:

1. Lee la variable `CONFIG_CICD` (JSON con la configuración del pipeline)
2. Ejecuta el script `scripts/cicd.py`
3. Genera el archivo `ci-cd-pipeline.yml`
4. Dispara un child pipeline con la configuración generada

### Aplicación del Framework

Para aplicar el framework a un proyecto:

1. Ir a **Settings > General > Compliance framework**
2. Seleccionar el framework configurado
3. El proyecto automáticamente usará `framework/framework-base.yml`

---

## 🐍 Script cicd.py - Generador Dinámico

### Ubicación

```
scripts/cicd.py
```

### Propósito

El script `cicd.py` es el **corazón del sistema de generación dinámica de pipelines**. Procesa la configuración JSON y genera un archivo YAML válido de GitLab CI/CD con todos los jobs necesarios.

### Funcionamiento Detallado

#### 1. Entrada: Variable `CONFIG_CICD`

El script espera una variable de entorno `CONFIG_CICD` que contiene un JSON (o lee el archivo `PipeJSON.json`). Esta configuración define:

- **Tipo de CI**: `source-code`, `external-image`, `tag-image`, `deploy-dast`, etc.
- **Tecnología de Build**: `mvn-quarkus`, `npm-react`, `nuget-dotnet`, etc.
- **Ambientes de Despliegue**: DEV, QA, PRD con sus respectivos clusters
- **Escaneos de Seguridad**: SAST, SCA, DAST, Container Scanning
- **Estrategias de Despliegue**: Blue-Green, Canary, etc.

#### 2. Procesamiento

El script ejecuta las siguientes funciones principales:

**a) `generate_ci_from_json(json_data)`**
- Genera la sección de CI (build, test, security scans)
- Determina qué includes agregar según la tecnología
- Crea jobs de build, unit-test, deploy-artifacts

**b) `generate_cd_from_json(json_data, yaml_ci)`**
- Genera la sección de CD (deploy)
- Crea jobs de despliegue por ambiente y cluster
- Aplica estrategias de despliegue (blue-green, canary)
- Genera jobs de rollback y delete

**c) Funciones de Includes**
- `add_includes_general_jobs()`: Agrega jobs generales (prepare, podman, quay)
- `add_includes_by_security_scanning()`: Agrega escaneos de seguridad
- `add_includes_for_package_manager()`: Agrega jobs específicos de tecnología
- `add_includes_by_type_deploy()`: Agrega jobs de despliegue
- `add_includes_by_platform()`: Agrega login a plataformas cloud

**d) Funciones de Generación de Jobs**
- `generate_deploy_job()`: Crea jobs de despliegue estándar
- `generate_deploy_multi_jobs()`: Crea múltiples jobs de despliegue
- `generate_deploy_strategy_job()`: Crea jobs para blue-green/canary
- `generate_job_rollback()`: Crea jobs de rollback
- `generate_job_dast()`: Crea jobs de DAST
- `generate_iac_jobs()`: Crea jobs de IaC (Terraform)

**e) Funciones de Scripts**
- `generate_login_script()`: Genera scripts de login a plataformas
- `generate_deploy_script()`: Genera scripts de despliegue
- `generate_delete_script()`: Genera scripts de eliminación
- `generate_rollback_script()`: Genera scripts de rollback

#### 3. Salida: `ci-cd-pipeline.yml`

El script genera un archivo YAML completo que incluye:

```yaml
stages:
  - build
  - test
  - deploy

include:
  - project: devsecops/templates-ci
    file:
      - /general/gitlab/prepare.yml
      - /application/anchors/mvn/maven-package.yml
      - /security/checkmarx/checkmarx.yml
      # ... más includes según configuración

build:
  extends: .build-mvn-quarkus
  rules:
    - !reference [.rules-standard, rules]

# ... más jobs generados dinámicamente
```

### Variables de Entorno Utilizadas

El script utiliza múltiples variables de entorno para personalizar la generación:

| Variable | Descripción | Ejemplo |
|----------|-------------|----------|
| `CONFIG_CICD` | Configuración JSON del pipeline | Ver ejemplo abajo |
| `CI_COMMIT_BRANCH` | Rama actual del commit | `dev`, `qa`, `main` |
| `TEC_BUILD` | Tecnología de build | `mvn-quarkus`, `npm-react` |
| `APPLY_UNIT_TEST` | Activar unit tests | `true`/`false` |
| `APPLY_DEPLOY_ARTIFACTS` | Activar deploy de artefactos | `true`/`false` |
| `APPLY_SAST_SCA` | Activar SAST/SCA | `true`/`false` |
| `APPLY_SECRETS` | Activar detección de secretos | `true`/`false` |
| `APPLY_CONTAINER` | Activar container scanning | `true`/`false` |
| `APPLY_DAST` | Activar DAST | `true`/`false` |
| `CONTAINER_SCAN` | Herramienta de container scan | `clair`, `tenable` |
| `CI_ONLY` | Solo CI, sin CD | `true`/`false` |

### Lógica de Decisión

El script implementa lógica condicional para:

1. **Selección de Rama**: Solo genera pipeline si la rama coincide con la configuración
2. **Tipo de CI**: Diferentes flujos según `source-code`, `external-image`, etc.
3. **Escaneos de Seguridad**: Incluye/excluye según variables `APPLY_*`
4. **Estrategias de Despliegue**: Genera jobs diferentes para blue-green vs estándar
5. **Plataformas**: Adapta scripts de login/deploy según `ocp`, `gcp`, `azure`, `ibm`

---

## 📁 Estructura del Proyecto

### Diagrama de Relaciones

```mermaid
graph TD
    FW[framework/] --> ASM[Job: Assembling]
    ASM --> SCR[scripts/cicd.py]
    SCR --> APP[application/]
    SCR --> SEC[security/]
    SCR --> GEN[general/]
    SCR --> CLD[cloud/]
    SCR --> EXT[externos/]
    
    APP --> ANCH[anchors/]
    ANCH --> MVN[mvn/]
    ANCH --> NPM[npm/]
    ANCH --> NUG[nuget/]
    ANCH --> GRAD[gradle/]
    ANCH --> HELM[helm/]
    
    SEC --> CHK[checkmarx/]
    SEC --> CLA[clair/]
    SEC --> APP2[appscan/]
    
    GEN --> OCP[openshift/]
    GEN --> POD[podman/]
    GEN --> QUAY[quay/]
    
    CLD --> GCP[gcp/]
    CLD --> AZU[azure/]
    CLD --> IBM[ibm/]
```

### Descripción de Carpetas

#### 🔧 `framework/`
**Propósito**: Contiene el Compliance Framework que se aplica automáticamente a los proyectos.

**Archivos clave**:
- `framework-base.yml`: Job `Assembling` que ejecuta `cicd.py`

**Relación**: Es el punto de entrada del sistema. Se ejecuta automáticamente cuando un proyecto tiene el compliance framework configurado.

---

#### 📜 `scripts/`
**Propósito**: Scripts de generación y utilidades.

**Archivos clave**:
- `cicd.py`: Generador dinámico de pipelines (ver sección anterior)

**Relación**: Procesado por el job `Assembling` del framework. Lee configuración y genera YAML.

---

#### 🚀 `application/`
**Propósito**: Templates y jobs específicos para aplicaciones y tecnologías.

**Subcarpetas**:

- **`anchors/`**: Jobs reutilizables (anchors) por tecnología
  - `mvn/`: Maven (Java, Quarkus, Spring)
    - `maven-package.yml`: Jobs de compilación
    - `maven-test.yml`: Jobs de testing
    - `maven-deploy.yml`: Jobs de deploy a Nexus
  - `npm/`: Node.js (React, Angular, Vue, Express)
    - `npm-package.yml`: Jobs de build
    - `npm-test.yml`: Jobs de testing
    - `npm-deploy.yml`: Jobs de deploy a npm registry
  - `nuget/`: .NET
    - `nuget-package.yml`: Jobs de build
    - `nuget-test.yml`: Jobs de testing
    - `nuget-deploy.yml`: Jobs de deploy a NuGet
  - `gradle/`: Gradle (Java)
  - `helm/`: Helm charts
    - `helm-deploy.yml`: Despliegue con Helm
    - `helm-rollback.yml`: Rollback con Helm
    - `helm-uninstall.yml`: Desinstalación
  - `python/`: Python
  - `flutter/`: Flutter
  - `ansible/`: Ansible
  - `ibm/`: IBM MCA, DataPower

- **`banorte/`**: Pipelines específicos de Banorte (no reutilizables)
  - `asm/`: Application Security Manager
  - `weblogic/`: WebLogic
  - `load_interno/`: Load balancers internos

**Relación**: El script `cicd.py` incluye estos archivos dinámicamente según la variable `TEC_BUILD`.

---

#### 🔒 `security/`
**Propósito**: Jobs de escaneo de seguridad y validación de vulnerabilidades.

**Subcarpetas y archivos**:

- **`checkmarx/`**: SAST y SCA con Checkmarx
  - `checkmarx.yml`: Job de escaneo
  - `checkmarx-anchor.yml`: Anchor reutilizable
  
- **`clair/`**: Container scanning con Clair
  - `clair.yml`: Escaneo de imágenes
  
- **`tenable/`**: Container scanning con Tenable
  - `tenable.yml`: Escaneo de imágenes
  
- **`appscan/`**: DAST con AppScan
  - `dast_aut.yml`: DAST automatizado
  - `dast_remote.yml`: DAST remoto
  
- **`secrets/`**: Detección de secretos
  - `detect-secrets.yml`: Escaneo de secretos en código
  
- **`check-vulnerabilities.yml`**: Job que valida el nivel de vulnerabilidades
- **`check-vulnerabilities-dast.yml`**: Validación de vulnerabilidades DAST

**Relación**: Incluidos por `cicd.py` según variables `APPLY_SAST_SCA`, `APPLY_CONTAINER`, `APPLY_DAST`, `APPLY_SECRETS`.

---

#### ⚙️ `general/`
**Propósito**: Jobs generales de infraestructura y herramientas comunes.

**Subcarpetas**:

- **`gitlab/`**: Utilidades de GitLab
  - `prepare.yml`: Job de preparación (variables, versiones)
  - `default-rules.yml`: Reglas reutilizables
  
- **`openshift/`**: Jobs de OpenShift
  - `login.yml`: Login a OpenShift
  - `master.yml`: Jobs de despliegue OCP
  - `anchors/`: Anchors de oc-apply, oc-delete, etc.
  
- **`podman/`**: Build de imágenes con Podman
  - `build-image.yml`: Build con Buildah
  - `build-image-shell.yml`: Build con Podman shell
  - `push-image-anchor.yml`: Push a registry
  
- **`quay/`**: Integración con Quay registry
  - `credentials.yml`: Credenciales de Quay
  - `delete-anchor.yml`: Eliminación de imágenes
  - `master.yml`: Jobs de Quay
  
- **`kubectl/`**: Jobs de Kubernetes genérico
  
- **`sonarqube/`**: Análisis de calidad de código

**Relación**: Siempre incluidos por `cicd.py` en la función `add_includes_general_jobs()`.

---

#### ☁️ `cloud/`
**Propósito**: Integraciones con plataformas cloud.

**Subcarpetas**:

- **`gcp/`**: Google Cloud Platform
  - `gcp-login.yml`: Autenticación GCP
  - `mlops/`: MLOps en GCP
    - `upload-gcp.yml`: Subir modelos
  - `compute/`: Cloud Run, GKE
    - `cloud-run.yml`: Despliegue en Cloud Run
  - `ai/`: Vertex AI
    - `vertex-ai-pipeline.yml`: Pipelines de ML
    - `conv-agents.yml`: Conversational Agents
  - `data-processing/`: Dataflow
  - `storage/`: Cloud Storage, Firestore
  - `artifact-registry/`: Container images
  
- **`azure/`**: Microsoft Azure
  - `azure-anchors.yml`: Anchors de Azure
  - Jobs para Function Apps, Logic Apps, Container Instances
  
- **`ibm/`**: IBM Cloud
  - `ibm-login.yml`: Autenticación IBM Cloud
  - `ibm-get-ingress.yml`: Obtener ingress
  
- **`terraform/`**: Infrastructure as Code
  - `terraform.yml`: Jobs de Terraform (plan, apply, destroy)

**Relación**: Incluidos por `cicd.py` según el `platform` configurado (`gcp`, `azure`, `ibm`, `ocp`).

---

#### 🔌 `externos/`
**Propósito**: Integraciones con sistemas externos y proveedores.

**Subcarpetas y archivos**:

- **`mca/`**: IBM Message Connect Adapter
- **`amim/`**: AMIM
- **`ventus/`**: Ventus
- **`apigee_shareflows.yml`**: Apigee Shared Flows
- **`master_apigee.yml`**: Master de Apigee

**Relación**: Incluidos manualmente en proyectos específicos o mediante compliance framework.

---

#### 🎨 `templates-dinamico/`
**Propósito**: Templates adicionales y experimentales.

**Relación**: Uso específico para casos especiales.

---

### Flujo de Inclusión de Archivos

Cuando `cicd.py` genera el pipeline, sigue este orden:

1. **Includes Generales** (siempre)
   - `general/gitlab/prepare.yml`
   - `general/gitlab/default-rules.yml`
   - `general/quay/credentials.yml`
   - `general/podman/build-image.yml`

2. **Includes de Seguridad** (según configuración)
   - `security/checkmarx/checkmarx.yml`
   - `security/clair/clair.yml` o `security/tenable/tenable.yml`
   - `security/secrets/detect-secrets.yml`
   - `security/check-vulnerabilities.yml`

3. **Includes de Tecnología** (según `TEC_BUILD`)
   - `application/anchors/mvn/maven-*.yml`
   - `application/anchors/npm/npm-*.yml`
   - etc.

4. **Includes de Despliegue** (según `type_deploy` y `platform`)
   - `application/anchors/helm/helm-deploy.yml`
   - `cloud/gcp/gcp-login.yml`
   - `general/openshift/login.yml`
   - etc.

---

## ⚙️ Configuración y Uso

### Configuración JSON (`CONFIG_CICD`)

La variable `CONFIG_CICD` debe contener un JSON con la siguiente estructura:

```json
{
  "cd": [
    {
      "branch": "dev",
      "ci": "source-code",
      "build-image": "buildah",
      "environment": "development",
      "trigger": "web",
      "target-branch": "",
      "deploy-ft": "false",
      "cd-mode": "single-job",
      "type": "helm",
      "type-run": "on_success",
      "platform": "ocp",
      "image": "quay.ocp.banorte.com/base/cicd/helm:latest",
      "clusters": [
        {
          "name": "dev-cluster-01",
          "OPENSHIFT_SERVER": "https://api.dev.ocp.banorte.com:6443",
          "OPENSHIFT_TOKEN": "$OPENSHIFT_TOKEN_DEV",
          "OC_NAMESPACE": "mi-proyecto-dev"
        }
      ]
    },
    {
      "branch": "qa",
      "ci": "source-code",
      "environment": "qa",
      "type": "helm",
      "platform": "ocp",
      "image": "quay.ocp.banorte.com/base/cicd/helm:latest",
      "clusters": [
        {
          "name": "qa-cluster-01",
          "OPENSHIFT_SERVER": "https://api.qa.ocp.banorte.com:6443",
          "OPENSHIFT_TOKEN": "$OPENSHIFT_TOKEN_QA",
          "OC_NAMESPACE": "mi-proyecto-qa"
        }
      ]
    },
    {
      "branch": "main",
      "ci": "source-code",
      "environment": "production",
      "type": "helm",
      "type-run": "manual",
      "platform": "ocp",
      "deployment-strategy": "blue-green",
      "resource-strategy": "route",
      "image": "quay.ocp.banorte.com/base/cicd/helm:latest",
      "clusters": [
        {
          "name": "prd-cluster-01",
          "OPENSHIFT_SERVER": "https://api.prd.ocp.banorte.com:6443",
          "OPENSHIFT_TOKEN": "$OPENSHIFT_TOKEN_PRD",
          "OC_NAMESPACE": "mi-proyecto-prd"
        }
      ]
    }
  ]
}
```

### Parámetros de Configuración

| Parámetro | Descripción | Valores Posibles |
|-----------|-------------|------------------|
| `branch` | Rama de Git | `dev`, `qa`, `main`, `feature/*` |
| `ci` | Tipo de CI | `source-code`, `external-image`, `tag-image`, `deploy-dast`, `cicd-no-scan`, `white-box`, `vertex-ai`, `config-files`, `iac`, `build-container`, `only-deploy` |
| `build-image` | Herramienta de build | `buildah`, `podman`, `no-build` |
| `environment` | Nombre del ambiente | `development`, `qa`, `staging`, `production` |
| `trigger` | Tipo de trigger | `web`, `push`, `schedule`, `api` |
| `target-branch` | Rama objetivo para MR | `dev`, `qa`, `main` |
| `deploy-ft` | Desplegar features | `true`, `false` |
| `cd-mode` | Modo de CD | `single-job`, `multi-job` |
| `cd-anchors` | Anchors para multi-job | `deploy-step1,deploy-step2` |
| `cd-execution-flow` | Flujo de ejecución | `sequential`, `parallel` |
| `type` | Tipo de despliegue | `helm`, `newapp`, `oc-apply`, `ansible`, `azure-function`, `azure-container`, `mlops-gcp`, `cloud-run`, `datapower`, `ace`, `terraform` |
| `type-run` | Cuándo ejecutar | `on_success`, `manual`, `always` |
| `platform` | Plataforma cloud | `ocp`, `gcp`, `azure`, `ibm`, `gcp-artifact`, `NA` |
| `deployment-strategy` | Estrategia de despliegue | `blue-green`, `canary`, `` (vacío para estándar) |
| `resource-strategy` | Recurso para estrategia | `route`, `service` |
| `image` | Imagen Docker para jobs | URL de imagen |
| `clusters` | Lista de clusters | Array de objetos con configuración |

### Variables de Proyecto Requeridas

Configurar en **Settings > CI/CD > Variables**:

#### Variables Generales

| Variable | Tipo | Descripción |
|----------|------|-------------|
| `CONFIG_CICD` | Variable | JSON con configuración del pipeline |
| `ACCESS_TOKEN` | Variable | Token de GitLab para operaciones |
| `BANORTE_CA_CERT_BUNDLE` | File | Certificado CA (.pem) |
| `RUNNER_DOCKER` | Variable | Tag del runner Docker |
| `RUNNER_PODMAN` | Variable | Tag del runner Podman |
| `RUNNER_DEPLOY` | Variable | Tag del runner de despliegue |
| `TEC_BUILD` | Variable | Tecnología de build (ej: `mvn-quarkus`) |

#### Variables de Quay Registry

| Variable | Descripción |
|----------|-------------|
| `QUAY_ORGANIZATION` | Organización en Quay |
| `QUAY_REGISTRY` | URL del registry Quay |
| `QUAY_USER` | Usuario de Quay |
| `QUAY_PASS` | Password de Quay |

#### Variables de OpenShift

| Variable | Descripción |
|----------|-------------|
| `OPENSHIFT_TOKEN_DEV` | Token de OpenShift DEV |
| `OPENSHIFT_TOKEN_QA` | Token de OpenShift QA |
| `OPENSHIFT_TOKEN_PRD` | Token de OpenShift PRD |
| `OC_NAMESPACE` | Namespace de OpenShift |
| `OC_DEPLOY_NAME` | Nombre del despliegue |
| `OC_GROUP_APP` | Label para agrupar en topología |
| `OC_RUNTIME` | Tag para icono en topología |
| `OC_BLUE_GREEN` | Activar blue-green |
| `OC_DEPLOYMENT_TYPE` | `dc` o `deployment` |

#### Variables de Seguridad

| Variable | Descripción |
|----------|-------------|
| `APPLY_SAST_SCA` | Activar SAST/SCA (`true`/`false`) |
| `APPLY_SECRETS` | Activar detección de secretos |
| `APPLY_CONTAINER` | Activar container scanning |
| `APPLY_DAST` | Activar DAST |
| `APPLY_UNIT_TEST` | Activar unit tests |
| `APPLY_DEPLOY_ARTIFACTS` | Activar deploy de artefactos |
| `CONTAINER_SCAN` | Herramienta (`clair`, `tenable`) |
| `SAST_DISABLE` | Deshabilitar SAST |
| `SCA_DISABLE` | Deshabilitar SCA |
| `DAST_DISABLE` | Deshabilitar DAST |
| `DAST_REMOTE` | DAST remoto (`true`/`false`) |
| `APPSCAN_URL` | URL para escaneo DAST |
| `APPSCAN_MACRO` | Macro de AppScan (1, 2, 3) |
| `CHECKMARX_BASE_URL_PRD` | URL de Checkmarx |
| `CHECKMARX_USERNAME_PRD` | Usuario de Checkmarx |
| `CHECKMARX_PASSWORD_PRD` | Password de Checkmarx |

#### Variables de Plataformas Cloud

**GCP**:
- `GCP_PROJECT_ID`
- `GCP_SERVICE_ACCOUNT_KEY`
- `GCP_REGION`

**Azure**:
- `AZURE_SUBSCRIPTION_ID`
- `AZURE_TENANT_ID`
- `AZURE_CLIENT_ID`
- `AZURE_CLIENT_SECRET`

**IBM**:
- `IBM_CLOUD_API_KEY`
- `IBM_CLOUD_REGION`

---

## 📚 Ejemplos de Uso

### Ejemplo 1: Aplicación Java con Maven y Quarkus

**Configuración**:

```json
{
  "cd": [
    {
      "branch": "dev",
      "ci": "source-code",
      "build-image": "buildah",
      "environment": "development",
      "type": "helm",
      "platform": "ocp",
      "image": "quay.ocp.banorte.com/base/cicd/helm:latest",
      "clusters": [
        {
          "name": "dev-01",
          "OPENSHIFT_SERVER": "https://api.dev.ocp.banorte.com:6443",
          "OPENSHIFT_TOKEN": "$OPENSHIFT_TOKEN_DEV",
          "OC_NAMESPACE": "quarkus-app-dev"
        }
      ]
    }
  ]
}
```

**Variables adicionales**:
```bash
TEC_BUILD=mvn-quarkus
APPLY_UNIT_TEST=true
APPLY_DEPLOY_ARTIFACTS=true
APPLY_SAST_SCA=true
APPLY_CONTAINER=true
APPLY_DAST=true
```

**Pipeline generado incluirá**:
- Build con Maven
- Unit tests
- Deploy a Nexus
- SAST/SCA con Checkmarx
- Container scanning con Clair
- Build de imagen con Buildah
- Push a Quay
- Deploy con Helm a OpenShift DEV
- DAST con AppScan

---

### Ejemplo 2: Aplicación Node.js React con Blue-Green

**Configuración**:

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "source-code",
      "build-image": "buildah",
      "environment": "production",
      "type": "helm",
      "type-run": "manual",
      "platform": "ocp",
      "deployment-strategy": "blue-green",
      "resource-strategy": "route",
      "image": "quay.ocp.banorte.com/base/cicd/helm:latest",
      "clusters": [
        {
          "name": "prd-01",
          "OPENSHIFT_SERVER": "https://api.prd.ocp.banorte.com:6443",
          "OPENSHIFT_TOKEN": "$OPENSHIFT_TOKEN_PRD",
          "OC_NAMESPACE": "react-app-prd"
        }
      ]
    }
  ]
}
```

**Variables adicionales**:
```bash
TEC_BUILD=npm-react
APPLY_UNIT_TEST=true
APPLY_SAST_SCA=true
APPLY_CONTAINER=true
```

**Pipeline generado incluirá**:
- Build con npm
- Unit tests con Jest
- SAST/SCA
- Build de imagen
- Deploy Blue-Green:
  - Job: `identify-prd-01-bluegreen` (identifica blue/green actual)
  - Job: `deploy-prd-01-blue` o `deploy-prd-01-green`
  - Job: `active-prd-01-blue` o `active-prd-01-green` (manual)
  - Job: `rollback-prd-01-blue` o `rollback-prd-01-green` (manual)

---

### Ejemplo 3: Despliegue de Imagen Externa

**Configuración**:

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "external-image",
      "environment": "production",
      "type": "helm",
      "platform": "ocp",
      "image": "quay.ocp.banorte.com/base/cicd/helm:latest",
      "clusters": [
        {
          "name": "prd-01",
          "OPENSHIFT_SERVER": "https://api.prd.ocp.banorte.com:6443",
          "OPENSHIFT_TOKEN": "$OPENSHIFT_TOKEN_PRD",
          "OC_NAMESPACE": "external-app-prd",
          "EXTERNAL_IMAGE": "docker.io/nginx:latest"
        }
      ]
    }
  ]
}
```

**Pipeline generado incluirá**:
- Pull de imagen externa
- Container scanning
- Push a Quay interno
- Deploy con Helm

---

### Ejemplo 4: MLOps en GCP

**Configuración**:

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "vertex-ai",
      "build-image": "buildah",
      "environment": "production",
      "type": "mlops-gcp",
      "platform": "gcp",
      "image": "quay.ocp.banorte.com/base/cicd/gcloud:latest",
      "clusters": [
        {
          "name": "gcp-prd",
          "GCP_PROJECT_ID": "banorte-ml-prod",
          "GCP_REGION": "us-central1",
          "DAG_NAME": "ml-training-pipeline"
        }
      ]
    }
  ]
}
```

**Variables adicionales**:
```bash
TEC_BUILD=python
APPLY_UNIT_TEST=true
APPLY_SAST_SCA=true
```

**Pipeline generado incluirá**:
- Build de imagen Python
- Unit tests
- SAST/SCA
- Push a GCP Artifact Registry
- Trigger de DAG en Vertex AI

---

### Ejemplo 5: Infrastructure as Code con Terraform

**Configuración**:

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "iac",
      "environment": "production",
      "type": "terraform",
      "type-run": "manual",
      "platform": "gcp",
      "image": "quay.ocp.banorte.com/base/cicd/terraform:latest",
      "clusters": [
        {
          "name": "gcp-infra",
          "GCP_PROJECT_ID": "banorte-infra",
          "TF_VAR_environment": "production",
          "TF_STATE_BUCKET": "banorte-terraform-state"
        }
      ]
    }
  ]
}
```

**Pipeline generado incluirá**:
- Validación de Terraform
- Security scanning de IaC
- Job: `terraform-preview-gcp-infra` (terraform plan)
- Job: `terraform-apply-gcp-infra` (terraform apply, manual)
- Job: `terraform-destroy-gcp-infra` (terraform destroy, manual)

---

### Ejemplo 6: Multi-Job CD con Ansible

**Configuración**:

```json
{
  "cd": [
    {
      "branch": "main",
      "ci": "source-code",
      "environment": "production",
      "cd-mode": "multi-job",
      "cd-anchors": "pre-deploy,deploy-app,post-deploy,smoke-tests",
      "cd-execution-flow": "sequential",
      "type": "ansible",
      "platform": "ocp",
      "image": "quay.ocp.banorte.com/base/cicd/ansible:latest",
      "clusters": [
        {
          "name": "prd-01",
          "ANSIBLE_TOWER_HOST": "https://tower.banorte.com",
          "ANSIBLE_TOWER_TOKEN": "$ANSIBLE_TOKEN_PRD",
          "JOB_TEMPLATE_ID": "123"
        }
      ]
    }
  ]
}
```

**Pipeline generado incluirá**:
- Job: `pre-deploy-prd-01`
- Job: `deploy-app-prd-01` (needs: pre-deploy)
- Job: `post-deploy-prd-01` (needs: deploy-app)
- Job: `smoke-tests-prd-01` (needs: post-deploy)

---

## 📏 Estándares y Convenciones

### Stages Estándar

**IMPORTANTE**: Usar únicamente estos 4 stages en todos los pipelines:

```yaml
stages:
  - build
  - test
  - deploy
  - .post
```

### Nomenclatura de Archivos y Jobs

#### Convenciones de Nombres

| Elemento | Convención | Ejemplo |
|----------|------------|----------|
| **Stages** | `kebab-case` | `build`, `test`, `deploy` |
| **Jobs** | `kebab-case` (minúsculas) | `podman-push`, `maven-build` |
| **Archivos YAML** | `kebab-case.yml` | `maven-package.yml`, `helm-deploy.yml` |
| **Variables** | `SNAKE_CASE_MAYUS` | `OPENSHIFT_TOKEN_PRD`, `QUAY_REGISTRY` |
| **Anchors** | `.PascalCase` | `.BuildMaven`, `.DeployHelm` |

#### Taxonomía de Jobs

Los nombres de jobs deben seguir el patrón: **`programa-operación-ambiente`** o **`programa-acción`**

**Ejemplos**:
- `podman-push`
- `oc-login`
- `oc-login-azure`
- `maven-build`
- `sast-checkmarx-mr`
- `dast-appscan-scheduler`
- `unit-test-button`
- `deploy-dev-cluster-01`
- `rollback-prd-cluster-01`

### Estructura de Jobs

#### Job Estándar

```yaml
job-kebab-case:
  extends: .AnchorJobPascalCase
  stage: build
  image: quay.ocp.banorte.com/base/cicd/alpine:latest
  tags:
    - $RUNNER_DOCKER
  variables:
    TOKEN: $MAYUSCULA_TOKEN_PROJECT
  needs:
    - job: prepare
      optional: true
      artifacts: true
  rules:
    - if: $CI_COMMIT_BRANCH != "main" && $CI_COMMIT_BRANCH != "qa" && $CI_PIPELINE_SOURCE != 'merge_request_event'
      allow_failure: true
  script:
    - echo "Ejecutando job"
```

#### Uso de Anchors

Los **anchors** son jobs reutilizables que NO deben incluir `rules` para permitir flexibilidad:

**Definición del Anchor** (en `application/anchors/mvn/maven-package.yml`):
```yaml
.build-mvn-quarkus:
  stage: build
  image: quay.ocp.banorte.com/base/cicd/maven:3.8-jdk17
  tags:
    - $RUNNER_DOCKER
  script:
    - mvn clean package -DskipTests
  artifacts:
    paths:
      - target/*.jar
    expire_in: 1 week
  # NO incluir rules aquí
```

**Uso del Anchor** (en el proyecto):
```yaml
build:
  extends: .build-mvn-quarkus
  rules:
    - !reference [.rules-standard, rules]
```

#### Uso de `needs`

**SIEMPRE** usar `needs` para:
- Mejorar la visibilidad del pipeline
- Compartir artefactos entre jobs
- Optimizar el tiempo de ejecución

```yaml
deploy-dev:
  needs:
    - job: prepare
      artifacts: true
      optional: false
    - job: build-image
      artifacts: true
      optional: true
    - job: check-vulnerabilities
      artifacts: false
      optional: true
```

#### Reglas Reutilizables

Las reglas pueden administrarse de forma genérica usando `!reference`:

```yaml
# Definición en general/gitlab/default-rules.yml
.rules-standard:
  rules:
    - if: ($CI_PIPELINE_SOURCE == "web" && $CI_COMMIT_BRANCH == "dev") || $CI_FORCE != null
    - if: $CI_PIPELINE_SOURCE != "web" && $CI_COMMIT_BRANCH == "dev"

# Uso en jobs
deploy-dev:
  rules:
    - !reference [.rules-standard, rules]
```

### Mejores Prácticas

#### ✅ Hacer

- ✅ Usar imágenes **Alpine** o **UBI8/9** para jobs
- ✅ Usar `needs` para optimizar pipelines
- ✅ Definir `rules` en el job que extiende el anchor, no en el anchor
- ✅ Usar artefactos para pasar datos entre jobs
- ✅ Generar releases con [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
- ✅ Usar variables de entorno para configuración
- ✅ Documentar jobs complejos con comentarios

#### ❌ Evitar

- ❌ Jobs con `delayed` (jobs de tiempo)
- ❌ Hardcodear valores (usar variables)
- ❌ Pipelines sin `needs` (ejecución secuencial innecesaria)
- ❌ Anchors con `rules` (limita reutilización)
- ❌ Nombres de archivos con espacios o guiones bajos

### Convenciones de Código

#### Resumen de Nomenclaturas

```json
{
  "camelCase": "variables en JavaScript/TypeScript",
  "PascalCase": "Anchors de GitLab CI",
  "snake_case": "nombres de archivos YAML",
  "SNAKE_CASE_MAYUS": "variables de entorno",
  "kebab-case": "stages, jobs, nombres de archivos"
}
```

**¿Por qué PascalCase para Anchors?**

Es más natural para las personas nombrar los stages con inicial en mayúscula, y los anchors se leen mejor con esta convención.

---

## 🌿 GitFlow y Estrategia de Ramas

### Ramas Principales

| Rama | Propósito | Ambiente |
|------|-----------|----------|
| `main` | Producción / Master | PRD |
| `qa` | Quality Assurance | QA |
| `dev` | Desarrollo | DEV |
| `feature/*` | Features / Issues | DEV (temporal) |
| `hotfix/*` | Correcciones urgentes | PRD (No aplica por ahora) |

### Modelos de GitFlow

#### GitFlow v1 (3 Ambientes: DEV → QA → PRD)

```mermaid
gitGraph
   commit
   branch qa
   branch dev
   commit
   branch ev01-issue-sprint-1
   commit
   checkout dev
   merge ev01-issue-sprint-1
   commit id:"v1.0.0-snapshot" tag:"snapshot"
   
   branch ev01-issue-sprint-2
   commit
   checkout dev
   merge ev01-issue-sprint-2
   commit id:"v1.0.1-snapshot" tag:"snapshot"
   
   checkout qa
   merge dev
   commit id:"v1.0.1-staging" tag:"staging"
   
   checkout main
   merge qa
   commit id:"v1.0.1-release" tag:"latest"
```

**Flujo**:
1. Desarrollo en `feature/*` → merge a `dev`
2. Tag `snapshot` en `dev`
3. Merge `dev` → `qa`
4. Tag `staging` en `qa`
5. Merge `qa` → `main`
6. Tag `release` y `latest` en `main`

---

#### GitFlow v2 (5 Ambientes: DEV → INT → PREPROD → PRD)

```mermaid
gitGraph
   commit
   branch preprod
   branch int
   branch dev
   commit
   branch ev01-issue-sprint-1
   commit
   checkout dev
   merge ev01-issue-sprint-1
   commit id:"v1.0.0-snapshot" tag:"snapshot"
   
   branch ev01-issue-sprint-2
   commit
   checkout dev
   merge ev01-issue-sprint-2
   commit id:"v1.0.1-snapshot" tag:"snapshot"
   
   checkout int
   merge dev
   commit id:"v1.0.1-staging" tag:"staging"
   
   checkout preprod
   merge int
   commit id:"v1.0.1-release" tag:"latest"
   
   checkout main
   merge preprod
```

**Flujo**:
1. Desarrollo en `feature/*` → merge a `dev`
2. Tag `snapshot` en `dev`
3. Merge `dev` → `int` (Integración)
4. Tag `staging` en `int`
5. Merge `int` → `preprod` (Pre-producción)
6. Tag `release` en `preprod`
7. Merge `preprod` → `main` (Producción)

---

### Estrategias de Ambientes

#### Estándar Simple (3 Ambientes)

```
DEV → QA → PRD
```

**Uso**: Aplicaciones no críticas, proyectos pequeños

---

#### Estándar Crítico (5 Ambientes)

```
DEV → QA → INT → PREPROD → PRD
```

**Uso**: Aplicaciones críticas, sistemas bancarios

**Ambientes**:
- **DEV**: Desarrollo continuo
- **QA**: Pruebas funcionales
- **INT**: Integración con otros sistemas
- **PREPROD**: Réplica de producción para pruebas finales
- **PRD**: Producción

---

### Reglas de Pipeline por Rama

#### Reglas para DEV

```yaml
rules:
  - if: ($CI_PIPELINE_SOURCE == "web" || $CI_PIPELINE_SOURCE == "push") && $CI_COMMIT_BRANCH != "qa" && $CI_COMMIT_BRANCH != "main"
```

#### Reglas para QA

```yaml
rules:
  - if: $CI_PIPELINE_SOURCE != "web" && $CI_COMMIT_BRANCH == "qa"
```

#### Reglas para PRD

```yaml
rules:
  - if: $CI_PIPELINE_SOURCE != "web" && $CI_COMMIT_BRANCH == "main"
```

#### Reglas para Merge Requests

```yaml
rules:
  - if: '$CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_SOURCE_BRANCH_NAME == "dev" && $CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "qa"'
    when: always
```

---

### Triggers de Pipeline

| Trigger | Descripción | Variable |
|---------|-------------|----------|
| `push` | Cuando se hace push o se crea un tag | `$CI_PIPELINE_SOURCE == "push"` |
| `web` | Cuando se da click al botón "Run pipeline" | `$CI_PIPELINE_SOURCE == "web"` |
| `merge_request_event` | Cuando se abre/actualiza un MR | `$CI_PIPELINE_SOURCE == "merge_request_event"` |
| `schedule` | Pipeline programado | `$CI_PIPELINE_SOURCE == "schedule"` |
| `api` | Disparado por API | `$CI_PIPELINE_SOURCE == "api"` |

**Nota**: Cuando se genera un tag, la variable `$CI_COMMIT_BRANCH` es `null`, pero se puede validar con `$CI_COMMIT_TAG`.

---

### Flujo de Pruebas (TEST FLOW)

Antes de aprobar cambios en templates-ci, realizar las siguientes pruebas:

#### Escenarios de Ramas

- ✅ Sin ramas, sin tags (solo `main`)
- ✅ Con ramas alternas (`dev`, `qa`, `main`)
- ✅ Con rama desde issue (`feature/123-nueva-funcionalidad`)
- ✅ Con despliegue al generar 1 tag
- ✅ Con despliegue al generar 2 tags consecutivos

#### Escenarios de Merge Request

**Desde Issue/Feature**:
- ✅ `issue` → `dev`
- ✅ `issue` → `qa`
- ✅ `issue` → `main`

**Desde Dev**:
- ✅ `dev` → `qa`
- ✅ `dev` → `issue` (rollback)
- ✅ `dev` → `main` (hotfix)

**Desde QA**:
- ✅ `qa` → `main`
- ✅ `qa` → `dev` (rollback)
- ✅ `qa` → `issue` (rollback)

---

## 📊 Tabla de Variables de Configuración

### Variables Generales

| Variable | Tipo | Descripción | Ejemplo |
|----------|------|-------------|----------|
| `CONFIG_CICD` | Variable | Configuración JSON del pipeline | Ver sección de configuración |
| `ACCESS_TOKEN` | Variable (Protected) | Token de GitLab para operaciones | `glpat-xxxxxxxxxxxx` |
| `BANORTE_CA_CERT_BUNDLE` | File | Certificado CA en formato PEM | `banorte-ca.pem` |
| `RUNNER_DOCKER` | Variable | Tag del runner Docker | `docker-runner` |
| `RUNNER_PODMAN` | Variable | Tag del runner Podman | `podman-runner` |
| `RUNNER_DEPLOY` | Variable | Tag del runner de despliegue | `deploy-runner` |
| `RUNNER_IBM` | Variable | Tag del runner IBM Cloud | `ibm-runner` |
| `CI_FORCE` | Variable | Forzar ejecución de pipeline | `true` (cualquier valor) |
| `CI_FEATURE_AUTOMATE` | Variable | Auto-actualizar features | `true` (cualquier valor) |
| `CI_ONLY` | Variable | Solo CI, sin CD | `true`/`false` |

### Variables de Tecnología

| Variable | Descripción | Valores Posibles |
|----------|-------------|------------------|
| `TEC_BUILD` | Tecnología de build | `mvn-quarkus`, `mvn-java`, `mvn-spring-nt`, `npm`, `npm-react`, `npm-angular`, `npm-vue`, `npm-express`, `nuget-dotnet`, `gradle-java`, `python`, `flutter`, `nginx`, `ace`, `docker` |
| `BUILD_IMAGE_VERSION` | Versión de imagen base | `17` (Java), `18` (Node), etc. |
| `DOCKER_PATH` | Path del Dockerfile | `./Dockerfile`, `./docker/Dockerfile` |

### Variables de Quay Registry

| Variable | Tipo | Descripción | Ejemplo |
|----------|------|-------------|----------|
| `QUAY_ORGANIZATION` | Variable | Organización en Quay | `banorte` |
| `QUAY_REGISTRY` | Variable | URL del registry | `quay.ocp.banorte.com` |
| `QUAY_USER` | Variable | Usuario de Quay | `robot-account` |
| `QUAY_PASS` | Variable (Masked) | Password de Quay | `xxxxxxxxxx` |

### Variables de OpenShift

| Variable | Tipo | Descripción | Ejemplo |
|----------|------|-------------|----------|
| `OPENSHIFT_TOKEN_DEV` | Variable (Masked) | Token de OCP DEV | `sha256~xxxxxxxxxx` |
| `OPENSHIFT_TOKEN_QA` | Variable (Masked) | Token de OCP QA | `sha256~xxxxxxxxxx` |
| `OPENSHIFT_TOKEN_PRD` | Variable (Masked) | Token de OCP PRD | `sha256~xxxxxxxxxx` |
| `OPENSHIFT_SERVER` | Variable | URL del API de OCP | `https://api.dev.ocp.banorte.com:6443` |
| `OPENSHIFT_DOMAIN` | Variable | Dominio de apps | `apps.dev.ocp.banorte.com` |
| `OC_NAMESPACE` | Variable | Namespace/Proyecto | `mi-aplicacion-dev` |
| `OC_DEPLOY_NAME` | Variable | Nombre del deployment | `$CI_PROJECT_NAME` (default) |
| `OC_GROUP_APP` | Variable | Label para agrupar | `banking-apps` |
| `OC_RUNTIME` | Variable | Runtime para icono | `quarkus`, `nodejs`, `dotnet` |
| `OC_BLUE_GREEN` | Variable | Activar blue-green | `true` (cualquier valor) |
| `OC_DEPLOYMENT_TYPE` | Variable | Tipo de deployment | `dc`, `deployment` |
| `CLUSTERS_DEV` | Variable | Clusters de DEV | `DEV_01,DEV_02` |
| `CLUSTERS_QA` | Variable | Clusters de QA | `QA_01,QA_02` |
| `CLUSTERS_PRD` | Variable | Clusters de PRD | `PRD_01,PRD_02` |
| `YAML_DIRECTORY` | Variable | Directorio de YAMLs | `./k8s`, `./manifests` |

### Variables de Seguridad

| Variable | Tipo | Descripción | Valores |
|----------|------|-------------|----------|
| `APPLY_SAST_SCA` | Variable | Activar SAST/SCA | `true`/`false` |
| `APPLY_SECRETS` | Variable | Detectar secretos | `true`/`false` |
| `APPLY_CONTAINER` | Variable | Container scanning | `true`/`false` |
| `APPLY_DAST` | Variable | DAST scanning | `true`/`false` |
| `APPLY_UNIT_TEST` | Variable | Unit tests | `true`/`false` |
| `APPLY_DEPLOY_ARTIFACTS` | Variable | Deploy a Nexus/npm | `true`/`false` |
| `CONTAINER_SCAN` | Variable | Herramienta de scan | `clair`, `tenable` |
| `SAST_DISABLE` | Variable | Deshabilitar SAST | `true`/`false` |
| `SCA_DISABLE` | Variable | Deshabilitar SCA | `true`/`false` |
| `DAST_DISABLE` | Variable | Deshabilitar DAST | `true`/`false` |
| `DAST_REMOTE` | Variable | DAST remoto | `true`/`false` |
| `DISABLE_CHECK_VULNERABILITIES` | Variable | Deshabilitar validación | Token de acceso |

### Variables de Checkmarx

| Variable | Tipo | Descripción |
|----------|------|-------------|
| `CHECKMARX_BASE_URL_PRD` | Variable | URL de Checkmarx |
| `CHECKMARX_USERNAME_PRD` | Variable | Usuario de Checkmarx |
| `CHECKMARX_PASSWORD_PRD` | Variable (Masked) | Password de Checkmarx |

### Variables de AppScan

| Variable | Tipo | Descripción | Valores |
|----------|------|-------------|----------|
| `APPSCAN_URL` | Variable | URL para escaneo | `https://app.example.com` |
| `APPSCAN_MACRO` | Variable | Tipo de macro | `1` (Normal), `2` (Login), `3` (Manual Explorer) |

### Variables de Plataformas Cloud

#### Google Cloud Platform (GCP)

| Variable | Descripción |
|----------|-------------|
| `GCP_PROJECT_ID` | ID del proyecto GCP |
| `GCP_SERVICE_ACCOUNT_KEY` | Service Account Key (JSON) |
| `GCP_REGION` | Región de GCP |
| `DAG_NAME` | Nombre del DAG (Airflow/Composer) |
| `STORAGE_DIR_LOCAL` | Directorio local para Cloud Storage |
| `STORAGE_BUCKET` | Bucket de Cloud Storage |

#### Microsoft Azure

| Variable | Descripción |
|----------|-------------|
| `AZURE_SUBSCRIPTION_ID` | ID de suscripción |
| `AZURE_TENANT_ID` | Tenant ID |
| `AZURE_CLIENT_ID` | Client ID (Service Principal) |
| `AZURE_CLIENT_SECRET` | Client Secret |
| `AZURE_RESOURCE_GROUP` | Resource Group |
| `AZURE_FUNCTION_APP_NAME` | Nombre de Function App |

#### IBM Cloud

| Variable | Descripción |
|----------|-------------|
| `IBM_CLOUD_API_KEY` | API Key de IBM Cloud |
| `IBM_CLOUD_REGION` | Región de IBM Cloud |
| `ANSIBLE_TOWER_HOST` | URL de Ansible Tower |
| `ANSIBLE_TOWER_TOKEN` | Token de Ansible Tower |
| `JOB_TEMPLATE_ID` | ID del Job Template |

### Variables de Runtime (Generadas Automáticamente)

| Variable | Descripción | Generada por |
|----------|-------------|---------------|
| `LAST_VERSION` | Última versión del tag | Job `prepare` |
| `PREV_VERSION` | Versión anterior | Job `prepare` |
| `CI_DEPLOY_NAME` | Nombre del deployment | Job `prepare` |
| `CI_REGISTRY_IMAG_QUAY` | Imagen completa en Quay | Job `push-image` |
| `DEPLOY_ACTUAL` | Deployment actual (blue/green) | Job `identify-bluegreen` |
| `DEPLOY_PREV` | Deployment anterior (blue/green) | Job `identify-bluegreen` |
| `IMAGE_BLUE` | Imagen blue | Job `identify-bluegreen` |
| `IMAGE_GREEN` | Imagen green | Job `identify-bluegreen` |

**Nota**: Las variables a nivel de proyecto tienen prioridad sobre las de grupo, y estas sobre las de instancia.

---

## 🛠️ Herramientas y Utilidades

### GitLab API

#### Obtener Última Versión de Tag

```bash
VERSION=$(curl -Ss --request GET \
  --header "PRIVATE-TOKEN: $ACCESS_TOKEN" \
  "$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/tags" | \
  jq -r '.[0] | .name')

test -z "$VERSION" && echo "No version tag found" && exit 1
```

#### Ver Estado del Pipeline

```bash
curl --header "PRIVATE-TOKEN: $ACCESS_TOKEN" \
  "$CI_API_V4_URL/projects/$CI_PROJECT_ID/pipelines"
```

#### Eliminar Pipeline

```bash
curl --request DELETE \
  --header "PRIVATE-TOKEN: $ACCESS_TOKEN" \
  "$CI_API_V4_URL/projects/$CI_PROJECT_ID/pipelines/$PIPELINE_ID"
```

### Tips de Bash

#### Manejo de Errores

```bash
# Ejecutar comando alternativo si falla
oc apply -f Deployment.yml 2> /dev/null || \
  echo "Ocurrió un error, aplicando alternativa" && \
  oc apply -f alternativa.yml

# Mensaje personalizado en error
oc apply -f Deployment.yml 2>&1 /dev/null || \
  echo "Configurar mensaje personalizado"

# Suprimir salida de error
oc apply -f x.yml 2> /dev/null || \
  echo "No se pudo ejecutar el new app"

# Redirigir error a salida estándar
oc apply -f x.yml 2>&1 || \
  echo "Texto adicional a la salida"
```

#### Validaciones Comunes

```bash
# Verificar si variable existe o está definida
if [ -z ${EXISTE_VALOR} ]; then
    echo "Variable no definida"
else
    echo "Variable definida: $EXISTE_VALOR"
fi

# Verificar si string contiene texto
if [[ $string == *"My long"* ]]; then
  echo "String contiene el texto"
fi

# Flags útiles
# -n STRING: la longitud de STRING es diferente de cero
# -z STRING: la longitud de STRING es cero
```

### Consejos de GitLab CI

#### Agregar Emojis a Logs

```yaml
script:
  - echo "✅ Build exitoso"
  - echo "❌ Error en deployment"
  - echo "⚠️ Advertencia de seguridad"
  - echo "🚀 Desplegando a producción"
```

Referencia: [Unicode Emoji Blocks](https://en.wikipedia.org/wiki/Emoji#Unicode_blocks)

#### Usar Artefactos para Pasar Datos

```yaml
generate-config:
  script:
    - echo "VERSION=1.2.3" > build.env
  artifacts:
    reports:
      dotenv: build.env

use-config:
  needs:
    - job: generate-config
      artifacts: true
  script:
    - echo "Usando versión $VERSION"
```

#### Regla para Merge Requests

```yaml
rules:
  - if: '$CI_MERGE_REQUEST_TARGET_BRANCH_NAME == "main"'
    when: always
```

### Pipelines Avanzados

#### Child Pipeline

Pipeline ejecutado a partir de un archivo CI dentro del mismo proyecto:

```yaml
trigger-child:
  stage: deploy
  trigger:
    include:
      - local: path/to/child-pipeline.yml
```

#### Multi-Project Pipeline

Ejecución de pipeline en otro proyecto:

```yaml
trigger-other-project:
  stage: deploy
  trigger:
    project: $CI_PROJECT_NAMESPACE/otro-proyecto
    branch: main
```

#### Pipeline Dinámico desde Artefacto

```yaml
generate-pipeline:
  stage: build
  script:
    - python scripts/cicd.py
  artifacts:
    paths:
      - ci-cd-pipeline.yml

trigger-dynamic:
  stage: deploy
  trigger:
    include:
      - artifact: ci-cd-pipeline.yml
        job: generate-pipeline
```

#### Trigger desde API

```yaml
trigger-api:
  stage: deploy
  script:
    - |
      curl --request POST \
        --form "token=$CI_JOB_TOKEN" \
        --form ref=main \
        "$CI_API_V4_URL/projects/9/trigger/pipeline"
```

**Nota**: Se pierde la referencia visual en GitLab.

#### Parallel Matrix

¿Cuándo usar `parallel: matrix`?

- Los jobs hacen lo mismo (mismo script, before_script, after_script)
- Solo cambian valores de variables
- Se ejecutan en plataformas diferentes
- Generar diferentes environments

```yaml
test:
  parallel:
    matrix:
      - PLATFORM: [linux, macos, windows]
        NODE_VERSION: [14, 16, 18]
  script:
    - npm test
```

Referencias:
- [GitLab Parallel Matrix](https://about.gitlab.com/blog/2021/06/21/how-to-become-more-productive-with-gitlab-ci/)
- [Artifact Dependencies](https://forum.gitlab.com/t/ci-specifying-artifact-dependencies-when-using-parallel-matrix/45026/4)

### Recursos de Límites en OpenShift

```bash
oc set resources ${OC_DEPLOYMENT_TYPE}/$OC_DEPLOY_NAME \
  --limits=cpu=100m,memory=500Mi \
  --requests=cpu=50m,memory=50Mi
```

---

## 🧰 Herramientas de Desarrollo

### Extensiones de Visual Studio Code

Extensiones recomendadas para trabajar con templates-ci:

| Extensión | Propósito |
|-----------|----------|
| **GitLab Workflow** | Integración con GitLab (MR, pipelines, issues) |
| **YAML** | Validación y autocompletado de YAML |
| **Tabnine AI Autocomplete** | Autocompletado inteligente |
| **shell-format** | Formateo de scripts bash |
| **Path Intellisense** | Autocompletado de rutas |
| **Material Theme** | Tema visual |
| **Material Theme Icons** | Iconos de archivos |
| **Indent Rainbow** | Visualización de indentación |
| **Error Lens** | Errores inline |
| **Markdown Preview Mermaid** | Preview de diagramas Mermaid |
| **Spanish/English Code Spell Checker** | Corrector ortográfico |

### Configuración de Schema para GitLab CI

Agregar validación de schema en VS Code:

**Settings.json**:
```json
{
  "yaml.schemas": {
    "https://gitlab.com/gitlab-org/gitlab/-/raw/master/app/assets/javascripts/editor/schema/ci.json": ".gitlab-ci.yml"
  }
}
```

Referencia: [GitLab VS Code Extension Issue](https://gitlab.com/gitlab-org/gitlab-vscode-extension/-/issues/382)

### Archivo de Pruebas: `bash.sh`

El proyecto incluye `bash.sh` para validar scripts antes de subirlos a GitLab:

```bash
# Copiar el contenido de script, before_script, after_script
# Ejecutar localmente para validar
bash bash.sh
```

---

## 📚 Referencias y Documentación

### GitLab CI/CD

- [GitLab CI/CD Documentation](https://docs.gitlab.com/ee/ci/)
- [Job Control](https://docs.gitlab.com/ee/ci/jobs/job_control.html)
- [Downstream Pipelines](https://docs.gitlab.com/ee/ci/pipelines/downstream_pipelines.html)
- [Parent-Child Pipelines](https://about.gitlab.com/blog/2020/04/24/parent-child-pipelines/)
- [Load Performance Testing](https://docs.gitlab.com/ee/ci/testing/load_performance_testing.html)
- [GitLab Markdown](https://docs.gitlab.com/ee/user/markdown.html)

### Versionado

- [Semantic Versioning](https://semver.org/spec/v2.0.0.html)

### Git

#### Comandos Útiles

```bash
# Hacer merge desde otra rama
git checkout dev
git merge main          # Traer versión productiva
git merge qa            # Traer versión de QA
git merge 4c6a26f8      # Merge de commit específico
```

---

## 🔗 Relación con Compliance Framework

### Apigee Shared Flows

Para proyectos de Apigee con GCP:

```yaml
include:
  - project: 'devsecops/templates-ci'
    file: '/externos/apigee_shareflows.yml'
```

---

## 📞 Soporte

Para dudas o soporte sobre templates-ci:

1. Revisar esta documentación
2. Consultar los ejemplos en la sección de uso
3. Contactar al equipo de DevSecOps
4. Crear un issue en el proyecto
