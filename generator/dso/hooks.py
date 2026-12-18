"""Hooks del catalogo (catalog/hooks/<nombre>/hook.yml).

Un hook agrega algo a todos los jobs del pipeline hijo sin tocar sus scripts. Hoy hay un tipo:
when: failure -> se agrega al after_script (el script del hook decide si actua con $CI_JOB_STATUS).

Cada hook esta apagado hasta que su variable enabled_by vale "true". Con todos apagados las
funciones devuelven "" y el pipeline queda igual que sin hooks.
"""
import json
import os

from . import includes as inc

_active = []


def activate(ctx):
    """Calcula los hooks prendidos para esta ejecucion. Se llama una vez al inicio."""
    del _active[:]
    for hook in ctx.catalog.hooks():
        var = hook.get("enabled_by")
        if var and os.environ.get(var, "").strip().lower() == "true":
            if hook.get("when") != "failure":
                raise ValueError(f"hook '{hook['name']}': when '{hook.get('when')}' no esta soportado (usa failure)")
            ref = hook.get("after_script")
            if not isinstance(ref, list) or len(ref) < 2:
                raise ValueError(f"hook '{hook['name']}': after_script debe ser [.job, after_script]")
            ctx.catalog.mark_used("hook", hook)
            _active.append(hook)
    return list(_active)


def active():
    return list(_active)


def names():
    return [h["name"] for h in _active]


def references():
    """Lineas !reference para el after_script de un job."""
    return ["!reference [" + ", ".join(h["after_script"]) + "]" for h in _active]


def includes(ctx):
    """Includes de los hooks, en el formato de include_template."""
    out = ""
    for h in _active:
        for f in h.get("includes") or []:
            out += inc.include_template(ctx, f)
    return out


def footer():
    """variables y default.after_script globales del archivo generado."""
    if not _active:
        return ""
    out = "\n# --- Hooks de Templates CI (generado): " + ", ".join(names()) + " ---"
    variables = {}
    for h in _active:
        variables.update(h.get("variables") or {})
    if variables:
        out += "\nvariables:"
        for k, v in variables.items():
            out += f"\n  {k}: {json.dumps(str(v))}"
    out += "\ndefault:\n  after_script:"
    for r in references():
        out += "\n    - " + r
    return out + "\n"
