"""Log del job Assembling: logo, colores, secciones colapsables y enmascarado.

Las secciones usan el formato de GitLab:
  \\e[0Ksection_start:<epoch>:<nombre>[collapsed=true]\\r\\e[0K<titulo>
  \\e[0Ksection_end:<epoch>:<nombre>\\r\\e[0K
Define NO_COLOR=1 para quitar los colores (las secciones se mantienen).
"""
import os
import re
import sys
import time

_COLOR = os.environ.get("NO_COLOR", "") == ""

# El log usa simbolos y acentos: se fuerza UTF-8 aunque el runner tenga otro locale
# (y si algun caracter no se puede escribir, se reemplaza en vez de fallar).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
BLUE = "\033[34m"
MAGENTA = "\033[35m"
CYAN = "\033[36m"
WHITE = "\033[37m"
BRIGHT_CYAN = "\033[96m"
BRIGHT_BLUE = "\033[94m"
BRIGHT_MAGENTA = "\033[95m"


def c(text, *codes):
    if not _COLOR or not codes:
        return str(text)
    return "".join(codes) + str(text) + RESET


def out(text=""):
    sys.stdout.write(str(text) + "\n")
    sys.stdout.flush()


LOGO = [
    r"  ____             ____             ___            ",
    r" |  _ \  _____   _/ ___|  ___  ___ / _ \ _ __  ___ ",
    r" | | | |/ _ \ \ / /\___ \ / _ \/ __| | | | '_ \/ __|",
    r" | |_| |  __/\ V /  ___) |  __/ (__| |_| | |_) \__ \ ",
    r" |____/ \___| \_/  |____/ \___|\___|\___/| .__/|___/",
    r"                                         |_|        ",
]
_LOGO_COLORS = [BRIGHT_CYAN, BRIGHT_CYAN, CYAN, BRIGHT_BLUE, BLUE, BRIGHT_MAGENTA]


def banner(version, ref, sha, generator="v2"):
    width = 58
    out()
    for line, col in zip(LOGO, _LOGO_COLORS):
        out(c(line, BOLD, col))
    out(c("  " + "═" * width, MAGENTA))
    out("   " + c("Templates CI", BOLD, WHITE) + c("  ·  ", DIM) + c(f"Pipeline dinámico v{version}", BOLD, GREEN)
        + c("  ·  ", DIM) + c("¡Actualizado!", BOLD, YELLOW))
    detail = f"generador {generator} + catálogo  ·  ref {ref}"
    if sha:
        detail += f" @ {sha[:8]}"
    out("   " + c(detail, CYAN))
    out(c("  " + "═" * width, MAGENTA))
    out()


_open_sections = []


def _ts():
    return str(int(time.time()))


def section_start(name, title, collapsed=False, icon="▶"):
    _open_sections.append(name)
    flag = "[collapsed=true]" if collapsed else ""
    sys.stdout.write(f"\033[0Ksection_start:{_ts()}:{name}{flag}\r\033[0K"
                     + c(f"{icon} {title}", BOLD, BRIGHT_BLUE) + "\n")
    sys.stdout.flush()


def section_end(name):
    if name in _open_sections:
        _open_sections.remove(name)
    sys.stdout.write(f"\033[0Ksection_end:{_ts()}:{name}\r\033[0K\n")
    sys.stdout.flush()


def close_all():
    for name in list(reversed(_open_sections)):
        section_end(name)


class section:
    """with log.section("dso_ci", "Generando CI"): ..."""

    def __init__(self, name, title, collapsed=False, icon="▶"):
        self.name, self.title, self.collapsed, self.icon = name, title, collapsed, icon

    def __enter__(self):
        section_start(self.name, self.title, self.collapsed, self.icon)
        return self

    def __exit__(self, *exc):
        section_end(self.name)
        return False


def step(text):
    out(c("  → ", BOLD, CYAN) + str(text))


def ok(text):
    out(c("  ✔ ", BOLD, GREEN) + str(text))


def info(text):
    out(c("  ℹ ", CYAN) + c(text, DIM))


def warn(text):
    out(c("  ⚠ ", BOLD, YELLOW) + c(text, YELLOW))


def error(text):
    out(c("  ✖ ", BOLD, RED) + c(text, BOLD, RED))


def kv(key, value, width=24):
    out("    " + c(f"{key:<{width}}", DIM) + str(value))


def table(headers, rows):
    widths = [len(h) for h in headers]
    for r in rows:
        for i, v in enumerate(r):
            widths[i] = max(widths[i], len(str(v)))
    line = "    " + "  ".join(c(f"{h:<{widths[i]}}", BOLD) for i, h in enumerate(headers))
    out(line)
    out("    " + "  ".join("─" * w for w in widths))
    for r in rows:
        out("    " + "  ".join(f"{str(v):<{widths[i]}}" for i, v in enumerate(r)))


def error_box(title, what, check=None, runbook=None):
    bar = c("  " + "━" * 58, RED)
    out()
    out(bar)
    out("  " + c(f"✖ {title}", BOLD, RED))
    out(bar)
    for line in str(what).splitlines():
        out("    " + line)
    if check:
        out()
        out("    " + c("Qué revisar:", BOLD))
        for item in check:
            out("      • " + item)
    if runbook:
        out()
        out("    " + c("Guía:", BOLD) + " " + runbook)
    out(bar)
    out()


# ---------------------------------------------------------------- enmascarado
_SENSITIVE_KEY = re.compile(
    r"^(\s*-?\s*[\"']?[A-Za-z0-9_.-]*(?:TOKEN|PASSWORD|PASSWD|PASS|SECRET|APIKEY|API_KEY|PRIVATE_KEY|CREDENTIAL|AUTH)"
    r"[A-Za-z0-9_.-]*[\"']?\s*:\s*)(.+)$", re.I | re.M)


def _mask_value(m):
    value = m.group(2).strip()
    # Las referencias a variables ($VAR, ${VAR}) no son secretos: se dejan visibles.
    if re.fullmatch(r"[\"']?\$\{?[A-Za-z_][A-Za-z0-9_]*\}?[\"']?", value):
        return m.group(0)
    if value in ("", "|", ">", "null", "~"):
        return m.group(0)
    return m.group(1) + "********************"


def mask(text):
    """Oculta valores de claves sensibles al imprimir el YAML en el log. No cambia los archivos."""
    text = _SENSITIVE_KEY.sub(_mask_value, text)
    # bloques 'value: "..."' de credenciales iOS (dos lineas)
    text = re.sub(r'((?:IOS_[A-Z_]*PASSWORD|IOS_UPLOAD_APPLE_ID):\s*\n\s*value:\s*)"(?:[^"\\]|\\.)*"',
                  r'\1"********************"', text)
    # tokens largos tipo JWT en cualquier lugar
    text = re.sub(r"\beyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}", "********************", text)
    return text
