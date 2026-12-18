#!/bin/bash
###############################################################################
# checkvulnerabilities.sh  (versión optimizada v2)
#
# Se ejecuta después de todos los escaneos de vulnerabilidades del pipeline.
#
# NO modifica ningún artifact:
#   - Lee  : gl-container-scanning-report.json, gl-secret-detection-report.json,
#            gl-sast-report.json, gl-dependency-scanning-report.json,
#            gl-dast-report.json   (solo lectura)
#   - Deja : dismissed*.json, dismissed.json, dismissed_clean.json, temp.txt,
#            userAuth.json y los templates descargados (mismos nombres de siempre)
#   - Los índices y archivos auxiliares nuevos viven en un directorio temporal
#     fuera del workspace y se borran al terminar.
#
# Variables opcionales (todas con default seguro):
#   SECURITY_API_SEVERITY      high,critical -> severidades que se piden a la API
#   SECURITY_API_SCOPE         (auto)        -> dismissed si RESOLVED_BLOCKS=true,
#                                               all si RESOLVED_BLOCKS=false
#   SECURITY_SYNC_CHECK        false         -> true repite la consulta hasta
#                                               obtener 2 lecturas idénticas
#   SECURITY_SYNC_MAX_ATTEMPTS 3             -> intentos máximos
#   SECURITY_SYNC_WAIT_SECONDS 5             -> espera entre intentos
#   SECURITY_API_PER_PAGE      100           -> findings por página (máx. GitLab: 100)
#   SECURITY_API_MAX_PAGES     50            -> tope de páginas a leer
#   RESOLVED_BLOCKS            true          -> "resolved" bloquea (igual que el original)
#   FAIL_ON_MISSING_REPORT     false         -> si true, falta de reporte bloquea
#   FAIL_ON_INVALID_REPORT     false         -> si true, JSON inválido bloquea
#
# Por qué solo se piden los "dismissed" a la API:
#   La regla del gate es: dismissed => no bloquea; detected, confirmed, resolved
#   o "no encontrada" => bloquea. Como todo lo que no es dismissed bloquea igual,
#   no hace falta descargar los demás estados. Si una vulnerabilidad no llega
#   (por ejemplo, por falta de sincronización) el resultado es "bloquear", nunca
#   un falso "pasa".
###############################################################################

set -uo pipefail

###############################################################################
# Colores y defaults de variables
###############################################################################
ERROR="\e[91m" && INFO="\e[34m" && SUCCESS="\e[92m" && WARNING="\e[93m" && TXT_CLEAR="\e[0m" && BOLD="\e[1;4m"

ACCESS_TOKEN="${ACCESS_TOKEN:-}"
CHECK_DAST="${CHECK_DAST:-}"
CI_API_V4_URL="${CI_API_V4_URL:-}"
CI_PROJECT_ID="${CI_PROJECT_ID:-}"
CI_PIPELINE_ID="${CI_PIPELINE_ID:-}"
CI_COMMIT_REF_SLUG="${CI_COMMIT_REF_SLUG:-}"
ID_PROJECT_TEMPLATES="${ID_PROJECT_TEMPLATES:-}"
SEARCH_ATTRIBUTE="${SEARCH_ATTRIBUTE:-}"
DISABLE_CHECK_VULNERABILITIES="${DISABLE_CHECK_VULNERABILITIES:-}"
DISABLE_CHECK_VULNERABILITIES_DAST="${DISABLE_CHECK_VULNERABILITIES_DAST:-}"

SECURITY_SYNC_CHECK="${SECURITY_SYNC_CHECK:-false}"
SECURITY_SYNC_MAX_ATTEMPTS="${SECURITY_SYNC_MAX_ATTEMPTS:-3}"
SECURITY_SYNC_WAIT_SECONDS="${SECURITY_SYNC_WAIT_SECONDS:-5}"
SECURITY_API_PER_PAGE="${SECURITY_API_PER_PAGE:-100}"
SECURITY_API_MAX_PAGES="${SECURITY_API_MAX_PAGES:-50}"
SECURITY_API_SEVERITY="${SECURITY_API_SEVERITY:-high,critical}"
RESOLVED_BLOCKS="${RESOLVED_BLOCKS:-true}"
FAIL_ON_MISSING_REPORT="${FAIL_ON_MISSING_REPORT:-false}"
FAIL_ON_INVALID_REPORT="${FAIL_ON_INVALID_REPORT:-false}"

