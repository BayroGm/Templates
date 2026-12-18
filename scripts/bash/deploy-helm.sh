#!/usr/bin/env bash

# Script extraido del job .deploy-helm de GitLab CI.
# Las variables del job deben existir como variables de entorno antes de ejecutarlo.
# No se activa "set -u" porque el job original permite variables opcionales vacias.
set -o pipefail

ERROR="\e[91m"
INFO="\e[34m"
SUCCESS="\e[92m"
WARNING="\e[93m"
TXT_CLEAR="\e[0m"
BOLD="\e[1;4m"

# Variables equivalentes a las declaradas en el job.
revision="${revision:-}"
if [[ -n "${HELM_URL_IMPORT:-}" ]]; then
  echo "Se utilizara la url externa de helm $HELM_URL_IMPORT"
  helm repo add $HELM_REPO_NAME $HELM_URL_IMPORT
fi

# Cambiar a OCI.
if [[ -n "${HELM_REPO_URL:-}" ]]; then
  echo "Se utilizara la url del template helm $HELM_REPO_URL"
else
  echo "Segunda opcion: utilizar registry"
  helm registry login "$HELM_TEMPLATE_SERVER" \
    -u "$HELM_TEMPLATE_USER" \
    -p "$HELM_TEMPLATE_PASSWORD" \
    --insecure
  HELM_REPO_URL="oci://${HELM_TEMPLATE_SERVER}${HELM_TEMPLATE_PATH}"
  export HELM_REPO_URL
  echo "Se utilizara la url del template helm: $HELM_REPO_URL"
fi

# Definir el nombre del release.
if [[ -n "${HELM_RELEASE_NAME:-}" ]]; then
  echo "CMD_RELEASE_NAME = $HELM_RELEASE_NAME"
  export CMD_RELEASE_NAME="$HELM_RELEASE_NAME"
elif [[ -n "${HOTFIX_BRANCH:-}" ]]; then
  echo "CMD_RELEASE_NAME = $CI_PROJECT_NAME-$HOTFIX_BRANCH"
  export CMD_RELEASE_NAME="$CI_PROJECT_NAME-$HOTFIX_BRANCH"
  echo "Se omite TEMPORALMENTE el despliegue golden-image-refresh"
elif [[ -n "${HELM_RELEASE_NAME_WITHOUT_BRANCH:-}" ]]; then
  echo "CMD_RELEASE_NAME = $CI_PROJECT_NAME_ORIGINAL"
  export CMD_RELEASE_NAME="$CI_PROJECT_NAME_ORIGINAL"
else
  echo "CMD_RELEASE_NAME = $CI_DEPLOY_NAME"
  export CMD_RELEASE_NAME="$CI_DEPLOY_NAME"
fi

if [[ -n "${ISNAME:-}" ]]; then
  echo "ISNAME tiene valor: $ISNAME"
  export CMD_RELEASE_NAME="$ISNAME"
  echo "CMD_RELEASE_NAME actualizado a: $CMD_RELEASE_NAME"
fi

helm version

# Clonar values Helm del repositorio hermano.
git config --global http.sslVerify false
URL_REPOSITORY="https://access-token:${ACCESS_TOKEN}@${DOMINIO_BAN}/${PATH_REPO_HELM}/values-helm.git"
echo "Repository $URL_REPOSITORY"
git clone "$URL_REPOSITORY" repo_values 2>/dev/null || echo "NO existe el repositorio a clonar"
ls "repo_values/${CI_PROJECT_NAME}" 2>/dev/null || echo "No existe la ruta $CI_PROJECT_NAME"
echo "Repo:$CI_PROJECT_NAME"

# Validar la existencia del values Helm.
if [[ -n "${HELM_VALUES:-}" ]]; then
  echo "HELM_VALUES = $HELM_VALUES"
  cp "./repo_values/${CI_PROJECT_NAME}/$HELM_VALUES" values.yml 2>/dev/null || \
    echo "No se pudo copiar el archivo $HELM_VALUES"
else
  echo "Se utiliza el nombre default values-$CI_COMMIT_BRANCH.yml"
  cp "./repo_values/${CI_PROJECT_NAME}/values-$CI_COMMIT_BRANCH.yml" values.yml 2>/dev/null || \
    echo "No se pudo copiar el archivo values"
fi

