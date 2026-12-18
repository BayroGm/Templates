#!/bin/bash
echo -e "\e[0Ksection_start:$(date +%s):env_variables[collapsed=true]\r\e[0KEnvironment "
env
echo -e "\e[0Ksection_end:$(date +%s):env_variables\r\e[0K"

echo -e "\e[0Ksection_start:$(date +%s):downloadFormats[collapsed=true]\r\e[0K DescargaFormatos Templates"

# TODO Cambiar URL por https://lnxocpgit1.dev.ocp.banorte.com:5443/api/v4/projects/$ID_PROJECT_TEMPLATES/repository/files/
# security/templates/cluster-image-scanning-report-format.json => security%2Ftemplates%2Fcluster-image-scanning-report-format.json/raw?ref=main
curl -o cluster-image-scanning-report-format.json -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2Fcluster%2Dimage%2Dscanning%2Dreport%2Dformat.json/raw?ref=main"
curl -o container-scanning-report-format.json -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2Fcontainer%2Dscanning%2Dreport%2Dformat.json/raw?ref=main"
curl -o coverage-fuzzing-report-format.json -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2Fcoverage%2Dfuzzing%2Dreport%2Dformat.json/raw?ref=main"
curl -o dast-report-format.json -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2Fdast%2Dreport%2Dformat.json/raw?ref=main"
curl -o sast-report-format.json -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2Fsast%2Dreport%2Dformat.json/raw?ref=main"
curl -o dependency-scanning-report-format.json -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2Fdependency%2Dscanning%2Dreport%2Dformat.json/raw?ref=main"
curl -o secret-detection-report-format.json -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2Fsecret%2Ddetection%2Dreport%2Dformat.json/raw?ref=main"

# Archivos para ejecutar la aplicacion
curl -o package.json -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2Fpackage.json/raw?ref=main"
curl -o validate.js -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2Fvalidate.js/raw?ref=main"

echo -e "\e[0Ksection_end:$(date +%s):downloadFormats$1\r\e[0K"

ERROR="\e[91m" && INFO="\e[34m" && SUCCESS="\e[92m" && WARNING="\e[93m" && TXT_CLEAR="\e[0m" && BOLD="\e[1;4m"

if [[ (-z "$DISABLE_CHECK_VULNERABILITIES" && "$CHECK_DAST" == "false") || (-z "$DISABLE_CHECK_VULNERABILITIES_DAST" && "$CHECK_DAST" == "true") ]]; then
    echo "Verificando vulnerabilidades"
else
    
    if [ -z "$DISABLE_CHECK_VULNERABILITIES" ]; then
        DISABLE_TOKEN=$DISABLE_CHECK_VULNERABILITIES_DAST
    else
        DISABLE_TOKEN=$DISABLE_CHECK_VULNERABILITIES
    fi

    curl -o userAuth.json --request GET --header "PRIVATE-TOKEN:$DISABLE_TOKEN"  "$CI_API_V4_URL/user" -k

    if jq -e '.message' userAuth.json &>/dev/null; then
        echo "Error en la solicitud de identificación de usuario"
        echo -e "❌ ${ERROR} Revisar que la variable DISABLE_CHECK_VULNERABILITIES contenga su access_token y que su usuario tenga el permiso para deshabilitar los escaneos ${TXT_CLEAR} "
        echo "Verificando vulnerabilidades"
    else
        echo "Validando identificación del usuario para deshabilitacion"
        # Extraer los campos "organization" y "job_title"
        usernameGitLab=$(cat "userAuth.json" | jq -r '.username')
        nameGitLab=$(cat "userAuth.json" | jq -r '.name')
        organization=$(cat "userAuth.json" | jq -r '.organization')
        job_title=$(cat "userAuth.json" | jq -r '.job_title')
        if [[ $organization == "Banorte" && $job_title == "DevSecOps" || $usernameGitLab == "UGDEVCOP" ]]; then
            echo "Escaneos de CI (SAST,SCA, Container y secrets) deshabilitados"
            echo "✅Autorización de usuario $usernameGitLab : $nameGitLab"
            exit 0
        else
            echo -e "❌ ${ERROR} Usuario $usernameGitLab : $nameGitLab SIN AUTORIZACION para deshabilitar escaneos ${TXT_CLEAR} "
            echo "Verificando vulnerabilidades"
        fi
    fi
    
    
