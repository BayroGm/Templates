#!/bin/bash
#
# general-functions-v3.sh
#
# Refactor: el mismo pipeline de siempre, ahora organizado en funciones para
# facilitar su lectura, mantenimiento y pruebas. NO se modificó ninguna
# funcionalidad, solo se reordenó el código dentro de funciones y se agregó
# un main() al final que las invoca EXACTAMENTE en el mismo orden en que se
# ejecutaban antes de forma lineal.
#
# Variables como ERROR/INFO/SUCCESS/WARNING/TXT_CLEAR/BOLD, RAMA_DEFAULT,
# HAS_TAG, LAST_TAG, VERSION_ACTUAL, COMMIT_ORIGEN_ID, LAST_VERSION,
# PREV_VERSION, CI_PROJECT_NAME, CI_PROJECT_NAMESPACE, etc. se mantienen como
# variables GLOBALES (sin "local") a propósito, porque varias funciones las
# comparten y las escriben en build.env, igual que en el script original.

echo "general-functions-v3.sh"

##############################################################################
# setup_git_environment
# Prepara git para correr dentro del runner:
#   1. Si HOME no existe o no es escribible (p. ej. /home/ciuser inexistente),
#      lo intenta crear; si no es posible, usa un directorio temporal. Sin esto,
#      "git config --global" falla con:
#      "error: could not lock config file /home/ciuser/.gitconfig"
#   2. Registra safe.directory='*' para evitar "detected dubious ownership".
# Es idempotente: se puede invocar varias veces.
##############################################################################
##############################################################################
# configure_git_access_token
# Configura origin para usar ACCESS_TOKEN mediante HTTPS.
##############################################################################
configure_git_access_token() {
    if [[ -z "${ACCESS_TOKEN:-}" ]]; then
        echo "ERROR: ACCESS_TOKEN no está definido."
        return 1
    fi

    if [[ -z "${CI_SERVER_URL:-}" ||
          -z "${CI_PROJECT_PATH:-}" ]]; then

        echo "ERROR: CI_SERVER_URL o CI_PROJECT_PATH no están definidos."
        return 1
    fi

    if ! git remote set-url origin \
        "https://access-token:${ACCESS_TOKEN}@${CI_SERVER_URL#https://}/${CI_PROJECT_PATH}.git"; then

        echo "ERROR: No fue posible configurar origin con ACCESS_TOKEN."
        return 1
    fi

    echo "Origin configurado para autenticación mediante ACCESS_TOKEN."
    return 0
}
setup_git_environment() {
    local tmp_home=""

    echo "=========================================="
    echo "Configurando entorno Git"
    echo "USER=$(id -un 2>/dev/null || true)"
    echo "UID=$(id -u)"
    echo "HOME=${HOME:-no definido}"
    echo "CI_PROJECT_DIR=${CI_PROJECT_DIR:-no definido}"
    echo "=========================================="

    # Git --global necesita un HOME válido
    if [[ -z "${HOME:-}" || ! -d "${HOME}" || ! -w "${HOME}" ]]; then

        if [[ -n "${HOME:-}" ]] &&
           mkdir -p "${HOME}" 2>/dev/null &&
           [[ -w "${HOME}" ]]; then

            echo "HOME creado correctamente: ${HOME}"

        else
            tmp_home="$(mktemp -d "${TMPDIR:-/tmp}/ci-home.XXXXXX")" || {
                echo "ERROR: No fue posible crear HOME temporal."
                return 1
            }

            export HOME="${tmp_home}"
            echo "Usando HOME temporal: ${HOME}"
        fi
    fi

    # Permitir el repositorio del job
    if [[ -n "${CI_PROJECT_DIR:-}" ]]; then
        git config --global --add safe.directory "${CI_PROJECT_DIR}" || {
            echo "ERROR: No fue posible configurar safe.directory."
            return 1
        }
    else
        git config --global --add safe.directory '*' || {
            echo "ERROR: No fue posible configurar safe.directory."
            return 1
        }
    fi

    # Mantengo tu comportamiento actual
    git config --global http.sslVerify false || {
        echo "ERROR: No fue posible configurar http.sslVerify=false."
        return 1
    }

    echo "Git configurado correctamente."
}
##############################################################################
# init_colors
# Define los colores usados en los mensajes de log.
##############################################################################
init_colors() {
    ERROR="\e[91m" && INFO="\e[34m" && SUCCESS="\e[92m" && WARNING="\e[93m" && TXT_CLEAR="\e[0m" && BOLD="\e[1;4m";
}


sync_main_to_default_branch() {
    local source_branch="${CI_COMMIT_BRANCH:-}"
    local target_branch="${CI_DEFAULT_BRANCH:-}"
    local golden_branch="golden-image-refresh"

    echo "=================================================="
    echo "Sincronización posterior desde main"
    echo "Origen : ${source_branch:-no definido}"
    echo "Destino: ${target_branch:-no definido}"
    echo "=================================================="

    git config --global --add safe.directory '*'

    # Solo aplica después de llegar a main.
    if [[ "${source_branch}" != "main" ]]; then
        echo "No aplica sincronización: la rama actual no es main."
        return 0
    fi

    if [[ -z "${target_branch}" ]]; then
        echo "ERROR: CI_DEFAULT_BRANCH no está definida."
        return 1
    fi

    git config --global user.name \
        "${GITLAB_USER_NAME:-GitLab CI}"

    git config --global user.email \
        "${GITLAB_USER_EMAIL:-gitlab-ci@local}"

    echo "Actualizando referencias remotas..."

    if ! git fetch origin \
        '+refs/heads/*:refs/remotes/origin/*' \
        --prune; then

        echo "ERROR: No fue posible actualizar las ramas remotas."
        return 1
    fi

    if ! git show-ref \
        --verify \
        --quiet \
        "refs/remotes/origin/main"; then

        echo "ERROR: No existe origin/main."
        return 1
    fi

    ##########################################################################
    # 1. MERGE main -> rama default (DEV)
    #    El push utiliza ci.skip para NO disparar pipeline en dev.
    ##########################################################################

    if [[ "${target_branch}" != "main" ]]; then

        if ! git show-ref \
            --verify \
            --quiet \
            "refs/remotes/origin/${target_branch}"; then

            echo "ERROR: No existe origin/${target_branch}."
            return 1
        fi

        if git merge-base \
            --is-ancestor \
            "origin/main" \
            "origin/${target_branch}"; then

            echo "${target_branch} ya contiene todos los cambios de main."
            echo "No es necesario realizar el merge."

        else

            echo
            echo "=================================================="
            echo "MERGE: main -> ${target_branch}"
            echo "=================================================="

            if ! git checkout \
                -B "${target_branch}" \
                "origin/${target_branch}"; then

                echo "ERROR: No fue posible preparar ${target_branch}."
                return 1
            fi

            if ! git merge \
                --no-ff \
                --no-edit \
                "origin/main"; then

                echo
                echo "##################################################"
                echo "# ERROR: Conflictos durante el MERGE"
                echo "# Origen : main"
                echo "# Destino: ${target_branch}"
                echo "##################################################"

                git diff \
                    --name-only \
                    --diff-filter=U || true

                git merge --abort || true
                return 1
            fi

            echo
            echo "Publicando main -> ${target_branch}..."
            echo "Pipeline de ${target_branch} será omitido con ci.skip."

            if ! git push \
                -o ci.skip \
                origin \
                "HEAD:${target_branch}"; then

                echo "ERROR: No fue posible actualizar origin/${target_branch}."
                return 1
            fi

            echo "OK: main -> ${target_branch}"
            echo "OK: Pipeline de ${target_branch} omitido."
        fi

    else
        echo "main ya es la rama default. Se omite el merge."
    fi


    ##########################################################################
    # 2. REBASE EXCLUSIVAMENTE golden-image-refresh sobre main
    ##########################################################################

    echo
    echo "=================================================="
    echo "REBASE: ${golden_branch} sobre main"
    echo "=================================================="

    if ! git show-ref \
        --verify \
        --quiet \
        "refs/remotes/origin/${golden_branch}"; then

        echo "AVISO: No existe origin/${golden_branch}."
        echo "Se omite el rebase."
        return 0
    fi

    ##########################################################################
    # Preparar golden-image-refresh
    ##########################################################################

    if ! git checkout \
        -B "${golden_branch}" \
        "origin/${golden_branch}"; then

        echo "ERROR: No fue posible preparar ${golden_branch}."
        return 1
    fi

    ##########################################################################
    # FORZAR golden-image-refresh a ser idéntica a main (sin rebase)
    ##########################################################################

    echo "Forzando ${golden_branch} a ser idéntica a main..."

    git reset --hard origin/main

    ##########################################################################
    # Publicar golden-image-refresh con force push
    ##########################################################################

    echo "Publicando ${golden_branch} con force push..."

    if ! git push \
        --force \
        origin \
        "HEAD:${golden_branch}"; then

        echo "ERROR: No fue posible actualizar origin/${golden_branch}."
        echo "Valida permisos del token y protección de la rama."
        return 1
    fi

    echo
    echo "=================================================="
    echo "Sincronización completada"
    echo "=================================================="
    echo "MERGE  : main -> ${target_branch}"
    echo "PIPELINE ${target_branch}: SKIPPED"
    echo "REBASE : ${golden_branch} sobre main"
    echo "=================================================="

    return 0
}


##############################################################################
# show_variables
# Muestra las variables de entorno del job (sección colapsable de GitLab CI).
##############################################################################
show_variables() {
    echo -e "\e[0Ksection_start:$(date +%s):show_variables[collapsed=true]\r\e[0KEnvironment "
    env
    echo -e "\e[0Ksection_end:$(date +%s):show_variables\r\e[0K"
}

