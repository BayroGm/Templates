"""Generacion de ci-cd-pipeline.yml (antes: generate_ci_from_json y generate_cd_from_json).

El flujo es el mismo que en scripts/cicd.py:
  1. CI: por cada entrada de CONFIG_CICD cuya rama coincide, el perfil (valor de "ci") dice
     que includes y jobs de CI van. Deja la marca REPLACE_DEPLOY donde iran los includes de CD.
  2. CD: la primera entrada cuya rama coincide genera los jobs de despliegue y se detiene.
Las decisiones que antes eran cadenas de if/elif ahora salen de catalog/.
"""
import json
import os

from . import decorate as D
from . import hooks as H
from . import includes as inc
from . import jobs as J
from . import log
from .jobs import ConfigError

CONFIGURATION_FILE = "PipeJSON.json"

HEADER = f"""
stages:
  - build
  - test
  - deploy
  - cloud-functions
  - workflow
  - store-procedure

# default:
#  after_script:
#    - !reference [.ai-diagnostics, after_script]
include:
#  - project: devsecops/templates-ci
#     file: /general/gitlab/ai-diagnostics.yml

    """

_PREFIX = {"newline": "\n", "newline-space": "\n "}


def load_config_cicd(fallback_file=CONFIGURATION_FILE):
    """CONFIG_CICD (JSON en la variable o ruta a archivo) o PipeJSON.json. Nunca imprime el contenido."""
    raw = os.environ.get("CONFIG_CICD", "").strip()
    if raw:
        if not raw.lstrip().startswith(("{", "[")) and os.path.isfile(raw):
            with open(raw, "r", encoding="utf-8") as f:
                raw = f.read()
        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            raise ConfigError(f"CONFIG_CICD no es un JSON valido (linea {e.lineno}, columna {e.colno})",
                              ["Valida el JSON de la variable CONFIG_CICD (comas, comillas, llaves)"])
    if not os.path.isfile(fallback_file):
        raise ConfigError(f"No existe CONFIG_CICD ni el archivo {fallback_file}",
                          ["Define la variable CONFIG_CICD en el proyecto o en el grupo"])
    with open(fallback_file, "r", encoding="utf-8") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError as e:
            raise ConfigError(f"{fallback_file} no es un JSON valido (linea {e.lineno}, columna {e.colno})")


def branch_matches(branch, deployft):
    """Misma condicion que antes: rama exacta, o rama contenida en CI_COMMIT_BRANCH con deploy-ft."""
    current = os.environ.get('CI_COMMIT_BRANCH')
    if branch == current:
        return True
    if current is None:
        raise ConfigError("CI_COMMIT_BRANCH no esta definida",
                          ["El generador solo corre en pipelines de rama (no en tags ni MR sin rama)"])
    return (branch in current) and (deployft == "true")


def _tec_build_or_fail():
    tec_build = os.environ.get('TEC_BUILD', 'no_apply')
    if tec_build == "no_apply":
        raise ConfigError("Framework/Tecnología no encontrada",
                          ["Define la variable TEC_BUILD (por ejemplo mvn-java, npm-react, docker)",
                           "Los valores validos son las carpetas de catalog/technologies/"])
    return tec_build


def _expand_includes(ctx, profile, build_image, tec_build):
    ci = profile["name"]
    out = ""
    for item in profile.get("includes") or []:
        if item == "general-jobs":
            out += inc.general_jobs(ctx, profile, build_image)
        elif item == "security":
            out += inc.security_scanning(ctx, profile)
        elif item == "package-manager":
            out += inc.package_manager(ctx, tec_build)
        elif item == "prepare":
            out += inc.include_template(ctx, ctx.catalog.general_jobs()["base"][-1])
        elif item == "default-rules":
            out += inc.include_template(ctx, ctx.catalog.general_jobs()["rules"][0])
        elif item == "project-factory":
            out += inc.project_factory(ctx)
        elif isinstance(item, str) and item.startswith("file:"):
            out += inc.include_template(ctx, item[5:])
        else:
            raise ValueError(f"perfil '{ci}': include desconocido '{item}'")
    return out


