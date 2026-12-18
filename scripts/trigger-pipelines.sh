#!/bin/bash

# Variables
# GROUP_ID="1097"               # ID del grupo
# GROUP_ID=385    #   Configurar como variable de ambiente en el entorno donde se ejecute
# ACCESS_TOKEN="<your_access_token>" # Token de acceso personal
# ACCESS_TOKEN=Z3gn_sApMC3m9DhQyut8
# CI_API_V4_URL="https://gitlab.com/api/v4"     # URL de tu instancia de GitLab con el contexto de la api
CI_API_V4_URL="https://lnxocpgit1.dev.ocp.banorte.com:5443/api/v4"
# Obtener todos los IDs de proyecto en el grupo
page=1
project_ids=()

while : ; do
    response=$(curl -k --silent --header "PRIVATE-TOKEN: $ACCESS_TOKEN" "$CI_API_V4_URL/groups/$GROUP_ID/projects?page=$page&per_page=100")
    ids=$(echo $response | jq '.[].id')

    if [ -z "$ids" ]; then
        break
    fi

    project_ids+=($ids)
    page=$((page + 1))
done

# Disparar pipeline en la rama 'main' para cada proyecto
for project_id in "${project_ids[@]}"; do

    CURL="curl -k --silent --request POST --header \"Content-Type:application/json\" --header \"PRIVATE-TOKEN:$ACCESS_TOKEN\" --data '{\"ref\": \"qa\", \"variables\": [{\"key\": \"CI_FORCE\", \"value\": \"true\"},{\"key\": \"CI_ONLY_DEPLOY\", \"value\": \"true\"}]}' $CI_API_V4_URL/projects/$project_id/pipeline";

    response=$(eval "$CURL")
    
    if echo $response | grep -q '"status":"created"'; then
        echo "Pipeline triggered for project ID $project_id"
    else
        echo "Failed to trigger pipeline for project ID $project_id"
    fi
done