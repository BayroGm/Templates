#!/usr/bin/env python3

import os
import sys
import json
import ssl
import urllib.request
from urllib.parse import quote
import subprocess
import xml.etree.ElementTree as ET

ssl._create_default_https_context = ssl._create_unverified_context

# =========================
# Variables CI
# =========================
CI_API = os.getenv("CI_API_V4_URL")
TOKEN = os.getenv("ACCESS_TOKEN")
NAMESPACE = os.getenv("CI_PROJECT_NAMESPACE")
PROJECT = os.getenv("CI_PROJECT_NAME")
BRANCH = os.getenv("CI_COMMIT_REF_NAME")
TEMPLATES_ID = os.getenv("ID_PROJECT_TEMPLATES")

# =========================
# Helpers
# =========================
def api_get(url):
    print(f" Ejecutando k6 para {url}")
    req = urllib.request.Request(url, headers={"PRIVATE-TOKEN": TOKEN})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode())

# =========================
# MODO RUN → ejecuta k6
# =========================
if len(sys.argv) > 1 and sys.argv[1] == "run":
    json_name = sys.argv[2]

    print(f"🚀 Ejecutando k6 para {json_name}")

    # El JSON ya existe en el repo insumos_k6,
    # se asume que el job hijo lo descargó o CI lo montó
    result = subprocess.run(
        ["k6", "run", "k6/run_from_json.js", "-e", f"K6_JSON={json_name}"],
        capture_output=True,
        text=True
    )

    # Reporte JSON
    with open("k6-report.json", "w") as f:
        json.dump({
            "request": json_name,
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr
        }, f, indent=2)

    # Reporte JUnit
    suite = ET.Element(
        "testsuite",
        name="k6-performance",
        tests="1",
        failures="1" if result.returncode != 0 else "0"
    )
    case = ET.SubElement(suite, "testcase", name=json_name)

    if result.returncode != 0:
        fail = ET.SubElement(case, "failure")
        fail.text = result.stderr

    ET.ElementTree(suite).write("k6-report.xml")

    sys.exit(result.returncode)

# =========================
# MODO DISCOVER (default)
# =========================
print("🔍 Descubriendo insumos k6")

# Proyecto insumos_k6 en el MISMO grupo
insumos_project_path = f"{NAMESPACE}/insumos_k6"
encoded_project = quote(insumos_project_path, safe="")

project_info = api_get(f"{CI_API}/projects/{encoded_project}")
INSUMOS_ID = project_info.get("id")
DEFAULT_BRANCH = project_info.get("default_branch", "main")

print(f"✅ insumos_k6 id={INSUMOS_ID}, branch={DEFAULT_BRANCH}")

# Path requerido:
# insumos_k6/<CI_PROJECT_NAME>/<rama>/*.json
relative_path = f"{PROJECT}/{BRANCH}"
encoded_path = quote(relative_path, safe="")

tree = api_get(
    f"{CI_API}/projects/{INSUMOS_ID}/repository/tree"
    f"?ref={DEFAULT_BRANCH}&recursive=true&per_page=100"
)

# Filtrar solo JSON que estén en:
# <CI_PROJECT_NAME>/<rama>/*.json
expected_prefix = f"/{BRANCH}/"

json_files = [
    item["name"]
    for item in tree
    if item.get("type") == "blob"
    and f"/{BRANCH}/" in item.get("path", "")
    and item["name"].endswith(".json")
]

print(f"📂 Se encontraron {len(json_files)} insumos k6")

# =========================
# Generar child pipeline
# =========================
with open("k6-child.yml", "w") as yml:
    yml.write(f"""
stages: 
- deploy
              
      """)
    for name in json_files:
        job = name.replace(".json", "")

        yml.write(f"""
k6-{job}:
  stage: deploy
  when: manual
  variables:
    INSUMOS_PROJECT_ID: "{INSUMOS_ID}"
  image:
    name: quay.ocp.banorte.com/base/grafana/k6
    entrypoint: ['']
  before_script:
    - apk add --no-cache curl
  script:
    - echo "Ejecutando k6 para {name}"
    - echo "$CI_API_V4_URL/projects/$INSUMOS_PROJECT_ID/repository/files/prueba%2Fdev%2F{name}/raw?ref=dev"

    # Descargar el JSON de insumos_k6
    - echo "$CI_API_V4_URL/projects/$INSUMOS_PROJECT_ID/repository/files/prueba%2Fdev%2F{name}/raw?ref=dev"
    - curl -s -k -o {name} -k -H "PRIVATE-TOKEN:$ACCESS_TOKEN"  \
      "$CI_API_V4_URL/projects/$INSUMOS_PROJECT_ID/repository/files/prueba%2Fdev%2F{name}/raw?ref=dev"
    - cat {name}
    - curl -o run_from_json.js -k -H "PRIVATE-TOKEN:$ACCESS_TOKEN" "$CI_API_V4_URL/projects/$ID_PROJECT_TEMPLATES/repository/files/scripts%2Frun_from_json.js/raw?ref=main"

    # DEBUG
    - echo "===== VERSION K6 ====="
    - k6 version

    - echo "===== TAMAÑO SCRIPT ====="
    - wc -c run_from_json.js

    - echo "===== CONTENIDO SCRIPT ====="
    - cat run_from_json.js

    - echo "===== BUSCANDO FS ====="
    - grep -n "fs" run_from_json.js || true

    - echo "===== EJECUTANDO ====="
    
    - |
        K6_WEB_DASHBOARD=true \
        K6_WEB_DASHBOARD_PORT=-1 \
        K6_WEB_DASHBOARD_EXPORT=k6-report.html \
        k6 run run_from_json.js \
          -e K6_JSON={name} \
          --summary-export=k6-report.json

    - |
      echo "=================================="
      echo "K6 EXECUTION FINISHED"
      echo "=================================="

      cat summary.json || true

      echo "=================================="


    # Convertir a JUnit (si tu script k6 lo genera)
    # o usar thresholds para fallar el job

  artifacts:
    when: always

    paths:
      - k6-report.html
      - k6-report.json
      - summary.json

""")

print("✅ k6-child.yml generado correctamente")



# Reportes vacíos (para que GitLab no falle)
with open("k6-report.json", "w") as f:
    json.dump([], f)

suite = ET.Element("testsuite", name="k6-performance", tests="0", failures="0")
ET.ElementTree(suite).write("k6-report.xml")



sys.exit(0)