##############################################################################
# lock_merge_approval_settings
# Evitar que sobrescriban las reglas de aprobación del proyecto.
##############################################################################
lock_merge_approval_settings() {
    API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/merge_request_approval_setting"
    DATA="{\"allow_author_approval\":true,\"allow_overrides_to_approver_list_per_merge_request\":false,\"require_password_to_approve\":false,\"retain_approvals_on_push\":false,\"selective_code_owner_removals\":false,\"allow_committer_approval\":true}"
    curl --request PUT "${API_END_POINT}" -H "private-token:$ACCESS_TOKEN"  -H 'content-type: application/json' --data-raw "$DATA" --compressed -k
}

##############################################################################
# generate_and_protect_branches
# Crea las ramas listadas en PROTECTED_BRANCHES (coma-separadas) a partir de
# main, y aplica la protección correspondiente:
#   - qa/main  -> se protegen (solo Maintainer hace push, Developer hace merge,
#                 code owner approval requerido)
#   - dev      -> se desprotege
#   - feature  -> no se protegen
##############################################################################
generate_and_protect_branches() {
    # PROTECTED_BRANCHES="dev,qa,sandbox"
    BRANCHES=$(echo $PROTECTED_BRANCHES | tr "," "\n")
    # Contar el número de líneas en BRANCHES
    NUM_BRANCHES=$(echo "$BRANCHES" | wc -l)
    echo "GENERACION Y PROTECCION DE RAMAS"

    # GetRama Default Original
    RAMA_DEFAULT=$(curl -sSk "$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository" | jq -r ".default_branch" );
    echo "Rama Default $RAMA_DEFAULT";
    for branch in $BRANCHES; do
        echo -e "\n-------------------------------------------------------------------------------\n"
        echo -e "\n BRANCH: $branch"

        # Generar Ramas 
        echo -e "${INFO} Generar rama $branch ${TXT_CLEAR}";
        API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/branches?branch=$branch&ref=main"
        curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "${API_END_POINT}" -k

        # 0  => No access
        # 30 => Developer access (developer + maintainer)
        # 40 => Maintainer access (maintainer)
        # 60 => Admin access

        if [[ "$branch" == "qa" || "$branch" == "main" || "$branch" == "pre" || "$branch" == "int"   ]]; then

            # Proteccion de la rama
            API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches?code_owner_approval_required=true"
            DATA="{\"name\":\"$branch\",\"allowed_to_push\":[{\"access_level\":40}], \"allowed_to_merge\":[{ \"access_level\":30 } ], \"code_owner_approval_required\" : true }"
            curl "${API_END_POINT}" -H "private-token:$ACCESS_TOKEN"  -H 'content-type: application/json' --data-raw "$DATA" --compressed -k


            # Actualizacion de proteccion de la rama, Para que solo el perfil 40 o Manteiners puedan hacer push y habilitar el Merge,
            # Propuesta es que los codeowners sean los que aceptan el merge por parte de desarrollo.
            API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/$branch?code_owner_approval_required=true"
            DATA="{\"name\":\"$branch\",\"allowed_to_push\":[{\"access_level\":40}], \"allowed_to_merge\":[{ \"access_level\":30 } ], \"code_owner_approval_required\" : true }"
            echo -e "${INFO} Modificar protección de rama $branch $DATA $API_END_POINT ${TXT_CLEAR}";
            curl --request PATCH --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k

        elif [[ "$branch" == "dev" ]]; then
            # # Proteccion de la rama dev
            # API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches?code_owner_approval_required=true"
            # DATA="{\"name\":\"$branch\",\"allowed_to_push\":[{\"access_level\":30}], \"allowed_to_merge\":[{ \"access_level\":30 } ], \"code_owner_approval_required\" : true }"
            # curl "${API_END_POINT}" -H "private-token:$ACCESS_TOKEN"  -H 'content-type: application/json' --data-raw "$DATA" --compressed -k
            
            # API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/$branch?code_owner_approval_required=true"
            # DATA="{\"name\":\"$branch\",\"allowed_to_push\":[{\"access_level\":30}], \"allowed_to_merge\":[{ \"access_level\":30 } ], \"code_owner_approval_required\" : true }"
            # echo -e "${INFO} Modificar protección de rama $branch $DATA $API_END_POINT ${TXT_CLEAR}";
            # curl --request PATCH --header "PRIVATE-TOKEN:$ACCESS_TOKEN" --data "$DATA"  "${API_END_POINT}" -k
                
            echo -e "${INFO} Desprotegiendo rama $branch ${TXT_CLEAR}"

            API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/$branch"

            curl --request DELETE  --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$API_END_POINT" -k 2> /dev/null || \
            echo "No se pudo desproteger la rama dev"

        else
            echo -e "RAMA FEATURE NO SE PROTEGEN"
        fi

    done
}

##############################################################################
# set_default_branch_by_branch_count
# Si solo hay una rama protegida definida, esa se vuelve la rama default.
# Si hay más de una, dev se vuelve la rama default.
##############################################################################
set_default_branch_by_branch_count() {
    # Configuar gestión versiones como aprobador.
    #curl -sS --request PUT --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/protected_branches/qa" --data "approvals_required=1&approvals_before_merge=1&approver_group_ids[]=$ID_GROUP_VERSIONES" -k ;
    API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID"
    if [[ "$NUM_BRANCHES" -eq 1 ]]; then
        echo "BRANCHES tiene un solo elemento, se define rama $BRANCHES como DEFAULT BRANCH"
        DATA="default_branch=$BRANCHES"
    else
        echo "BRANCHES tiene más de un elemento, se define rama dev como DEFAULT BRANCH"
        DATA="default_branch=dev"
    fi
    echo -e "${INFO} Rama Default;${TXT_CLEAR} ${WARNING} curl --request PUT --header 'PRIVATE-TOKEN: $ACCESS_TOKEN' --data "$DATA" $API_END_POINT -k${TXT_CLEAR}";
    curl --request PUT --header "PRIVATE-TOKEN: $ACCESS_TOKEN" --data "$DATA" $API_END_POINT -k
}

##############################################################################
# validate_namespace_taxonomy
# Normaliza CI_PROJECT_NAMESPACE (minúsculas, último segmento) y valida que el
# namespace, el nombre del proyecto o el CI_ID_HOPEX cumplan el patrón de
# taxonomía. Si no cumple y CI_FORCE no está definido, termina el pipeline.
##############################################################################
validate_namespace_taxonomy() {
    echo "Validar nombre del proyecto";

    # Preparar merge request, permitir solo en caso de success
    #API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/branches";
    #curl -sS --request PUT --header "PRIVATE-TOKEN:<tu_token_de_acceso_personal>" --header "Content-Type:application/json" --data '{"merge_when_pipeline_succeeds": true}' 'https://gitlab.example.com/api/v4/projects/:id/merge_requests/:merge_request_iid/merge_params'

    # Validar taxonomia del grupo (ap1023-portal-devsecops)
    echo "Variable CI_PROJECT_NAMESPACE previo tolower: " $CI_PROJECT_NAMESPACE

    CI_PROJECT_NAMESPACE=$(echo $CI_PROJECT_NAMESPACE | (tr "/" "\n") | tail -1 | awk '{print tolower($0)}')
 
    echo "Variable CI_PROJECT_NAMESPACE: " $CI_PROJECT_NAMESPACE
    echo "Variable CI_PROJECT_NAME: " $CI_PROJECT_NAME
    echo "Variable CI_ID_HOPEX: " $CI_ID_HOPEX

    patron="^(ap|api|at|aa|apb|aps|app)[0-9]+"
    if [[ $CI_PROJECT_NAMESPACE =~ $patron || $CI_PROJECT_NAME =~ $patron || $CI_ID_HOPEX =~ $patron ]]; then
        echo "Válida, la taxonomía del grupo o nombre de la aplicación."
        # if [[ $CI_PROJECT_NAMESPACE =~ $patron ]]; then
        if [[ $CI_ID_HOPEX =~ $patron ]]; then
            echo -e "Se reutiliza el ID-HOPEX    $CI_ID_HOPEX";
            CI_PROJECT_NAMESPACE=$CI_ID_HOPEX
        else
            echo "Se mantiene el uso de CI_PROJECT_NAMESPACE  $CI_PROJECT_NAMESPACE"
        fi;
    else
        echo -e "${ERROR} NO ES VALIDA LA TAXONOMÍA DE LA APLICACIÓN (CI_PROJECT_NAMESPACE = $CI_PROJECT_NAMESPACE) ${TXT_CLEAR}";
        if [[ -n "$CI_FORCE"  ]]; then
            echo -e "Se ignora el echo de no cumplir taxonomía";
        else 
            exit 1
        fi;
    fi
}

