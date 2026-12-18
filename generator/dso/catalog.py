"""Acceso al catalogo de piezas (catalog/).

Cada pieza es una carpeta con un manifiesto (.yml) y, opcionalmente, fragmentos .snip.
El generador busca las piezas por el nombre de su carpeta: si la carpeta existe, la pieza existe.

  catalog/profiles/<ci>.yml                     valor de "ci" en CONFIG_CICD
  catalog/technologies/<TEC_BUILD>/technology.yml
  catalog/deployers/<type>/deployer.yml
  catalog/platforms/<platform>/platform.yml
  catalog/scanners/scanners.yml
  catalog/core/general-jobs.yml   y   catalog/core/snippets/*.snip
  catalog/hooks/<nombre>/hook.yml                se prende con su variable enabled_by

Un fragmento .snip es texto YAML que se inserta tal cual en el pipeline generado
(con la misma indentacion que tenia en scripts/cicd.py).
"""
import os

from .miniyaml import ManifestError, load_file

REQUIRED = ("name", "owner", "status")
STATUSES = ("experimental", "stable", "deprecated")


class Catalog:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        if not os.path.isdir(self.root):
            raise ManifestError(f"no existe el catalogo en {self.root}")
        self._cache = {}
        self.used = []          # (tipo, nombre, status) de las piezas usadas, para el resumen
        self.warnings = []

    # ------------------------------------------------------------ helpers
    def _path(self, *parts):
        return os.path.join(self.root, *parts)

    def _load(self, kind, name, rel):
        key = (kind, name)
        if key in self._cache:
            return self._cache[key]
        path = self._path(*rel)
        if not os.path.isfile(path):
            self._cache[key] = None
            return None
        data = load_file(path)
        if not isinstance(data, dict):
            raise ManifestError(f"{path}: el manifiesto debe ser un mapa")
        for field in REQUIRED:
            if field not in data:
                raise ManifestError(f"{path}: falta el campo obligatorio '{field}'")
        if str(data["name"]) != name:
            raise ManifestError(f"{path}: name '{data['name']}' no coincide con la carpeta '{name}'")
        if data["status"] not in STATUSES:
            raise ManifestError(f"{path}: status '{data['status']}' no es valido ({', '.join(STATUSES)})")
        data["_dir"] = os.path.dirname(path)
        self._cache[key] = data
        return data

    def _mark_used(self, kind, data):
        if data is None:
            return
        entry = (kind, data["name"], data["status"])
        if entry not in self.used:
            self.used.append(entry)
            if data["status"] == "deprecated":
                rep = data.get("replaced_by")
                msg = f"{kind} '{data['name']}' esta deprecated" + (f": usa '{rep}'" if rep else "")
                self.warnings.append(msg)
            elif data["status"] == "experimental":
                self.warnings.append(f"{kind} '{data['name']}' es experimental")

    @staticmethod
    def _safe_name(name):
        name = str(name or "")
        return name and "/" not in name and "\\" not in name and name not in (".", "..")

    def snippet_file(self, data, filename):
        path = os.path.join(data["_dir"], filename)
        if not os.path.isfile(path):
            raise ManifestError(f"{path}: el fragmento declarado en el manifiesto no existe")
        with open(path, encoding="utf-8") as f:
            body = f.read()
        if body.endswith("\n"):
            body = body[:-1]
        return "\n" + body

    def core_snippet(self, name):
        path = self._path("core", "snippets", f"{name}.snip")
        with open(path, encoding="utf-8") as f:
            body = f.read()
        if body.endswith("\n"):
            body = body[:-1]
        return "\n" + body

    # ------------------------------------------------------------ piezas
    def profile(self, ci):
        if not self._safe_name(ci) or str(ci).startswith("_"):
            return None
        data = self._load("perfil", ci, ("profiles", f"{ci}.yml"))
        self._mark_used("perfil", data)
        return data

    def default_profile(self):
        return self._load("perfil", "_default", ("profiles", "_default.yml"))

    def profile_names(self):
        d = self._path("profiles")
        return sorted(f[:-4] for f in os.listdir(d) if f.endswith(".yml") and not f.startswith("_"))

    def technology(self, tec):
        if not self._safe_name(tec):
            return None
        data = self._load("tecnologia", tec, ("technologies", tec, "technology.yml"))
        if data is None or data.get("abstract"):
            return None
        self._mark_used("tecnologia", data)
        return self._resolve_extends("tecnologia", data, ("technologies", "{}", "technology.yml"))

    def _resolve_extends(self, kind, data, pattern, seen=None):
        parent_name = data.get("extends")
        if not parent_name:
            return data
        seen = seen or [data["name"]]
        if parent_name in seen:
            raise ManifestError(f"{kind} '{data['name']}': extends forma un ciclo ({' -> '.join(seen + [parent_name])})")
        rel = tuple(p.format(parent_name) for p in pattern)
        parent = self._load(kind, parent_name, rel)
        if parent is None:
            raise ManifestError(f"{kind} '{data['name']}': extends '{parent_name}' no existe en el catalogo")
        parent = self._resolve_extends(kind, parent, pattern, seen + [parent_name])
        merged = dict(parent)
        merged.update({k: v for k, v in data.items() if k not in ("abstract",)})
        merged.pop("abstract", None)
        if "includes" not in data:
            merged["includes"] = parent.get("includes", [])
        return merged

    def deployer(self, type_deploy):
        if not self._safe_name(type_deploy):
            return None
        data = self._load("deployer", type_deploy, ("deployers", type_deploy, "deployer.yml"))
        self._mark_used("deployer", data)
        return data

    def platform(self, platform):
        if not self._safe_name(platform):
            return None
        data = self._load("plataforma", platform, ("platforms", platform, "platform.yml"))
        self._mark_used("plataforma", data)
        return data

    def hooks(self):
        """Todos los hooks del catalogo (prendidos o no), ordenados por nombre."""
        d = self._path("hooks")
        if not os.path.isdir(d):
            return []
        out = []
        for name in sorted(os.listdir(d)):
            if os.path.isfile(self._path("hooks", name, "hook.yml")):
                out.append(self._load("hook", name, ("hooks", name, "hook.yml")))
        return out

    def mark_used(self, kind, data):
        self._mark_used(kind, data)

    def general_jobs(self):
        return self._load("core", "general-jobs", ("core", "general-jobs.yml"))

    def scanners(self):
        return self._load("core", "scanners", ("scanners", "scanners.yml"))

    # ------------------------------------------------------------ validacion completa
    def validate_all(self):
        """Carga todos los manifiestos y fragmentos. Devuelve lista de errores (texto)."""
        errors = []

        def check(fn, *args):
            try:
                return fn(*args)
            except ManifestError as e:
                errors.append(str(e))
                return None

        for f in sorted(os.listdir(self._path("profiles"))):
            if f.endswith(".yml"):
                check(self._load, "perfil", f[:-4], ("profiles", f))
        for kind, folder, manifest, getter in (
                ("tecnologia", "technologies", "technology.yml", self.technology),
                ("deployer", "deployers", "deployer.yml", self.deployer),
                ("plataforma", "platforms", "platform.yml", self.platform)):
            for name in sorted(os.listdir(self._path(folder))):
                if not os.path.isfile(self._path(folder, name, manifest)):
                    errors.append(f"{folder}/{name}: falta {manifest}")
                    continue
                data = check(getter, name)
                if data is None:
                    continue
                for value in _snip_refs(data.get("scripts") or {}):
                    check(self.snippet_file, data, value)
        check(self.general_jobs)
        check(self.scanners)
        check(self.hooks)
        self.used.clear()
        self.warnings.clear()
        return errors


def _snip_refs(scripts):
    for v in scripts.values():
        if isinstance(v, dict):
            for vv in v.values():
                yield vv
        elif isinstance(v, str):
            yield v