fi

# TODO Mover aun job independiente que corra en paralelo al check (Aun pendiente)
# Installar las dependencias necesarias para la validación 
#npm install --force
# Validar todos los escaneos
#echo -e "\e[0Ksection_start:$(date +%s):validaciones[collapsed=true]\r\e[0K DetalleValidacionesFormato "
#node validate.js gl-container-scanning-report.json container-scanning-report-format.json
#node validate.js gl-sast-report.json sast-report-format.json
#node validate.js gl-dependency-scanning-report.json dependency-scanning-report-format.json
#node validate.js gl-dast-report.json dast-report-format.json
#node validate.js gl-secret-detection-report.json secret-detection-report-format.json
#echo -e "\e[0Ksection_end:$(date +%s):validaciones\r\e[0K"

# false_positive
# Documento con el cual se validara cuales son positivos, para omitirlos en el check_vulnerabilities

echo "CORRIGIENDO EL FORMATO DE ARCHIVO DE LA API DE VULNERABILITY_FINDINGS..."
echo "La estructura de la api es:"

if [[ $SEARCH_ATTRIBUTE == "pipeline-id" ]]; then
    URL_SEARCH_VUL="$CI_API_V4_URL/projects/$CI_PROJECT_ID/vulnerability_findings?scope=all&per_page=1000&pipeline_id=$CI_PIPELINE_ID"
    echo "$URL_SEARCH_VUL&page=1"
else
    URL_SEARCH_VUL="$CI_API_V4_URL/projects/$CI_PROJECT_ID/vulnerability_findings?scope=all&per_page=1000&report_type=dependency_scanning,sast,secret_detection,container_scanning,dast"
    echo "$URL_SEARCH_VUL&page=1"
fi
# echo "$CI_API_V4_URL/projects/$CI_PROJECT_ID/vulnerability_findings?scope=all&per_page=1000&page=1&report_type=dependency_scanning,sast,secret_detection,container_scanning,dast"

# curl -o dismissed1.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/vulnerability_findings?scope=all&per_page=1000&page=1&report_type=dependency_scanning,sast,secret_detection,container_scanning,dast" -k
curl -o dismissed1.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$URL_SEARCH_VUL&page=1" -k
lengthVF=$(jq '. | length' dismissed1.json) 
contPages=1

while [[ $lengthVF -gt 0 && $contPages -le 15 ]]; do
    let contPages++
    # curl -o dismissed${contPages}.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$CI_PROJECT_ID/vulnerability_findings?scope=all&per_page=1000&page=${contPages}&report_type=dependency_scanning,sast,secret_detection,container_scanning,dast" -k
    curl -o dismissed${contPages}.json --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$URL_SEARCH_VUL&page=${contPages}" -k
    lengthVF=$(jq '. | length' dismissed${contPages}.json)   
done

contPages=$((contPages - 1))

if [[ $contPages -eq 0 || $contPages -eq 1 ]]; then
    cat dismissed1.json >> dismissed.json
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
    sed '$s/,$//' concatenado.json > dismissed.json
    echo "]" >> "dismissed.json"
fi
lengthVF=$(jq '. | length' dismissed.json)
echo "Se concatenaron $contPages pagina(s) y un total de $lengthVF elementos en el dismissed.json"
echo -e "\e[0Ksection_start:$(date +%s):show_variables[collapsed=true]\r\e[0KDISMISSED-JSON "
# cat dismissed.json
echo -e "\e[0Ksection_end:$(date +%s):show_variables\r\e[0K"

# Eliminando saltos de linea y espacios en blanco
cat "dismissed.json" > "dismissed_clean.json"
num_vul_dismissed=$(jq '. | length' dismissed_clean.json)
echo "Comienza iteracion"
for ((i = 0; i < $num_vul_dismissed; i++)); do
    identifier=$(jq -r ".[$i].identifiers[0].external_id" dismissed_clean.json 2>/dev/null)
    identifier_fixed=$(echo "$identifier" | tr -d '\n' | tr -d ' ')
    jq ".[$i].identifiers[0].external_id = \"$identifier_fixed\"" "dismissed_clean.json" > temp.json && mv temp.json "dismissed_clean.json"
done
echo "Proceso completado."
# cat "dismissed.json" | jq -r '.[]' | sed 's/\\n//g' | sed 's/ //g' > "dismissed_clean.json"