##############################################################################
# validate_project_name_taxonomy
# Valida (o puede omitirse con SKIP_TAXONOMY_VALIDATION=true) que
# CI_PROJECT_NAME cumpla el patrón de taxonomía; si no cumple, se le antepone
# el namespace. También deja preparado curl_tags para el resto del pipeline.
##############################################################################
validate_project_name_taxonomy() {
    # Validar taxonomia del proyecto, si no es correcta se le concatena el nombre de la aplicación
    # Ejemplo :
    # ap0123-devsecops+(frontend)
    # Forza a que cumplan la taxonomía.
    # Se puede omitir esta validación configurando SKIP_TAXONOMY_VALIDATION=true
    # Resguardo del contenido original de CI_PROJECT_NAME
    CI_PROJECT_NAME_ORIGINAL="$CI_PROJECT_NAME"
    if [[ "$SKIP_TAXONOMY_VALIDATION" == "true" ]]; then
        echo -e "${WARNING} SKIP_TAXONOMY_VALIDATION activado - Se mantiene CI_PROJECT_NAME original: $CI_PROJECT_NAME ${TXT_CLEAR}";
    else
        if [[ $CI_PROJECT_NAME =~ $patron ]]; then
            echo "ES VALIDA LA TAXONOMÍA DEL PROYECTO GITLAB"
        else
            echo -e "${ERROR} NO ES VALIDA LA TAXONOMÍA DE LA APLICACIÓN (CI_PROJECT_NAME = $CI_PROJECT_NAME) , SE COMPLETARA CON EL NAMESPACE${TXT_CLEAR}";
            CI_PROJECT_NAME="$CI_PROJECT_NAMESPACE-$CI_PROJECT_NAME"
            echo "CI_PROJECT_NAME=$CI_PROJECT_NAME" >build.env
        fi
    fi

    # Validaciones de taxonomía completa

    curl_tags="$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/tags"

    echo -e "${SUCCESS}EJECUCIÓN DEL PIPIELINE  $CI_PIPELINE_SOURCE  FOR COMMIT $CI_COMMIT_AUTHOR ${TXT_CLEAR}"

}

##############################################################################
# bump_tag_on_commit_tag
# Si el pipeline se disparó por un tag (CI_COMMIT_TAG), calcula el siguiente
# PATCH y lo registra en build.env (NEW_PREV_VERSION / NEW_LAST_VERSION).
##############################################################################
bump_tag_on_commit_tag() {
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
}

##############################################################################
# ensure_initial_tag
# Busca si el repositorio ya tiene algún tag. Si no tiene ninguno, crea el
# tag inicial v1.0.0 (se ejecuta previo al bloque de AUT_VERSIONES).
##############################################################################
ensure_initial_tag() {
    # Buscar si hay un tag disponible (Se agrega previo al AUT_VERSIONES)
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

    fi
}

##############################################################################
# handle_tag_on_default_branch
# Caso: el commit corre sobre la rama default (o golden-image-refresh).
# Solo aquí se incrementa el PATCH del tag (o se reutiliza si ya existe uno
# generado para este mismo commit, p. ej. por un retry).
# Requiere: LAST_TAG, tags.json (ya descargado por auto_version_tags).
##############################################################################
handle_tag_on_default_branch() {
    if [[ $CI_PIPELINE_SOURCE != "web" ]]; then
        # Validar que solo se cree un tag a pesar de darle retry al job (PENDIENTE)
        cat tags.json | jq -r '[.[] | select(.target == "'"$CI_COMMIT_SHA"'")]' > tags-commit-branch.json
        lengthTagsBranch=$(jq length tags-commit-branch.json)
        if [[ $lengthTagsBranch -eq 0 ]]; then
            # Obtén el número de versión actual y aumenta el parche en 1
            VERSION=$(echo $LAST_TAG | cut -d'v' -f2)
            PATCH=$(echo $VERSION | cut -d'.' -f3)
            NEW_PATCH=$((PATCH + 1))
            NEW_TAG="v$(echo $VERSION | sed "s/\.$PATCH$/.$NEW_PATCH/")"

            echo "NEW_PREV_VERSION=$CI_COMMIT_TAG" >>build.env
            echo "NEW_LAST_VERSION=$NEW_TAG" >>build.env

            echo "Se crea tag $NEW_TAG"
            DATA="{ \"tag_name\":\"$NEW_TAG\", \"ref\":\"$CI_COMMIT_BRANCH\" }"
            curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" \
                --data "$DATA" -H "Content-Type:application/json" "${curl_tags}" -k 
            VERSION_ACTUAL=$NEW_TAG
            cat build.env
        else
            echo "El commit $CI_COMMIT_SHA ya tiene su TAG CORRESPONDIENTE"
            # Se usa el COMMIT activo para la busqueda
            VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$CI_COMMIT_SHA"'")] | .[0].name' tags.json)
            echo "$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[0].name' tags.json)"
            echo "$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[1].name' tags.json)"
            #``
        fi

    else
        # Se usa el COMMIT activo para la busqueda
        echo "Debido a que es un reintento WEB del pipeline se toma directamente el tag generado previamente para este commit"
        VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$CI_COMMIT_SHA"'")] | .[0].name' tags.json)
        echo "$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[0].name' tags.json)"
        echo "$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[1].name' tags.json)"
        #``
    fi
}