# Si "resolved" bloquea (default), basta con pedir los dismissed.
# Si "resolved" NO debe bloquear, hace falta ese estado: se consulta scope=all.
if [[ -z "${SECURITY_API_SCOPE:-}" ]]; then
    if [[ "$RESOLVED_BLOCKS" == "true" ]]; then
        SECURITY_API_SCOPE="dismissed"
    else
        SECURITY_API_SCOPE="all"
    fi
fi

# Medición de tiempos (aparece en el log como ⏱️).
SCRIPT_START=$SECONDS
tiempo() { echo "⏱️  $1: $((SECONDS - SCRIPT_START))s acumulados"; }

# Directorio temporal para índices y archivos auxiliares (no son artifacts).
TMP_DIR="$(mktemp -d 2>/dev/null || mktemp -d -t checkvuln)"
trap 'rm -rf "$TMP_DIR"' EXIT
DISMISSED_INDEX="$TMP_DIR/dismissed_index.json"

###############################################################################
# Environment (SIN imprimir secretos: ya no se ejecuta `env`)
###############################################################################
echo -e "\e[0Ksection_start:$(date +%s):env_variables[collapsed=true]\r\e[0KEnvironment "
echo "CI_PROJECT_ID=${CI_PROJECT_ID}"
echo "CI_PIPELINE_ID=${CI_PIPELINE_ID}"
echo "CI_COMMIT_REF_SLUG=${CI_COMMIT_REF_SLUG}"
echo "CI_API_V4_URL=${CI_API_V4_URL}"
echo "ID_PROJECT_TEMPLATES=${ID_PROJECT_TEMPLATES}"
echo "SEARCH_ATTRIBUTE=${SEARCH_ATTRIBUTE}"
echo "CHECK_DAST=${CHECK_DAST}"
echo "RESOLVED_BLOCKS=${RESOLVED_BLOCKS}"
echo "FAIL_ON_MISSING_REPORT=${FAIL_ON_MISSING_REPORT}"
echo "FAIL_ON_INVALID_REPORT=${FAIL_ON_INVALID_REPORT}"
echo "SECURITY_SYNC_CHECK=${SECURITY_SYNC_CHECK}"
echo "SECURITY_API_SCOPE=${SECURITY_API_SCOPE}"
echo "SECURITY_API_SEVERITY=${SECURITY_API_SEVERITY}"
echo -e "\e[0Ksection_end:$(date +%s):env_variables\r\e[0K"

###############################################################################
# Descarga de templates (mismos archivos y nombres; ahora en paralelo)
###############################################################################
echo -e "\e[0Ksection_start:$(date +%s):downloadFormats[collapsed=true]\r\e[0K DescargaFormatos Templates"

# security/templates/<archivo> => security%2Ftemplates%2F<archivo con - como %2D>/raw?ref=main
descargar_template() {
    local archivo="$1"
    local archivo_codificado="${archivo//-/%2D}"

    curl -sS -o "$archivo" -k -H "PRIVATE-TOKEN: $ACCESS_TOKEN" \
        "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/security%2Ftemplates%2F${archivo_codificado}/raw?ref=main" \
        || echo "⚠️ No se pudo descargar $archivo"
}

TEMPLATES=(
    "cluster-image-scanning-report-format.json"
    "container-scanning-report-format.json"
    "coverage-fuzzing-report-format.json"
    "dast-report-format.json"
    "sast-report-format.json"
    "dependency-scanning-report-format.json"
    "secret-detection-report-format.json"
    # Archivos para ejecutar la aplicacion
    "package.json"
    "validate.js"
)