def generate_ci(ctx, data):
    cd_env = data.get("cd", [])
    valid_branch = False
    yaml_output = HEADER + H.includes(ctx)

    ft = dict(target="", image="", clusters="", branch="", type="", platform="")
    for envs in cd_env:
        if envs.get("deploy-ft", "false") == "true":
            ctx.flag_delete = True
            ft = dict(target=envs.get("target-branch", "null"), type=envs.get("type", ""),
                      platform=envs.get("platform", ""), image=envs.get("image", ""),
                      clusters=envs.get("clusters", []), branch="feature")

    known = set(ctx.catalog.profile_names())
    for envs in cd_env:
        branch = envs.get("branch", "")
        ci = envs.get("ci", "")
        build_image = envs.get("build-image", "buildah")
        deployft = envs.get("deploy-ft", "false")

        if branch_matches(branch, deployft) and ci in known:
            profile = ctx.catalog.profile(ci)
            ctx.event("step", f"Rama '{branch}' → perfil ci '{ci}'")
            mode = profile.get("dast", "keep")
            if mode == "enable":
                ctx.flag_dast = True
            elif mode == "disable":
                ctx.flag_dast = False
            elif mode == "if-apply-dast" and os.environ.get('APPLY_DAST', 'false') == "true":
                ctx.flag_dast = True
            if profile.get("message"):
                ctx.event("info", profile["message"])

            if not profile.get("includes"):
                valid_branch = True
                ctx.event("info", f"El perfil '{ci}' no genera includes ni jobs de CI")
                continue

            tec_build = _tec_build_or_fail() if profile.get("requires_tec_build") else ""
            if profile.get("legacy_empty_include"):
                includes = "\n  - project: devsecops/templates-ci\n    file: "
            else:
                includes = _PREFIX[profile.get("include_prefix", "newline-space")]
            includes += _expand_includes(ctx, profile, build_image, tec_build)
            includes += "\n"
            if os.environ.get('CI_ONLY', 'false') != "true":
                includes += "REPLACE_DEPLOY"

            fragment_jobs = ""
            for job in profile.get("jobs") or []:
                if job == "delete-features":
                    fragment_jobs += J.delete_features(ctx, ctx.flag_delete, ft["target"], ft["image"], ft["clusters"],
                                                       ft["branch"], ft["type"], ft["platform"])
                elif job == "ci-script":
                    fragment_jobs += J.ci_script(ctx, tec_build, os.environ.get('APPLY_UNIT_TEST', ''),
                                                 os.environ.get('APPLY_DEPLOY_ARTIFACTS', ''))
                else:
                    raise ValueError(f"perfil '{ci}': job desconocido '{job}'")
            if mode == "enable-after":
                ctx.flag_dast = True
            yaml_output += includes + fragment_jobs
            valid_branch = True
        elif branch == os.environ.get('CI_COMMIT_BRANCH'):
            ctx.event("warn", f"Rama '{branch}' con ci '{ci}' que no esta en catalog/profiles: solo prepare")
            includes = "\n "
            includes += _expand_includes(ctx, ctx.catalog.default_profile(), build_image, "")
            includes += "\n"
            if os.environ.get('CI_ONLY', 'false') != "true":
                includes += "REPLACE_DEPLOY"
            yaml_output += includes
            valid_branch = True

    if not valid_branch:
        ctx.event("warn", f"La rama '{os.environ.get('CI_COMMIT_BRANCH')}' no esta en CONFIG_CICD: job revision-config-json")
        yaml_output += J.revision_config_json()
    return yaml_output


def generate_cd(ctx, data, yaml_ci):
    S = J.S
    cd_env = data.get("cd", [])
    yaml_output = yaml_ci
    current = os.environ.get('CI_COMMIT_BRANCH')
    for envs in cd_env:
        environment = envs.get("environment", "")
        ci = envs.get("ci", "")
        branch = envs.get("branch", "")
        deployft = envs.get("deploy-ft", "false")
        cd_mode = envs.get("cd-mode", "single-job")
        cd_anchors = envs.get("cd-anchors", "")
        cd_execution_flow = envs.get("cd-execution-flow", "sequential")
        type_deploy = envs.get("type", "")
        type_run = envs.get("type-run", "on_success")
        platform = envs.get("platform", "")
        deployment_strategy = envs.get("deployment-strategy", "")
        resource_strategy = envs.get("resource-strategy", "route")
        image = envs.get("image", "")
        path_trigger_project = envs.get("trigger-project", "")
        target_branch = envs.get("target-branch", "")
        trigger = envs.get("trigger", "")
        clusters = envs.get("clusters", [])

        if branch_matches(branch, deployft) and os.environ.get('CI_ONLY', 'false') != "true":
            ctx.event("step", f"CD de la rama '{branch}': type '{type_deploy}', platform '{platform}', modo '{cd_mode}'"
                      + (f", estrategia '{deployment_strategy}'" if deployment_strategy else ""))
            include_deploy = inc.type_deploy(ctx, type_deploy, False)
            include_deploy += inc.platform(ctx, platform)
            if ci == "iac":
                include_deploy += inc.iac(ctx, type_deploy)
            yaml_output = yaml_output.replace("REPLACE_DEPLOY", include_deploy)

            if type_deploy == "ios":
                yaml_output += J.ios_jobs(clusters)
                yaml_output += J.rule_fragment(environment, current, target_branch, trigger, ci)
                break

            for cluster in clusters:
                if deployment_strategy == "blue-green":
                    ctx.event("info", f"blue-green: {cluster.get('name', '')}")
                    yaml_output += J.deploy_strategy(ctx, image, cluster, current, type_deploy, platform, environment,
                                                     target_branch, trigger, ci, deployment_strategy, resource_strategy)
                elif ci == "iac":
                    ctx.event("info", f"IaC: {cluster.get('name', '')}")
                    yaml_output += J.iac_jobs(ctx, image, cluster, current, type_deploy, type_run, platform)
                elif cd_mode == "multi-job":
                    ctx.event("info", f"multi-job: {cluster.get('name', '')}")
                    yaml_output += J.multi_jobs(ctx, cluster, current, environment, type_deploy, type_run, platform,
                                                cd_anchors, cd_execution_flow)
                elif cd_mode == "multi-job-v2":
                    ctx.event("info", f"multi-job-v2: {cluster.get('name', '')}")
                    yaml_output += J.multi_jobs_v2(ctx, cluster, current, environment, type_deploy, type_run, platform,
                                                   cd_anchors, cd_execution_flow)
                else:
                    if ((platform == "NA") and S.behavior(ctx, type_deploy, "deploy_without_platform", False) is True) \
                            or (platform != "NA"):
                        yaml_output += J.deploy_job(ctx, image, cluster, current, environment, type_deploy, type_run,
                                                    platform, path_trigger_project)
                    else:
                        ctx.event("info", f"platform NA: no se genera deploy-{cluster.get('name', '')}")
            if (os.environ.get('APPLY_DAST') == "true") and ctx.flag_dast and (branch != "golden-image-refresh"):
                ctx.event("info", "DAST activo: check-cd y delete-deployment")
                yaml_output += J.dast_job(ctx, clusters, branch, cd_mode, cd_anchors, type_deploy)
                yaml_output += J.delete_job(ctx, image, clusters, current, type_deploy, platform, path_trigger_project)
            if (S.behavior(ctx, type_deploy, "rollback_job", True) is not False) and not deployment_strategy \
                    and (platform != "NA") and (ci != "iac") and (cd_mode != "multi-job") and (cd_mode != "multi-job-v2"):
                yaml_output += J.rollback(ctx, image, clusters, current, type_deploy, platform, environment,
                                          target_branch, trigger, ci)
            yaml_output += J.rule_fragment(environment, current, target_branch, trigger, ci)
            break
        elif branch_matches(branch, deployft):
            yaml_output += J.rule_fragment(environment, current, target_branch, trigger, ci)
            break
    return yaml_output