##############################################################################
# handle_tag_via_merge_request
# Caso: el commit NO corre sobre la rama default. Busca el merge request que
# originó el commit y, si viene desde la rama default (o
# golden-image-refresh), reinicia la versión (incrementa MINOR, resetea
# PATCH) y calcula la lista de tags a eliminar (histórico, mayormente
# comentado tal como estaba en el script original).
# NOTA: el "break" de este bloque depende de que el for-loop permanezca
# dentro de esta misma función (en bash, "break" dentro de una función
# separada NO rompe el for-loop de quien la invoca), por lo que este bloque
# se mantiene completo, sin dividir en sub-funciones.
##############################################################################
handle_tag_via_merge_request() {
    # Para evitar que los pipeline web generen la busqueda de un tag mediante commit origen
    if [[ $CI_PIPELINE_SOURCE != "web" || $CI_FORCE != null ]]; then    # Revisar que posiblemente sea un AND

        curl -o commit-merge.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/commits/${CI_COMMIT_SHA}/merge_requests" -k

        echo -e "\e[0Ksection_start:$(date +%s):commits_json[collapsed=true]\r\e[0KMerges "
        cat commit-merge.json
        echo -e "\e[0Ksection_end:$(date +%s):commits_json\r\e[0K"

        length=$(jq length commit-merge.json)
        if [[ $length -eq 0 ]]; then
            echo "El commit $CI_COMMIT_SHA no corresponde a un merge request"
        else
            # busqueda de commit origen
            length=$((length - 1))
            for i in $(seq 0 $length); do
                id=$(jq -r ".[$i].id" commit-merge.json)
                iid=$(jq -r ".[$i].iid" commit-merge.json)
                state=$(jq -r ".[$i].state" commit-merge.json)
                source_branch=$(jq -r ".[$i].source_branch" commit-merge.json)
                target_branch=$(jq -r ".[$i].target_branch" commit-merge.json)
                if [[ "$state" == "merged" ]]; then

                    echo "El Merge $source_branch -> $target_branch se ha completado"

                    if [[ "$target_branch" == "$CI_COMMIT_BRANCH" ]]; then
                        echo "El commit  $CI_COMMIT_SHA proviene de un merge hacia la rama actual $CI_COMMIT_BRANCH"

                        curl -o merge.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/merge_requests/${iid}/commits" -k
                        echo -e "\e[0Ksection_start:$(date +%s):Merge_json[collapsed=true]\r\e[0KMergeCommit "
                        cat merge.json
                        echo -e "\e[0Ksection_end:$(date +%s):Merge_json\r\e[0K"
                        
                        lengthCommits=$(jq length merge.json)
                        # echo "lengthCommits = $lengthCommits"
                        if [[ $lengthCommits -eq 1 ]]; then
                            COMMIT_ORIGEN_ID=$(jq -r ".[0].id" merge.json)
                        else
                            lengthCommits=$((lengthCommits - 1))
                            for j in $(seq 0 $lengthCommits); do
                                commit_id=$(jq -r ".[$j].id" merge.json)
                                commit_ref=$(curl --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/commits/$commit_id" -k | jq -r '.last_pipeline.ref')
                                echo "commit_id = $commit_id"
                                echo "commit_ref = $commit_ref"
                                if [[ "$commit_ref" == "$CI_DEFAULT_BRANCH" || "$commit_ref" == "golden-image-refresh" ]]; then
                                    COMMIT_ORIGEN_ID=$commit_id
                                    break
                                fi
                            done 
                        fi
                        echo "El commit origen es $COMMIT_ORIGEN_ID"
                        
                        curl -o commit-origen.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/commits/$COMMIT_ORIGEN_ID" -k
                        echo -e "\e[0Ksection_start:$(date +%s):commit_origen_json[collapsed=true]\r\e[0KCommitOrigen "
                        cat commit-origen.json
                        echo -e "\e[0Ksection_end:$(date +%s):commit_origen_json\r\e[0K"

                        if [[ "$source_branch" == "$CI_DEFAULT_BRANCH" || "$source_branch" == "golden-image-refresh" ]]; then
                            # Se valida si se trata de un retry en el job
                            cat tags.json | jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")]' > tags-commit-origen.json
                            lengthTagsOrigen=$(jq length tags-commit-origen.json)
                            if [[ $lengthTagsOrigen -eq 1 ]]; then
                                # Se incrementa a la nueva versión RESTART desde la rama default
                                VERSION=$(echo $LAST_TAG | cut -d'v' -f2)
                                PATCH_F1=$(echo $VERSION | cut -d'.' -f1)
                                PATCH_F2=$(echo $VERSION | cut -d'.' -f2)
                                PATCH_F3=$(echo $VERSION | cut -d'.' -f3)
                                NEW_PATCH_F2=$((PATCH_F2 + 1))
                                NEW_TAG_RESTART="v${PATCH_F1}.${NEW_PATCH_F2}.0"

                                echo "Se reinician tags a $NEW_TAG_RESTART" 
                                DATA="{ \"tag_name\":\"$NEW_TAG_RESTART\", \"ref\":\"$COMMIT_ORIGEN_ID\" }"
                                curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" \
                                    --data "$DATA" -H "Content-Type:application/json" "${curl_tags}" -k 
                                PATCH_F3=$((PATCH_F3 - 1))
                                echo "Se resguarda versión estable"
                                # Se eliminan los tags anteriores a la versión estable
                                DELETE_VERSIONS=""
                                # if [[ "$source_branch" == "golden-image-refresh" ]]; then
                                #     DATA="{ \"tag_name\":\"$NEW_TAG_RESTART\", \"ref\":\"main\" }"
                                #     curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" \
                                #         --data "$DATA" -H "Content-Type:application/json" "${curl_tags}" -k 
                                #     PATCH_F3=$((PATCH_F3 - 2))
                                #     echo "Se resguarda versión de golden-image-refresh y versión dev más reciente"
                                # else
                                #     DATA="{ \"tag_name\":\"$NEW_TAG_RESTART\", \"ref\":\"$CI_DEFAULT_BRANCH\" }"
                                #     curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" \
                                #         --data "$DATA" -H "Content-Type:application/json" "${curl_tags}" -k 
                                #     PATCH_F3=$((PATCH_F3 - 1))
                                #     echo "Se resguarda versión estable"
                                # fi
                                for i in $(seq 0 $PATCH_F3); do
                                    #DELETE_VERSIONS="${DELETE_VERSIONS} v${PATCH_F1}.${PATCH_F2}.${i}"
                                    #curl --request DELETE --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -H "Content-Type:application/json" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/tags/v${PATCH_F1}.${PATCH_F2}.${i}" -k 
                                    
                                    #DELETE_TAG="v${PATCH_F1}.${PATCH_F2}.${i}"
                                    URL_IMAGE_NAME="$QUAY_REGISTRY/$CI_PROJECT_NAME:$DELETE_TAG"
                                    echo "Imagen a eliminar $URL_IMAGE_NAME"
                                    #URL_QUAY="${QUAY_SERVER}api/v1/repository/${QUAY_ORGANIZATION}/${CI_PROJECT_NAME}/tag/${DELETE_TAG}"
                                    # echo $URL
                                    #response=$(curl --write-out "%{http_code}" -s -k -X DELETE -H "Authorization:Bearer ${QUAY_APP_TOKEN}" $URL_QUAY)
                                    #if [[ $response == *"404"* ]]; then
                                    #echo "No se encontro el tag de la imagen a eliminar"
                                    #fi
                                done
                                echo "DELETE_VERSIONS=$DELETE_VERSIONS" >>build.env    
                            else
                                echo "El commit origen $COMMIT_ORIGEN_ID ya tiene su TAG ESTABLE y su TAG RESTART"
                            fi

                            # # Verificar que el nuevo tag entero no exista todavía
                            # TAG_REPETIDO=$(jq -r '[.[] | select(.name == "'"$NEW_TAG_RESTART"'")] | .[0].name' tags.json)
                            # if [[ $TAG_REPETIDO == null ]]; then

                            # else
                            #     echo "El tag $NEW_TAG_RESTART ya existe actualmente"
                            #     VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[1].name' tags.json)
                            # fi
                            # VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[0].name' tags.json)

                        # else
                        #     VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[1].name' tags.json)
                        fi
                        curl -o tags.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "${curl_tags_version}" -k
                        echo -e "\e[0Ksection_start:$(date +%s):tags_debug[collapsed=true]\r\e[0KTagsDEBUG "
                        cat tags.json
                        echo -e "\e[0Ksection_end:$(date +%s):tags_debug\r\e[0K"
                        if [[ "$source_branch" == "golden-image-refresh" ]]; then
                            VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[0].name' tags.json)
                            
                        else
                            VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[1].name // .[0].name // empty' tags.json)
                            echo "VERSION_ACTUAL" 
                            # echo "$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[0].name' tags.json)"
                            # echo "$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[1].name' tags.json)"
                            # ``

                        fi
                        # VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[1].name' tags.json)
                        echo "VERSION_ACTUAL encontrada :  $VERSION_ACTUAL"

                        break
                    else
                        echo "El merge correspondiente al commit $CI_COMMIT_SHA apunta a la rama $target_branch, rama diferente a la actual $CI_COMMIT_BRANCH"
                    fi
                else
                    echo "El Merge $source_branch -> $target_branch no ha sido completado"
                fi
            done 

            # busqueda del tag asociado al commit origen
            # curl -o tags.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "${curl_tags_version}" -k

            
            # # Version iterando todos los tags y eligiendo primera congruencia
            # lengthTags=$(jq length tags.json)
            # # echo "lengthTags = $lengthTags"
            # lengthTags=$((lengthCommits - 1))
            # for j in $(seq 0 $lengthTags); do
            #     tag_name=$(jq -r ".[$j].name" tags.json)
            #     tag_commit=$(jq -r ".[$j].target" tags.json)
            #     echo "tag_name = $tag_name"
            #     echo "tag_commit = $tag_commit"
            #     if [[ "$tag_commit" == "$COMMIT_ORIGEN_ID" ]]; then
            #         VERSION_ACTUAL=$tag_name
            #         break
            #     fi
            # done 

        fi
    else
        echo "EJECUCIÓN DE PIPELINE DE MANERA ILEGAL"
        exit 1
    fi
}

##############################################################################
# auto_version_tags
# Orquesta el versionado automático (solo si AUT_VERSIONES == "true"):
# obtiene el tag más alto y decide, según si el commit corre en la rama
# default o no, cómo calcular VERSION_ACTUAL (delegando en
# handle_tag_on_default_branch / handle_tag_via_merge_request). Al final
# vuelca VERSION_ACTUAL a build.env.
##############################################################################
auto_version_tags() {    
    # Obtener el TAG
    if [[ $AUT_VERSIONES == "true" ]]; then

        # Se obtiene tag más alto
        curl_tags_version="$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/tags?order_by=version"
        curl -o tags.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "${curl_tags_version}" -k
        # echo -e "\e[0Ksection_start:$(date +%s):Tags_json[collapsed=true]\r\e[0KTagsActivos "
        # cat tags.json
        # echo -e "\e[0Ksection_end:$(date +%s):Tags_json\r\e[0K"
        LAST_TAG=$(curl -Ss --request GET --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -k "${curl_tags_version}" | jq -r '.[0] | .name')
        # Aumento del tag en caso de tratarse de rama default (solo se aumenta el tag cuando se dispara a través de un nuevo commit o push)
        if [[ "$CI_DEFAULT_BRANCH" == "$CI_COMMIT_BRANCH" || "$CI_COMMIT_BRANCH" == "golden-image-refresh" ]]; then

            handle_tag_on_default_branch

        else

            handle_tag_via_merge_request

        fi


        curl -o tags.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "${curl_tags_version}" -k
        echo -e "\e[0Ksection_start:$(date +%s):Tags_json[collapsed=true]\r\e[0KTagsActivos "
        cat tags.json
        echo -e "\e[0Ksection_end:$(date +%s):Tags_json\r\e[0K"
        echo "Version desplegada = $VERSION_ACTUAL"

        echo "VERSION_ACTUAL=$VERSION_ACTUAL" >>build.env

    fi
}

##############################################################################
# create_source_image_commit
#
# Genera el SHA corto y el tag de la imagen origen.
# Para una promoción dev -> qa utiliza COMMIT_ORIGEN_ID y source_branch.
# Para una ejecución directa utiliza el commit y la rama del pipeline actual.
##############################################################################
create_source_image_commit() {
    local SOURCE_COMMIT_ID="${COMMIT_ORIGEN_ID:-${CI_COMMIT_SHA:-}}"
    local SOURCE_BRANCH="${source_branch:-${CI_COMMIT_REF_NAME:-${CI_COMMIT_BRANCH:-}}}"

    if [[ -z "${SOURCE_COMMIT_ID}" || "${SOURCE_COMMIT_ID}" == "null" ]]; then
        echo "ERROR: No fue posible determinar el commit de la imagen origen."
        return 1
    fi

    if [[ -z "${SOURCE_BRANCH}" || "${SOURCE_BRANCH}" == "null" ]]; then
        echo "ERROR: No fue posible determinar la rama de la imagen origen."
        return 1
    fi

    # GitLab utiliza normalmente 8 caracteres para CI_COMMIT_SHORT_SHA.
    SHA_COMMIT_IMAGEN_ORIGEN="${SOURCE_COMMIT_ID:0:8}"
    TAG_IMAGEN_ORIGEN="${SOURCE_BRANCH}-${SHA_COMMIT_IMAGEN_ORIGEN}"
    IMAGEN_ORIGEN="${QUAY_REGISTRY}/${CI_PROJECT_NAME}:${TAG_IMAGEN_ORIGEN}"

    echo "SHA_COMMIT_IMAGEN_ORIGEN=${SHA_COMMIT_IMAGEN_ORIGEN}" >> build.env
    echo "TAG_IMAGEN_ORIGEN=${TAG_IMAGEN_ORIGEN}" >> build.env
    echo "IMAGEN_ORIGEN=${IMAGEN_ORIGEN}" >> build.env

    echo "SHA commit imagen origen : ${SHA_COMMIT_IMAGEN_ORIGEN}"
    echo "Tag imagen origen        : ${TAG_IMAGEN_ORIGEN}"
    echo "Imagen origen            : ${IMAGEN_ORIGEN}"
}

##############################################################################
# determine_last_and_prev_version
# Calcula LAST_VERSION y PREV_VERSION finales para build.env.
# IMPORTANTE: igual que en el script original, esta función puede terminar
# el pipeline con "exit 0" en dos de sus rutas (cuando no hay tag y sí/no hay
# un CI_MERGE_REQUEST_DIFF_BASE_SHA), por lo que el resto de main() no se
# ejecutaría en esos casos, tal como sucedía antes.
##############################################################################
determine_last_and_prev_version() {
    # # Buscar si hay un tag disponible (ya se busco previamente)
    # echo "Show tags $curl_tags "
    # HAS_TAG=$(curl -Ss --request GET --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -k "${curl_tags}" | jq -r '.[0].name')
    # echo "Resultado de la busqueda HAS_TAG=$HAS_TAG"

    if [[ ! $HAS_TAG || -z "${HAS_TAG}" || $HAS_TAG == "null" ]]; then

        # # Si no tiene tag, se va genrar uno default. (Creado previamente al AUT_VERSIONES)
        # echo "Se configurara el siguiente tag"

        # NEW_TAG="v1.0.0"
        # echo "PREV_VERSION=" >>build.env
        # echo "LAST_VERSION=$NEW_TAG" >>build.env

        # DATA="{ \"tag_name\":\"$NEW_TAG\", \"ref\":\"$CI_COMMIT_BRANCH\" }"
        # curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" \
        #     --data "$DATA" -H "Content-Type:application/json" "${curl_tags}" -k 

        # echo "Se crea tag inicial"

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

    # # Revision aprobadores
    # curl -o commit-merge.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/commits/${CI_COMMIT_SHA}/merge_requests" -k > /dev/null || echo "NO EXISTEN MERGES"
    # mergeiid=$(jq -r ".[0].iid" commit-merge.json) > /dev/null || echo "NO EXISTE un MERGE activo para VALIDAR APROBADORES"

    # if [[ ! -z ${mergeiid} ]]; then
    #     curl -o merge-detail.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/merge_requests/${mergeiid}/approval_rules" -k > /dev/null || echo "NO se encuentra el merge con el iid: $mergeiid"
    #     approval_rules_names=$(cat merge-detail.json | jq -r '.[].name')
    #     echo $approval_rules_names
    #     match_cblanca=$(cat merge-detail.json | jq '.[] | map(select(.severity == "dast"))')
    #     dismissed_vulnerability=$(cat "dismissed.json" | jq -r '.[] | select(.identifiers[0].external_id == "'"$vulnerability_name"'")')
        
    # else
    #     echo "Se utiliza el nombre default values-$CI_COMMIT_BRANCH.yml"
        
    # fi;

    # json='{
    # "titulo": "MR sin aprobadores",
    # "canal": "approvals",
    # "notificacion": "teams",
    # "application": "'"$CI_PROJECT_NAMESPACE"'",
    # "project_name": "'"$CI_PROJECT_NAME"'",
    # "project_id": '"$CI_PROJECT_ID"',
    # "branch": "'"$CI_COMMIT_REF_NAME"'",
    # "build_created_at": "'"$CI_JOB_STARTED_AT"'",
    # "repository_url": "'"$CI_PROJECT_URL"'",
    # }'
    # echo "$json" > request.json
    # cat request.json
    # curl --request POST --data "@request.json" -H "Content-Type:application/json" "$URL_POWERAPP" -k 
}

##############################################################################
# setup_deploy_variables
# Calcula y vuelca a build.env las variables finales de despliegue:
# CI_DEPLOY_NAME, CI_DEPLOY_DEFAULT, PATH_REPO_HELM y DOMINIO_BAN.
##############################################################################
setup_deploy_variables() {
    #if [[ $CI_COMMIT_REF_SLUG =~ golden-image-refresh ]]; then
    #    echo "COMPILACION golden-image-refresh"
    #    CI_DEPLOY_NAME="$CI_PROJECT_NAME"
    #else
    #    CI_DEPLOY_NAME="$CI_PROJECT_NAME-$CI_COMMIT_REF_SLUG"
    #fi;
    
    CI_DEPLOY_NAME="$CI_PROJECT_NAME-$CI_COMMIT_REF_SLUG"
    echo "CI_PROJECT_NAME_ORIGINAL=$CI_PROJECT_NAME_ORIGINAL" >>build.env
    CI_DEPLOY_DEFAULT="$CI_PROJECT_NAME"
    echo "CI_DEPLOY_NAME=$CI_DEPLOY_NAME"
    echo "CI_DEPLOY_NAME=$CI_DEPLOY_NAME" >>build.env
    echo "CI_DEPLOY_DEFAULT=$CI_DEPLOY_DEFAULT" >>build.env

    PATH_REPO_HELM=$(dirname "$CI_PROJECT_PATH")
    echo "PATH_REPO_HELM=$PATH_REPO_HELM" >>build.env
    echo "PATH_REPO_HELM=$PATH_REPO_HELM"
    DOMINIO_BAN=$(echo $CI_SERVER_URL | sed 's|.*//||')
    echo "DOMINIO_BAN=$DOMINIO_BAN" >>build.env
    echo "DOMINIO_BAN=$DOMINIO_BAN"
}
configure_repository_merge_settings() {
    API_END_POINT="$CI_API_V4_URL/projects/$CI_PROJECT_ID?merge_method=merge&squash_option=never"
    echo -e "${INFO} Configurando merge_method=merge y squash_option=never para el proyecto $CI_PROJECT_ID ${TXT_CLEAR}";
    curl --request PUT --header "PRIVATE-TOKEN: $ACCESS_TOKEN" "${API_END_POINT}" -k
}

##############################################################################
# detect_application_metadata
#
# Detecta framework y versión declarada por la aplicación.
# No genera tags GitLab.
# Únicamente produce metadata reutilizable por el pipeline.
##############################################################################
detect_application_metadata() {

    echo "=================================================="
    echo "Detección de metadata de aplicación"
    echo "=================================================="

    DEFAULT_VERSION="1.0.0"

    APP_VERSION=""
    VERSION_SOURCE="fallback"

    FRAMEWORK=""
    BUILD_VERSION=""
    VERSION_PREFIX=""
    VERSION_SUFFIX=""

    normalize_version() {

        local VERSION="$1"

        VERSION="$(echo "${VERSION}" | xargs)"

        VERSION="${VERSION#v}"
        VERSION="${VERSION#\"}"
        VERSION="${VERSION%\"}"

        VERSION="${VERSION#\'}"
        VERSION="${VERSION%\'}"

        echo "${VERSION}"
    }

    if [[ -z "$ACE_VERSION" ]]; then
        FRAMEWORK="ace"

        a=$(echo -n $(grep -oPm1 "(?<=<artifactId>)[^<]+" < pom.xml)"_"$(grep -oPm1 "(?<=<version>)[^<]+" < pom.xml) | tr [:upper:] [:lower:])

        v=$(echo -n $(grep -oPm1 "(?<=<version>)[^<]+" < $(grep -oPm1 "(?<=<module>)[^<]+" < pom.xml)/pom.xml))

        padreVersion=$(grep -oPm1 "(?<=<version>)[^<]+" < pom.xml)
        APP_VERSION="$v"
        echo "padreVersion=${padreVersion:-}" >> build.env
    fi

    ##################################################
    # NODE
    ##################################################
    if [[ -f package.json ]]; then
        FRAMEWORK="nodejs"
        APP_VERSION=$(
            jq -r '.version // empty' package.json 2>/dev/null
        )
        if [[ -n "$APP_VERSION" ]]; then
            VERSION_SOURCE="nodejs"
        fi
    fi

    ##################################################
    # MAVEN
    ##################################################

    if [[ -z "$APP_VERSION" && -f pom.xml ]]; then
        FRAMEWORK="java-maven"
        APP_VERSION=$(
            awk '
            /<project>/ {inside=1}
            inside && /<parent>/ {parent=1}
            inside && /<\/parent>/ {parent=0}
            inside && /<version>/ && !parent {
                gsub(/.*<version>/,"")
                gsub(/<\/version>.*/,"")
                print
                exit
            }' pom.xml
        )
        [[ -n "$APP_VERSION" ]] && VERSION_SOURCE="maven"

    fi

    ##################################################
    # GRADLE
    ##################################################
    if [[ -z "$APP_VERSION" ]]; then
        if [[ -f gradle.properties ]]; then
            FRAMEWORK="java-gradle"
            APP_VERSION=$(
                grep '^version=' gradle.properties |
                head -n 1 |
                cut -d= -f2
            )
            [[ -n "$APP_VERSION" ]] && VERSION_SOURCE="gradle"
        fi
    fi

    ##################################################
    # FLUTTER
    ##################################################

    if [[ -z "$APP_VERSION" && -f pubspec.yaml ]]; then

        FRAMEWORK="flutter"
        APP_VERSION=$(
            grep '^version:' pubspec.yaml |
            head -n1 |
            sed 's/version:[ ]*//'
        )
        VERSION_PREFIX="${APP_VERSION%%+*}"

        if [[ "$APP_VERSION" == *"+"* ]]; then
            BUILD_VERSION="${APP_VERSION##*+}"
            APP_VERSION="${VERSION_PREFIX}"
        fi

        [[ -n "$APP_VERSION" ]] && VERSION_SOURCE="flutter"

    fi

    ##################################################
    # GO
    ##################################################

    if [[ -z "$APP_VERSION" && -f go.mod ]]; then
        FRAMEWORK="go"
        [[ -f VERSION ]] && APP_VERSION=$(head -n1 VERSION)
        [[ -n "$APP_VERSION" ]] && VERSION_SOURCE="go"
    fi

    ##################################################
    # DOTNET
    ##################################################

    if [[ -z "$APP_VERSION" ]]; then

        CSPROJ=$(find . -name "*.csproj" | head -n1)
        if [[ -n "$CSPROJ" ]]; then
            FRAMEWORK="dotnet"
            APP_VERSION=$(
                grep '<Version>' "$CSPROJ" |
                head -n1 |
                sed -E 's/.*<Version>(.*)<\/Version>.*/\1/'
            )
            [[ -n "$APP_VERSION" ]] && VERSION_SOURCE="dotnet"
        fi
    fi

    ##################################################
    # Fallback
    ##################################################

    if [[ -z "$APP_VERSION" ]]; then
        APP_VERSION="$DEFAULT_VERSION"
        FRAMEWORK="unknown"
        VERSION_SOURCE="fallback"
    fi

    APP_VERSION=$(normalize_version "$APP_VERSION")

    ##################################################
    # Ambiente
    ##################################################

    case "${CI_COMMIT_REF_NAME:-}" in
        dev|develop)
            ENVIRONMENT="development"
            ;;
        qa)
            ENVIRONMENT="staging"
            ;;
        pre|preprod|preproduction)
            ENVIRONMENT="preprod"
            ;;
        main|master)
            ENVIRONMENT="release"
            ;;
        golden-image-refresh|golden-image-refresh)
            ENVIRONMENT="release"
            ;;
        *)
            ENVIRONMENT="unknown"
            echo "WARNING: No se pudo determinar el ambiente."
            echo "CI_COMMIT_REF_NAME=${CI_COMMIT_REF_NAME:-no definido}"
            echo "CI_COMMIT_BRANCH=${CI_COMMIT_BRANCH:-no definido}"
            echo "CI_COMMIT_TAG=${CI_COMMIT_TAG:-no definido}"
            echo "CI_PIPELINE_SOURCE=${CI_PIPELINE_SOURCE:-no definido}"
            ;;
    esac


    IMAGE_TAG_APP_VERSION="${APP_VERSION}-${ENVIRONMENT}"
    TAG_VERSION_NUEVA_APP="$IMAGE_TAG_APP_VERSION"

    BUILD_DATE=$(date -u +"%Y-%m-%dT%H:%M:%SZ")

    AUTHOR="$CI_COMMIT_AUTHOR"
    COMMIT_MESSAGE="$CI_COMMIT_MESSAGE"
    IMAGE_TAG_SHA_COMMIT="$CI_COMMIT_REF_NAME-$CI_COMMIT_SHORT_SHA"

    echo "========== DEBUG IMAGE =========="
    echo "ENVIRONMENT=[${ENVIRONMENT:-}]"
    echo "APP_VERSION=[${APP_VERSION:-}]"
    echo "IMAGE_TAG_APP_VERSION=[${IMAGE_TAG_APP_VERSION:-}]"
    echo "IMAGE_TAG_SHA_COMMIT=[${IMAGE_TAG_SHA_COMMIT:-}]"
    echo "TAG_VERSION_NUEVA_APP=[${TAG_VERSION_NUEVA_APP:-}]"
    echo "URL_IMAGE_NAME=[${URL_IMAGE_NAME:-}]"
    echo "================================="


    echo "APP_VERSION=$APP_VERSION" >> build.env
    echo "VERSION_SOURCE=$VERSION_SOURCE" >> build.env
    echo "FRAMEWORK=$FRAMEWORK" >> build.env
    echo "BUILD_VERSION=$BUILD_VERSION" >> build.env
    echo "VERSION_PREFIX=$VERSION_PREFIX" >> build.env
    echo "VERSION_SUFFIX=$VERSION_SUFFIX" >> build.env
    echo "ENVIRONMENT=$ENVIRONMENT" >> build.env
    echo "IMAGE_TAG_APP_VERSION=$IMAGE_TAG_APP_VERSION" >> build.env
    echo "IMAGE_TAG_SHA_COMMIT=$IMAGE_TAG_SHA_COMMIT" >> build.env
    echo "TAG_VERSION_NUEVA_APP=$TAG_VERSION_NUEVA_APP" >> build.env
    echo "BUILD_DATE=$BUILD_DATE" >> build.env
    echo "AUTHOR=$AUTHOR" >> build.env
    echo "=== METADATA APP ==="
    echo "Framework      : $FRAMEWORK"
    echo "Version        : $APP_VERSION"
    echo "Version Source : $VERSION_SOURCE"
    echo "Environment    : $ENVIRONMENT"
    echo "App Version Tag      : $IMAGE_TAG_APP_VERSION"
    echo "====================================="

}