for template in "${TEMPLATES[@]}"; do
    descargar_template "$template" &
done
wait

echo -e "\e[0Ksection_end:$(date +%s):downloadFormats\r\e[0K"
tiempo "Templates descargados"

###############################################################################
# Autorización para deshabilitar los escaneos (misma lógica que el original)
###############################################################################
if [[ (-z "$DISABLE_CHECK_VULNERABILITIES" && "$CHECK_DAST" == "false") || (-z "$DISABLE_CHECK_VULNERABILITIES_DAST" && "$CHECK_DAST" == "true") ]]; then
    echo "Verificando vulnerabilidades"
else

    if [ -z "$DISABLE_CHECK_VULNERABILITIES" ]; then
        DISABLE_TOKEN=$DISABLE_CHECK_VULNERABILITIES_DAST
    else
        DISABLE_TOKEN=$DISABLE_CHECK_VULNERABILITIES
    fi

    curl -sS -o userAuth.json --request GET --header "PRIVATE-TOKEN:$DISABLE_TOKEN" "$CI_API_V4_URL/user" -k

    if jq -e '.message' userAuth.json &>/dev/null; then
        echo "Error en la solicitud de identificación de usuario"
        echo -e "❌ ${ERROR} Revisar que la variable DISABLE_CHECK_VULNERABILITIES contenga su access_token y que su usuario tenga el permiso para deshabilitar los escaneos ${TXT_CLEAR} "
        echo "Verificando vulnerabilidades"
    else
        echo "Validando identificación del usuario para deshabilitacion"
        # Extraer los campos "organization" y "job_title"
        usernameGitLab=$(jq -r '.username' userAuth.json 2>/dev/null)
        nameGitLab=$(jq -r '.name' userAuth.json 2>/dev/null)
        organization=$(jq -r '.organization' userAuth.json 2>/dev/null)
        job_title=$(jq -r '.job_title' userAuth.json 2>/dev/null)
        if [[ ( "$organization" == "Banorte" && "$job_title" == "DevSecOps" ) || "$usernameGitLab" == "UGDEVCOP" ]]; then
            echo "Escaneos de CI (SAST,SCA, Container y secrets) deshabilitados"
            echo "✅Autorización de usuario $usernameGitLab : $nameGitLab"
            exit 0
        else
            echo -e "❌ ${ERROR} Usuario $usernameGitLab : $nameGitLab SIN AUTORIZACION para deshabilitar escaneos ${TXT_CLEAR} "
            echo "Verificando vulnerabilidades"
        fi
    fi

fi

###############################################################################
# Findings de GitLab (falsos positivos / estados)
###############################################################################
echo "CORRIGIENDO EL FORMATO DE ARCHIVO DE LA API DE VULNERABILITY_FINDINGS..."
echo "La estructura de la api es:"

if [[ $SEARCH_ATTRIBUTE == "pipeline-id" ]]; then
    URL_SEARCH_VUL="$CI_API_V4_URL/projects/$CI_PROJECT_ID/vulnerability_findings?scope=${SECURITY_API_SCOPE}&severity=${SECURITY_API_SEVERITY}&per_page=${SECURITY_API_PER_PAGE}&pipeline_id=$CI_PIPELINE_ID"
    echo "$URL_SEARCH_VUL&page=1"
else
    URL_SEARCH_VUL="$CI_API_V4_URL/projects/$CI_PROJECT_ID/vulnerability_findings?scope=${SECURITY_API_SCOPE}&severity=${SECURITY_API_SEVERITY}&per_page=${SECURITY_API_PER_PAGE}&report_type=dependency_scanning,sast,secret_detection,container_scanning,dast"
    echo "$URL_SEARCH_VUL&page=1"
fi

FETCHED_PAGES=0

