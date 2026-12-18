# BASARME EN ESTE PARA ITERAR 
concatenatePagesJson() {
    echo "Group ID: $1"
    echo "name json: $2"

    apiStructure="$CI_API_V4_URL/groups/$1/projects?include_subgroups=true&scope=all&per_page=100"
    echo "La estructura de la api es:"
    echo "API: $apiStructure"

    curl -o page1.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$apiStructure&page=1" -k
    lengthVF=$(jq '. | length' page1.json) 
    contPages=1

    while [[ $lengthVF -gt 0 && $contPages -le 15 ]]; do
        let contPages++
        curl -o page${contPages}.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$apiStructure&page=$contPages" -k
        lengthVF=$(jq '. | length' page${contPages}.json)   
    done

    contPages=$((contPages - 1))

    if [[ $contPages -eq 0 || $contPages -eq 1 ]]; then
        cat page1.json > "$2"
    else
        echo "[" > "concatenado.json"
        for i in $(seq 1 $contPages); do
            lengthVF=$(jq '. | length' page${i}.json)
            echo "La pagina $i tiene $lengthVF elementos"
            sed '1s/\[//' page${i}.json | sed '$s/]$//' > previo.json
            #cat "page${i}.json" >> "dismissed.json"   #Concatena con todo y corchetes
            cat previo.json >> "concatenado.json"
            echo "," >> "concatenado.json"
        done
        sed '$s/,$//' concatenado.json > "$2"
        echo "]" >> "$2"
    fi
    lengthVF=$(jq '. | length' "$2")
    echo "Se concatenaron $contPages pagina(s) y un total de $lengthVF elementos en el $2"
    echo -e "\e[0Ksection_start:$(date +%s):show_variables$2[collapsed=true]\r\e[0KVULNERABILITY-FINDINGS-JSON $2"
    # cat "$2"
    echo -e "\e[0Ksection_end:$(date +%s):show_variables$2\r\e[0K"

}




# Función para obtener datos
function get_data() {

    json_items=$(cat "$1" | jq -c '.[]')
    while IFS= read -r json_data; do

        project_name=$(echo "$json_data" | jq -r '.name')
        group_name=$(echo "$json_data" | jq -r '.namespace.name')
        path=$(echo "$json_data" | jq -r '.namespace.full_path')
        url=$(echo "$json_data" | jq -r '.web_url')
        last_activity=$(echo "$json_data" | jq -r '.last_activity_at')
        id_project=$(echo "$json_data" | jq -r '.id')
        compliance_framework=$(echo "$json_data" | jq -r '.compliance_frameworks[0]')

        echo "URL latest pipeline $CI_API_V4_URL/projects/$id_project/pipelines/latest"
        data_pipeline=$(curl --header "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$id_project/pipelines/latest" -k)
        if [[ -n "$data_pipeline" ]]; then
            last_pipeline=$(echo "$data_pipeline" | jq -r '.updated_at')
        else
            echo "El project: $project_name no tiene pipeline configurado"
            last_pipeline=""
        fi
        # echo "$group_name,$project_name,$last_activity,$last_pipeline,$path" >> $OUTPUT_FILE
        # echo "$group_name,$project_name,$last_activity,$last_pipeline,$path" 
        echo "$group_name,$project_name,$compliance_framework,${last_activity:0:10},${last_pipeline:0:10},$path,$url" >> $OUTPUT_FILE
        echo "$group_name,$project_name,$compliance_framework,${last_activity:0:10},${last_pipeline:0:10},$path,$url" 
    done <<< "$json_items"

}





# Función para proteger reglas de aprobación
function protect_rules() {

    json_items=$(cat "$1" | jq -c '.[]')
    while IFS= read -r json_data; do

        project_name=$(echo "$json_data" | jq -r '.name')
        group_name=$(echo "$json_data" | jq -r '.namespace.name')
        path=$(echo "$json_data" | jq -r '.namespace.full_path')
        url=$(echo "$json_data" | jq -r '.web_url')
        last_activity=$(echo "$json_data" | jq -r '.last_activity_at')
        id_project=$(echo "$json_data" | jq -r '.id')


        # Evitar que sobrescriban las reglas de aprobación 
        API_END_POINT="$CI_API_V4_URL/projects/$id_project/merge_request_approval_setting"
        DATA="{\"allow_author_approval\":true,\"allow_overrides_to_approver_list_per_merge_request\":false,\"require_password_to_approve\":false,\"retain_approvals_on_push\":false,\"selective_code_owner_removals\":false,\"allow_committer_approval\":true}"
        curl --request PUT "${API_END_POINT}" -H "private-token:$ACCESS_TOKEN"  -H 'content-type: application/json' --data-raw "$DATA" --compressed -k
        echo "------------------------------------------------------------------------------------------------------"

    done <<< "$json_items"

}








