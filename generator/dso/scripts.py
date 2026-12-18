"""Fragmentos de script por plataforma y tipo de despliegue (antes: generate_*_script).

Cada funcion devuelve exactamente el mismo texto que la funcion equivalente de scripts/cicd.py,
pero lo toma del catalogo. Si la pieza no existe o no declara ese fragmento, se usa el
fragmento por defecto de catalog/core/snippets/ (el mismo "caso default" de antes).
"""


def _platform_snip(ctx, platform, key, default_name):
    pl = ctx.catalog.platform(platform) if platform else None
    name = ((pl or {}).get("scripts") or {}).get(key)
    if pl is not None and name:
        return ctx.catalog.snippet_file(pl, name)
    return ctx.catalog.core_snippet(default_name)


def _deployer_snip(ctx, type_deploy, key, default_name):
    dep = ctx.catalog.deployer(type_deploy) if type_deploy else None
    name = ((dep or {}).get("scripts") or {}).get(key)
    if dep is not None and name:
        return ctx.catalog.snippet_file(dep, name)
    return ctx.catalog.core_snippet(default_name)


def login(ctx, platform):
    return _platform_snip(ctx, platform, "login", "login-default")


def after(ctx, platform):
    return _platform_snip(ctx, platform, "after", "after-default")


def identify(ctx, type_deploy, platform, name):
    return _platform_snip(ctx, platform, "identify", "identify-default").replace("{name}", str(name))


def runner_tag(ctx, platform):
    pl = ctx.catalog.platform(platform) if platform else None
    if pl is not None and pl.get("runner_tag"):
        return pl["runner_tag"]
    return "$RUNNER_DOCKER"


def deploy(ctx, type_deploy, platform):
    """fragmento del tipo + "\\n" + fragmento extra de la plataforma (bash, database, kubernetes)."""
    dep = ctx.catalog.deployer(type_deploy) if type_deploy else None
    variants = ((dep or {}).get("scripts") or {}).get("deploy") or {}
    chosen = None
    if platform in variants:
        chosen = variants[platform]
    elif platform != "NA" and "*" in variants:
        chosen = variants["*"]
    elif "any" in variants:
        chosen = variants["any"]
    if dep is not None and chosen:
        fragment_script = ctx.catalog.snippet_file(dep, chosen)
    else:
        fragment_script = ctx.catalog.core_snippet("deploy-default")

    pl = ctx.catalog.platform(platform) if platform else None
    extra = ((pl or {}).get("scripts") or {}).get("deploy_extra")
    fragment_platform = ctx.catalog.snippet_file(pl, extra) if (pl is not None and extra) else ""
    return f"{fragment_script}\n{fragment_platform}"


def delete(ctx, type_deploy):
    return _deployer_snip(ctx, type_deploy, "delete", "delete-default")


def rollback(ctx, type_deploy):
    return _deployer_snip(ctx, type_deploy, "rollback", "rollback-default")


def vanity(ctx, type_deploy):
    return _deployer_snip(ctx, type_deploy, "vanity", "vanity-default")


def behavior(ctx, type_deploy, key, default=None):
    dep = ctx.catalog.deployer(type_deploy) if type_deploy else None
    value = ((dep or {}).get("behavior") or {}).get(key, default)
    return value


def rollout_dynamic(ctx, type_deploy, platform):
    """Igual que generate_rollout_dynamic_script: helm agrega el rollout; el resto escribe
    pipe-rollout-NA.yml con el job Rollout-NA."""
    if behavior(ctx, type_deploy, "dynamic_rollout", False) is True:
        dep = ctx.catalog.deployer(type_deploy)
        return ctx.catalog.snippet_file(dep, dep["scripts"]["rollout"])
    job_content = f"""
Rollout-NA:
  stage: deploy
  when: manual
  allow_failure: true
  image:
    name: quay.ocp.banorte.com/base/jq-git-oc:latest
  script:
    - 'echo "No Aplica Rollout'
      """
    ctx.write_file("pipe-rollout-NA.yml", job_content)
    return """
      - echo "NO APLICA ROLLOUT"
          """
