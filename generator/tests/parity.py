"""Prueba de paridad: generador v2 (generator/cicd.py + catalog/) contra scripts/cicd.py.

Corre los dos generadores con la misma matriz de casos (cada perfil ci, tecnologia, tipo de
deploy, plataforma, blue-green, multi-job, IaC, iOS, banderas APPLY_* y casos de rama) y compara:
  1. si los dos terminan bien o los dos fallan;
  2. los mismos archivos .yml generados;
  3. el mismo texto (sin espacios al final de linea ni lineas en blanco), con DSO_LOG_DECORATION=false;
  4. con el log nuevo activado: YAML valido y los mismos jobs (mas el job oculto .dso-log);
  5. con APPLY_AI_DIAGNOSTICS=true: YAML valido, mismos jobs (+ default y variables), el include
     de ai-diagnostics.yml en cada archivo que lo usa y ningun trigger con after_script.

Uso:
  python generator/tests/parity.py                 # repo = carpeta actual
  python generator/tests/parity.py --repo <ruta> --verbose
Requiere PyYAML solo para el punto 4 (si no esta, se omite y se avisa).
"""
import argparse
import difflib
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile

def make_workdir(with_dirs):
    d = tempfile.mkdtemp(prefix="cicd-")
    if with_dirs:
        for p, c in [("cloud-functions/fn_cobros/main.py", "x=1\n"),
                     ("workflows/wf-alta.yaml", "main: {}\n"),
                     ("store-procedures/ventas/sp_total.sql", "select 1;\n")]:
            fp = os.path.join(d, p)
            os.makedirs(os.path.dirname(fp), exist_ok=True)
            with open(fp, "w") as f:
                f.write(c)
        subprocess.run(["git", "init", "-q"], cwd=d)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A"], cwd=d)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x"], cwd=d)
    return d

BASE_ENV = {
    "CI_COMMIT_BRANCH": "dev", "TEC_BUILD": "mvn-quarkus", "APPLY_UNIT_TEST": "true",
    "APPLY_DEPLOY_ARTIFACTS": "false", "APPLY_SAST_SCA": "true", "APPLY_DAST": "true",
    "APPLY_SECRETS": "true", "APPLY_CONTAINER": "true", "CI_COMMIT_SHA": "HEAD",
    "RUNNER_IOS": "ios", "RUNNER_INTERNET_TAG": "inet",
}
CLUSTER = {"name": "dev-1", "OPENSHIFT_SERVER": "https://api.example:6443",
           "OPENSHIFT_TOKEN": "$OPENSHIFT_TOKEN_DEV", "OC_NAMESPACE": "ns-dev"}

def entry(**kw):
    e = {"branch": "dev", "ci": "source-code", "environment": "development", "trigger": "push",
         "type": "helm", "platform": "ocp", "image": "helm:latest", "clusters": [dict(CLUSTER)]}
    for k, v in kw.items():
        k = k.replace("_", "-")
        if v is None:
            e.pop(k, None)
        else:
            e[k] = v
    return e

# ---------------------------------------------------------------- matrix
CI_VALUES = ["source-code", "external-image", "tag-image", "deploy-dast", "mirror", "cicd-no-scan",
             "vertex-ai", "white-box", "white-box-no-build", "config-files", "iac", "build-container",
             "only-deploy", "valor-desconocido"]
TEC = ["mvn-quarkus", "mvn-quarkus-nt", "mvn-java", "mvn-spring-nt", "npm", "npm-react", "npm-angular",
       "npm-express", "npm-vue", "pnpm", "pnpm-react", "pnpm-angular", "pnpm-express", "pnpm-vue",
       "nuget-dotnet", "gradle-java", "nginx", "ace", "docker", "python", "flutter", "external-image",
       "tec-desconocida"]
TYPES = ["helm", "ansible", "azure-function", "azure-logic", "azure-container", "azure-function-ts",
         "azure-webapp", "newapp", "mlops-gcp", "gcp", "cloud-run", "cloud-function", "container-image-gcp",
         "vertex-ai-pipelines", "dataflow", "cloud-storage", "firestore", "conv-agents", "datapower", "ace",
         "oc-apply", "mulesoft", "kubectl", "trigger", "terraform", "tipo-desconocido", ""]