# Validar existencia del values.yml.
if [[ -e "values.yml" ]]; then
  valuesPath="values.yml"

  echo -e "Proyecto values-helm encontrado ${SUCCESS} Mostrar el ${valuesPath} ${TXT_CLEAR}"
  echo -e "\e[0Ksection_start:$(date +%s):show_variables[collapsed=true]\r\e[0Kvalues-helm"
  cat "$valuesPath"
  echo -e "\e[0Ksection_end:$(date +%s):show_variables\r\e[0K"
else
  echo -e "${ERROR} NO se encontro Proyecto values-helm, se procede a buscar la variable de ambiente ${TXT_CLEAR}"
  CI_COMMIT_BRANCH_MOD="$(echo "$CI_COMMIT_BRANCH" | sed 's/-/_/g')"
  NAME_VAR="values_${CI_COMMIT_BRANCH_MOD}"
  echo "NAME_VAR = $NAME_VAR"

  # Se conserva la intencion del job: leer indirectamente values_<rama> si existe.
  if [[ -n "${!NAME_VAR:-}" ]]; then
    printf '%s\n' "${!NAME_VAR}" >> values.yml
    valuesPath="values.yml"
    echo -e "\e[0Ksection_start:$(date +%s):show_variables[collapsed=true]\r\e[0Kvalues-helm-repo"
    cat "$valuesPath"
    echo -e "\e[0Ksection_end:$(date +%s):show_variables\r\e[0K"
  else
    echo "NO hay VARIABLES de ambiente configuradas, se procede a utilizar el archivo values del repo"

    if [[ -n "${HELM_VALUES:-}" ]]; then
      echo "HELM_VALUES = $HELM_VALUES"
      echo "Search values in the directory helm => helm/$HELM_VALUES"
      valuesPath="helm/$HELM_VALUES"
    else
      echo "Se utiliza el nombre default values-$CI_COMMIT_BRANCH.yml"
      echo "Search values in the directory helm => helm/values-$CI_COMMIT_BRANCH.yml"
      valuesPath="helm/values-$CI_COMMIT_BRANCH.yml"
    fi
  fi
fi

# Validar el despliegue anterior.
echo -e "\e[0Ksection_start:$(date +%s):show_helm_list[collapsed=true]\r\e[0Khelm-list"
echo -e "${INFO} Buscar el despliegue objetivo a remplazar ${TXT_CLEAR}"
echo "Validar estatus del despliegue:$CMD_RELEASE_NAME"
helm list -f "$CMD_RELEASE_NAME" -o json
echo -e "\e[0Ksection_end:$(date +%s):show_helm_list\r\e[0K"

# Logica de desbloqueo.
echo -e "${INFO} Verificando estado del release: $CMD_RELEASE_NAME...${TXT_CLEAR}"
HELM_STATUS="$(helm status "$CMD_RELEASE_NAME" -n "$OC_NAMESPACE" -o json 2>/dev/null | jq -r '.info.status' || echo 'NotDeployed')"

if [[ "$HELM_STATUS" == "pending-upgrade" || "$HELM_STATUS" == "pending-install" ]]; then
  echo -e "${WARNING} Estado bloqueado ($HELM_STATUS) detectado. Ejecutando limpieza forzada...${TXT_CLEAR}"
  helm rollback "$CMD_RELEASE_NAME" -n "$OC_NAMESPACE"  || \
    echo "No se pudo realizar rollback, procediendo con el flujo"
fi

# Forzar la eliminacion.
if [[ -n "${HELM_UNINSTALL_FORCE:-}" ]]; then
  echo "helm uninstall force $CMD_RELEASE_NAME"
  helm uninstall "$CMD_RELEASE_NAME" 2>/dev/null || echo "No se pudo desinstalar $CMD_RELEASE_NAME"
fi

# Construir comando de despliegue.
CMD_DEPLOY=""
CMD_DEPLOY1=""
CMD_DEPLOY2=""

if [[ -f "Chart.yaml" ]]; then
  echo "Esto es un proyecto HELM"
  echo "ls helm"
  helm ls --namespace "$OC_NAMESPACE"
  CMD_DEPLOY="helm upgrade --install --take-ownership --server-side=true --force-conflicts --wait --timeout 10m --insecure-skip-tls-verify --values \"$valuesPath\" \"$CMD_RELEASE_NAME\" . --debug"