# Función para modificar el archivo README.md en la rama especificada y disparar el pipeline
function modify_file() {

    json_items=$(cat "$1" | jq -c '.[]')
    while IFS= read -r json_data; do

        id_project=$(echo "$json_data" | jq -r '.id')


        # Obtener contenido actual
        CURRENT_CONTENT=$(curl -k --header "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$id_project/repository/files/$2/raw?ref=$3")

        # Combinar contenido actual con el nuevo contenido
        UPDATED_CONTENT=$(printf "%s\n%s" "$CURRENT_CONTENT" "$4")
        # UPDATED_CONTENT="${CURRENT_CONTENT} ${4}"

        AUTHOR_EMAIL="l.devsecops@banorte.com"
        AUTHOR_NAME="Pipeline Gitlab"
        COMMIT_MESSAGE="Commit desde pipeline automatizado"
        # Actualizar archivo
        # DATA="{\"branch\":\"$3\",\"author_email\":\"l.devsecops@banorte.com\",\"author_name\":\"Pipeline Gitlab\",\"content\":\"$UPDATED_CONTENT\",\"commit_message\":\"Commit desde pipeline automatizado\"}"
        DATA=$(jq -n --arg branch "$3" --arg email "$AUTHOR_EMAIL" --arg name "$AUTHOR_NAME" --arg content "$UPDATED_CONTENT" --arg message "$COMMIT_MESSAGE" \
  '{        branch: $branch, author_email: $email, author_name: $name, content: $content, commit_message: $message}')
        curl -k --request PUT --header "PRIVATE-TOKEN: $ACCESS_TOKEN" --header "Content-Type: application/json" \
        --url "$CI_API_V4_URL/projects/$id_project/repository/files/$2" \
        --data "$DATA"

        # Abrir Merge Request con cambios realizados
        echo "Se abre el Merge Request correspondiente"
        curl -k --request POST \
          "$CI_API_V4_URL/projects/$id_project/merge_requests" \
          --header "PRIVATE-TOKEN:$ACCESS_TOKEN" \
          --data "source_branch=$3" \
          --data "target_branch=$5" \
          --data "title=$6" \
          --data "description=$7" 


        echo "------------------------------------------------------------------------------------------------------"
        echo "------------------------------------------------------------------------------------------------------"

    done <<< "$json_items"

}






echo "Concatenando paginas JSON"
concatenatePagesJson "$GROUP_ID" repositorios_gitlab.json


# Archivo CSV de salida
OUTPUT_FILE="pipelines_info.csv"
# Encabezados del archivo CSV
echo "Subgrupo,Repositorio,Compliance Framework,Ultima Modificacion,Ultimo Pipeline,Path,URL" > $OUTPUT_FILE
echo "Busqueda para el grupo GROUP_ID : $GROUP_ID"


# Iniciar la obtención de repositorios
get_data repositorios_gitlab.json


# # Iniciar la protección de reglas de aprobación de repositorios
# protect_rules repositorios_gitlab.json


# # Iterar repositorios del grupo y modificar archivo indicado en rama especificada
# TITLE_MERGE="F-129165 HIP - EXC - Maya – Nuevas Transacciones 2022 / Homologacion imagen de contenedor"
# DESCRIPTION_MERGE="F-129165 HIP - EXC - Maya – Nuevas Transacciones 2022 / Homologacion imagen de contenedor. El cambio consiste en homologar la versión de la imagen de contenedo y es únicamente a nivel configuración, no se cambia código que afecte a los flujos y/o transacciones. Impacto en Canales: No se tiene impacto en canales, al ser un cambio a nivel archivo de configuración. CH: Aún no se tiene CH porque es un merge para QA"
# modify_file repositorios_gitlab.json README.md dev "Homologación de versión de imagen base $CI_COMMIT_TIMESTAMP" qa "$TITLE_MERGE" "$DESCRIPTION_MERGE"



echo "Información guardada en $OUTPUT_FILE"

