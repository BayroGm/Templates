# Validaciones de taxonomía completa

curl_tags="$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/tags"

echo -e "${SUCCESS}EJECUCIÓN DEL PIPIELINE  $CI_PIPELINE_SOURCE  FOR COMMIT $CI_COMMIT_AUTHOR ${TXT_CLEAR}"

# Mostrar variables
echo -e "\e[0Ksection_start:$(date +%s):show_variables[collapsed=true]\r\e[0KEnvironment "
env
echo -e "\e[0Ksection_end:$(date +%s):show_variables\r\e[0K"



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


# Se obtiene tag más alto
curl_tags_version="$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/tags?order_by=version"
curl -o tags.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "${curl_tags_version}" -k
# echo -e "\e[0Ksection_start:$(date +%s):Tags_json[collapsed=true]\r\e[0KTagsActivos "
# cat tags.json
# echo -e "\e[0Ksection_end:$(date +%s):Tags_json\r\e[0K"
LAST_TAG=$(curl -Ss --request GET --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -k "${curl_tags_version}" | jq -r '.[0] | .name')
# Aumento del tag en caso de tratarse de rama default (solo se aumenta el tag cuando se dispara a través de un nuevo commit o push)
if [[ "$CI_DEFAULT_BRANCH" == "$CI_COMMIT_BRANCH" ]]; then
    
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
        fi

    else
        # Se usa el COMMIT activo para la busqueda
        echo "Debido a que es un reintento WEB del pipeline se toma directamente el tag generado previamente para este commit"
        VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$CI_COMMIT_SHA"'")] | .[0].name' tags.json)
    fi
    

else
    # Para evitar que los pipeline web generen la busqueda de un tag mediante commit origen
    if [[ $CI_PIPELINE_SOURCE != "web" || $CI_FORCE != null ]]; then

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
                                if [[ "$commit_ref" == "$CI_DEFAULT_BRANCH" ]]; then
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

                        if [[ "$source_branch" == "$CI_DEFAULT_BRANCH" ]]; then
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
                                DATA="{ \"tag_name\":\"$NEW_TAG_RESTART\", \"ref\":\"$CI_DEFAULT_BRANCH\" }"
                                curl --request POST --header "PRIVATE-TOKEN:$ACCESS_TOKEN" \
                                    --data "$DATA" -H "Content-Type:application/json" "${curl_tags}" -k  
                                # Se eliminan los tags anteriores a la versión estable
                                DELETE_VERSIONS=""
                                PATCH_F3=$((PATCH_F3 - 1)) 
                                for i in $(seq 0 $PATCH_F3); do
                                    DELETE_VERSIONS="${DELETE_VERSIONS}  v${PATCH_F1}.${PATCH_F2}.${i}"
                                    curl --request DELETE --header "PRIVATE-TOKEN:$ACCESS_TOKEN" -H "Content-Type:application/json" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/repository/tags/v${PATCH_F1}.${PATCH_F2}.${i}" -k 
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
                        VERSION_ACTUAL=$(jq -r '[.[] | select(.target == "'"$COMMIT_ORIGEN_ID"'")] | .[1].name' tags.json)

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


fi
curl -o tags.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "${curl_tags_version}" -k
echo -e "\e[0Ksection_start:$(date +%s):Tags_json[collapsed=true]\r\e[0KTagsActivos "
cat tags.json
echo -e "\e[0Ksection_end:$(date +%s):Tags_json\r\e[0K"
echo "Version desplegada = $VERSION_ACTUAL"
echo "VERSION_ACTUAL=$VERSION_ACTUAL" >>build.env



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
   
   
   



echo "CI_COMMIT_SHA = $CI_COMMIT_SHA"



   
# CI_COMMIT_TAG="v1.2.5"
# VERSION=$(echo $CI_COMMIT_TAG | cut -d'v' -f2)
# echo "VERSION = $VERSION"
# PATCH=$(echo $VERSION | cut -d'.' -f3)
# echo "PATCH = $PATCH"
# NEW_PATCH=$((PATCH + 1))
# echo "NEW_PATCH = $NEW_PATCH"
# NEW_TAG="v$(echo $VERSION | sed "s/\.$PATCH$/.$NEW_PATCH/")"
# echo "NEW_TAG = $NEW_TAG"
# echo "NEW_PREV_VERSION=$CI_COMMIT_TAG" 
# echo "NEW_LAST_VERSION=$NEW_TAG" 