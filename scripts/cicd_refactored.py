#!/usr/bin/env python3
"""
CI/CD Pipeline Generator - Refactored Architecture

Arquitectura modular basada en plugins para soportar múltiples tecnologías
y plataformas sin modificar el código principal.

Buenas Prácticas Implementadas:
1. Separación de responsabilidades (SRP)
2. Inyección de dependencias
3. Configuración externa (no hardcoded)
4. Plugin pattern para extensibilidad
5. Validación de configuración
6. Logging y trazabilidad
"""

import json
import os
import sys
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum
from pathlib import Path

# ============================================================================
# CONFIGURACIÓN Y LOGGING
# ============================================================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class Stage(Enum):
    """Etapas estándar del pipeline"""
    BUILD = "build"
    TEST = "test"
    DEPLOY = "deploy"


# ============================================================================
# MODELOS DE DATOS
# ============================================================================

@dataclass
class ClusterConfig:
    """Configuración de un cluster de despliegue"""
    name: str
    environment: str
    variables: Dict[str, str] = field(default_factory=dict)
    
    def validate(self) -> bool:
        """Valida que el cluster tenga configuración mínima requerida"""
        if not self.name or not self.environment:
            logger.error(f"Cluster inválido: {self}")
            return False
        return True


@dataclass
class TechnologyConfig:
    """Configuración de una tecnología (Maven, NPM, etc.)"""
    name: str
    build_image: str
    supports_unit_test: bool = True
    supports_artifacts: bool = True
    
    def validate(self) -> bool:
        if not self.name or not self.build_image:
            logger.error(f"Tecnología inválida: {self}")
            return False
        return True


@dataclass
class PlatformConfig:
    """Configuración de una plataforma (OCP, GCP, Azure, etc.)"""
    name: str
    login_anchor: str
    post_deploy_anchor: Optional[str] = None
    runner_tag: str = "$RUNNER_DOCKER"
    
    def validate(self) -> bool:
        if not self.name or not self.login_anchor:
            logger.error(f"Plataforma inválida: {self}")
            return False
        return True


@dataclass
class DeploymentConfig:
    """Configuración de despliegue"""
    type: str  # helm, ansible, azure-function, etc.
    platform: str
    strategy: Optional[str] = None  # blue-green, canary
    resource_strategy: str = "route"
    clusters: List[ClusterConfig] = field(default_factory=list)
    
    def validate(self) -> bool:
        if not self.type or not self.platform:
            logger.error(f"Despliegue inválido: {self}")
            return False
        return all(c.validate() for c in self.clusters)


@dataclass
class PipelineEnvironment:
    """Configuración de un ambiente del pipeline"""
    branch: str
    ci_type: str  # source-code, external-image, config-files, etc.
    technology: Optional[TechnologyConfig] = None
    deployment: Optional[DeploymentConfig] = None
    apply_unit_test: bool = False
    apply_deploy_artifacts: bool = False
    apply_dast: bool = False
    apply_sast_sca: bool = False
    apply_secrets: bool = False
    apply_container: bool = False
    
    def validate(self) -> bool:
        if not self.branch or not self.ci_type:
            logger.error(f"Ambiente inválido: {self}")
            return False
        if self.technology and not self.technology.validate():
            return False
        if self.deployment and not self.deployment.validate():
            return False
        return True


# ============================================================================
# INTERFACES (PLUGINS)
# ============================================================================

class IncludeProvider(ABC):
    """Interface para proveedores de includes YAML"""
    
    @abstractmethod
    def get_includes(self, config: Any) -> str:
        """Retorna los includes YAML necesarios"""
        pass


class JobGenerator(ABC):
    """Interface para generadores de jobs"""
    
    @abstractmethod
    def generate(self, config: Any) -> str:
        """Genera los jobs YAML"""
        pass


class SecurityScanningProvider(IncludeProvider):
    """Proveedor de includes para escaneos de seguridad"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
    
    def get_includes(self, env_config: PipelineEnvironment) -> str:
        includes = ""
        
        if env_config.apply_sast_sca:
            includes += self._add_sast_sca_includes()
        else:
            includes += self._add_no_sast_sca_includes()
        
        if env_config.apply_secrets:
            includes += self._add_secrets_includes()
        
        if env_config.apply_container:
            includes += self._add_container_includes()
        
        if not env_config.apply_container and not env_config.apply_dast:
            includes += self._add_no_dast_container_includes()
        
        return includes
    
    def _add_sast_sca_includes(self) -> str:
        return """
  - project: devsecops/templates-ci
    file: /security/checkmarx/checkmarx.yml
  - project: devsecops/templates-ci
    file: /security/checkmarx/checkmarx-anchor.yml
