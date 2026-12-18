
concatenateVulnerability() {
    echo "Project: $1"
    echo "name json: $2"
    echo "report type: $3"

    if [[ "$4" == "vulnerability_findings" ]]; then
        apiVulFindings="$CI_API_V4_URL/projects/$1/vulnerability_findings?scope=all&per_page=1000"
    elif [[ "$4" == "vulnerability_project" ]]; then
        apiVulFindings="$CI_API_V4_URL/projects/$1/vulnerabilities?scope=all&per_page=1000"
    fi
    
    if [[ "$3" == "all" ]]; then
        reportType="dependency_scanning,sast,secret_detection,container_scanning,dast"
    else
        reportType="$3"
    fi

    echo "La estructura de la api es:"
    echo "API: $apiVulFindings&page=1&report_type=$reportType"

    curl -o dismissed1.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$apiVulFindings&page=1&report_type=$reportType" -k
    lengthVF=$(jq '. | length' dismissed1.json) 
    contPages=1

    while [[ $lengthVF -gt 0 && $contPages -le 15 ]]; do
        let contPages++
        curl -o dismissed${contPages}.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$apiVulFindings&page=$contPages&report_type=$reportType" -k
        lengthVF=$(jq '. | length' dismissed${contPages}.json)   
    done

    contPages=$((contPages - 1))

    if [[ $contPages -eq 0 || $contPages -eq 1 ]]; then
        cat dismissed1.json > "$2"
    else
        echo "[" > "concatenado.json"
        for i in $(seq 1 $contPages); do
            lengthVF=$(jq '. | length' dismissed${i}.json)
            echo "La pagina $i tiene $lengthVF elementos"
            sed '1s/\[//' dismissed${i}.json | sed '$s/]$//' > previo.json
            #cat "dismissed${i}.json" >> "dismissed.json"   #Concatena con todo y corchetes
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








validarVulnerabilidadesDismissGolden() {
    echo -e "\e[0Ksection_start:$(date +%s):reply_dismiss$1[collapsed=true]\r\e[0K DISMISS REPLICADOS $1"
    contVulnes=0
    if [ -e "$1" ]; then

        if [[ "$1" == "gl-dast-report.json" ]]; then
            echo "Inicio de validación de vulnerabilidades Altas y Criticas" # Busca vulnerabildiades de nivel alto y critico sobre el archivo.
            vulnerabilities=$(cat "$1" | jq 'map(select(.severity == "high" or .severity == "critical"))')
        else
            echo "Validación de vulnerabilidades tipo $3"
            vulnerabilities=$(cat "$1" | jq 'map(select(.report_type == "'"$3"'"))')
            echo "Inicio de validación de vulnerabilidades Medias, Altas y Criticas" # Busca vulnerabildiades de nivel alto, medio y critico sobre el archivo.
            vulnerabilities=$(echo "$vulnerabilities" | jq 'map(select(.severity == "high" or .severity == "critical" or .severity == "medium" or .severity == "low"))')
        fi


        if [[ "$vulnerabilities" == "[]" || ! -s "$1" ]]; then
            echo -e "${SUCCES} No hay vulnerabilidades para el archivo $1 ${TXT_CLEAR}"
        else
            echo -e "${WARNING}Existen Vulnerabilidades ${TXT_CLEAR}"
            HAS_VULNERABILITIES="si"
            
            # Validar que solo se detecten vulnerabilidades con solución.
            echo "... buscando vulnerabilidades Golden Image con dismiss..."

            json_items=$(echo "$vulnerabilities" | jq -c '.[]')
            while IFS= read -r json_data; do

                falsopositivo="" #Reiniciar la bandera de falsos positivos


                # vulnerability_name=$(echo "$json_data" | jq -r '.identifiers[0].external_id')
                # solution=$(echo "$json_data" | jq -r '.["solution"]')
                # idActualReport=$(echo "$json_data" | jq -r '.["id"]')
                vulnerability_name=$(echo "$json_data" | jq -r '.title')
                solution=$(echo "$json_data" | jq -r '.finding.solution')
                idActualReport=$(echo "$json_data" | jq -r '.id')
                stateActualProject=$(echo "$json_data" | jq -r '.state')
                dismissed_vulnerability=$(cat "$2" | jq -r '.[] | select(.identifiers[0].external_id == "'"$vulnerability_name"'")')


                if [ -n "$dismissed_vulnerability" ]; then
                    falsopositivo="$(echo "$dismissed_vulnerability" | jq -r '.state')" #Obtener el estatus de la vulnerabilidad
                    idGoldenReport=$(echo "$dismissed_vulnerability" | jq -r '.id') #Obtener el ID de la vulnerabilidad en el proyecto GOLDEN
                    #echo "valor de la variable falsopositivo: $falsopositivo"
                    if [[ "$falsopositivo" == *"dismissed"* ]]; then
                        echo "✅ $vulnerability_name DISMISSED"
                        echo "idActualReport : $idActualReport"
                        echo "idGoldenReport : $idGoldenReport"
                        # echo "$CI_API_V4_URL/vulnerabilities/$idActualReport/dismiss"
                        curl --request POST --header "PRIVATE-TOKEN: $TOKEN_DISMISS_GOLDEN" "$CI_API_V4_URL/vulnerabilities/$idActualReport/dismiss" -k > /dev/null || echo "ERROR dismiss API"
                        let contVulnes++
                    elif [[ "$falsopositivo" == *"detected"* || "$falsopositivo" == *"resolved"* ]]; then
                        echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                        if [[ "$stateActualProject" == *"dismissed"* ]]; then
                            curl --request POST --header "PRIVATE-TOKEN: $TOKEN_DISMISS_GOLDEN" "$CI_API_V4_URL/vulnerabilities/$idActualReport/revert" -k > /dev/null || echo "ERROR dismiss API"
                        fi
                    else
                        echo "Revisar status de la vulnerabilidad: $vulnerability_name STATUS: $falsopositivo"
                    fi
                else
                    echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                fi    


                # Se quita la SOLUTION UNKNOWN para poder darle dismiss
                # # Comparamos el valor de "solution" con "Unknown" e imprimimos "name" si coincide
                # if [[ "$solution" == *"Unknown"* ]]; then
                #     echo "🟡 $vulnerability_name SOLUTION UNKNOWN"
                # else
                #     if [ -n "$dismissed_vulnerability" ]; then
                #         falsopositivo="$(echo "$dismissed_vulnerability" | jq -r '.state')" #Obtener el estatus de la vulnerabilidad
                #         idGoldenReport=$(echo "$dismissed_vulnerability" | jq -r '.id') #Obtener el ID de la vulnerabilidad en el proyecto GOLDEN
                #         #echo "valor de la variable falsopositivo: $falsopositivo"
                #         if [[ "$falsopositivo" == *"dismissed"* ]]; then
                #             echo "✅ $vulnerability_name DISMISSED"
                #             echo "idActualReport : $idActualReport"
                #             echo "idGoldenReport : $idGoldenReport"
                #             curl --request POST --header "PRIVATE-TOKEN: $TOKEN_DISMISS_GOLDEN" "$CI_API_V4_URL/vulnerabilities/$idActualReport/dismiss" -k > /dev/null || echo "ERROR dismiss API"
                #             let contVulnes++
                #         elif [[ "$falsopositivo" == *"detected"* || "$falsopositivo" == *"resolved"* ]]; then
                #             echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                #             if [[ "$stateActualProject" == *"dismissed"* ]]; then
                #                 curl --request POST --header "PRIVATE-TOKEN: $TOKEN_DISMISS_GOLDEN" "$CI_API_V4_URL/vulnerabilities/$idActualReport/revert" -k > /dev/null || echo "ERROR dismiss API"
                #             fi
                #         else
                #             echo "Revisar status de la vulnerabilidad: $vulnerability_name STATUS: $falsopositivo"
                #         fi
                #     else
                #         echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                #     fi    
                # fi

            done <<< "$json_items"

            if [[ "$1" == "gl-container-scanning-report.json" ]]; then
                echo "Por eliminar esta sección"
            fi

        fi

    else
        echo "no hay archivo $1 no se puede revisar 🫣"
    fi
    echo "Vulnerabilidades con Dismiss Replicado $contVulnes"
    echo -e "\e[0Ksection_end:$(date +%s):reply_dismiss$1\r\e[0K"
}


echo "Obteniendo vulnerability findings PROYECTO GOLDEN IMAGE"
concatenateVulnerability "$GOLDEN_PROJECT_ID" dismissed_cs_golden.json container_scanning vulnerability_findings

echo "Obteniendo vulnerability findings PROYECTO ACTUAL containner scaning"
# concatenateVulnerability "$CI_PROJECT_ID" dismissed_cs_actual.json container_scanning vulnerability_project
concatenateVulnerability "$CI_PROJECT_ID" vulnesProject.json container_scanning vulnerability_project

# curl -o vulnesProject.json  --header "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/vulnerabilities" -k

echo "Iniciando comparación de vulnerabilidades dissmised en Golden image"
# validarVulnerabilidadesDismissGolden dismissed_cs_actual.json dismissed_cs_golden.json
validarVulnerabilidadesDismissGolden vulnesProject.json dismissed_cs_golden.json container_scanning