else
  echo "Se utilizara la plantilla helm $HELM_REPO_URL"

  if [[ -z "${HELM_REPO_URL:-}" ]]; then
    echo -e "${ERROR} Falta asignar la variable HELM_REPO_URL ${TXT_CLEAR}"
    exit 1
  fi

  if [[ -z "${DEPLOYMENT_STRATEGY:-}" ]]; then
    echo "Despliegue Normal, sin estrategia blue/green o canary"

    if [[ -f "$valuesPath" ]]; then
      echo -e "${SUCCESS}Existe el archivo values para el despliegue ${TXT_CLEAR}"
      CMD_DEPLOY="helm upgrade --install  --debug --take-ownership --server-side=true --force-conflicts --wait --timeout 10m --insecure-skip-tls-verify \"$CMD_RELEASE_NAME\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values \"$valuesPath\" --values dynamic-values-override.yaml"
    else
      echo "NO Existe el archivo values para el despliegue (VALORES DEFAULT)"
      CMD_DEPLOY="helm upgrade --install  --debug --take-ownership --server-side=true --force-conflicts --wait --timeout 10m --insecure-skip-tls-verify \"$CMD_RELEASE_NAME\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values dynamic-values-override.yaml"
    fi
  elif [[ "$DEPLOYMENT_STRATEGY" == "blue-green" ]]; then
    echo "Despliegue con estrategia BLUE-GREEN"
    echo "DEPLOY_ACTUAL=${DEPLOY_ACTUAL:-}"
    echo "DEPLOY_PREV=${DEPLOY_PREV:-}"

    if [[ "${DEPLOY_ACTUAL:-}" == "${DEPLOY_PREV:-}" ]]; then
      echo "PRIMER DESPLIEGUE BLUE-GREEN"

      if [[ -f "$valuesPath" ]]; then
        echo "Existe el archivo values para el despliegue"
        CMD_DEPLOY1="helm upgrade --install --take-ownership --server-side=true --force-conflicts --wait --insecure-skip-tls-verify \"$CMD_RELEASE_NAME-blue\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values \"$valuesPath\" --values dynamic-values-override.yaml --set vanity.create=false,serviceVanity.create=false,configmap.name=${CMD_RELEASE_NAME}-blue,secret.name=${CMD_RELEASE_NAME}-blue --debug"
        CMD_DEPLOY2="helm upgrade --install --take-ownership --server-side=true --force-conflicts --wait --insecure-skip-tls-verify \"$CMD_RELEASE_NAME-green\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values \"$valuesPath\" --values dynamic-values-override.yaml --set vanity.create=false,serviceVanity.create=false,configmap.name=${CMD_RELEASE_NAME}-green,secret.name=${CMD_RELEASE_NAME}-green --debug"
      else
        echo "NO Existe el archivo values para el despliegue (VALORES DEFAULT)"
        CMD_DEPLOY1="helm upgrade --install --take-ownership --server-side=true --force-conflicts --wait --insecure-skip-tls-verify \"$CMD_RELEASE_NAME-blue\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values dynamic-values-override.yaml --set vanity.create=false,serviceVanity.create=false,configmap.name=${CMD_RELEASE_NAME}-blue,secret.name=${CMD_RELEASE_NAME}-blue --debug"
        CMD_DEPLOY2="helm upgrade --install --take-ownership --server-side=true --force-conflicts --wait --insecure-skip-tls-verify \"$CMD_RELEASE_NAME-green\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values dynamic-values-override.yaml --set vanity.create=false,serviceVanity.create=false,configmap.name=${CMD_RELEASE_NAME}-green,secret.name=${CMD_RELEASE_NAME}-green --debug"
      fi
    else
      echo "Validar estatus del despliegue DeployActual:$CMD_RELEASE_NAME-$DEPLOY_ACTUAL"
      helm list  -f "$CMD_RELEASE_NAME-$DEPLOY_ACTUAL" -o json

      RELEASE_NAME_FALLIDO="$(helm list  -o json | jq -r --arg name "$CMD_RELEASE_NAME-$DEPLOY_ACTUAL" '.[] | select(.name == $name and (.status | ascii_downcase) != "deployed") | .name')"
      if [[ -n "$RELEASE_NAME_FALLIDO" ]]; then
        helm history "$RELEASE_NAME_FALLIDO" 2>/dev/null || echo "Sin Despliegue Actual"
        echo "Release a eliminar $RELEASE_NAME_FALLIDO"
        helm uninstall "$RELEASE_NAME_FALLIDO" 2>/dev/null || \
          echo "No hay despliegue previo deployado, $RELEASE_NAME_FALLIDO"
      else
        echo "No hay RELEASE_NAME_FALLIDO $CMD_RELEASE_NAME-$DEPLOY_ACTUAL"
      fi

      if [[ -f "$valuesPath" ]]; then
        echo "Existe el archivo values para el despliegue"
        CMD_DEPLOY="helm upgrade --install --take-ownership --server-side=true --force-conflicts --wait --insecure-skip-tls-verify \"$CMD_RELEASE_NAME-$DEPLOY_ACTUAL\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values \"$valuesPath\" --values dynamic-values-override.yaml --set vanity.create=false,serviceVanity.create=false,configmap.name=${CMD_RELEASE_NAME}-${DEPLOY_ACTUAL},secret.name=${CMD_RELEASE_NAME}-${DEPLOY_ACTUAL} --debug"
      else
        echo "NO Existe el archivo values para el despliegue (VALORES DEFAULT)"
        CMD_DEPLOY="helm upgrade --install --take-ownership --server-side=true --force-conflicts --wait --insecure-skip-tls-verify \"$CMD_RELEASE_NAME-$DEPLOY_ACTUAL\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values dynamic-values-override.yaml --set vanity.create=false,serviceVanity.create=false,configmap.name=${CMD_RELEASE_NAME}-${DEPLOY_ACTUAL},secret.name=${CMD_RELEASE_NAME}-${DEPLOY_ACTUAL} --debug"
      fi
    fi
  else
    echo "Estrategia de despliegue NO RECONOCIDA: $DEPLOYMENT_STRATEGY"
    exit 1
  fi
