#!/bin/bash
echo "general-functions.sh"
# Definir colores
ERROR="\e[91m" && INFO="\e[34m" && SUCCESS="\e[92m" && WARNING="\e[93m" && TXT_CLEAR="\e[0m" && BOLD="\e[1;4m";

# Generar Ramas 
echo -e "${INFO} Generar rama qa ${TXT_CLEAR}";
API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/branches"
DATA="{ \"branch\":\"qa\", \"ref\":\"main\" }"
curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k

echo -e "${INFO} Generar rama dev${TXT_CLEAR}";
DATA="{ \"branch\":\"dev\", \"ref\":\"qa\", \"default\":\"true\" }"
curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k

# Proteger rama main
API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches"
curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k
curl "${API_END_POINT}" -H "private-token:$ACCESS_TOKEN"  -H 'content-type: application/json' --data-raw '{"name": "main","allowed_to_push": [{"access_level": 40}],"allowed_to_merge": [{"access_level": 30}]}' --compressed -k

API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/main"
DATA="{ \"allowed_to_push\":[{\"access_level\":40}], \"allowed_to_merge\":[{ \"access_level\":30 } ]}"
echo -e "${INFO} Modificar protección de rama main $DATA $API_END_POINT ${TXT_CLEAR}";
curl --request PATCH --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k

# Proteger rama QA
API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches"
curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k
curl "${API_END_POINT}" -H "private-token:$ACCESS_TOKEN"  -H 'content-type: application/json' --data-raw '{"name": "qa","allowed_to_push": [{"access_level": 40}],"allowed_to_merge": [{"access_level": 30}]}' --compressed -k

# Actualizar protección de rama QA
API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/qa"
DATA="{ \"allowed_to_push\":[{\"access_level\":40}], \"allowed_to_merge\":[{ \"access_level\":30 } ]}"
echo -e "${INFO} Modificar protección de rama qa $DATA $API_END_POINT ${TXT_CLEAR}";
curl -sS --request PATCH --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k 


# # Proteger rama int(MCA)
# API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches"
# curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k
# curl "${API_END_POINT}" -H "private-token:$ACCESS_TOKEN"  -H 'content-type: application/json' --data-raw '{"name": "int","allowed_to_push": [{"access_level": 40}],"allowed_to_merge": [{"access_level": 30}]}' --compressed -k

# API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/int"
# DATA="{ \"allowed_to_push\":[{\"access_level\":40}], \"allowed_to_merge\":[{ \"access_level\":30 } ]}"
# echo -e "${INFO} Modificar protección de rama int $DATA $API_END_POINT ${TXT_CLEAR}";
# curl --request PATCH --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k


# # Proteger rama pre(MCA)
# API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches"
# curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k
# curl "${API_END_POINT}" -H "private-token:$ACCESS_TOKEN"  -H 'content-type: application/json' --data-raw '{"name": "pre","allowed_to_push": [{"access_level": 40}],"allowed_to_merge": [{"access_level": 30}]}' --compressed -k

# API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/pre"
# DATA="{ \"allowed_to_push\":[{\"access_level\":40}], \"allowed_to_merge\":[{ \"access_level\":30 } ]}"
# echo -e "${INFO} Modificar protección de rama pre $DATA $API_END_POINT ${TXT_CLEAR}";
# curl --request PATCH --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k


# Proteger rama Dev
API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches"
# Dev y Manteiner podran hacer push
echo -e "${INFO}  protección de rama dev $API_END_POINT ${TXT_CLEAR}";
curl "${API_END_POINT}" -H "private-token:$ACCESS_TOKEN"  -H 'content-type: application/json' --data-raw '{"name": "dev","allowed_to_push": [{"access_level": 30}],"allowed_to_merge": [{"access_level": 30}]}' --compressed -k

# Actualizar protección de rama dev
API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/dev"
DATA="{ \"allowed_to_push\":[{\"access_level\":40}], \"allowed_to_merge\":[{ \"access_level\":30 },{ \"access_level\":40 } ]}"
echo -e "${INFO} Modificar protección de rama dev $DATA $API_END_POINT ${TXT_CLEAR}";
curl -sS --request PATCH --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k 

