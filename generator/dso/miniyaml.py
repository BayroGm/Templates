"""Lector de YAML minimo para los manifiestos de catalog/.

La imagen de Assembling (python-38) puede no traer PyYAML, por eso el generador no depende de el.
Soporta el subconjunto que usan los manifiestos:
  - mapas por indentacion:          clave: valor   /   clave:  + bloque indentado
  - listas:                         - valor   /   - clave: valor (mapa dentro de lista)
  - escalares: texto, "comillas", 'comillas', true/false, null/~, enteros
  - listas en linea simples:        [a, b]   y   []      mapa vacio: {}
  - comentarios con # (linea completa o despues de un espacio)
No soporta: anclas (&, *), etiquetas (!), bloques | o >, mapas en linea con contenido.
Si un manifiesto usa algo fuera de esto, se lanza ManifestError con el archivo y la linea.
"""


class ManifestError(Exception):
    pass


def _strip_comment(line):
    out, quote = [], None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            break
        out.append(ch)
    return "".join(out).rstrip()


def _scalar(text, where):
    t = text.strip()
    if t == "":
        return None
    if t[0] in "&*!|>":
        raise ManifestError(f"{where}: '{t[0]}' no esta soportado en los manifiestos")
    if t[0] == '"' or t[0] == "'":
        if len(t) < 2 or t[-1] != t[0]:
            raise ManifestError(f"{where}: comillas sin cerrar")
        body = t[1:-1]
        if t[0] == "'":
            return body.replace("''", "'")
        return body.replace('\\"', '"').replace("\\\\", "\\")
    if t == "[]":
        return []
    if t == "{}":
        return {}
    if t[0] == "[":
        if t[-1] != "]":
            raise ManifestError(f"{where}: lista en linea sin cerrar")
        return [_scalar(x, where) for x in t[1:-1].split(",") if x.strip()]
    if t[0] == "{":
        raise ManifestError(f"{where}: mapas en linea con contenido no estan soportados")
    low = t.lower()
    if low in ("true", "false"):
        return low == "true"
    if low in ("null", "~"):
        return None
    if t.lstrip("-").isdigit():
        return int(t)
    return t


def _split_key(text, where):
    """Separa 'clave: valor'. Devuelve (clave, resto) o None si no es par clave/valor."""
    quote = None
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"') and i == 0:
            quote = ch
            continue
        if ch == ":" and (i + 1 == len(text) or text[i + 1] in " \t"):
            key = _scalar(text[:i], where)
            if not isinstance(key, (str, int)) or isinstance(key, bool):
                key = text[:i].strip()
            return str(key), text[i + 1:].strip()
    return None


def loads(text, source="<manifiesto>"):
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        if "\t" in raw[: len(raw) - len(raw.lstrip())]:
            raise ManifestError(f"{source}:{n}: usa espacios, no tabuladores, para indentar")
        s = _strip_comment(raw)
        if s.strip() == "" or s.strip() == "---":
            continue
        lines.append((n, len(s) - len(s.lstrip(" ")), s.strip()))
    if not lines:
        return {}
    value, pos = _block(lines, 0, lines[0][1], source)
    if pos != len(lines):
        n = lines[pos][0]
        raise ManifestError(f"{source}:{n}: indentacion inesperada")
    return value


def _block(lines, pos, indent, source):
    n, ind, text = lines[pos]
    if text.startswith("- ") or text == "-":
        return _seq(lines, pos, indent, source)
    return _map(lines, pos, indent, source)


def _map(lines, pos, indent, source):
    out = {}
    while pos < len(lines):
        n, ind, text = lines[pos]
        where = f"{source}:{n}"
        if ind < indent:
            break
        if ind > indent:
            raise ManifestError(f"{where}: indentacion inesperada")
        if text.startswith("- "):
            break
        kv = _split_key(text, where)
        if kv is None:
            raise ManifestError(f"{where}: se esperaba 'clave: valor'")
        key, rest = kv
        if key in out:
            raise ManifestError(f"{where}: la clave '{key}' esta repetida")
        pos += 1
        if rest == "":
            if pos < len(lines) and (lines[pos][1] > indent or
                                     (lines[pos][1] == indent and lines[pos][2].startswith("- "))):
                child_indent = lines[pos][1]
                out[key], pos = _block(lines, pos, child_indent, source)
            else:
                out[key] = None
        else:
            out[key] = _scalar(rest, where)
    return out, pos


def _seq(lines, pos, indent, source):
    out = []
    while pos < len(lines):
        n, ind, text = lines[pos]
        where = f"{source}:{n}"
        if ind < indent or not (text.startswith("- ") or text == "-"):
            if ind > indent:
                raise ManifestError(f"{where}: indentacion inesperada")
            break
        if ind > indent:
            raise ManifestError(f"{where}: indentacion inesperada")
        item = text[1:].strip()
        pos += 1
        if item == "":
            if pos < len(lines) and lines[pos][1] > indent:
                val, pos = _block(lines, pos, lines[pos][1], source)
                out.append(val)
            else:
                out.append(None)
            continue
        kv = _split_key(item, where) if not item.startswith(("'", '"', "[")) else None
        if kv is None:
            out.append(_scalar(item, where))
            continue
        # mapa dentro de la lista: la primera clave va en la linea del guion
        item_indent = ind + 2
        key, rest = kv
        first = {}
        if rest == "":
            if pos < len(lines) and lines[pos][1] > item_indent:
                first[key], pos = _block(lines, pos, lines[pos][1], source)
            else:
                first[key] = None
        else:
            first[key] = _scalar(rest, where)
        if pos < len(lines) and lines[pos][1] == item_indent and not lines[pos][2].startswith("- "):
            more, pos = _map(lines, pos, item_indent, source)
            for k in more:
                if k in first:
                    raise ManifestError(f"{where}: la clave '{k}' esta repetida")
            first.update(more)
        out.append(first)
    return out, pos


def load_file(path):
    with open(path, encoding="utf-8") as f:
        return loads(f.read(), path)