# Descarga todas las páginas (dismissed1.json, dismissed2.json, ...).
# Usa el header X-Next-Page de GitLab; si no viene, avanza por tamaño de página.
descargar_findings() {
    local page=1
    local file header_file len next

    header_file="$TMP_DIR/headers.txt"
    FETCHED_PAGES=0
    rm -f dismissed[0-9]*.json

    while [[ $page -le $SECURITY_API_MAX_PAGES ]]; do
        file="dismissed${page}.json"
        : > "$header_file"

        if ! curl -sS --fail --retry 2 --connect-timeout 15 --max-time 120 -k \
            -D "$header_file" -o "$file" \
            --header "PRIVATE-TOKEN:$ACCESS_TOKEN" "$URL_SEARCH_VUL&page=${page}"; then
            echo "⚠️ Falló la consulta de findings en la página $page"
            rm -f "$file"
            return 1
        fi

        if ! jq -e 'type == "array"' "$file" &>/dev/null; then
            echo "⚠️ La página $page no regresó un arreglo JSON válido"
            rm -f "$file"
            return 1
        fi

        FETCHED_PAGES=$page
        len=$(jq 'length' "$file")

        if grep -qi '^x-next-page:' "$header_file"; then
            next=$(grep -i '^x-next-page:' "$header_file" | tail -n1 | cut -d: -f2 | tr -d '[:space:]')
            [[ -z "$next" ]] && break
            page=$((page + 1))
        else
            [[ "$len" -lt "$SECURITY_API_PER_PAGE" ]] && break
            page=$((page + 1))
        fi
    done

    if [[ $page -gt $SECURITY_API_MAX_PAGES ]]; then
        echo "⚠️ Se alcanzó el tope de ${SECURITY_API_MAX_PAGES} páginas; puede haber findings sin leer"
    fi
    return 0
}