def generate(ctx):
    hooks_on = H.activate(ctx)
    data = load_config_cicd()
    if not isinstance(data, dict):
        raise ConfigError("CONFIG_CICD debe ser un objeto JSON con la lista \"cd\"")
    cd = data.get("cd", [])
    if not isinstance(cd, list) or not all(isinstance(e, dict) for e in cd):
        raise ConfigError("\"cd\" en CONFIG_CICD debe ser una lista de objetos: \"cd\": [ {...}, {...} ]",
                          ["Revisa que cd use corchetes [ ] aunque tenga una sola rama"])
    with log.section("dso_config", "Configuración (CONFIG_CICD)", collapsed=True, icon="⚙"):
        current = os.environ.get('CI_COMMIT_BRANCH')
        log.kv("Rama", current)
        log.kv("Entradas en cd", len(data.get("cd", [])))
        rows = []
        for e in data.get("cd", []):
            if not isinstance(e, dict):
                continue
            mark = "◀" if e.get("branch") == current else ""
            rows.append([e.get("branch", ""), e.get("ci", ""), e.get("type", ""), e.get("platform", ""),
                         e.get("cd-mode", "single-job"), ",".join(str(c.get("name", "")) for c in e.get("clusters", [])
                                                                  if isinstance(c, dict)), mark])
        if rows:
            log.table(["branch", "ci", "type", "platform", "cd-mode", "clusters", ""], rows)
        for v in ("TEC_BUILD", "APPLY_SAST_SCA", "APPLY_SECRETS", "APPLY_CONTAINER", "APPLY_DAST", "CONTAINER_SCAN",
                  "DAST_REMOTE", "CI_ONLY", "APPLY_UNIT_TEST", "APPLY_DEPLOY_ARTIFACTS", "APPLY_PROJECT_FACTORY",
                  "IGNORE_NEEDS_DEPLOY", "CI_BRANCH_PREV", "APPLY_AI_DIAGNOSTICS"):
            log.kv(v, os.environ.get(v, "(sin definir)"))

    if hooks_on:
        log.info("Hooks de error activos: " + ", ".join(H.names())
                 + " (se ejecutan en el after_script cuando un job falla)")

    with log.section("dso_ci", "Etapa CI: includes y jobs de build", icon="🧱"):
        start = len(ctx.events)
        yaml_ci = generate_ci(ctx, data)
        _flush_events(ctx, start)
        log.kv("flag_dast después de CI", ctx.flag_dast)

    with log.section("dso_cd", "Etapa CD: despliegue", icon="🚀"):
        start = len(ctx.events)
        yaml_ci_cd = generate_cd(ctx, data, yaml_ci)
        _flush_events(ctx, start)
        if os.environ.get('CI_ONLY', 'false') == "true":
            log.info("CI_ONLY=true: no se generan jobs de despliegue")

    if D.ENABLED and "[.dso-log," in yaml_ci_cd:
        yaml_ci_cd += D.hidden_job()
    yaml_ci_cd += H.footer()
    return yaml_ci_cd


def _flush_events(ctx, start):
    for kind, text in ctx.events[start:]:
        {"step": log.step, "info": log.info, "warn": log.warn, "ok": log.ok}.get(kind, log.info)(text)