"""
    
    def _add_no_sast_sca_includes(self) -> str:
        return """
  - project: devsecops/templates-ci
    file: /security/no-scanning-sast-sca.yml
"""
    
    def _add_secrets_includes(self) -> str:
        return """
  - project: devsecops/templates-ci
    file: /security/secrets/detect-secrets.yml
"""
    
    def _add_container_includes(self) -> str:
        scanner = self.config.get('CONTAINER_SCAN', 'clair')
        if scanner == 'clair':
            return """
  - project: devsecops/templates-ci
    file: /security/clair/clair.yml
"""
        else:
            return """
  - project: devsecops/templates-ci
    file: /security/tenable/tenable.yml
"""
    
    def _add_no_dast_container_includes(self) -> str:
        return """
  - project: devsecops/templates-ci
    file: /security/no-scanning-dast-container.yml
"""


class TechnologyIncludeProvider(IncludeProvider):
    """Proveedor de includes para tecnologías específicas"""
    
    # Mapeo de tecnologías a sus anchors
    TECHNOLOGY_ANCHORS = {
        "mvn-quarkus": [
            "/application/anchors/mvn/maven-package.yml",
            "/application/anchors/mvn/maven-test.yml",
            "/application/anchors/mvn/maven-deploy.yml"
        ],
        "mvn-java": [
            "/application/anchors/mvn/maven-package.yml",
            "/application/anchors/mvn/maven-test.yml",
            "/application/anchors/mvn/maven-deploy.yml"
        ],
        "npm": [
            "/application/anchors/npm/npm-package.yml",
            "/application/anchors/npm/npm-test.yml",
            "/application/anchors/npm/npm-deploy.yml"
        ],
        "npm-react": [
            "/application/anchors/npm/npm-package.yml",
            "/application/anchors/npm/npm-test.yml",
            "/application/anchors/npm/npm-deploy.yml"
        ],
        "nuget-dotnet": [
            "/application/anchors/nuget/nuget-package.yml",
            "/application/anchors/nuget/nuget-test.yml",
            "/application/anchors/nuget/nuget-deploy.yml"
        ],
        "gradle-java": [
            "/application/anchors/gradle/gradle-package.yml",
            "/application/anchors/gradle/gradle-test.yml",
            "/application/anchors/gradle/gradle-deploy.yml"
        ],
        "python": [
            "/application/anchors/python/python_anchor.yml"
        ],
        "docker": [
            "/application/anchors/docker_anchor.yml"
        ],
        "nginx": [
            "/application/anchors/nginx_anchor.yml"
        ],
    }
    
    def get_includes(self, technology_name: str) -> str:
        """Retorna los includes para una tecnología"""
        anchors = self.TECHNOLOGY_ANCHORS.get(technology_name, [])
        if not anchors:
            logger.warning(f"Tecnología no encontrada: {technology_name}")
            return ""
        
        includes = ""
        for anchor in anchors:
            includes += f"  - project: devsecops/templates-ci\n    file: {anchor}\n"
        return includes


class DeploymentIncludeProvider(IncludeProvider):
    """Proveedor de includes para tipos de despliegue"""
    
    DEPLOYMENT_ANCHORS = {
        "helm": [
            "/application/anchors/helm/helm-deploy.yml",
            "/application/anchors/helm/helm-rollback.yml",
            "/application/anchors/helm/helm-rollout.yml",
            "/application/anchors/helm/helm-uninstall.yml"
        ],
        "ansible": [
            "/application/anchors/ansible/job-template-launch.yml"
        ],
        "azure-function": [
            "/cloud/azure/azure-anchors.yml"
        ],
        "newapp": [
            "/general/quay/master.yml",
            "/general/openshift/master.yml"
        ],
        "mlops-gcp": [
            "/cloud/gcp/mlops/upload-gcp.yml"
        ],
        "cloud-run": [
            "/cloud/gcp/compute/cloud-run.yml"
        ],
        "cloud-function": [
            "/cloud/gcp/compute/cloud-function.yml"
        ],
        "terraform": [
            "/cloud/terraform/terraform.yml"
        ],
    }
    
    def get_includes(self, deployment_type: str) -> str:
        """Retorna los includes para un tipo de despliegue"""
        anchors = self.DEPLOYMENT_ANCHORS.get(deployment_type, [])
        if not anchors:
            logger.warning(f"Tipo de despliegue no encontrado: {deployment_type}")
            return ""
        
        includes = ""
        for anchor in anchors:
            includes += f"  - project: devsecops/templates-ci\n    file: {anchor}\n"
        return includes


class PlatformIncludeProvider(IncludeProvider):
    """Proveedor de includes para plataformas"""
    
    PLATFORM_ANCHORS = {
        "ocp": [
            "/general/openshift/login.yml",
            "/general/openshift/anchors/oc-identify-bg.yml",
            "/general/openshift/anchors/oc-get-route-din.yml"
        ],
        "gcp": [
            "/cloud/gcp/gcp-login.yml"
        ],
        "ibm": [
            "/cloud/ibm/ibm-login.yml",
            "/cloud/ibm/ibm-get-ingress.yml"
        ],
        "azure": [
            "/cloud/azure/azure-login.yml"
        ],
    }
    
    def get_includes(self, platform_name: str) -> str:
        """Retorna los includes para una plataforma"""
        anchors = self.PLATFORM_ANCHORS.get(platform_name, [])
        if not anchors:
            logger.warning(f"Plataforma no encontrada: {platform_name}")
            return ""
        
        includes = ""
        for anchor in anchors:
            includes += f"  - project: devsecops/templates-ci\n    file: {anchor}\n"
        return includes


# ============================================================================
# GENERADORES DE JOBS
# ============================================================================

class CIJobGenerator(JobGenerator):
    """Generador de jobs para la etapa CI"""
    
    def __init__(self, security_provider: SecurityScanningProvider,
                 tech_provider: TechnologyIncludeProvider):
        self.security_provider = security_provider
        self.tech_provider = tech_provider
    
    def generate(self, env_config: PipelineEnvironment) -> str:
        """Genera los jobs de CI"""
        if not env_config.technology:
            return ""
        
        jobs = ""
        tech_name = env_config.technology.name
        
        # Job de Build
        jobs += f"""
