#!/bin/bash

# Función para ejecutar el comando Curl
rm allrespositories.json 2> /dev/null;
execute_curl() {
    response=$(curl -sS -X GET -H "Authorization: Bearer I14Hlh922HKTq1kU3Oxr0fJ6sfWzJmLWwtvVJ3f8" "$1")
    echo "$response" | jq --raw-output '.repositories[].name' >> allrespositories.json;
    next_page=$(echo "$response" | jq -r '.next_page');
    if [[ $next_page == "null" ]]; then        
        cat allrespositories.json;
        exit 0;clea
    else
        curl "$1&next_page=$next_page";
        execute_curl "$1&next_page=$next_page"
    fi;
}
# Llamada inicial al comando Curl
execute_curl 'https://quay.ocp.banorte.com/api/v1/repository?last_modified=true&namespace=application&popularity=true&public=false&quota=true&state=true';