# Configuar gestión versiones como aprobador.
#curl -sS --request PUT --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/qa" --data "approvals_required=1&approvals_before_merge=1&approver_group_ids[]=$ID_GROUP_VERSIONES" -k ;
# API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID"
# DATA="default_branch=dev"
# echo -e "${INFO} Rama Default;${TXT_CLEAR} ${WARNING} curl --request PUT --header "PRIVATE-TOKEN: $ACCESS_TOKEN" --data "$DATA" $API_END_POINT -k${TXT_CLEAR}";
# curl --request PUT --header "PRIVATE-TOKEN: $ACCESS_TOKEN" --data "$DATA" $API_END_POINT -k

echo "Validar nombre del proyecto";

# Preparar merge request, permitir solo en caso de success
#API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/branches";
#curl -sS --request PUT --header "PRIVATE-TOKEN:<tu_token_de_acceso_personal>" --header "Content-Type:application/json" --data '{"merge_when_pipeline_succeeds": true}' 'https://gitlab.example.com/api/v4/projects/:id/merge_requests/:merge_request_iid/merge_params'

# Validar taxonomia del gruppo
CI_PROJECT_NAMESPACE=$(echo $CI_PROJECT_NAMESPACE | (tr "/" "\n") | tail -1 | awk '{print tolower($0)}')

patron="^(ap|at)[0-9]+"
if [[ $CI_PROJECT_NAMESPACE =~ $patron ]]; then
    echo "Válida, la taxonomía del grupo o nombre de la aplicación."
else
    echo -e "${ERROR} NO ES VALIDA LA TAXONOMÍA DE LA APLICACIÓN (CI_PROJECT_NAMESPACE) ${TXT_CLEAR}";
    if [[ -n "$CI_FORCE"  ]]; then
        echo -e "Se ignora el echo de no cumplir taxonomía";
    else 
        exit 1
    fi;
fi

# Validar taxonomia del proyecto, si no es correcta se le concatena el nombre de la aplicación
# Ejemplo :
# ap0123-devsecops+(frontend)
# Forza a que cumplan la taxonomía.
if [[ $CI_PROJECT_NAME =~ $patron ]]; then
    echo "NO ES VALIDA LA TAXONOMÍA DE LA APLICACIÓN"
else
    echo -e "${ERROR} NO ES VALIDA LA TAXONOMÍA DE LA APLICACIÓN (CI_PROJECT_NAME) ${TXT_CLEAR}";
    CI_PROJECT_NAME="$CI_PROJECT_NAMESPACE-$CI_PROJECT_NAME"
fi
echo "CI_PROJECT_NAME=$CI_PROJECT_NAME" >>build.env

# Validaciones de taxonomía completa

curl_tags="$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/tags"

echo -e "${SUCCESS}EJECUCIÓN DEL PIPIELINE  $CI_PIPELINE_SOURCE  FOR COMMIT $CI_COMMIT_AUTHOR ${TXT_CLEAR}"

# Mostrar variables
echo -e "\e[0Ksection_start:$(date +%s):show_variables[collapsed=true]\r\e[0KEnvironment "
env
echo -e "\e[0Ksection_end:$(date +%s):show_variables\r\e[0K"

#  export GIT_DISCOVERY_ACROSS_FILESYSTEM=1
# yum install -y git
# git config --global user.email $GITLAB_USER_EMAIL
# git config --global user.name $GITLAB_USER_LOGIN
# git config --global http.sslVerify false

# Obtener el TAG
if [[ $CI_COMMIT_TAG ]]; then
    # Obtén el número de versión actual y aumenta el parche en 1
    VERSION=$(echo $CI_COMMIT_TAG | cut -d'v' -f2)
    PATCH=$(echo $VERSION | cut -d'.' -f3)
    NEW_PATCH=$((PATCH + 1))
    NEW_TAG="v$(echo $VERSION | sed "s/\.$PATCH$/.$NEW_PATCH/")"

    echo "NEW_PREV_VERSION=$CI_COMMIT_TAG" >>build.env
    echo "NEW_LAST_VERSION=$NEW_TAG" >>build.env

    cat build.env
    # Si no es por versió, subirla automaticamente, como se presenta aquí,
    # para obligar el estandar.
fi

# Buscar si hay un tag disponible
echo "Show tags $curl_tags "
HAS_TAG=$(curl -Ss --request GET --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -k "${curl_tags}" | jq -r '.[0].name')
echo "Resultado de la busqueda HAS_TAG=$HAS_TAG"