build:
  extends: .build-{tech_name}
  rules:
    - !reference [.rules-standard, rules]
"""
        
        # Job de Unit Test (opcional)
        if env_config.apply_unit_test:
            jobs += f"""

unit-test:
  extends: .unit-test-{tech_name}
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
"""
        
        # Job de Deploy Artifacts (opcional)
        if env_config.apply_deploy_artifacts:
            jobs += f"""

deploy-artifacts:
  extends: .deploy-{tech_name}
  rules:
    - !reference [.rules-standard, rules]
"""
        
        return jobs


class CDJobGenerator(JobGenerator):
    """Generador de jobs para la etapa CD"""
    
    def generate(self, deployment_config: DeploymentConfig,
                 platform_config: PlatformConfig) -> str:
        """Genera los jobs de CD"""
        jobs = ""
        
        for cluster in deployment_config.clusters:
            jobs += self._generate_deploy_job(
                cluster, deployment_config, platform_config
            )
        
        return jobs
    
    def _generate_deploy_job(self, cluster: ClusterConfig,
                            deployment_config: DeploymentConfig,
                            platform_config: PlatformConfig) -> str:
        """Genera un job de despliegue para un cluster"""
        
        env_vars = self._format_env_variables(cluster.variables)
        
        job = f"""

deploy-{cluster.name}:
  stage: deploy
  environment:
    name: {cluster.environment}/{cluster.name}
    action: start
  variables:
{env_vars}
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
    - {platform_config.runner_tag}
  script:
    - echo "Iniciando despliegue en {cluster.name}"
    - !reference [.{deployment_config.type}-deploy, script]
  rules:
    - !reference [.rules-standard, rules]
"""
        return job
    
    def _format_env_variables(self, variables: Dict[str, str]) -> str:
        """Formatea variables de entorno para YAML"""
        lines = []
        for key, value in variables.items():
            lines.append(f"    {key}: {value}")
        return "\n".join(lines)


# ============================================================================
# ORQUESTADOR PRINCIPAL
# ============================================================================

class PipelineGenerator:
    """Orquestador principal para generar pipelines CI/CD"""
    
    def __init__(self, config_file: str):
        self.config = self._load_config(config_file)
        self.security_provider = SecurityScanningProvider(self.config)
        self.tech_provider = TechnologyIncludeProvider()
        self.deployment_provider = DeploymentIncludeProvider()
        self.platform_provider = PlatformIncludeProvider()
        self.ci_generator = CIJobGenerator(self.security_provider, self.tech_provider)
        self.cd_generator = CDJobGenerator()
    
    def _load_config(self, config_file: str) -> Dict[str, Any]:
        """Carga la configuración desde archivo JSON"""
        try:
            with open(config_file, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            logger.error(f"Archivo de configuración no encontrado: {config_file}")
            sys.exit(1)
        except json.JSONDecodeError:
            logger.error(f"Error al parsear JSON: {config_file}")
            sys.exit(1)
    
    def generate(self) -> str:
        """Genera el pipeline completo"""
        yaml_output = self._generate_header()
        
        # Procesar cada ambiente configurado
        for env_config in self._parse_environments():
            if not env_config.validate():
                logger.error(f"Configuración inválida para rama: {env_config.branch}")
                continue
            
            # Generar includes
            yaml_output += self._generate_includes(env_config)
            
            # Generar jobs de CI
            yaml_output += self.ci_generator.generate(env_config)
            
            # Generar jobs de CD
            if env_config.deployment:
                yaml_output += self.cd_generator.generate(
                    env_config.deployment,
                    self._get_platform_config(env_config.deployment.platform)
                )
        
        return yaml_output
    
    def _generate_header(self) -> str:
        """Genera el encabezado del pipeline"""
        return """
