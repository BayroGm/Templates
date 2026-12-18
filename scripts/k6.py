#!/usr/bin/env python3

import sys
import os
import subprocess
import json
import requests
from pathlib import Path
import xml.etree.ElementTree as ET

# =========================
# Inputs
# =========================
PROJECT_NAME = sys.argv[1]
BRANCH = sys.argv[2]
ENVIRONMENT = sys.argv[3]
PIPELINE_ID = sys.argv[4]

# =========================
# Env vars GitLab
# =========================
CI_API = os.getenv("CI_API_V4_URL")
ACCESS_TOKEN = os.getenv("ACCESS_TOKEN")
PATH_REPO_HELM = os.getenv("PATH_REPO_HELM")

INSUMOS_PROJECT_PATH = f"{PATH_REPO_HELM}/insumos_k6"

HEADERS = {"PRIVATE-TOKEN": ACCESS_TOKEN}

WORKDIR = Path("k6-workdir")
WORKDIR.mkdir(exist_ok=True)

REPORT_JSON = "k6-report.json"
REPORT_XML = "k6-report.xml"

# =========================
# Helpers
# =========================
def api_get(url):
    r = requests.get(url, headers=HEADERS, verify=False)
    if r.status_code != 200:
        return None
    return r.json()

def encode_path(path):
    return path.replace("/", "%2F")

# =========================
# 1. Obtener ID del repo insumos
# =========================
project_api = f"{CI_API}/projects/{encode_path(INSUMOS_PROJECT_PATH)}"
project = api_get(project_api)

if not project or "id" not in project:
    print("⚠️ Repo insumos_k6 no accesible. K6 omitido.")
    sys.exit(0)

INSUMOS_PROJECT_ID = project["id"]
print(f"✅ insumos_k6 ID: {INSUMOS_PROJECT_ID}")

# =========================
# 2. Listar JSON del proyecto
# =========================
tree_api = f"{CI_API}/projects/{INSUMOS_PROJECT_ID}/repository/tree?path={PROJECT_NAME}&per_page=100"
tree = api_get(tree_api)

if not tree or not isinstance(tree, list):
    print("⚠️ No hay insumos para este proyecto. K6 omitido.")
    sys.exit(0)

json_files = [f for f in tree if f["type"] == "blob" and f["name"].endswith(".json")]

if not json_files:
    print("⚠️ No hay archivos JSON para K6.")
    sys.exit(0)

print(f"📂 {len(json_files)} insumos encontrados")

# =========================
# 3. Descargar insumos
# =========================
paths = []
for file in json_files:
    raw_api = (
        f"{CI_API}/projects/{INSUMOS_PROJECT_ID}/repository/files/"
        f"{encode_path(file['path'])}/raw?ref=main"
    )
    r = requests.get(raw_api, headers=HEADERS, verify=False)
    local = WORKDIR / file["name"]
    local.write_text(r.text)
    paths.append(local)

# =========================
# 4. Ejecutar k6
# =========================
results = []

for json_file in paths:
    print(f"🚀 Ejecutando k6 → {json_file.name}")

    cmd = [
        "k6", "run", "k6/run_from_json.js",
        "-e", f"K6_JSON={json_file}"
    ]

    proc = subprocess.run(cmd, capture_output=True, text=True)

    results.append({
        "file": json_file.name,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr
    })

# =========================
# 5. Guardar reporte JSON
# =========================
with open(REPORT_JSON, "w") as f:
    json.dump(results, f, indent=2)

# =========================
# 6. Generar JUnit XML
# =========================
testsuite = ET.Element("testsuite", name="k6-performance", tests=str(len(results)))

failures = 0
for r in results:
    case = ET.SubElement(testsuite, "testcase", name=r["file"])
    if r["returncode"] != 0:
        failures += 1
        fail = ET.SubElement(case, "failure")
        fail.text = r["stderr"]

testsuite.set("failures", str(failures))
ET.ElementTree(testsuite).write(REPORT_XML)

# =========================
# 7. Exit code (gate)
# =========================
if failures > 0:
    print("❌ K6 detectó fallas")
    sys.exit(1)

print("✅ Pruebas K6 exitosas")
sys.exit(0)