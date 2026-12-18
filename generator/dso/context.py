"""Estado compartido de una generacion (antes: variables globales de scripts/cicd.py)."""
import os

TEMPLATES_PROJECT = "devsecops/templates-ci"


def env(name, default=None):
    return os.environ.get(name, default)


class Context:
    def __init__(self, catalog):
        self.catalog = catalog
        self.templates_ref = (os.environ.get("CI_BRANCH_PREV", "") or "").strip() or "main"
        # flag_dast y flagDelete del generador anterior: se conservan con el mismo comportamiento
        # (flag_dast pasa de una entrada de CONFIG_CICD a la siguiente).
        self.flag_dast = False
        self.flag_delete = False
        self.files = []           # archivos escritos (ademas de ci-cd-pipeline.yml)
        self.events = []          # (tipo, texto) para el resumen del log

    def event(self, kind, text):
        self.events.append((kind, text))

    def write_file(self, name, content):
        with open(name, "w", encoding="utf-8") as f:
            f.write(content)
        if name not in self.files:
            self.files.append(name)
