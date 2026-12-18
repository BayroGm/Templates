

yum install -y unzip > /dev/null 2>&1
# yum install git
# yum install openssl
# yum install compat-openssl11
# yum reinstall git
git --version

CI_SERVER_URL="https://lnxocpgit1.dev.ocp.banorte.com:5443"
DOMINIO="${CI_SERVER_URL#*://}"
# GROUP_PATH="${CI_PROJECT_URL%/*}"
GROUP_PATH="${CI_PROJECT_PATH%/*}"
echo "GROUP_PATH = $GROUP_PATH "

while IFS=, read -r nombre_repositorio nombre_repositorio_gitlab url || [[ -n "$nombre_repositorio" ]]; do
    # Omite la primera línea (encabezado)
    if [ "$nombre_repositorio" != "Nombre del Repositorio en GitHub" ]; then
        echo "Nombre del Repositorio: $nombre_repositorio.zip"
        echo "URL: $url"

        # Descomprimir el archivo .zip
        unzip "./repositorios/$nombre_repositorio.zip" > /dev/null 2>&1
        path=$(ls | grep -E "$nombre_repositorio")
        echo "cd $path"
        cd ./$path
        # Crear un nuevo repositorio en GitLab
        # git init > /dev/null 2>&1
        # git config --global init.defaultBranch $BRANCH_DESTINO 
        # git config --global http.sslVerify false
        # git config --global --add safe.directory '*'
        # git config user.email "pavel.palma.nicolas@banorte.com"
        # git config user.name "PAVEL PALMA"
        # git remote rename origin old-origin
        # git remote add origin "https://access-token:$CLONE_TOKEN@$DOMINIO/$GROUP_PATH/$nombre_repositorio_gitlab.git"
        # git add . > /dev/null 2>&1
        # echo "commit"
        # git commit -m "Initial commit" > /dev/null 2>&1
        # git push --set-upstream origin --all
        # git push --set-upstream origin --tags


        git init > /dev/null 2>&1
        git config --global init.defaultBranch $BRANCH_DESTINO 
        git config --global http.sslVerify false
        git config --global --add safe.directory '*'
        git config user.email "pavel.palma.nicolas@banorte.com"
        git config user.name "PAVEL PALMA"
        git remote add origin "https://access-token:$CLONE_TOKEN@$DOMINIO/$GROUP_PATH/$nombre_repositorio_gitlab.git"
        echo "fetch"
        git fetch origin > /dev/null 2>&1
        echo "checkout"
        git checkout -b $BRANCH_DESTINO
        echo "add"
        git add . > /dev/null 2>&1
        echo "commit"
        git commit -m "Initial commit" > /dev/null 2>&1
        echo "push"
        git push -u --force-with-lease origin $BRANCH_DESTINO 
        git push -u origin $BRANCH_DESTINO 
        
        # Regreso a la ruta raíz
        echo "Push a rama $BRANCH_DESTINO de repositorio https://$DOMINIO/$GROUP_PATH/$nombre_repositorio_gitlab.git EXITOSO"
        echo "------------------------"
        echo ""
        cd -
        cd /builds/desarrollo/desarrollo-y-servicios/desarrollo-captacion/ap1102-avm/carga-codigo
    fi
done < "repositorios_gitlab.csv"

ls -lstrah