echo "LIST VULNERABILIDADES GITLAB"


echo "Iniciando validaciones"





validarVulnerabilidades() {
    echo -e "\e[0Ksection_start:$(date +%s):show_variables$1[collapsed=true]\r\e[0K Detalle $1"
    contVulnes=0
    if [ -e "$1" ]; then

        # Escaneo de DAST
        if [[ "$1" == "gl-dast-report.json" ]]; then
            echo "Inicio de validación de vulnerabilidades Altas y Criticas" # Busca vulnerabildiades de nivel alto y critico sobre el archivo.
            vulnerabilities=$(cat "$1" | jq '.vulnerabilities | map(select(.severity == "High" or .severity == "Critical"))')
        else
            # Escaneo de Contenedores
            if [[ "$1" == "gl-container-scanning-report.json" ]]; then
                echo "Inicio de validación de vulnerabilidades Medias, Altas, Criticas y Low" # Busca vulnerabildiades de nivel alto, medio , critico y bajo sobre el archivo.
                vulnerabilities=$(cat "$1" | jq '.vulnerabilities | map(select(.severity == "High" or .severity == "Critical" ))')
            else
                echo "Inicio de validación de vulnerabilidades Medias, Altas y Criticas" # Busca vulnerabildiades de nivel alto, medio y critico sobre el archivo.
                vulnerabilities=$(cat "$1" | jq '.vulnerabilities | map(select(.severity == "High" or .severity == "Critical" ))')
            fi   
        fi
        #     # echo "Inicio de validación de vulnerabilidades Medias, Altas y Criticas" # Busca vulnerabildiades de nivel alto, medio y critico sobre el archivo.
        #     # vulnerabilities=$(cat "$1" | jq '.vulnerabilities | map(select(.severity == "High" or .severity == "Critical" ))')
        # fi



        if [[ "$vulnerabilities" == "[]" || ! -s "$1" ]]; then
            echo -e "${SUCCES} No hay vulnerabilidades para el archivo $1 ${TXT_CLEAR}"
        else

            echo -e "${WARNING}Existen Vulnerabilidades ${TXT_CLEAR}"

            HAS_VULNERABILITIES="si"
            
            # Iterar por nombre cada una de las vulnerabilidades encontradas...
            if [[ "$1" == "gl-sast-report.json" || "$1" == "gl-dependency-scanning-report.json" ]]; then
                echo "... buscando falsos positivos..."

                #vulnerabilities_names=$(echo $vulnerabilities | jq -r '.[].name')
                if [[ "$1" == "gl-sast-report.json" ]]; then
                    vulnerabilities_names=$(echo $vulnerabilities | jq -r '.[].id')
                    # echo "Nombres de vulnerabilidades encontradas"
                    # echo $vulnerabilities_names
                else #Cuando se agregue el DAST se tendra que agregar el if else para comparar
                    vulnerabilities_names=$(echo "$vulnerabilities" | jq -r '.[]."identifiers"[0].value')
                    # echo "Nombres de vulnerabilidades encontradas"
                    # echo $vulnerabilities_names
                fi

                
                for vulnerability_name in $vulnerabilities_names; do
                    #echo "vulnerability_name: $vulnerability_name"
                    falsopositivo="" #Reiniciar la bandera de falsos positivos
                    # Buscar si existe en las vulnerabilidades de Gitlab
                    #dismissed_vulnerability=$(cat "dismissed.json" | jq -r '.[] | select(.name == "'"$vulnerability_name"'")')
                    dismissed_vulnerability=$(cat "dismissed.json" | jq -r '.[] | select(.identifiers[0].external_id == "'"$vulnerability_name"'")')
                    
                    # echo "El retorno de dismissed_vulnerability es : $dismissed_vulnerability"

                    if [ -n "$dismissed_vulnerability" ]; then
                        falsopositivo="$(echo "$dismissed_vulnerability" | jq -r '.state')" #Obtener el estatus de la vulnerabilidad
                        #echo "valor de la variable falsopositivo: $falsopositivo"
                        if [[ "$falsopositivo" == *"dismissed"* ]]; then
                            echo "✅ $vulnerability_name DISMISSED"
                        elif [[ "$falsopositivo" == *"detected"* || "$falsopositivo" == *"resolved"* ]]; then
                            echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                            flagVulne="true"
                            echo "$flagVulne" > temp.txt
                            let contVulnes++
                        else
                            echo "Revisar status de la vulnerabilidad: $vulnerability_name STATUS: $falsopositivo"
                            let contVulnes++
                        fi
                    else
                        echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                        flagVulne="true"
                        echo "$flagVulne" > temp.txt
                        let contVulnes++
                    fi
                done
            fi

            # Validar que solo se detecten vulnerabilidades con solución.
            if [[ "$1" == "gl-container-scanning-report.json" ]]; then

                echo "... buscando falsos positivos..."

                # echo "$vulnerabilities" | jq -c '.[]' | while read -r json_data; do
                # Deduplicar por vulnerability_name (.id sin espacios), priorizando entradas con solución conocida (distinta de Unknown)
                json_items=$(echo "$vulnerabilities" | jq -c '
                    group_by((.id // "") | tostring | gsub("\\s+"; ""))
                    | map(sort_by((.solution // "") | tostring | contains("Unknown")) | .[0])
                    | .[]
                ')
                while IFS= read -r json_data; do
                    [[ -z "$json_data" ]] && continue

                    falsopositivo="" #Reiniciar la bandera de falsos positivos

                    # vulnerability_name=$(echo "$json_data" | jq -r '.["id"]')
                    vulnerability_name=$(echo "$json_data" | jq -r '.["id"]' | tr -d '\n' | tr -d '[:space:]')
                    #name=$(echo "$json_data" | jq -r '.["name"]')
                    solution=$(echo "$json_data" | jq -r '.["solution"]')
                    # dismissed_vulnerability=$(cat "dismissed.json" | jq -r '.[] | select(.identifiers[0].external_id == "'"$vulnerability_name"'")')
                    # dismissed_vulnerability=$(cat "dismissed.json" | tr -d '\n' | jq -r '.[] | select(.identifiers[0].external_id == "'"$vulnerability_name"'")')
                    # dismissed_vulnerability=$(cat "dismissed.json" | tr -d '\n' | tr -d '[:space:]' | jq -r '.[] | select(.identifiers[0].external_id == "'"$vulnerability_name"'")')
                    dismissed_vulnerability=$(cat "dismissed_clean.json" | jq -r '.[] | select(.identifiers[0].external_id == "'"$vulnerability_name"'")')

                    # Comparamos el valor de "solution" con "Unknown" e imprimimos "name" si coincide
                    if [[ "$solution" == *"Unknown"* ]]; then
                        echo "🟡 $vulnerability_name SOLUTION UNKNOWN"
                    else
                        if [ -n "$dismissed_vulnerability" ]; then
                            falsopositivo="$(echo "$dismissed_vulnerability" | jq -r '.state')" #Obtener el estatus de la vulnerabilidad
                            #echo "valor de la variable falsopositivo: $falsopositivo"
                            if [[ "$falsopositivo" == *"dismissed"* ]]; then
                                echo "✅ $vulnerability_name DISMISSED"
                            elif [[ "$falsopositivo" == *"detected"* || "$falsopositivo" == *"resolved"* ]]; then
                                let contVulnes++
                                echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                                flagVulne="true"
                                echo "$flagVulne" > temp.txt
                                
                            else
                                echo "Revisar status de la vulnerabilidad: $vulnerability_name STATUS: $falsopositivo"
                            fi
                        else
                            let contVulnes++
                            echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                            flagVulne="true"
                            echo "$flagVulne" > temp.txt
                        fi    
                    fi


                    # if [ -n "$dismissed_vulnerability" ]; then
                    #     falsopositivo="$(echo "$dismissed_vulnerability" | jq -r '.state')" #Obtener el estatus de la vulnerabilidad
                    #     #echo "valor de la variable falsopositivo: $falsopositivo"
                    #     if [[ "$falsopositivo" == *"dismissed"* ]]; then
                    #         echo "✅ $vulnerability_name DISMISSED"
                    #     elif [[ "$falsopositivo" == *"detected"* || "$falsopositivo" == *"resolved"* ]]; then
                    #         let contVulnes++
                    #         echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                    #         flagVulne="true"
                    #         echo "$flagVulne" > temp.txt
                            
                    #     else
                    #         echo "Revisar status de la vulnerabilidad: $vulnerability_name STATUS: $falsopositivo"
                    #     fi
                    # else
                    #     # Comparamos el valor de "solution" con "Unknown" e imprimimos "name" si coincide
                    #     if [[ "$solution" == *"Unknown"* ]]; then
                    #         echo "✅ $vulnerability_name SOLUTION UNKNOWN"
                    #     else
                    #         let contVulnes++
                    #         echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                    #         flagVulne="true"
                    #         echo "$flagVulne" > temp.txt
                            
                    #     fi

                    # fi

                done <<< "$json_items"
                # vulnerabilities2=$(jq '.vulnerabilities' "$1")
                # #echo "imprimiendo array extraído"
                # #echo "$vulnerabilities2"

                # echo "$vulnerabilities2" | jq -c '.[]' | while read -r json_data; do
                #     name=$(echo "$json_data" | jq -r '.["name"]')
                #     solution=$(echo "$json_data" | jq -r '.["solution"]')

                #     # Comparamos el valor de "solution" con "Unknown" e imprimimos "name" si coincide
                #     if [[ "$solution" == *"Unknown"* ]]; then
                #         echo "✅ $name SOLUTION UNKNOWN"
                #     else
                #         echo -e "❌ ${ERROR} $name VULNERABILIDAD ${TXT_CLEAR}"
                #         flagVulne="true"
                #         echo "$flagVulne" > temp.txt
                #     fi
                # done

            fi

            if [[ "$1" == "gl-secret-detection-report.json" ]]; then

                vulnerabilities_names=$(echo $vulnerabilities | jq -r '.[].category')

                for vulnerability_name in $vulnerabilities_names; do
                    # falsopositivo="" #Reiniciar la bandera de falsos positivos
                    # # Buscar si existe en las vulnerabilidades de Gitlab
                    # dismissed_vulnerability=$(cat "dismissed.json" | jq -r '.[] | select(.identifiers[0].external_id == "'"$vulnerability_name"'")')
                    # #echo "El retorno de dismissed_vulnerability es : $dismissed_vulnerability"

                    # if [ -n "$dismissed_vulnerability" ]; then
                    #     falsopositivo="$(echo "$dismissed_vulnerability" | jq -r '.state')" #Obtener el estatus de la vulnerabilidad
                    #     #echo "valor de la variable falsopositivo: $falsopositivo"
                    #     if [[ "$falsopositivo" == *"dismissed"* ]]; then
                    #         echo "✅ $vulnerability_name DISMISSED"
                    #     elif [[ "$falsopositivo" == *"detected"* ]]; then
                    #         echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                    #         flagVulne="true"
                    #         echo "$flagVulne" > temp.txt
                    #     else
                    #         echo "Revisar status de la vulnerabilidad: $vulnerability_name"
                    #     fi
                    # else
                    #     #echo "$falsopositivo"
                    #     echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                    #     flagVulne="true"
                    #     echo "$flagVulne" > temp.txt
                    #     #break;
                    # fi


                    echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR}"
                    flagVulne="true"
                    echo "$flagVulne" > temp.txt
                    let contVulnes++

                done
            fi


            if [[ "$1" == "gl-dast-report.json" ]]; then
                echo "... buscando falsos positivos..."

                vulnerabilities_names=$(echo $vulnerabilities | jq -r '.[].identifiers[0].type')
                
                for vulnerability_name in $vulnerabilities_names; do
                    #echo "vulnerability_name: $vulnerability_name"
                    falsopositivo="" #Reiniciar la bandera de falsos positivos
                    # Buscar si existe en las vulnerabilidades de Gitlab
                    #dismissed_vulnerability=$(cat "dismissed.json" | jq -r '.[] | select(.name == "'"$vulnerability_name"'")')
                    dismissed_vulnerability=$(cat "dismissed.json" | jq -r '.[] | select(.identifiers[0].external_type == "'"$vulnerability_name"'")')
                    #echo "El retorno de dismissed_vulnerability es : $dismissed_vulnerability"

                    if [ -n "$dismissed_vulnerability" ]; then
                        falsopositivo="$(echo "$dismissed_vulnerability" | jq -r '.state')" #Obtener el estatus de la vulnerabilidad
                        #echo "valor de la variable falsopositivo: $falsopositivo"
                        if [[ "$falsopositivo" == *"dismissed"* ]]; then
                            echo "✅ $vulnerability_name DISMISSED"
                        elif [[ "$falsopositivo" == *"detected"* || "$falsopositivo" == *"resolved"* ]]; then
                            echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                            flagVulne="true"
                            echo "$flagVulne" > temp.txt
                            let contVulnes++
                        else
                            echo "Revisar status de la vulnerabilidad: $vulnerability_name STATUS: $falsopositivo"
                            let contVulnes++
                        fi
                    else
                        echo -e "❌ ${ERROR} $vulnerability_name  ${TXT_CLEAR} "
                        flagVulne="true"
                        echo "$flagVulne" > temp.txt
                        let contVulnes++
                    fi
                done
            fi

        fi

    else
        echo "no hay archivo $1 no se puede revisar 🫣"
    fi
    echo "Vulnerabilidades por atender $contVulnes"
    echo -e "\e[0Ksection_end:$(date +%s):show_variables$1\r\e[0K"
}

flagVulne="false"
echo "$flagVulne" > temp.txt
echo "El valor inicial de la bandera flagVulne = $flagVulne"


validarVulnerabilidades gl-container-scanning-report.json
vulnesCont=$contVulnes
validarVulnerabilidades gl-secret-detection-report.json
vulnesSec=$contVulnes
validarVulnerabilidades gl-sast-report.json
vulnesSast=$contVulnes
validarVulnerabilidades gl-dependency-scanning-report.json
vulnesSca=$contVulnes
validarVulnerabilidades gl-dast-report.json
vulnesDast=$contVulnes

flagVulne=$(cat temp.txt)
echo "El valor de la bandera flagVulne = $flagVulne"

# if [[ $vulnesCont -eq 0 && $CI_COMMIT_REF_SLUG =~ golden-image-refresh ]]; then
if [[ $CI_COMMIT_REF_SLUG =~ "golden-image-refresh" ]]; then   # Deshabilita el check vulnerabilties para temas de PGV
    echo -e "${ERROR} ⚠️ ======================= ⚠️"
    echo -e "WARNING : Vulnerabilidades existentes en despliegue 'golden-image-refresh' (Check SAST,SCA,secrets y DAST solo INFORMATIVO) "
    echo -e "🙅‍♂️ ATENCIÓN : Se encontrarón vulnerabilidades de severidad media, alta y crítica. 🚔 "
    echo -e "       CONTAINNER SCANNING : ${vulnesCont} vulnerabilidades por atender "
    echo -e "       SECRET DETECTION : ${vulnesSec} vulnerabilidades por atender "
    echo -e "       SAST : ${vulnesSast} vulnerabilidades por atender "
    echo -e "       SCA (DEPENDENCY SCANNING) : ${vulnesSca} vulnerabilidades por atender "
    echo -e "       DAST : ${vulnesDast} vulnerabilidades por atender "
    echo -e "${ERROR} ⚠️ ======================= ⚠️"
    echo -e "🫵   ¡NOTA! : REVISA LA PESTAÑA DE SECURITY DEL PIPELINE 🫵 ${TXT_CLEAR}"
    exit 0 # Enviar variable de salida correcta para avanzar al despliegue
elif [[ "$flagVulne" == *"true"* ]]; then
    echo -e "${ERROR} ⚠️ ======================= ⚠️"
    echo -e "🙅‍♂️ ATENCIÓN : Se encontrarón vulnerabilidades de severidad media, alta y crítica. 🚔 "
    echo -e "       CONTAINNER SCANNING : ${vulnesCont} vulnerabilidades por atender "
    echo -e "       SECRET DETECTION : ${vulnesSec} vulnerabilidades por atender "
    echo -e "       SAST : ${vulnesSast} vulnerabilidades por atender "
    echo -e "       SCA (DEPENDENCY SCANNING) : ${vulnesSca} vulnerabilidades por atender "
    echo -e "       DAST : ${vulnesDast} vulnerabilidades por atender "
    echo -e "${ERROR} ⚠️ ======================= ⚠️"
    echo -e "🫵   ¡NOTA! : REVISA LA PESTAÑA DE SECURITY DEL PIPELINE 🫵 ${TXT_CLEAR}"
    exit 1 # Enviar variable de falla al DEPLOY
else
    echo -e "Sin Vulnerabilidades 🤞"
fi