"""Generador del pipeline dinamico (v2): CONFIG_CICD + catalog/  ->  ci-cd-pipeline.yml

Lo ejecuta el job Assembling a traves de generator/bootstrap.sh. Mismo contrato que scripts/cicd.py:
  entrada:  CONFIG_CICD (o PipeJSON.json) y las variables APPLY_*, TEC_BUILD, CI_*, ...
  salida:   ci-cd-pipeline.yml (+ pipe-rollback.yml, pipe-rollout*.yml, pipe-bluegreen-*.yml)
  codigos:  0 = ok, 1 = error de configuracion (igual que antes), 70 = error interno del generador
            (el bootstrap usa entonces scripts/cicd.py, el generador anterior).

Variables propias (opcionales):
  DSO_CATALOG_DIR       carpeta del catalogo (por defecto ../catalog junto a esta carpeta)
  DSO_LOG_DECORATION    false = jobs generados sin log nuevo (salida identica a la v1)
  DSO_TEMPLATES_SHA     sha de templates-ci que bajo el bootstrap (solo para el log)
  NO_COLOR              1 = log sin colores

Solo libreria estandar; compatible con Python 3.8 (imagen golden/python-38).
"""
import os
import subprocess
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from dso import decorate as D  # noqa: E402
from dso import log  # noqa: E402
from dso.catalog import Catalog  # noqa: E402
from dso.context import Context  # noqa: E402
from dso.jobs import ConfigError  # noqa: E402
from dso.miniyaml import ManifestError  # noqa: E402
from dso.pipeline import generate  # noqa: E402

EXIT_CONFIG = 1
EXIT_INTERNAL = 70
OUTPUT = "ci-cd-pipeline.yml"
RUNBOOK = "docs/wiki-pipeline-dinamico.html (sección Errores frecuentes)"


def _version():
    try:
        with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "dev"


def _top_level_jobs(text):
    names = []
    for line in text.splitlines():
        if not line or line[0] in " #-\t" or ":" not in line:
            continue
        key = line.split(":", 1)[0].strip()
        if key in ("stages", "include", "variables", "default", "workflow") or key.startswith("."):
            continue
        names.append(key)
    return names


def main():
    version = _version()
    ref = (os.environ.get("CI_BRANCH_PREV", "") or "").strip() or "main"
    sha = os.environ.get("DSO_TEMPLATES_SHA", "")
    D.configure(version, ref, sha)
    log.banner(version, ref, sha)

    catalog_dir = os.environ.get("DSO_CATALOG_DIR") or os.path.join(os.path.dirname(HERE), "catalog")
    with log.section("dso_setup", "Generador y catálogo", collapsed=True, icon="📦"):
        log.kv("Versión", version)
        log.kv("Templates ref", ref + (f" @ {sha[:8]}" if sha else ""))
        log.kv("Catálogo", catalog_dir)
        log.kv("Python", sys.version.split()[0])
        log.kv("Log en jobs generados", D.describe())
        catalog = Catalog(catalog_dir)
        log.ok("Catálogo cargado")

    ctx = Context(catalog)
    yaml_ci_cd = generate(ctx)

    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write(yaml_ci_cd)

    with log.section("dso_summary", "Resumen", icon="📋"):
        jobs = _top_level_jobs(yaml_ci_cd)
        log.kv("Archivo", OUTPUT)
        if ctx.files:
            log.kv("Archivos extra", ", ".join(ctx.files))
        log.kv("Jobs definidos", len(jobs))
        for name in jobs:
            log.out("      " + log.c("•", log.CYAN) + " " + name)
        if catalog.used:
            log.out()
            log.table(["pieza", "nombre", "status"], [list(u) for u in catalog.used])
        for w in catalog.warnings:
            log.warn(w)

    with log.section("dso_yaml", f"Contenido de {OUTPUT} (valores sensibles ocultos)", collapsed=True, icon="📄"):
        log.out(log.mask(yaml_ci_cd))

    log.out()
    log.ok(log.c(f"Pipeline generado con Templates CI v{version}", log.BOLD))
    return 0


def run():
    try:
        return main()
    except ConfigError as e:
        log.close_all()
        log.error_box("Error de configuración", str(e), e.check, RUNBOOK)
        return EXIT_CONFIG
    except subprocess.CalledProcessError as e:
        log.close_all()
        log.error_box("No se pudo leer el commit con git", str(e),
                      ["multi-job-v2 usa 'git show' para saber que archivos cambiaron",
                       "Revisa que el job tenga GIT_STRATEGY clone o fetch"], RUNBOOK)
        return EXIT_CONFIG
    except ManifestError as e:
        log.close_all()
        log.error_box("Error en el catálogo (catalog/)", str(e),
                      ["Este error es de templates-ci, no del proyecto: avisa al equipo de soporte"], RUNBOOK)
        return EXIT_INTERNAL
    except Exception:  # noqa: BLE001 - cualquier fallo interno activa el respaldo del bootstrap
        log.close_all()
        log.error_box("Error interno del generador v2", traceback.format_exc(limit=6),
                      ["El bootstrap usara el generador anterior (scripts/cicd.py)",
                       "Avisa al equipo de soporte con el link de este job"], RUNBOOK)
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(run())