if [[ ! $HAS_TAG || -z "${HAS_TAG}" || $HAS_TAG == "null" ]]; then

    # Si no tiene tag, se va genrar uno default.
    echo "Se configurara el siguiente tag"

    NEW_TAG="v1.0.0"
    echo "PREV_VERSION=" >>build.env
    echo "LAST_VERSION=$NEW_TAG" >>build.env

    DATA="{ \"tag_name\":\"$NEW_TAG\", \"ref\":\"$CI_COMMIT_BRANCH\" }"
    curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" \
        --data "$DATA" -H "Content-Type:application/json" "${curl_tags}" -k 

    echo "Se crea tag inicial"

    # Search commit predecessor
    if [[ ! -z ${CI_MERGE_REQUEST_DIFF_BASE_SHA} && $CI_MERGE_REQUEST_DIFF_BASE_SHA != "null" ]]; then
        echo "Se encontró un merge asociado previo al commit, se buscara su short_id"

        REQUEST_COMMIT_NFO="${CI_API_V4_URL}/projects/${CI_PROJECT_ID}/repository/commits/${CI_MERGE_REQUEST_DIFF_BASE_SHA}"
        echo "GET $REQUEST_COMMIT_NFO"
        RESPONSE_COMMIT_INFO=$(curl --request GET --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -H "Content-Type:application/json" "${REQUEST_COMMIT_NFO}" -k | jq '.')
        SHORT_CI_MERGE_REQUEST_DIFF_BASE_SHA=$(echo $RESPONSE_COMMIT_INFO | jq -r 'sort_by(.commit.created_at) |  .short_id')

        PREV_VERSION=$SHORT_CI_MERGE_REQUEST_DIFF_BASE_SHA
        #LAST_VERSION=$CI_COMMIT_SHORT_SHA;
        # Asignar version default
        LAST_VERSION="v1.0.0"

        echo "PREV_VERSION=$PREV_VERSION" >>build.env
        echo "LAST_VERSION=$LAST_VERSION" >>build.env
        cat build.env
        exit 0
    else
        # Si no tiene tag predecesor, dejarlo vacio
        LAST_VERSION=$(curl -Ss --request GET --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -k "${curl_tags}" | jq -r 'sort_by(.commit.created_at) |  .[-1] | .name')
        echo "LAST_VERSION=$CI_COMMIT_SHORT_SHA" >>build.env
        echo "PREV_VERSION=" >>build.env
        cat build.env
        exit 0
    fi

else

    # Si tiene Tag, debe traer el ultimo resultado, ordenado por la creacion de este
    LAST_VERSION=$(curl -Ss --request GET --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -k "${curl_tags}" | jq -r 'sort_by(.commit.created_at) |  .[-1] | .name')
    echo -e "${BOLD} Tag version ultima:$LAST_VERSION ${TXT_CLEAR}"
    echo "LAST_VERSION=$LAST_VERSION" >>build.env
fi

# Si usa tags, busca la versión previa.
PREV_VERSION=$(curl --request GET --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -k "${curl_tags}" | jq -r 'sort_by(.commit.created_at) |  .[-2] | .name')
if [[ ! $PREV_VERSION || -z "${PREV_VERSION}" || $PREV_VERSION == "null" ]]; then
    echo "no existe tag de previa"
    echo "PREV_VERSION=" >>build.env
else
    echo "Tag version previa:$PREV_VERSION"
    echo "PREV_VERSION=$PREV_VERSION" >>build.env
fi

CI_DEPLOY_NAME="$CI_PROJECT_NAMESPACE-$CI_PROJECT_NAME-$CI_COMMIT_REF_SLUG"
echo "CI_DEPLOY_NAME=$CI_DEPLOY_NAME" >>build.env

PATH_REPO_HELM=$(dirname "$CI_PROJECT_PATH")
echo "PATH_REPO_HELM=$PATH_REPO_HELM" >>build.env
echo "PATH_REPO_HELM=$PATH_REPO_HELM"
DOMINIO_BAN=$(echo $CI_SERVER_URL | sed 's|.*//||')
echo "DOMINIO_BAN=$DOMINIO_BAN" >>build.env
echo "DOMINIO_BAN=$DOMINIO_BAN"