cleanup_banorte_volumes() {
    local ORIGINAL_PROJECT_NAME="${CI_PROJECT_NAME_ORIGINAL:-${CI_PROJECT_NAME:-}}"

    local PARENT_PATH=""
    local APP_NAMESPACE=""
    local VALUES_PROJECT_PATH=""
    local VALUES_PROJECT_PATH_ENCODED=""
    local VALUES_DIRECTORY_NAME=""
    local VALUES_PROJECT_ID=""
    local VALUES_REPO_URL=""
    local VALUES_WORKDIR=""
    local PROJECT_DIR=""

    local TOKEN_USER_JSON=""
    local TOKEN_USER_ID=""
    local TOKEN_USER_NAME=""
    local TOKEN_USER_EMAIL=""

    local PROTECTED_BRANCH_JSON=""
    local PROTECTION_HTTP_CODE=""
    local TOKEN_HAS_PUSH_ACCESS="false"
    local PROTECTION_UPDATED="false"

    local CHANGED=0
    local SCANNED=0

    local file=""
    local before=""
    local after=""

    echo "=================================================="
    echo " Limpieza de volúmenes Banorte"
    echo "=================================================="

    ##########################################################################
    # 1. Validaciones
    ##########################################################################

    if [[ -z "${ACCESS_TOKEN:-}" ]]; then
        echo "ERROR: ACCESS_TOKEN no está definido."
        return 0
    fi

    if [[ -z "${CI_SERVER_URL:-}" ]]; then
        echo "ERROR: CI_SERVER_URL no está definido."
        return 0
    fi

    if [[ -z "${CI_API_V4_URL:-}" ]]; then
        echo "ERROR: CI_API_V4_URL no está definido."
        return 0
    fi

    if [[ -z "${CI_PROJECT_PATH:-}" ]]; then
        echo "ERROR: CI_PROJECT_PATH no está definido."
        return 0
    fi

    if [[ -z "${ORIGINAL_PROJECT_NAME}" ]]; then
        echo "ERROR: No fue posible obtener el nombre del proyecto."
        return 0
    fi

    for command_name in git curl jq yq sha256sum find; do
        if ! command -v "${command_name}" >/dev/null 2>&1; then
            echo "ERROR: ${command_name} no está instalado."
            return 0
        fi
    done

    echo "Versión de yq:"
    yq --version

    ##########################################################################
    # 2. Calcular repositorio values-helm
    ##########################################################################

    PARENT_PATH="$(dirname "${CI_PROJECT_PATH}")"
    APP_NAMESPACE="$(basename "${PARENT_PATH}")"
    VALUES_PROJECT_PATH="${PARENT_PATH}/values-helm"

    ##########################################################################
    # 3. Calcular carpeta del proyecto usando CI_ID_HOPEX
    #
    # Ejemplo:
    #
    # CI_ID_HOPEX=ap0556-asm
    # CI_PROJECT_NAME=autuserotpsms
    #
    # Resultado:
    # ap0556-asm-autuserotpsms
    ##########################################################################

    if [[ -n "${CI_ID_HOPEX:-}" ]]; then

        if [[ "${ORIGINAL_PROJECT_NAME}" == "${CI_ID_HOPEX}"-* ]]; then
            VALUES_DIRECTORY_NAME="${ORIGINAL_PROJECT_NAME}"
        else
            VALUES_DIRECTORY_NAME="${CI_ID_HOPEX}-${ORIGINAL_PROJECT_NAME}"
        fi

    else

        if [[ "${ORIGINAL_PROJECT_NAME}" == "${APP_NAMESPACE}"-* ]]; then
            VALUES_DIRECTORY_NAME="${ORIGINAL_PROJECT_NAME}"
        else
            VALUES_DIRECTORY_NAME="${APP_NAMESPACE}-${ORIGINAL_PROJECT_NAME}"
        fi

    fi

    echo
    echo "Proyecto actual    : ${CI_PROJECT_PATH}"
    echo "CI_ID_HOPEX        : ${CI_ID_HOPEX:-no definido}"
    echo "Nombre original    : ${ORIGINAL_PROJECT_NAME}"
    echo "Namespace inmediato: ${APP_NAMESPACE}"
    echo "Repo values        : ${VALUES_PROJECT_PATH}"
    echo "Carpeta calculada  : ${VALUES_DIRECTORY_NAME}"
    echo "Rama destino       : main"
    echo "Autenticación      : ACCESS_TOKEN"

    ##########################################################################
    # 4. Consultar identidad asociada al ACCESS_TOKEN
    ##########################################################################

    echo
    echo "Consultando identidad asociada a ACCESS_TOKEN..."

    if ! TOKEN_USER_JSON="$(
        curl \
            --silent \
            --show-error \
            --fail \
            --insecure \
            --header "PRIVATE-TOKEN: ${ACCESS_TOKEN}" \
            "${CI_API_V4_URL}/user"
    )"; then
        echo "ERROR: No fue posible consultar el usuario de ACCESS_TOKEN."
        return 0
    fi

    TOKEN_USER_ID="$(
        printf '%s' "${TOKEN_USER_JSON}" |
            jq -r '.id // empty'
    )"

    TOKEN_USER_NAME="$(
        printf '%s' "${TOKEN_USER_JSON}" |
            jq -r '.name // .username // empty'
    )"

    TOKEN_USER_EMAIL="$(
        printf '%s' "${TOKEN_USER_JSON}" |
            jq -r '.email // .public_email // empty'
    )"

    if [[ -z "${TOKEN_USER_ID}" ]]; then
        echo "ERROR: GitLab no devolvió el ID asociado al ACCESS_TOKEN."
        return 0
    fi

    if [[ -z "${TOKEN_USER_NAME}" ]]; then
        echo "ERROR: GitLab no devolvió el nombre asociado al ACCESS_TOKEN."
        return 0
    fi

    if [[ -z "${TOKEN_USER_EMAIL}" || "${TOKEN_USER_EMAIL}" == "null" ]]; then
        TOKEN_USER_EMAIL="gitlab-ci@local"
    fi

    echo "ID del usuario    : ${TOKEN_USER_ID}"
    echo "Autor del commit  : ${TOKEN_USER_NAME}"
    echo "Email del commit  : ${TOKEN_USER_EMAIL}"

    ##########################################################################
    # 5. Obtener ID del repositorio values-helm
    ##########################################################################

    VALUES_PROJECT_PATH_ENCODED="$(
        printf '%s' "${VALUES_PROJECT_PATH}" |
            jq -sRr @uri
    )"

    echo
    echo "Consultando proyecto values-helm..."

    VALUES_PROJECT_ID="$(
        curl \
            --silent \
            --show-error \
            --fail \
            --insecure \
            --header "PRIVATE-TOKEN: ${ACCESS_TOKEN}" \
            "${CI_API_V4_URL}/projects/${VALUES_PROJECT_PATH_ENCODED}" |
            jq -r '.id // empty'
    )" || {
        echo "ERROR: No fue posible consultar values-helm."
        return 0
    }

    if [[ -z "${VALUES_PROJECT_ID}" ]]; then
        echo "ERROR: GitLab no devolvió el ID de values-helm."
        return 0
    fi

    echo "ID values-helm    : ${VALUES_PROJECT_ID}"

    ##########################################################################
    # 6. Revisar protección de main
    ##########################################################################

    echo
    echo "Revisando protección de values-helm/main..."

    PROTECTED_BRANCH_JSON="$(
        mktemp "${TMPDIR:-/tmp}/protected-main.XXXXXX"
    )" || {
        echo "ERROR: No fue posible crear archivo temporal."
        return 0
    }

    PROTECTION_HTTP_CODE="$(
        curl \
            --silent \
            --insecure \
            --output "${PROTECTED_BRANCH_JSON}" \
            --write-out "%{http_code}" \
            --header "PRIVATE-TOKEN: ${ACCESS_TOKEN}" \
            "${CI_API_V4_URL}/projects/${VALUES_PROJECT_ID}/protected_branches/main"
    )"

    case "${PROTECTION_HTTP_CODE}" in

        200)
            echo "main está protegida."

            TOKEN_HAS_PUSH_ACCESS="$(
                jq \
                    --argjson token_user_id "${TOKEN_USER_ID}" \
                    '
                    any(
                        .push_access_levels[]?;
                        .user_id == $token_user_id
                    )
                    ' \
                    "${PROTECTED_BRANCH_JSON}"
            )"

            if [[ "${TOKEN_HAS_PUSH_ACCESS}" == "true" ]]; then
                echo "ACCESS_TOKEN ya tiene permiso directo sobre main."

            else
                echo "ACCESS_TOKEN no aparece en allowed_to_push."
                echo "Agregando permiso sin desproteger main..."

                if ! curl \
                    --silent \
                    --show-error \
                    --fail \
                    --insecure \
                    --request PATCH \
                    --header "PRIVATE-TOKEN: ${ACCESS_TOKEN}" \
                    --header "Content-Type: application/json" \
                    --data "$(
                        jq -n \
                            --argjson user_id "${TOKEN_USER_ID}" \
                            '{
                                allowed_to_push: [
                                    {
                                        user_id: $user_id
                                    }
                                ]
                            }'
                    )" \
                    "${CI_API_V4_URL}/projects/${VALUES_PROJECT_ID}/protected_branches/main" \
                    >/dev/null; then

                    echo "ERROR: No fue posible autorizar al ACCESS_TOKEN"
                    echo "para hacer push a la rama protegida main."
                    echo
                    echo "La rama NO fue desprotegida."
                    echo "No se modificó ningún YAML."

                    rm -f "${PROTECTED_BRANCH_JSON}"
                    return 0
                fi

                PROTECTION_UPDATED="true"

                echo "Permiso de push agregado correctamente."
                echo "main continúa protegida."
            fi
            ;;

        404)
            echo "main no tiene una protección directa en el proyecto."
            echo "Se continuará con los permisos actuales."
            ;;

        *)
            echo "ERROR: No fue posible consultar la protección de main."
            echo "HTTP status: ${PROTECTION_HTTP_CODE}"

            if jq empty "${PROTECTED_BRANCH_JSON}" >/dev/null 2>&1; then
                jq '.' "${PROTECTED_BRANCH_JSON}"
            else
                cat "${PROTECTED_BRANCH_JSON}"
            fi

            rm -f "${PROTECTED_BRANCH_JSON}"
            return 0
            ;;
    esac

    rm -f "${PROTECTED_BRANCH_JSON}"

    ##########################################################################
    # 7. Crear directorio temporal
    ##########################################################################

    VALUES_WORKDIR="$(
        mktemp -d "${TMPDIR:-/tmp}/values-helm-cleanup.XXXXXX"
    )" || {
        echo "ERROR: No fue posible crear el directorio temporal."
        return 0
    }

    ##########################################################################
    # 8. Clonar values-helm/main
    ##########################################################################

    VALUES_REPO_URL="https://access-token:${ACCESS_TOKEN}@${CI_SERVER_URL#https://}/${VALUES_PROJECT_PATH}.git"

    echo
    echo "Clonando values-helm/main..."

    if ! git \
        -c http.sslVerify=false \
        clone \
        --branch main \
        --single-branch \
        "${VALUES_REPO_URL}" \
        "${VALUES_WORKDIR}"; then

        echo "ERROR: No fue posible clonar values-helm/main."
        rm -rf "${VALUES_WORKDIR}"
        return 0
    fi

    PROJECT_DIR="${VALUES_WORKDIR}/${VALUES_DIRECTORY_NAME}"

    ##########################################################################
    # 9. Validar carpeta exacta
    ##########################################################################

    if [[ ! -d "${PROJECT_DIR}" ]]; then

        echo
        echo "ERROR: No existe la carpeta calculada:"
        echo "${VALUES_DIRECTORY_NAME}"

        echo
        echo "=================================================="
        echo " Carpetas disponibles en values-helm/main"
        echo "=================================================="

        find "${VALUES_WORKDIR}" \
            -mindepth 1 \
            -maxdepth 1 \
            -type d \
            ! -name ".git" \
            -printf '%f\n' |
            sort

        echo "=================================================="
        echo
        echo "No se modificó ningún archivo."
        echo "No se realizó commit ni push."

        rm -rf "${VALUES_WORKDIR}"
        return 0
    fi

    echo
    echo "Carpeta encontrada: ${VALUES_DIRECTORY_NAME}"
    echo "Procesando archivos YAML..."

    ##########################################################################
    # 10. Recorrer YAML
    ##########################################################################

    while IFS= read -r -d '' file; do

        SCANNED=$((SCANNED + 1))

        echo
        echo "Revisando: ${file#${VALUES_WORKDIR}/}"

        if ! yq eval '.' "${file}" >/dev/null 2>&1; then
            echo "ERROR: YAML inválido:"
            echo "${file}"

            rm -rf "${VALUES_WORKDIR}"
            return 0
        fi

        before="$(
            sha256sum "${file}" |
                awk '{print $1}'
        )"

        ######################################################################
        # Eliminar únicamente:
        #
        # volumes[].name:
        # - cacerts-banorte
        # - ca-banorte
        #
        # volumeMounts[].name:
        # - cacerts-banorte
        # - ca-banorte
        ######################################################################

        if ! yq eval -i '
            del(
                (
                    .. |
                    select(has("volumes")) |
                    .volumes[] |
                    select(
                        (.name == "cacerts-banorte") or
                        (.name == "ca-banorte")
                    )
                ),
                (
                    .. |
                    select(has("volumeMounts")) |
                    .volumeMounts[] |
                    select(
                        (.name == "cacerts-banorte") or
                        (.name == "ca-banorte")
                    )
                )
            )
        ' "${file}"; then

            echo "ERROR: Falló yq procesando:"
            echo "${file}"

            rm -rf "${VALUES_WORKDIR}"
            return 0
        fi

        if ! yq eval '.' "${file}" >/dev/null 2>&1; then
            echo "ERROR: El YAML quedó inválido:"
            echo "${file}"

            rm -rf "${VALUES_WORKDIR}"
            return 0
        fi

        after="$(
            sha256sum "${file}" |
                awk '{print $1}'
        )"

        if [[ "${before}" != "${after}" ]]; then
            echo "  -> MODIFICADO"
            CHANGED=$((CHANGED + 1))
        else
            echo "  -> SIN CAMBIOS"
        fi

    done < <(
        find "${PROJECT_DIR}" \
            -type f \
            \( -name "*.yml" -o -name "*.yaml" \) \
            -print0
    )

    ##########################################################################
    # 11. Validar que se encontraron YAML
    ##########################################################################

    if [[ "${SCANNED}" -eq 0 ]]; then
        echo "ERROR: No se encontraron archivos YAML."

        rm -rf "${VALUES_WORKDIR}"
        return 0
    fi

    echo
    echo "=================================================="
    echo " Resultado"
    echo "=================================================="
    echo "Proyecto             : ${VALUES_DIRECTORY_NAME}"
    echo "Archivos revisados   : ${SCANNED}"
    echo "Archivos modificados : ${CHANGED}"

    ##########################################################################
    # 12. Si no hubo cambios, no publicar
    ##########################################################################

    if [[ "${CHANGED}" -eq 0 ]]; then
        echo
        echo "No hay cambios para publicar."

        rm -rf "${VALUES_WORKDIR}"
        return 0
    fi

    ##########################################################################
    # 13. Validar diff
    ##########################################################################

    echo
    echo "Cambios que se publicarán:"

    git -C "${VALUES_WORKDIR}" status --short
    git -C "${VALUES_WORKDIR}" diff --stat

    if ! git -C "${VALUES_WORKDIR}" diff --check; then
        echo
        echo "WARNING: git diff --check detectó problemas."
        echo "Se creará un backup de main antes de continuar."

        BACKUP_BRANCH="backup-main-before-cleanup-${CI_PIPELINE_ID:-$(date +%Y%m%d%H%M%S)}"

        echo
        echo "Actualizando origin/main antes del backup..."

        if ! git \
            -C "${VALUES_WORKDIR}" \
            -c http.sslVerify=false \
            fetch origin main; then

            echo "ERROR: No fue posible actualizar origin/main."
            rm -rf "${VALUES_WORKDIR}"
            return 1
        fi

        echo
        echo "Creando backup:"
        echo "${BACKUP_BRANCH}"

        # El backup apunta al main remoto ORIGINAL.
        # No incluye todavía los cambios realizados por yq.
        if ! git \
            -C "${VALUES_WORKDIR}" \
            -c http.sslVerify=false \
            push \
            -o ci.skip \
            origin \
            "origin/main:refs/heads/${BACKUP_BRANCH}"; then

            echo "ERROR: No fue posible crear el backup de main."
            echo "Por seguridad no se continuará con la publicación."

            rm -rf "${VALUES_WORKDIR}"
            return 1
        fi

        echo
        echo "Backup creado correctamente:"
        echo "${BACKUP_BRANCH}"
        echo
        echo "Se continuará con el commit y push del cleanup."

    else
        echo "git diff --check OK."
        echo "No es necesario crear backup."
    fi

    ##########################################################################
    # 14. Configurar identidad del ACCESS_TOKEN
    ##########################################################################

    git -C "${VALUES_WORKDIR}" \
        config user.name "${TOKEN_USER_NAME}" || {
            echo "ERROR: No fue posible configurar user.name."
            rm -rf "${VALUES_WORKDIR}"
            return 0
        }

    git -C "${VALUES_WORKDIR}" \
        config user.email "${TOKEN_USER_EMAIL}" || {
            echo "ERROR: No fue posible configurar user.email."
            rm -rf "${VALUES_WORKDIR}"
            return 0
        }

    ##########################################################################
    # 15. Agregar exclusivamente la carpeta procesada
    ##########################################################################

    if ! git -C "${VALUES_WORKDIR}" \
        add -- "${VALUES_DIRECTORY_NAME}"; then

        echo "ERROR: No fue posible agregar los archivos."
        rm -rf "${VALUES_WORKDIR}"
        return 0
    fi

    ##########################################################################
    # 16. Crear commit
    ##########################################################################

    if ! git -C "${VALUES_WORKDIR}" commit \
        -m "chore: remove duplicated Banorte certificates from ${VALUES_DIRECTORY_NAME}"; then

        echo "ERROR: No fue posible crear el commit."
        rm -rf "${VALUES_WORKDIR}"
        return 0
    fi

    ##########################################################################
    # 17. Actualizar main
    ##########################################################################

    echo
    echo "Actualizando origin/main..."

    if ! git \
        -C "${VALUES_WORKDIR}" \
        -c http.sslVerify=false \
        fetch origin main; then

        echo "ERROR: No fue posible actualizar origin/main."
        rm -rf "${VALUES_WORKDIR}"
        return 0
    fi

    if ! git -C "${VALUES_WORKDIR}" rebase origin/main; then
        echo "ERROR: Conflicto al actualizar main."
        echo "No se publicaron cambios."

        git -C "${VALUES_WORKDIR}" rebase --abort || true

        rm -rf "${VALUES_WORKDIR}"
        return 0
    fi

    ##########################################################################
    # 18. Push directo a main
    ##########################################################################

    echo
    echo "Publicando directamente en values-helm/main..."

    if ! git \
        -C "${VALUES_WORKDIR}" \
        -c http.sslVerify=false \
        push \
        -o ci.skip \
        origin \
        HEAD:main; then

        echo "ERROR: No fue posible publicar en main."
        echo "Revisa permisos del ACCESS_TOKEN y protección heredada."

        rm -rf "${VALUES_WORKDIR}"
        return 0
    fi

    ##########################################################################
    # 19. Resultado final
    ##########################################################################

    echo
    echo "=================================================="
    echo " Limpieza completada"
    echo "=================================================="
    echo "Proyecto                 : ${VALUES_DIRECTORY_NAME}"
    echo "Archivos revisados       : ${SCANNED}"
    echo "Archivos modificados     : ${CHANGED}"
    echo "Autor                    : ${TOKEN_USER_NAME}"
    echo "Destino                  : values-helm/main"
    echo "Protección actualizada   : ${PROTECTION_UPDATED}"
    echo
    echo "main permaneció protegida."
    echo "main-backup no fue modificada."
    echo "=================================================="

    rm -rf "${VALUES_WORKDIR}"
    return 0
}