# Une las páginas en dismissed.json con una sola ejecución de jq.
armar_dismissed() {
    local files=()
    local i len

    for ((i = 1; i <= FETCHED_PAGES; i++)); do
        files+=("dismissed${i}.json")
        len=$(jq 'length' "dismissed${i}.json")
        echo "La pagina $i tiene $len elementos"
    done

    if [[ ${#files[@]} -eq 0 ]]; then
        echo "[]" > dismissed.json
    else
        jq -s 'add // []' "${files[@]}" > dismissed.json
    fi
}

# Descarga los findings. Con SECURITY_SYNC_CHECK=true repite la consulta hasta que
# dos lecturas seguidas sean idénticas (GitLab puede tardar en procesar reportes).
sincronizar_findings() {
    local attempt=1
    local previous=""
    local signature=""

    rm -f dismissed.json

    while [[ $attempt -le $SECURITY_SYNC_MAX_ATTEMPTS ]]; do
        if descargar_findings; then
            armar_dismissed

            if [[ "$SECURITY_SYNC_CHECK" != "true" ]]; then
                return 0
            fi

            signature=$(jq -c 'map({u: .uuid, s: .state, i: (.identifiers[0].external_id // "")}) | sort_by(.u, .s, .i)' dismissed.json | sha256sum | cut -d' ' -f1)
            echo "Sincronización $attempt/$SECURITY_SYNC_MAX_ATTEMPTS: firma ${signature:0:12}"

            if [[ "$signature" == "$previous" ]]; then
                echo "✅ Findings de GitLab estables"
                return 0
            fi
            previous="$signature"
        else
            previous=""
        fi

        attempt=$((attempt + 1))
        if [[ $attempt -le $SECURITY_SYNC_MAX_ATTEMPTS ]]; then
            sleep "$SECURITY_SYNC_WAIT_SECONDS"
        fi
    done

    echo "⚠️ No se confirmó la lectura de findings; se usa la última disponible"
    [[ -s dismissed.json ]] || echo "[]" > dismissed.json
    return 0
}

sincronizar_findings
tiempo "Findings de GitLab descargados"

lengthVF=$(jq '. | length' dismissed.json)
echo "Se concatenaron $FETCHED_PAGES pagina(s) y un total de $lengthVF elementos en el dismissed.json"
echo -e "\e[0Ksection_start:$(date +%s):show_variables[collapsed=true]\r\e[0KDISMISSED-JSON "
# cat dismissed.json
echo -e "\e[0Ksection_end:$(date +%s):show_variables\r\e[0K"

# Limpia saltos de línea y espacios del external_id (una sola ejecución, sin loop).
echo "Comienza iteracion"
jq '
    map(
        if (.identifiers | type) == "array" and (.identifiers | length) > 0 then
            .identifiers[0].external_id = (
                (.identifiers[0].external_id // "") | tostring | gsub("\\s"; "")
            )
        else
            .
        end
    )
' dismissed.json > dismissed_clean.json
echo "Proceso completado."

# Índice temporal (estado por external_id y por external_type).
# Si un mismo id aparece varias veces gana: dismissed > detected/confirmed > resolved > otros
# (igual que el comportamiento original, donde "dismissed" se evaluaba primero).
jq '
    def rank:
        if . == "dismissed" then 0
        elif . == "detected" or . == "confirmed" then 1
        elif . == "resolved" then 2
        else 3 end;
    def pick: sort_by(rank) | .[0];
    def indexar(campo):
        map({k: ((.identifiers[0][campo] // "") | tostring), v: (.state // "unknown")})
        | map(select(.k != ""))
        | group_by(.k)
        | map({key: .[0].k, value: (map(.v) | pick)})
        | from_entries;
    {
        by_id:   (indexar("external_id")),
        by_type: (indexar("external_type"))
    }
' dismissed_clean.json > "$DISMISSED_INDEX"

tiempo "Índice de findings listo"
echo "LIST VULNERABILIDADES GITLAB"
echo "Iniciando validaciones"

###############################################################################
# Validación de reportes
###############################################################################
HAS_VULNERABILITIES=""

bloquear_vulnerabilidad() {
    echo -e "❌ ${ERROR} $1  ${TXT_CLEAR} "
    flagVulne="true"
    echo "$flagVulne" > temp.txt
    contVulnes=$((contVulnes + 1))
}

# Evalúa el estado que tiene GitLab para una vulnerabilidad.
evaluar_estado() {
    local nombre="$1"
    local estado="$2"

    case "$estado" in
        dismissed)
            echo "✅ $nombre DISMISSED"
            ;;
        resolved)
            if [[ "$RESOLVED_BLOCKS" == "true" ]]; then
                bloquear_vulnerabilidad "$nombre"
            else
                echo "✅ $nombre RESOLVED"
            fi
            ;;
        detected | confirmed | not_found)
            bloquear_vulnerabilidad "$nombre"
            ;;
        *)
            echo "Revisar status de la vulnerabilidad: $nombre STATUS: $estado"
            bloquear_vulnerabilidad "$nombre"
            ;;
    esac
}

validarVulnerabilidades() {
    local reporte="$1"
    local tipo=""
    local tsv nombre estado sin_solucion

    echo -e "\e[0Ksection_start:$(date +%s):show_variables$1[collapsed=true]\r\e[0K Detalle $1"
    contVulnes=0

    if [ -e "$reporte" ]; then

        case "$reporte" in
            gl-dast-report.json)                tipo="dast" ;;
            gl-container-scanning-report.json)  tipo="container" ;;
            gl-sast-report.json)                tipo="sast" ;;
            gl-dependency-scanning-report.json) tipo="sca" ;;
            gl-secret-detection-report.json)    tipo="secret" ;;
            *)                                  tipo="otro" ;;
        esac
        echo "Inicio de validación de vulnerabilidades Altas y Criticas"

        if [[ ! -s "$reporte" ]]; then
            echo -e "${SUCCESS} No hay vulnerabilidades para el archivo $reporte ${TXT_CLEAR}"

        elif ! jq empty "$reporte" &>/dev/null; then
            echo -e "${WARNING}El archivo $reporte no contiene un JSON válido ${TXT_CLEAR}"
            if [[ "$FAIL_ON_INVALID_REPORT" == "true" ]]; then
                bloquear_vulnerabilidad "REPORTE_INVALIDO:$reporte"
            fi

        else
            tsv="$TMP_DIR/$(basename "$reporte").tsv"

            # Una sola ejecución de jq por reporte: filtra High/Critical y cruza
            # contra el índice de GitLab. Salida: nombre <TAB> estado <TAB> sin_solucion
            jq -r --slurpfile idx "$DISMISSED_INDEX" --arg tipo "$tipo" '
                def nz: if . == "" then "null" else . end;
                def limpio: tostring | gsub("\\s"; "") | nz;
                ($idx[0]) as $i
                | (.vulnerabilities // [])[]
                | select(.severity == "High" or .severity == "Critical")
                | (
                    if   $tipo == "sast"      then (.id // "null" | limpio)
                    elif $tipo == "sca"       then (.identifiers[0].value // "null" | limpio)
                    elif $tipo == "container" then (.id // "null" | limpio)
                    elif $tipo == "dast"      then (.identifiers[0].type // "null" | limpio)
                    else (.category // "null" | limpio) end
                  ) as $nombre
                | (
                    if   $tipo == "dast"   then ($i.by_type[$nombre] // "not_found")
                    elif $tipo == "secret" or $tipo == "otro" then "n/a"
                    else ($i.by_id[$nombre] // "not_found") end
                  ) as $estado
                | ((.solution // "") | tostring | contains("Unknown")) as $sin_solucion
                | [$nombre, $estado, (if $sin_solucion then "1" else "0" end)]
                | @tsv
            ' "$reporte" > "$tsv"

            if [[ ! -s "$tsv" ]]; then
                echo -e "${SUCCESS} No hay vulnerabilidades para el archivo $reporte ${TXT_CLEAR}"
            else
                echo -e "${WARNING}Existen Vulnerabilidades ${TXT_CLEAR}"
                HAS_VULNERABILITIES="si"

                if [[ "$tipo" != "secret" && "$tipo" != "otro" ]]; then
                    echo "... buscando falsos positivos..."
                fi

                while IFS=$'\t' read -r nombre estado sin_solucion; do
                    case "$tipo" in
                        container)
                            # Solo se consideran vulnerabilidades con solución.
                            if [[ "$sin_solucion" == "1" ]]; then
                                echo "🟡 $nombre SOLUTION UNKNOWN"
                            else
                                evaluar_estado "$nombre" "$estado"
                            fi
                            ;;
                        secret | otro)
                            # Secret Detection: igual que el original, no se omiten por FP.
                            bloquear_vulnerabilidad "$nombre"
                            ;;
                        *)
                            evaluar_estado "$nombre" "$estado"
                            ;;
                    esac
                done < "$tsv"
            fi
        fi

    else
        echo "no hay archivo $reporte no se puede revisar 🫣"
        if [[ "$FAIL_ON_MISSING_REPORT" == "true" ]]; then
            bloquear_vulnerabilidad "REPORTE_FALTANTE:$reporte"
        fi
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
tiempo "Validación de reportes terminada"

###############################################################################
# Resultado del quality gate (mismos códigos de salida que el original)
###############################################################################
if [[ "$CI_COMMIT_REF_SLUG" == *"golden-image-refresh"* ]]; then # Deshabilita el check vulnerabilties para temas de PGV
    echo -e "${ERROR} ⚠️ ======================= ⚠️"
    echo -e "WARNING : Vulnerabilidades existentes en despliegue 'golden-image-refresh' (Check SAST,SCA,secrets y DAST solo INFORMATIVO) "
    echo -e "🙅‍♂️ ATENCIÓN : Se encontrarón vulnerabilidades de severidad alta y crítica. 🚔 "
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
    echo -e "🙅‍♂️ ATENCIÓN : Se encontrarón vulnerabilidades de severidad alta y crítica. 🚔 "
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