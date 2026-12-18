function show_projects(){
    #  Obtienen proyectos publicos
    JSON_PROJECTS=$(curl --location "https://lnxocpgit1.dev.ocp.banorte.com:5443/api/v4/projects?visibility=public" \ --header 'Authorization: Bearer $ACCESS_TOKEN' -k)

    # Se iteran los valores del JSON mostrandolos en pantalla
    echo "$JSON_PROJECTS" | jq -r '.[].id' | while read -r id_project; do echo "https://lnxocpgit1.dev.ocp.banorte.com:5443/api/v4/projects/$id_project"; done

    # Se setea variable de el JSON con filtro de kind user
    JSON_PROJECTS_KIND_USER=$(echo "$JSON_PROJECTS" | jq '.[] | select(.namespace.kind == "user") | .id')

    # Se imprimen los valores a eliminar
    echo "$JSON_PROJECTS_KIND_USER"
}

function delete_projects(){

    # Se iteran los proyectos a eliminar para eliminarlos
    for id in $JSON_PROJECTS_KIND_USER; do
        echo "Processing ID: $id"
    done
}