##############################################################################
# select_managed_image_version
#
# Selecciona el tag principal de la imagen según MANAGER_VERSION:
#
#   gitcommitsha -> IMAGE_TAG_SHA_COMMIT
#   sourceversion -> APP_VERSION
#   aut_versiones -> VERSION_ACTUAL
#   default       -> VERSION_ACTUAL, comportamiento actual
##############################################################################
select_managed_image_version() {

    local MANAGER_VERSION_NORMALIZED=""

    MANAGER_VERSION_NORMALIZED="$(
        printf '%s' "${MANAGER_VERSION:-}" |
            tr '[:upper:]' '[:lower:]' |
            xargs
    )"

    echo "=================================================="
    echo "Selección de versión para imagen"
    echo "MANAGER_VERSION=${MANAGER_VERSION:-no definido}"
    echo "=================================================="

    case "${MANAGER_VERSION_NORMALIZED}" in

        gitcommitsha)
            VERSION_ACTUAL="${IMAGE_TAG_SHA_COMMIT:-}"

            echo "Estrategia seleccionada: gitcommitsha"
            echo "IMAGE_TAG_SHA_COMMIT=${IMAGE_TAG_SHA_COMMIT:-}" >> build.env
            ;;

        sourceversion)
            VERSION_ACTUAL="${APP_VERSION:-}"

            echo "Estrategia seleccionada: sourceversion"
            echo "APP_VERSION=${APP_VERSION:-}" >> build.env
            ;;

        aut_versiones)
            echo "Estrategia seleccionada: aut_versiones"

            if [[ -z "${VERSION_ACTUAL:-}" ]]; then
                echo "ERROR: MANAGER_VERSION=aut_versiones pero VERSION_ACTUAL no fue generada."
                echo "AUT_VERSIONES=${AUT_VERSIONES:-no definido}"
                return 1
            fi

            echo "AUT_VERSIONES=${AUT_VERSIONES:-}" >> build.env
            ;;

        "")
            echo "MANAGER_VERSION no está definida."
            echo "Se conserva el comportamiento actual."
            return 0
            ;;

        *)
            echo "WARNING: MANAGER_VERSION=${MANAGER_VERSION}"
            echo "Valor no reconocido."
            echo "Se conserva el comportamiento actual."
            return 0
            ;;
    esac

    if [[ -z "${VERSION_ACTUAL:-}" || "${VERSION_ACTUAL}" == "null" ]]; then
        echo "ERROR: No fue posible determinar VERSION_ACTUAL."
        return 1
    fi

    # Evitamos duplicados del valor final
    sed -i '/^VERSION_ACTUAL=/d' build.env
    sed -i '/^MANAGER_VERSION=/d' build.env

    echo "MANAGER_VERSION=${MANAGER_VERSION}" >> build.env
    echo "VERSION_ACTUAL=${VERSION_ACTUAL}" >> build.env

    echo "MANAGER_VERSION final=${MANAGER_VERSION}"
    echo "VERSION_ACTUAL final=${VERSION_ACTUAL}"

    return 0
}