PLATFORMS = ["ocp", "gcp", "gcp-artifact", "azure", "ibm", "mulesoft", "NA", "kubernetes", "bash", "database", ""]
NATURAL = {"helm": ["ocp", "ibm"], "ansible": ["ocp"], "azure-function": ["azure"], "azure-logic": ["azure"],
           "azure-container": ["azure"], "azure-function-ts": ["azure"], "azure-webapp": ["azure"],
           "newapp": ["ocp"], "mlops-gcp": ["gcp", "gcp-artifact", "NA"], "gcp": ["gcp"], "cloud-run": ["gcp"],
           "cloud-function": ["gcp"], "container-image-gcp": ["gcp"], "vertex-ai-pipelines": ["gcp"],
           "dataflow": ["gcp"], "cloud-storage": ["gcp"], "firestore": ["gcp"], "conv-agents": ["gcp"],
           "datapower": ["ocp"], "ace": ["ocp"], "oc-apply": ["ocp"], "mulesoft": ["mulesoft"],
           "kubectl": ["kubernetes"], "trigger": ["ocp"], "terraform": ["gcp"], "tipo-desconocido": ["ocp"], "": ["ocp"]}

cases = []
def add(group, desc, config, env=None, with_dirs=False, raw=None):
    cases.append((f"{group}-{len(cases):04d}", group, desc, config, env, with_dirs, raw))

# 1. cada tipo de CI con el resto por defecto
for ci in CI_VALUES:
    add("ci", f"ci={ci}", {"cd": [entry(ci=ci)]})
# 2. cada tecnologia con source-code y cicd-no-scan
for t in TEC + ["no_apply"]:
    for ci in ("source-code", "cicd-no-scan", "build-container"):
        add("tec", f"ci={ci} TEC_BUILD={t}", {"cd": [entry(ci=ci)]}, {"TEC_BUILD": t if t != "no_apply" else None})
# 3. cada tipo de deploy en sus plataformas naturales, single-job, con source-code y only-deploy
for ty in TYPES:
    for pl in NATURAL[ty]:
        for ci in ("source-code", "only-deploy"):
            add("deploy", f"ci={ci} type={ty} platform={pl}", {"cd": [entry(ci=ci, type=ty, platform=pl)]})
# 4. todas las plataformas con helm (login/after/delete)
for pl in PLATFORMS:
    add("platform", f"type=helm platform={pl}", {"cd": [entry(platform=pl)]})
# 5. blue-green
for ty in ("helm", "newapp", "ace", "cloud-run"):
    for pl in ("ocp", "ibm", "gcp"):
        add("bluegreen", f"blue-green type={ty} platform={pl}",
            {"cd": [entry(type=ty, platform=pl, deployment_strategy="blue-green", type_run="manual")]})
# 6. multi-job y multi-job-v2
for anchors in ("cloud-function", "workflow", "store-procedure", "cloud-function,workflow,store-procedure"):
    for flow in ("sequential", "parallel"):
        add("multijob", f"multi-job anchors={anchors} flow={flow}",
            {"cd": [entry(ci="only-deploy", type="gcp", platform="gcp", cd_mode="multi-job", cd_anchors=anchors, cd_execution_flow=flow)]})
for anchor in ("cloud-function", "workflow", "store-procedure", "otro"):
    for dirs in (True, False):
        cl = dict(CLUSTER, anchor=anchor)
        add("multijobv2", f"multi-job-v2 anchor={anchor} carpetas={'si' if dirs else 'no'}",
            {"cd": [entry(ci="only-deploy", type="gcp", platform="gcp", cd_mode="multi-job-v2", clusters=[cl])]},
            with_dirs=dirs)
# 7. IaC
for ty in ("terraform", "helm"):
    add("iac", f"ci=iac type={ty}", {"cd": [entry(ci="iac", type=ty, platform="gcp")]})
# 8. iOS
add("ios", "type=ios completo", {"cd": [entry(type="ios", platform="NA", clusters=[{"name": "ios-dev",
    "IOS_DIST_CERT_PASSWORD": "x1", "IOS_KEYCHAIN_PASSWORD": "x2", "IOS_UPLOAD_APPLE_ID": "a@b",
    "IOS_UPLOAD_APP_PASSWORD": "x3"}])]})
add("ios", "type=ios sin credenciales", {"cd": [entry(type="ios", platform="NA", clusters=[{"name": "ios-dev"}])]})
# 9. banderas de seguridad
for sast, dast, sec, cont in itertools.product(("true", "false"), repeat=4):
    for sast_dis in ("", "true"):
        add("flags", f"SAST_SCA={sast} DAST={dast} SECRETS={sec} CONTAINER={cont} SAST_DISABLE={sast_dis or '-'}",
            {"cd": [entry()]}, {"APPLY_SAST_SCA": sast, "APPLY_DAST": dast, "APPLY_SECRETS": sec,
                                "APPLY_CONTAINER": cont, "SAST_DISABLE": sast_dis or None})