fi

echo -e "IMAGEN a desplegar ${WARNING} ${CI_REGISTRY_IMAG_QUAY:-} ${TXT_CLEAR}"

# Crear valores dinamicos.
echo -e "\e[0Ksection_start:$(date +%s):show_variables_dinamicas[collapsed=true]\r\e[0Kvalues-dinamico"

cat "$HELM_DYNAMIC_VALUE" > dynamic-values.yaml.tpl
echo "Archivo de plantilla de HELM_DYNAMIC_VALUE"
cat dynamic-values.yaml.tpl
echo "---"
echo "Sustitucion de variables"
envsubst < dynamic-values.yaml.tpl > dynamic-values.yaml
echo "Resultado"
cat dynamic-values.yaml

cat "$HELM_DYNAMIC_VALUE_OVERRIDE" > dynamic-values-override.yaml.tpl
echo "Archivo de plantilla de HELM_DYNAMIC_VALUE_OVERRIDE"
cat dynamic-values-override.yaml.tpl
echo "---"
echo "Sustitucion de variables"
envsubst < dynamic-values-override.yaml.tpl > dynamic-values-override.yaml
echo "Resultado que sobrescribe los values-helm"
cat dynamic-values-override.yaml

echo -e "\e[0Ksection_end:$(date +%s):show_variables_dinamicas\r\e[0K"

# Hacer Helm Template.
echo -e "${INFO}Variables a considerar para el despliegue\nCI_REGISTRY_IMAG_QUAY: ${CI_REGISTRY_IMAG_QUAY:-}\nCMD_RELEASE_NAME: $CMD_RELEASE_NAME\nHELM_REPO_URL: $HELM_REPO_URL${TXT_CLEAR}"

