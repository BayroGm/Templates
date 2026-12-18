#!/usr/bin/env python3
import sys
import json
import subprocess
import time
from pathlib import Path
from collections import defaultdict


# ================== VALIDACIÓN DE ARGUMENTOS ==================
if len(sys.argv) < 3:
    raise SystemExit(
        "Uso: python3 sanity_api.py <project_name> <sanity_repo_path>"
    )

project_name = sys.argv[1].strip()
repo_path = Path(sys.argv[2]).resolve()

project_dir = repo_path / project_name


# ================== UTILIDADES ==================
def run(cmd):
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True
    )


def resolve_body(body, requests_dir):
    """
    Devuelve:
    - body_data: str | Path | None
    - content_type: str | None
    """
    if body is None or body == "":
        return None, None

    # JSON inline
    if isinstance(body, (dict, list)):
        return json.dumps(body), "application/json"

    # Archivo (xml, json, binario)
    if isinstance(body, str):
        path = requests_dir / body
        if not path.exists():
            raise FileNotFoundError(f"Body no encontrado: {path}")

        if body.endswith(".json"):
            return path, "application/json"
        if body.endswith(".xml"):
            return path, "application/xml"

        return path, "application/octet-stream"

    raise ValueError("Formato de body no soportado")


# ================== EJECUCIÓN DE ENDPOINT ==================
def run_endpoint(ep, alias, base_url, requests_dir):
    method = ep.get("method", "GET").upper()
    expected = ep.get("expected_code")
    body = ep.get("body")

    # Resolver URL
    if "url" in ep:
        url = ep["url"]
    else:
        url = base_url.rstrip("/") + ep["path"]

    curl_cmd = [
        "curl",
        "-sS",
        "--connect-timeout", "5",
        "--max-time", "20",
        "-X", method,
        "-w", "%{http_code}",
        "-o", "response.bin"
    ]

    try:
        body_data, content_type = resolve_body(body, requests_dir)
    except Exception as e:
        return False, f"Error en body: {e}", "000", 0

    if body_data:
        curl_cmd += ["-H", f"Content-Type: {content_type}"]
        if isinstance(body_data, Path):
            curl_cmd += ["--data-binary", f"@{body_data}"]
        else:
            curl_cmd += ["--data-binary", body_data]

    curl_cmd.append(url)

    start = time.time()
    completed = run(curl_cmd)
    elapsed = time.time() - start

    code = completed.stdout.strip() if completed.stdout.strip().isdigit() else "000"

    if expected is not None:
        ok = completed.returncode == 0 and int(code) == int(expected)
    else:
        ok = completed.returncode == 0 and int(code) < 400

    error_detail = None
    if not ok:
        error_detail = completed.stderr.strip() or Path("response.bin").read_text(errors="ignore")

    return ok, error_detail, code, elapsed


# ================== MAIN ==================
print(f"🚀 Ejecutando sanity path : {repo_path}\n ")
print(f"🚀 Ejecutando sanity carpeta : {project_dir}\n ")
print(f"🚀 Ejecutando sanity para: {project_name}\n ")

if not project_dir.exists():
    print(f"ℹ️ No hay sanity definido para {project_name}")
    print("📌 Se omite ejecución de sanity")
    sys.exit(0)

endpoints_file = project_dir / "endpoints.json"
requests_dir = project_dir / "requests"

if not endpoints_file.exists():
    print(f"ℹ️ No existe endpoints.json para {project_name}")
    sys.exit(0)

with open(endpoints_file, encoding="utf-8") as f:
    config = json.load(f)

base_url = config.get("base_url", "")
endpoints = config.get("endpoints", [])

if not endpoints:
    print("ℹ️ No hay endpoints definidos")
    sys.exit(0)

results = []
counter = defaultdict(int)

for ep in endpoints:
    base = ep["name"]
    counter[base] += 1
    alias = f"{base}#{counter[base]}"

    ok, error_detail, code, elapsed = run_endpoint(
        ep, alias, base_url, requests_dir
    )

    results.append({
        "alias": alias,
        "method": ep.get("method", "GET"),
        "code": code,
        "time": f"{elapsed:.2f}s",
        "ok": ok,
        "error": error_detail
    })

    if not ok:
        print(f"❌ ERROR – {alias}")
        print(f"HTTP   : {code}")
        print(f"Tiempo : {elapsed:.2f}s")
        print(error_detail)
        print("-" * 50)


# ================== RESUMEN FINAL ==================
print("\n" + "=" * 56)
print("✅ SANITY TEST – RESUMEN FINAL")
print("=" * 56)
print("| Endpoint | Método | HTTP | Tiempo | Resultado |")
print("|----------|--------|------|--------|-----------|")

failed = False
for r in results:
    res = "✅ OK" if r["ok"] else "❌ ERROR"
    print(
        f"| {r['alias']:<8} "
        f"| {r['method']:<6} "
        f"| {r['code']:<4} "
        f"| {r['time']:<6} "
        f"| {res:<9} |"
    )
    if not r["ok"]:
        failed = True

if failed:
    print("\n📌 Resultado del sanity: FAILED")
    sys.exit(1)

print("\n📌 Resultado del sanity: OK")
sys.exit(0)