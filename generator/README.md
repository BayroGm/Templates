# Generador v2

`Assembling` → `generator/bootstrap.sh` → `generator/cicd.py` → `ci-cd-pipeline.yml`

| Archivo | Qué hace |
|---|---|
| `bootstrap.sh` | Baja `generator/` y `catalog/` (ref `CI_BRANCH_PREV` o `main`), corre el generador y usa `scripts/cicd.py` si algo falla |
| `cicd.py` | Entrada: logo, versión, secciones del log, resumen y códigos de salida (0 ok, 1 configuración, 70 interno) |
| `dso/pipeline.py` | Etapas CI y CD (antes `generate_ci_from_json` / `generate_cd_from_json`) |
| `dso/jobs.py` | Plantillas de jobs portadas de `scripts/cicd.py` sin cambios de formato |
| `dso/includes.py`, `dso/scripts.py` | Includes y fragmentos tomados del catálogo |
| `dso/catalog.py`, `dso/miniyaml.py` | Lectura y validación de `catalog/` (solo librería estándar) |
| `dso/log.py`, `dso/decorate.py` | Log de `Assembling` y log de los jobs generados (`.dso-log`) |
| `tests/parity.py` | Compara contra `scripts/cicd.py` con 251 casos |
| `VERSION` | Versión que se muestra en los logs. Súbela en cada cambio que llegue a `main` |

Requisitos: Python 3.8+, sin dependencias (la imagen `golden/python-38` puede no tener PyYAML).
PyYAML solo hace falta para la parte de `tests/parity.py` que valida el YAML con log.

Prueba local (desde la raíz del repo):

```
python generator/tests/parity.py
python generator/tests/parity.py --only "type=helm" --verbose
```

Variables: `DSO_GENERATOR=legacy`, `DSO_SHADOW=true`, `DSO_LOG_DECORATION=false`, `DSO_CATALOG_DIR`, `DSO_SOURCE_DIR`, `NO_COLOR=1`.
Más detalle en `catalog/README.md`.
