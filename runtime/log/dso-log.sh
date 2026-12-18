#!/bin/sh
# Libreria de log de Templates CI para scripts .sh (flujos, run.sh, trigger.sh, pasos nuevos).
# Mismas funciones que el job oculto .dso-log que agrega el generador a los jobs que escribe.
#
# Uso dentro de un script:
#   . "$(dirname "$0")/../../runtime/log/dso-log.sh"     (o la ruta donde se descargue)
#   dso_banner "Templates CI v2.0.0" "Golden image refresh"
#   dso_open build "Construyendo imagen"          # seccion abierta
#   dso_open vars  "Variables" true               # seccion colapsada
#   ...
#   dso_close build
#   dso_ok "Listo"; dso_info "dato"; dso_warn "cuidado"; dso_err "fallo"
#   dso_step build "Construyendo imagen" podman build ...   # abre, corre, cierra y dice ✔/✖
#
# POSIX sh (sh, ash, dash, bash). NO_COLOR=1 quita los colores.

if [ -n "${NO_COLOR:-}" ]; then
  _dso_c() { :; }
else
  _dso_c() { printf '\033[%sm' "$1"; }
fi

dso_banner() {
  _dso_c "1;96"
  cat <<'DSO_LOGO'
  ____             ____             ___
 |  _ \  _____   _/ ___|  ___  ___ / _ \ _ __  ___
 | | | |/ _ \ \ / /\___ \ / _ \/ __| | | | '_ \/ __|
 | |_| |  __/\ V /  ___) |  __/ (__| |_| | |_) \__ \
 |____/ \___| \_/  |____/ \___|\___|\___/| .__/|___/
                                         |_|
DSO_LOGO
  _dso_c "0;35"; printf '  ══════════════════════════════════════════════════════════\n'
  _dso_c "1;37"; printf '   %s' "${1:-Templates CI}"; _dso_c "1;33"; printf '  ¡Actualizado!\n'
  _dso_c "0;36"; printf '   Job %s · %s\n' "${CI_JOB_NAME:-local}" "${2:-}"
  _dso_c "0;35"; printf '  ══════════════════════════════════════════════════════════\n'; _dso_c 0
}

dso_open() {
  printf '\033[0Ksection_start:%s:%s[collapsed=%s]\r\033[0K' "$(date +%s)" "$1" "${3:-false}"
  _dso_c "1;94"; printf '▶ %s' "$2"; _dso_c 0; printf '\n'
}

dso_close() {
  printf '\033[0Ksection_end:%s:%s\r\033[0K\n' "$(date +%s)" "$1"
}

dso_ok()   { _dso_c "1;32"; printf '  ✔ %s' "$*"; _dso_c 0; printf '\n'; }
dso_info() { _dso_c "0;36"; printf '  ℹ %s' "$*"; _dso_c 0; printf '\n'; }
dso_warn() { _dso_c "1;33"; printf '  ⚠ %s' "$*"; _dso_c 0; printf '\n'; }
dso_err()  { _dso_c "1;31"; printf '  ✖ %s' "$*"; _dso_c 0; printf '\n'; }

# dso_step <id> "<titulo>" comando args...   -> mismo codigo de salida que el comando
dso_step() {
  _id="$1"; _title="$2"; shift 2
  dso_open "$_id" "$_title"
  "$@"; _rc=$?
  dso_close "$_id"
  if [ "$_rc" -eq 0 ]; then dso_ok "$_title"; else dso_err "$_title (codigo $_rc)"; fi
  return "$_rc"
}