if (( ${#CMD_RELEASE_NAME} > 53 )); then
  echo -e "${WARNING}Release name supera 53 caracteres: $CMD_RELEASE_NAME ${TXT_CLEAR}"
  CMD_RELEASE_NAME="${CMD_RELEASE_NAME:0:53}"
  echo -e "${WARNING}Release name truncado a: $CMD_RELEASE_NAME ${TXT_CLEAR}"
fi

{
  echo "CMD_RELEASE_NAME=$CMD_RELEASE_NAME"
  echo "HELM_REPO_URL=${HELM_REPO_URL:-}"
} > build.env

if [[ -f "$valuesPath" ]]; then
  echo -e "${SUCCESS}Existe el archivo values para el helm template ${TXT_CLEAR}"
  CMD_HELM_TEMPLATE="helm template --insecure-skip-tls-verify \"$CMD_RELEASE_NAME\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values \"$valuesPath\" --values dynamic-values-override.yaml > final_manifest.yml"
else
  echo -e "${WARNING} NO Existe el archivo values para el helm template VALORES DEFAULT ${TXT_CLEAR}"
  CMD_HELM_TEMPLATE="helm template --insecure-skip-tls-verify \"$CMD_RELEASE_NAME\" \"$HELM_REPO_URL\" -n \"$OC_NAMESPACE\" --values dynamic-values.yaml --values dynamic-values-override.yaml > final_manifest.yml"
fi

echo -e "\e[0Ksection_start:$(date +%s):show_helm_template_sinvalues[collapsed=true]\r\e[0Khelm-template"
echo "$CMD_HELM_TEMPLATE"
eval "$CMD_HELM_TEMPLATE"
cat final_manifest.yml
echo -e "\e[0Ksection_end:$(date +%s):show_helm_template_sinvalues\r\e[0K"
echo "Fin de HelmTemplate"

# Ejecutar despliegue.
if [[ -n "$CMD_DEPLOY1" && -n "$CMD_DEPLOY2" ]]; then
  echo "Ejecucion del Despliegue HELM Blue/Green"
  echo "Despliegue BLUE"
  echo "$CMD_DEPLOY1"
  eval "$CMD_DEPLOY1"
  echo "Despliegue GREEN"
  echo "$CMD_DEPLOY2"
  eval "$CMD_DEPLOY2"
  echo "Despliegue inicial BLUE-GREEN"
else
  echo "Ejecucion del Despliegue HELM"
  echo "$CMD_DEPLOY"
  eval "$CMD_DEPLOY"
fi

# Obtener revision y ejecutar rollout.
if [[ "${DEPLOYMENT_STRATEGY:-}" == "blue-green" && -n "${DEPLOY_ACTUAL:-}" && "${DEPLOY_ACTUAL:-}" != "${DEPLOY_PREV:-}" ]]; then
  DEPLOYMENT_NAME="$CMD_RELEASE_NAME-$DEPLOY_ACTUAL"
else
  DEPLOYMENT_NAME="$CMD_RELEASE_NAME"
  echo "DEPLOYMENT_NAME=$DEPLOYMENT_NAME"
fi

if [[ -n "$CMD_RELEASE_NAME" ]]; then
  if helm status "$DEPLOYMENT_NAME" -n "$OC_NAMESPACE" >/dev/null 2>&1; then
    REVISION="$(helm history "$DEPLOYMENT_NAME" -n "$OC_NAMESPACE" -o json | jq -r '.[-1].revision')"
    echo "REVISION=$REVISION"
  elif helm status "$CMD_RELEASE_NAME" -n "$OC_NAMESPACE" >/dev/null 2>&1; then
    DEPLOYMENT_NAME="$CMD_RELEASE_NAME"
    REVISION="$(helm history "$CMD_RELEASE_NAME" -n "$OC_NAMESPACE" -o json | jq -r '.[-1].revision')"
    echo "REVISION=$REVISION"
  else
    echo "ERROR: El release '$DEPLOYMENT_NAME' no existe en el namespace '$OC_NAMESPACE'"
    exit 0
  fi

  {
    echo "REVISION=$REVISION"
    echo "DEPLOYMENT_NAME=$DEPLOYMENT_NAME"
    echo "OC_NAMESPACE=$OC_NAMESPACE"
    echo "CI_DEPLOY_NAME=$CI_DEPLOY_NAME"
  } >> build.env

  curl -o rollout.py -k \
    -H "PRIVATE-TOKEN:$ACCESS_TOKEN" \
    "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/scripts%2Frollout.py/raw?ref=main"

  python3 rollout.py \
    "$REVISION" \
    "$DEPLOYMENT_NAME" \
    "$OC_NAMESPACE" \
    "$OPENSHIFT_SERVER" \
    "$OC_DEPLOYMENT_TYPE" \
    "$OPENSHIFT_TOKEN" \
    "$CLUSTER_NAME"
fi

# Customizacion.
if [[ -n "${ALIAS_IP:-}" && -n "${ALIAS_HOSTNAME:-}" ]]; then
  echo "Patch HostAliases"
  sleep 20
  oc patch deployment "$CMD_RELEASE_NAME" \
    --patch="{\"spec\":{\"template\":{\"spec\":{\"hostAliases\":[{\"ip\":\"$ALIAS_IP\",\"hostnames\":[\"$ALIAS_HOSTNAME\"]}]}}}}"
fi
