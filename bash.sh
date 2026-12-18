# Mapeos de rutas YAML a variables de entorno
HELM_MAPPINGS="image.repository=CI_REGISTRY_IMAG_QUAY,git.commitSha=CI_COMMIT_SHA,git.pipelineId=CI_PIPELINE_ID"

# Creamos el archivo y escribimos los valores planos directamente
echo "" > dynamic-values.yaml

IFS=, read -r -a mappings <<< "$HELM_MAPPINGS"
for mapping in "${mappings[@]}"; do
  IFS='=' read -r yaml_path env_var_name <<< "$mapping"
  var_value=$(eval echo "\$$env_var_name")
  
  if [ -n "$var_value" ]; then
    echo "${yaml_path}: \"$var_value\"" >> dynamic-values.yaml
    echo -e "${INFO}Añadiendo ${yaml_path} con valor: ${var_value}${TXT_CLEAR}"
  else
    echo -e "${WARNING}La variable de entorno ${env_var_name} está vacía. No se agregará a dynamic-values.yaml.${TXT_CLEAR}"
  fi
done