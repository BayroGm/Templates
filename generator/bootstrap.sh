#!/bin/sh
# Bootstrap del generador v2. Lo ejecuta el job Assembling (frameworks/framework_base.yml)
# en lugar de "python3 cicd.py". Mismo resultado: ci-cd-pipeline.yml en la carpeta actual.
#
#  1. Baja generator/ y catalog/ de templates-ci (ref CI_BRANCH_PREV o main) a .dso/
#  2. Corre python3 .dso/generator/cicd.py
#  3. Si no se pudo bajar, o el generador v2 tuvo un error interno (codigo 70),
#     usa el generador anterior: python3 cicd.py (Assembling ya lo descargo).
#
# Variables opcionales:
#  DSO_GENERATOR=legacy   usar siempre scripts/cicd.py (apagado de emergencia, sin tocar templates)
#  DSO_SHADOW=true        tambien corre el generador anterior y compara (solo informa, no cambia nada)
#  DSO_SOURCE_DIR=<ruta>  usar generator/ y catalog/ de una carpeta local (pruebas)
set -u

REF="${CI_BRANCH_PREV:-main}"
WORK=".dso"

c_info='\033[0;36m'; c_ok='\033[1;32m'; c_warn='\033[1;33m'; c_err='\033[1;31m'; c_t='\033[1;94m'; c_0='\033[0m'
open_s()  { printf '\033[0Ksection_start:%s:%s[collapsed=%s]\r\033[0K%b▶ %s%b\n' "$(date +%s)" "$1" "${3:-true}" "$c_t" "$2" "$c_0"; }
close_s() { printf '\033[0Ksection_end:%s:%s\r\033[0K\n' "$(date +%s)" "$1"; }
say()  { printf '%b  ℹ %s%b\n' "$c_info" "$*" "$c_0"; }
ok()   { printf '%b  ✔ %s%b\n' "$c_ok" "$*" "$c_0"; }
warn() { printf '%b  ⚠ %s%b\n' "$c_warn" "$*" "$c_0"; }

legacy() {
  warn "$1"
  warn "Usando el generador anterior (scripts/cicd.py)"
  python3 cicd.py
  exit $?
}

if [ "${DSO_GENERATOR:-v2}" = "legacy" ]; then
  legacy "DSO_GENERATOR=legacy"
fi

open_s dso_bootstrap "Descargando generador v2 y catálogo (ref $REF)"
if [ -n "${DSO_SOURCE_DIR:-}" ]; then
  SRC="$DSO_SOURCE_DIR"
  say "Fuente local: $SRC"
else
  rm -rf "$WORK" && mkdir -p "$WORK"
  API="$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository"
  for part in generator catalog; do
    if ! curl -sSfk -H "PRIVATE-TOKEN:$ACCESS_TOKEN" -o "$WORK/$part.tar.gz" \
         "$API/archive.tar.gz?sha=$REF&path=$part"; then
      close_s dso_bootstrap
      legacy "No se pudo descargar $part/ de templates-ci"
    fi
  done
  SHA=$(python3 - "$WORK" <<'PY'
import os, re, sys, tarfile
work = sys.argv[1]
sha = ""
for part in ("generator", "catalog"):
    with tarfile.open(os.path.join(work, part + ".tar.gz")) as tar:
        for m in tar.getmembers():
            name = m.name.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/") or not (m.isfile() or m.isdir()):
                continue  # solo archivos y carpetas dentro del destino
            top, _, rest = name.partition("/")
            if not rest or not rest.startswith(part):
                continue
            found = re.search(r"[0-9a-f]{40}", top)
            if not sha and found:
                sha = found.group(0)
            m.name = rest
            tar.extract(m, work)
print(sha)
PY
  ) || { close_s dso_bootstrap; legacy "No se pudo extraer el generador"; }
  export DSO_TEMPLATES_SHA="$SHA"
  SRC="$WORK"
fi
if [ ! -f "$SRC/generator/cicd.py" ] || [ ! -d "$SRC/catalog" ]; then
  close_s dso_bootstrap
  legacy "El generador v2 no esta completo en $SRC"
fi
ok "Generador v2 listo $(cat "$SRC/generator/VERSION" 2>/dev/null) ${DSO_TEMPLATES_SHA:-}"
close_s dso_bootstrap

export DSO_CATALOG_DIR="$SRC/catalog"
python3 "$SRC/generator/cicd.py"
rc=$?
if [ "$rc" -eq 70 ]; then
  legacy "Error interno del generador v2 (codigo 70)"
fi

if [ "$rc" -eq 0 ] && [ "${DSO_SHADOW:-false}" = "true" ]; then
  open_s dso_shadow "Modo sombra: comparando con el generador anterior"
  SH_DIR="$WORK/shadow"; rm -rf "$SH_DIR"; mkdir -p "$SH_DIR"
  cp cicd.py "$SH_DIR/" 2>/dev/null; cp PipeJSON.json "$SH_DIR/" 2>/dev/null
  ( cd "$SH_DIR" && DSO_LOG_DECORATION=false python3 cicd.py >/dev/null 2>&1 )
  DSO_LOG_DECORATION=false DSO_CATALOG_DIR="$SRC/catalog" python3 "$SRC/generator/cicd.py" >/dev/null 2>&1 \
    && mv ci-cd-pipeline.yml "$WORK/plain.yml"
  python3 "$SRC/generator/cicd.py" >/dev/null 2>&1   # deja otra vez la salida con log
  if python3 - "$SH_DIR/ci-cd-pipeline.yml" "$WORK/plain.yml" <<'PY'
import sys
def norm(p):
    try:
        return [l.rstrip() for l in open(p, encoding="utf-8") if l.strip()]
    except OSError:
        return None
a, b = norm(sys.argv[1]), norm(sys.argv[2])
sys.exit(0 if a is not None and a == b else 1)
PY
  then ok "Mismo pipeline que el generador anterior"
  else warn "El pipeline difiere del generador anterior: avisa al equipo de soporte (no afecta este pipeline)"
  fi
  close_s dso_shadow
fi
exit "$rc"