for k, v in [("CONTAINER_SCAN", "tenable"), ("DAST_REMOTE", "true"), ("CI_ONLY", "true"),
             ("IGNORE_NEEDS_DEPLOY", "true"), ("APPLY_PROJECT_FACTORY", "true"),
             ("APPLY_DEPLOY_ARTIFACTS", "true"), ("APPLY_UNIT_TEST", "false"), ("DYNAMIC_ROLLOUT_ENABLED", "true"),
             ("CI_BRANCH_PREV", "feature-x")]:
    add("flags", f"{k}={v}", {"cd": [entry()]}, {k: v})
for bi in ("buildah", "podman", "no-build"):
    add("flags", f"build-image={bi}", {"cd": [entry(build_image=bi)]})
for tr in ("push", "web", "", None):
    add("flags", f"trigger={tr!r} target-branch=qa", {"cd": [entry(trigger=tr, target_branch="qa")]})
# 10. seleccion de rama y forma del JSON
add("rama", "rama sin entrada", {"cd": [entry(branch="qa")]})
add("rama", "dos entradas misma rama", {"cd": [entry(), entry(type="newapp")]})
add("rama", "deploy-ft=true en rama feature", {"cd": [entry(branch="feature", deploy_ft="true")]},
    {"CI_COMMIT_BRANCH": "feature/login"})
add("rama", "deploy-ft=true y subcadena accidental", {"cd": [entry(branch="dev", deploy_ft="true"), entry(branch="feature/devops")]},
    {"CI_COMMIT_BRANCH": "feature/devops"})
add("rama", "branch vacio con deploy-ft", {"cd": [entry(branch="", deploy_ft="true"), entry(branch="qa")]},
    {"CI_COMMIT_BRANCH": "qa"})
add("rama", "CI_COMMIT_BRANCH sin definir (MR/tag)", {"cd": [entry()]}, {"CI_COMMIT_BRANCH": None})
add("rama", "cd como objeto", None, raw=json.dumps({"cd": entry()}))
add("rama", "cd vacio", {"cd": []})
add("rama", "sin clusters", {"cd": [entry(clusters=None)]})
add("rama", "dos clusters", {"cd": [entry(clusters=[dict(CLUSTER), dict(CLUSTER, name="dev-2")])]})
add("rama", "cluster sin name", {"cd": [entry(clusters=[{k: v for k, v in CLUSTER.items() if k != "name"}])]})
add("rama", "JSON invalido", None, raw='{"cd": [ {"branch": "dev", }')
add("rama", "type-run invalido", {"cd": [entry(type_run="manuel")]})
add("rama", "valor con dos puntos en cluster", {"cd": [entry(clusters=[dict(CLUSTER, EXTRA="a: b")])]})



# ------------------------------------------------------------------ ejecucion
def _env(env_over, config, raw):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("CI_", "APPLY_", "TEC_", "CONFIG_", "DSO_", "SAST_", "DAST_", "CONTAINER_", "IGNORE_"))}
    env.update(BASE_ENV)
    for k, v in (env_over or {}).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    env["CONFIG_CICD"] = raw if raw is not None else json.dumps(config)
    env["NO_COLOR"] = "1"
    return env


