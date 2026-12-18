# Función para obtener y concatenar proyectos desde la API de GitLab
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
            cat previo.json >> "concatenado.json"
            echo "," >> "concatenado.json"
        done
        sed '$s/,$//' concatenado.json > "$2"
        echo "]" >> "$2"
    fi
    lengthVF=$(jq '. | length' "$2")
    echo "Se concatenaron $contPages pagina(s) y un total de $lengthVF elementos en el $2"
    echo -e "\e[0Ksection_start:$(date +%s):show_variables$2[collapsed=true]\r\e[0KVULNERABILITY-FINDINGS-JSON $2"
    echo -e "\e[0Ksection_end:$(date +%s):show_variables$2\r\e[0K"
}

# Variables de entorno
ACCESS_TOKEN="<tu_token_aquí>"
CI_API_V4_URL="https://lnxocpgit1.dev.ocp.banorte.com:5443/api/v4"
GROUP_ID="<tu_group_id_aquí>"
OUTPUT_JSON="proyectos.json"

# Llamar a la función para oGROUP_IDbtener y concatenar proyectos
concatenatePagesJson $ $OUTPUT_JSON

# Leer el JSON concatenado en una variable
json_content=$(cat $OUTPUT_JSON)

# Iterar sobre cada proyecto y crear pipeline schedules trimestrales
echo "$json_content" | jq -c '.[]' | while read -r project; do
    project_id=$(echo "$project" | jq -r '.id')
    project_name=$(echo "$project" | jq -r '.name')

    echo "Creando schedule para el proyecto: $project_name (ID: $project_id)"

    curl --request POST         --header "PRIVATE-TOKEN: $ACCESS_TOKEN"         --form description="Build packages"         --form ref="main"         --form cron="0 1 1 */3 *"         --form cron_timezone="UTC"         --form active="true"         "$CI_API_V4_URL/projects/$project_id/pipeline_schedules"
    
    echo -e "\n---"
done
