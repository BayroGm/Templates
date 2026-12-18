"""Log de los jobs que escribe el generador (deploy, delete, rollback, blue-green, IaC, check-cd).

Agrega al YAML generado un job oculto `.dso-log` con funciones de shell (POSIX: sh, ash, bash):
  dso_banner "<texto>"   logo + version de templates
  dso_open <id> "<titulo>" [true]   abre una seccion (true = colapsada)
  dso_close <id>         cierra la seccion
  dso_ok / dso_info / dso_warn / dso_err "<texto>"
y `status`, que va en after_script y dice si el job termino bien o en que fallo.

Solo se decora lo que escribe el generador. Los jobs que vienen de anchors existentes
(build, prepare, escaneos...) no se tocan: algunos corren en PowerShell (AppScan) y un
before_script global en shell los romperia.

Con DSO_LOG_DECORATION=false todas las funciones devuelven "" y el YAML generado queda
identico al del generador anterior (asi lo verifica generator/tests/parity.py).
"""
import os

from . import log as _log

ENABLED = os.environ.get("DSO_LOG_DECORATION", "true").strip().lower() not in ("false", "0", "no", "off")

_state = {"version": "", "ref": "", "sha": ""}


def configure(version, ref, sha):
    _state.update(version=version, ref=ref, sha=(sha or "")[:8])


def _safe(text):
    """Texto seguro para un escalar YAML plano dentro de comillas dobles de shell."""
    return (str(text).replace("\\", "/").replace('"', "'").replace(": ", " - ")
            .replace(" #", " ").replace("`", "'").replace("$", ""))


def _item(cmd, indent):
    return "\n" + " " * indent + "- " + cmd


def init(title, indent=6):
    """Carga las funciones y pinta el logo. Va al inicio de before_script o script."""
    if not ENABLED:
        return ""
    label = f"Templates CI v{_state['version']} - ref {_state['ref']}"
    if _state["sha"]:
        label += f" @ {_state['sha']}"
    return (_item("!reference [.dso-log, functions]", indent)
            + _item(f'dso_banner "{_safe(label)}" "{_safe(title)}"', indent))


def open(sid, title, indent=6, collapsed=False):  # noqa: A001 - nombre corto a proposito
    if not ENABLED:
        return ""
    extra = " true" if collapsed else ""
    return _item(f'dso_open {sid} "{_safe(title)}"{extra}', indent)


def close(sid, indent=6):
    if not ENABLED:
        return ""
    return _item(f"dso_close {sid}", indent)


def note(kind, text, indent=6):
    if not ENABLED:
        return ""
    return _item(f'dso_{kind} "{_safe(text)}"', indent)


def after_script():
    """Bloque after_script completo (solo para jobs que no extienden anchors).
    Lleva el estado ✔/✖ (si el log esta prendido) y despues los hooks de error activos."""
    from . import hooks
    items = (["!reference [.dso-log, status]"] if ENABLED else []) + hooks.references()
    if not items:
        return ""
    return "\n  after_script:" + "".join("\n    - " + i for i in items)


_FUNCTIONS = r"""
.dso-log:
  functions:
    - |
      dso_banner() {
        printf '\033[1;96m'
        cat <<'DSO_LOGO'
        ____             ____             ___
       |  _ \  _____   _/ ___|  ___  ___ / _ \ _ __  ___
       | | | |/ _ \ \ / /\___ \ / _ \/ __| | | | '_ \/ __|
       | |_| |  __/\ V /  ___) |  __/ (__| |_| | |_) \__ \
       |____/ \___| \_/  |____/ \___|\___|\___/| .__/|___/
                                               |_|
      DSO_LOGO
        printf '\033[0;35m  ══════════════════════════════════════════════════════════\033[0m\n'
        printf '\033[1;37m   %s\033[0m  \033[1;33m¡Actualizado!\033[0m\n' "$1"
        printf '\033[0;36m   Job %s · %s\033[0m\n' "${CI_JOB_NAME:-}" "$2"
        printf '\033[0;35m  ══════════════════════════════════════════════════════════\033[0m\n'
      }
      dso_open() {
        printf '\033[0Ksection_start:%s:%s[collapsed=%s]\r\033[0K\033[1;94m▶ %s\033[0m\n' "$(date +%s)" "$1" "${3:-false}" "$2"
      }
      dso_close() {
        printf '\033[0Ksection_end:%s:%s\r\033[0K\n' "$(date +%s)" "$1"
      }
      dso_ok()   { printf '\033[1;32m  ✔ %s\033[0m\n' "$*"; }
      dso_info() { printf '\033[0;36m  ℹ %s\033[0m\n' "$*"; }
      dso_warn() { printf '\033[1;33m  ⚠ %s\033[0m\n' "$*"; }
      dso_err()  { printf '\033[1;31m  ✖ %s\033[0m\n' "$*"; }
  status:
    - |
      if [ "${CI_JOB_STATUS:-}" = "success" ]; then
        printf '\033[1;32m  ✔ %s terminó correctamente\033[0m\n' "${CI_JOB_NAME:-job}"
      else
        printf '\033[1;31m  ✖ %s terminó con estado %s\033[0m\n' "${CI_JOB_NAME:-job}" "${CI_JOB_STATUS:-desconocido}"
        printf '\033[1;33m  ⚠ Abre la última sección (▶) del log: ahí está el paso que falló.\033[0m\n'
      fi
"""


def hidden_job():
    """Definicion de .dso-log que se agrega al final de cada archivo generado que la usa."""
    if not ENABLED:
        return ""
    return "\n# --- Log de Templates CI (generado) ---" + _FUNCTIONS


def describe():
    return "activado" if ENABLED else "desactivado (DSO_LOG_DECORATION=false)"


__all__ = ["ENABLED", "configure", "init", "open", "close", "note", "after_script", "hidden_job", "describe", "_log"]