stages:
  - build
  - test
  - deploy

"""
    
    def _generate_includes(self, env_config: PipelineEnvironment) -> str:
        """Genera los includes necesarios para un ambiente"""
        includes = "include:\n"
        
        # Includes generales
        includes += """
  - project: devsecops/templates-ci
    file: /general/gitlab/variables-power.yml
  - project: devsecops/templates-ci
    file: /general/gitlab/prepare.yml
  - project: devsecops/templates-ci
    file: /general/gitlab/default-rules.yml
"""
        
        # Includes de tecnología
        if env_config.technology:
            includes += self.tech_provider.get_includes(env_config.technology.name)
        
        # Includes de seguridad
        includes += self.security_provider.get_includes(env_config)
        
        # Includes de despliegue
        if env_config.deployment:
            includes += self.deployment_provider.get_includes(env_config.deployment.type)
            includes += self.platform_provider.get_includes(env_config.deployment.platform)
        
        return includes + "\n"
    
    def _parse_environments(self) -> List[PipelineEnvironment]:
        """Parsea los ambientes desde la configuración"""
        environments = []
        
        for env_data in self.config.get('cd', []):
            env = PipelineEnvironment(
                branch=env_data.get('branch', ''),
                ci_type=env_data.get('ci', ''),
                apply_unit_test=env_data.get('apply_unit_test', False),
                apply_deploy_artifacts=env_data.get('apply_deploy_artifacts', False),
                apply_dast=env_data.get('apply_dast', False),
                apply_sast_sca=env_data.get('apply_sast_sca', False),
                apply_secrets=env_data.get('apply_secrets', False),
                apply_container=env_data.get('apply_container', False),
            )
            
            # Parsear tecnología si existe
            if 'technology' in env_data:
                tech_data = env_data['technology']
                env.technology = TechnologyConfig(
                    name=tech_data.get('name', ''),
                    build_image=tech_data.get('build_image', 'buildah')
                )
            
            # Parsear despliegue si existe
            if 'deployment' in env_data:
                deploy_data = env_data['deployment']
                clusters = [
                    ClusterConfig(
                        name=c.get('name', ''),
                        environment=c.get('environment', ''),
                        variables=c.get('variables', {})
                    )
                    for c in deploy_data.get('clusters', [])
                ]
                env.deployment = DeploymentConfig(
                    type=deploy_data.get('type', ''),
                    platform=deploy_data.get('platform', ''),
                    strategy=deploy_data.get('strategy'),
                    clusters=clusters
                )
            
            environments.append(env)
        
        return environments
    
    def _get_platform_config(self, platform_name: str) -> PlatformConfig:
        """Obtiene la configuración de una plataforma"""
        platform_configs = {
            "ocp": PlatformConfig(
                name="ocp",
                login_anchor=".oc-login",
                post_deploy_anchor=".oc-get-route",
                runner_tag="$RUNNER_DEPLOY"
            ),
            "gcp": PlatformConfig(
                name="gcp",
                login_anchor=".gcp-login",
                runner_tag="$RUNNER_DOCKER"
            ),
            "ibm": PlatformConfig(
                name="ibm",
                login_anchor=".ibm-login",
                post_deploy_anchor=".ibm-get-ingress",
                runner_tag="$RUNNER_IBM"
            ),
            "azure": PlatformConfig(
                name="azure",
                login_anchor=".az-login",
                runner_tag="$RUNNER_DOCKER"
            ),
        }
        
        return platform_configs.get(
            platform_name,
            PlatformConfig(name="default", login_anchor=".default-login")
        )


# ============================================================================
# PUNTO DE ENTRADA
# ============================================================================

if __name__ == "__main__":
    config_file = os.environ.get('CONFIG_CICD', 'PipeJSON.json')
    
    logger.info(f"Generando pipeline desde configuración: {config_file}")
    
    generator = PipelineGenerator(config_file)
    pipeline_yaml = generator.generate()
    
    # Escribir salida
    output_file = "ci-cd-pipeline.yml"
    with open(output_file, 'w') as f:
        f.write(pipeline_yaml)
    
    logger.info(f"Pipeline generado exitosamente: {output_file}")
    print(f"\n✓ Pipeline generado: {output_file}")