def _run(script, env, with_dirs, extra_env=None):
    d = make_workdir(with_dirs)
    e = dict(env)
    e.update(extra_env or {})
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", script], cwd=d, env=e,
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        files = {}
        for fn in sorted(os.listdir(d)):
            if fn.endswith(".yml"):
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    files[fn] = f.read()
        return p.returncode, files, p.stdout + p.stderr
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _norm(text):
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def _yaml_loader():
    try:
        import yaml
    except ImportError:
        return None

    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor("!reference", lambda l, n: ["!reference"] + l.construct_sequence(n))
    return lambda text: yaml.load(text, Loader=Loader)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=os.getcwd())
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--only", default="", help="filtra casos por texto en la descripcion")
    args = ap.parse_args()
    legacy = os.path.join(args.repo, "scripts", "cicd.py")
    new = os.path.join(args.repo, "generator", "cicd.py")
    catalog = os.path.join(args.repo, "catalog")
    load = _yaml_loader()
    if load is None:
        print("aviso: PyYAML no esta instalado, se omite la validacion del YAML con log")

    failures = 0
    preexisting = set()
    selected = [c for c in cases if args.only in c[2]]
    for (case_id, group, desc, config, env_over, with_dirs, raw) in selected:
        env = _env(env_over, config, raw)
        rc_old, f_old, out_old = _run(legacy, env, with_dirs)
        rc_new, f_new, out_new = _run(new, env, with_dirs, {"DSO_LOG_DECORATION": "false", "DSO_CATALOG_DIR": catalog})
        problems = []
        if (rc_old == 0) != (rc_new == 0):
            problems.append(f"codigo de salida distinto: antes {rc_old}, ahora {rc_new}")
        if rc_new not in (0, 1):
            problems.append(f"codigo de salida inesperado {rc_new}:\n" + out_new[-1500:])
        if rc_old == 0 or rc_new == 0:
            if sorted(f_old) != sorted(f_new):
                problems.append(f"archivos distintos: antes {sorted(f_old)}, ahora {sorted(f_new)}")
            for fn in sorted(set(f_old) & set(f_new)):
                a, b = _norm(f_old[fn]), _norm(f_new[fn])
                if a != b:
                    diff = "\n".join(list(difflib.unified_diff(a, b, "antes/" + fn, "ahora/" + fn, lineterm="", n=1))[:40])
                    problems.append(f"{fn} distinto:\n{diff}")
        # con log nuevo
        if rc_new == 0 and load is not None:
            rc_dec, f_dec, out_dec = _run(new, env, with_dirs, {"DSO_CATALOG_DIR": catalog})
            if rc_dec != 0:
                problems.append(f"con log falla (rc {rc_dec}):\n" + out_dec[-1500:])
            for fn in sorted(f_new):
                if fn not in f_dec:
                    problems.append(f"con log falta {fn}")
                    continue
                if fn.startswith("pipe-rollout") and fn != "pipe-rollout-NA.yml":
                    continue
                try:
                    plain = load(f_new[fn]) or {}
                except Exception:  # noqa: BLE001
                    preexisting.add(case_id)  # el generador anterior ya produce YAML invalido aqui
                    continue
                try:
                    dec = load(f_dec[fn]) or {}
                except Exception as e:  # noqa: BLE001
                    problems.append(f"con log {fn} no es YAML valido: {str(e).splitlines()[0]}")
                    continue
                if isinstance(plain, dict) and isinstance(dec, dict):
                    extra = set(dec) - set(plain)
                    if set(plain) - set(dec) or extra - {".dso-log"}:
                        problems.append(f"con log {fn} cambia los jobs: {sorted(set(plain) ^ set(dec))}")
                    if "[.dso-log," in f_dec[fn] and ".dso-log" not in dec:
                        problems.append(f"con log {fn} usa .dso-log sin definirlo")
        # con el hook ai-diagnostics prendido
        if rc_new == 0 and load is not None:
            rc_h, f_h, out_h = _run(new, env, with_dirs, {"DSO_CATALOG_DIR": catalog, "APPLY_AI_DIAGNOSTICS": "true"})
            if rc_h != 0:
                problems.append(f"con hook falla (rc {rc_h}):\n" + out_h[-1500:])
            for fn in sorted(f_new):
                if fn not in f_h:
                    problems.append(f"con hook falta {fn}")
                    continue
                if case_id in preexisting or (fn.startswith("pipe-rollout") and fn != "pipe-rollout-NA.yml"):
                    continue
                try:
                    plain, hk = load(f_new[fn]) or {}, load(f_h[fn]) or {}
                except Exception as e:  # noqa: BLE001
                    problems.append(f"con hook {fn} no es YAML valido: {str(e).splitlines()[0]}")
                    continue
                if not (isinstance(plain, dict) and isinstance(hk, dict)):
                    continue
                if set(plain) - set(hk) or (set(hk) - set(plain)) - {".dso-log", "default", "variables"}:
                    problems.append(f"con hook {fn} cambia los jobs: {sorted(set(plain) ^ set(hk))}")
                uses = "[.ai-diagnostics, after_script]" in f_h[fn]
                if uses and "/general/gitlab/ai-diagnostics.yml" not in f_h[fn]:
                    problems.append(f"con hook {fn} usa .ai-diagnostics sin incluir ai-diagnostics.yml")
                if fn in ("ci-cd-pipeline.yml", "pipe-rollback.yml") or fn.startswith("pipe-bluegreen"):
                    if "default" not in hk:
                        problems.append(f"con hook {fn} no tiene default.after_script")
                for name, job in hk.items():
                    if isinstance(job, dict) and "trigger" in job and "after_script" in job:
                        problems.append(f"con hook {fn}: el trigger {name} quedo con after_script")
                    if isinstance(job, dict) and "after_script" in job and "after_script" in (plain.get(name) or {}) \
                            and ["!reference", ".ai-diagnostics", "after_script"] not in job["after_script"]:
                        problems.append(f"con hook {fn}: {name} tiene after_script propio sin el hook")
        status = "OK " if not problems else "DIF"
        if problems:
            failures += 1
        if problems or args.verbose:
            print(f"{status} {case_id} {desc}  (exit {rc_old}/{rc_new})")
            for p in problems:
                print("     " + p.replace("\n", "\n     "))
    print(f"\n{len(selected) - failures}/{len(selected)} casos con paridad")
    if preexisting:
        print(f"{len(preexisting)} casos donde scripts/cicd.py ya genera YAML invalido (bug conservado, ver catalog/README.md):")
        print("  " + ", ".join(sorted(preexisting)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
