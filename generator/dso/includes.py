"""Includes del pipeline generado. Los archivos salen del catalogo; el formato es el mismo de
scripts/cicd.py (include_template, add_includes_* ) para que el YAML resultante no cambie."""
import os

from .context import TEMPLATES_PROJECT


def include_template(ctx, file_or_files, ref=None):
    selected_ref = ref or ctx.templates_ref
    if isinstance(file_or_files, list):
        files_yaml = ""
        for item in file_or_files:
            files_yaml += f"\n'{item}"
        return f"""
  - project: {TEMPLATES_PROJECT}
    ref: "{selected_ref}"
    file:{files_yaml}"""
    return f"""
  - project: {TEMPLATES_PROJECT}
    ref: "{selected_ref}"
    file: {file_or_files}"""


def _many(ctx, files):
    return "".join(include_template(ctx, f) for f in (files or []) if f)


def project_factory(ctx):
    if os.environ.get('APPLY_PROJECT_FACTORY', '').lower() == 'true':
        path = ctx.catalog.general_jobs()["project_factory"]
        return (
            "\n"
            "  - project: devsecops/templates-ci\n"
            f"    file: {path}\n"
        )
    return ""


def general_jobs(ctx, profile, build_image):
    g = ctx.catalog.general_jobs()
    includes = _many(ctx, g["base"])
    includes += project_factory(ctx)
    includes += _many(ctx, g["rules"])
    if profile.get("builds_image", False):
        includes += _many(ctx, g["image"])
        variants = g["build_image"]
        if build_image in variants and build_image != "default":
            chosen = variants[build_image]
        else:
            chosen = variants["default"]
        if chosen:
            includes += include_template(ctx, chosen)
        else:
            includes += f"\n{'  # No Aplica BuildImage '}"
    if profile.get("vulnerability_check", True):
        includes += _many(ctx, g["vulnerabilities"])
    return includes


def security_scanning(ctx, profile):
    s = ctx.catalog.scanners()
    sec = profile.get("security") or {}
    ns = s["no_scanning"]
    includes = ""
    if os.environ.get('APPLY_SAST_SCA') == "true":
        includes += _many(ctx, s["checkmarx"]["includes"])
    else:
        if sec.get("sast_sca_placeholder", True):
            includes += include_template(ctx, ns["sast_sca"])

    if os.environ.get('APPLY_SECRETS') == "true":
        includes += _many(ctx, s["secrets"]["includes"])
    if os.environ.get('APPLY_CONTAINER') == "true":
        if os.environ.get('CONTAINER_SCAN', 'clair') == "clair":
            includes += _many(ctx, s["clair"]["includes"])
        else:
            includes += _many(ctx, s["tenable"]["includes"])

    if (os.environ.get('APPLY_CONTAINER') == "false") and sec.get("container_placeholders", True):
        if os.environ.get('APPLY_DAST') == "false":
            if os.environ.get('SAST_DISABLE', '') == "true":
                includes += include_template(ctx, ns["dast_container_sast"])
            else:
                includes += include_template(ctx, ns["dast_container"])
        else:
            includes += include_template(ctx, ns["container"])
    elif (os.environ.get('APPLY_DAST') == "false") and sec.get("dast_placeholder", True):
        includes += include_template(ctx, ns["dast"])
    return includes


def package_manager(ctx, tec_build):
    tec = ctx.catalog.technology(tec_build)
    if tec is None:
        ctx.event("warn", f"TEC_BUILD '{tec_build}' no esta en catalog/technologies: no se agregan includes de build")
        return ""
    return _many(ctx, tec.get("includes"))


_HEADER = """
  - project: devsecops/templates-ci
    file: """


def type_deploy(ctx, type_deploy_name, cancel_dast):
    includes = _HEADER
    dep = ctx.catalog.deployer(type_deploy_name) if type_deploy_name else None
    if dep is not None and dep.get("includes"):
        includes += _many(ctx, dep["includes"])
    elif dep is None:
        ctx.event("info", "No se aplica ningun despliegue, no se especifico type-deploy"
                  if not type_deploy_name else f"type '{type_deploy_name}' no esta en catalog/deployers")
    if (os.environ.get('APPLY_DAST') == "true") and ctx.flag_dast and not cancel_dast:
        dast = ctx.catalog.scanners()["dast"]
        if os.environ.get('DAST_REMOTE') == "true":
            includes += _many(ctx, dast["remote"])
        else:
            includes += _many(ctx, dast["local"])
    return includes


def platform(ctx, platform_name):
    includes = _HEADER
    pl = ctx.catalog.platform(platform_name) if platform_name else None
    if pl is not None:
        includes += _many(ctx, pl.get("includes"))
    return includes


def iac(ctx, type_deploy_name):
    includes = _HEADER
    dep = ctx.catalog.deployer(type_deploy_name) if type_deploy_name else None
    if dep is not None:
        includes += _many(ctx, dep.get("iac_includes"))
    return includes