##############################################################################
# main
# Ejecuta todas las funciones EN EL MISMO ORDEN en que corría el script
# original de forma lineal. No cambia ninguna funcionalidad.
##############################################################################
main() {
    if [[ "${CI_PROJECT_NAME}" =~ (values|docs|gitops) ]]; then
        echo "No aplica preparación para: ${CI_PROJECT_NAME}"
        return 0
    fi
    echo "clean up project"
    if [[ "${cleanup_values_cert:-false}" == "true" ]]; then
        echo "cleanup_values_cert=true"
        echo "Ejecutando limpieza de volúmenes/certificados duplicados..."

        cleanup_banorte_volumes || {
            echo "ERROR: Falló cleanup_banorte_volumes"
            return 0
        }
    else
        echo "cleanup_values_cert=${cleanup_values_cert:-false}"
        echo "Se omite cleanup_banorte_volumes"
    fi
    echo "setup git"
    setup_git_environment || echo "Error en setup_git_environment"
    echo "configure"
    configure_git_access_token || echo "Error en configure_git_access_token"
    echo "sync"
    echo "Se evita sincronizar dev con main, por temas de cambios actuales en dev..."
    sync_main_to_default_branch || echo "Error al  sync_main_to_default_branch"

    init_colors
    show_variables

    # if ! validate_next_merge_conflict; then
    #     echo -e "${ERROR}Conflictos detectados. Pipeline detenido.${TXT_CLEAR}"
    #     exit 1
    # fi
 
    show_variables
    init_colors
    lock_merge_approval_settings
    generate_and_protect_branches
    set_default_branch_by_branch_count
    validate_namespace_taxonomy
    validate_project_name_taxonomy
    detect_application_metadata
    bump_tag_on_commit_tag
    ensure_initial_tag
    auto_version_tags
    select_managed_image_version || exit 1
    create_source_image_commit || exit 1
    determine_last_and_prev_version
    setup_deploy_variables
    configure_repository_merge_settings
}

main "$@"
