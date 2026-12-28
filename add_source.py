#!/usr/bin/env python3
"""Añade repos de GitHub a sources.json a partir de un texto libre (un link, "dueño/repo"
o el contenido de un issue). Lo usa el workflow add-payload.yml.

El texto puede traer, además del link, opciones sueltas (una por línea o separadas por ";"):
    asset: nexHEN-PS5\\.elf$      regex del archivo a descargar (si hay varios .elf)
    exclude: probe, debug        palabras a descartar entre los .elf (separadas por comas)
    category: Games              categoría en Payload Manager
    id: mi-id                    id estable del payload (por defecto, el nombre del repo)
    name: Nombre bonito          nombre visible
    prereleases: true            usar también pre-releases
    icon: docs/logo.png          imagen del repo (o URL) para el icono; "icon: false" = sin icono

Si el intento falla, basta con responder en el issue con la corrección (por ejemplo "id: otro-nombre").
Se lee el título, el cuerpo y TODOS los comentarios del dueño, en orden: las correcciones se acumulan y,
si repites una opción, gana la última. (Los comentarios del bot no cuentan.)

Si el repo tiene VARIAS imágenes que podrían ser el logo, no se añade todavía: el bot comenta una lista
numerada (de la más a la menos probable, con la imagen de cada una) y espera tu respuesta. Contesta con
un comentario que sea solo el número (por ejemplo "2"); el elegido se guarda como "icon" en sources.json.
Esto solo ocurre desde un issue y con un repo por petición (no desde "Run workflow").

Antes de añadir nada comprueba que el repo existe y que su release trae un .elf
identificable; si no, explica el motivo y no toca sources.json.
Escribe add_result.md (para comentar en el issue) y, en GitHub Actions, la salida "added".
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse

import update_catalog as uc

SOURCES_FILE = "sources.json"
RESULT_FILE = "add_result.md"
OPTION_KEYS = ("id", "name", "category", "asset", "exclude", "prereleases", "icon")
OPTION_RE = re.compile(r"^\s*(%s)\s*[:=]\s*(.+?)\s*$" % "|".join(OPTION_KEYS), re.I)
URL_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", re.I)
BARE_RE = re.compile(r"^([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)$")
NOT_OWNERS = {"orgs", "sponsors", "settings", "topics", "features", "marketplace", "apps"}
TRUE = ("true", "1", "yes", "si", "sí")
FALSE = ("false", "none", "no", "0", "sin icono")
# Un comentario que es SOLO un número: "2", "#2", "2.", "opción 2", "número 2"
CHOICE_RE = re.compile(r"^\s*(?:opci[oó]n\s*|n[uú]mero\s*|n[º°]\s*|#)?(\d{1,2})\s*[.)]?\s*$", re.I)


def parse_input(text):
    """Devuelve (lista de 'dueño/repo', dict de opciones)."""
    text = re.sub(r"<!--.*?-->", "", text or "", flags=re.S)  # los comentarios de la plantilla no cuentan
    segments = [x.strip() for x in re.split(r"[;\n]+", text) if x.strip()]
    options, rest = {}, []
    for seg in segments:
        m = OPTION_RE.match(seg)
        if m:
            options[m.group(1).lower()] = m.group(2).strip().strip("`\"'")
        else:
            rest.append(seg)

    def clean(owner, name):
        name = re.sub(r"\.git$", "", name.rstrip(".")).rstrip(".")
        return None if owner.lower() in NOT_OWNERS or not name else "%s/%s" % (owner, name)

    found = [clean(o, n) for seg in rest for o, n in URL_RE.findall(seg)]
    if not any(found):  # sin links: aceptar "dueño/repo" suelto
        found = [clean(*BARE_RE.match(seg).groups()) for seg in rest if BARE_RE.match(seg)]
    repos = []
    for r in found:
        if r and r.lower() not in [x.lower() for x in repos]:
            repos.append(r)
    return repos, options


def inspect(repo, opts, sources):
    """Valida el repo y devuelve (entrada para sources.json, información, avisos, datos del repo)."""
    notes = []
    try:
        meta = uc.api_json("/repos/%s" % repo)
    except urllib.error.HTTPError as exc:
        raise ValueError("el repo no existe o es privado" if exc.code == 404
                         else "GitHub respondió HTTP %s" % exc.code)
    canonical = meta["full_name"]
    if meta.get("archived"):
        notes.append("el repo está **archivado**: probablemente no recibirá más versiones")

    prerelease = opts.get("prereleases", "").lower() in TRUE
    try:
        rel = uc.get_release(canonical, prerelease)
    except (urllib.error.HTTPError, ValueError):
        if prerelease:
            raise ValueError("no tiene releases publicadas")
        try:  # quizá solo publica pre-releases
            rel = uc.get_release(canonical, True)
            prerelease = True
            notes.append("solo tiene **pre-releases**, así que activé `prereleases`")
        except (urllib.error.HTTPError, ValueError):
            raise ValueError("no tiene releases publicadas (el catálogo necesita el .elf como archivo "
                             "de una release de GitHub)")

    exclude = [x.strip() for x in opts.get("exclude", "").split(",") if x.strip()]
    try:
        asset = uc.pick_asset(rel.get("assets", []), opts.get("asset"), exclude)
    except re.error as exc:
        raise ValueError("la regex de `asset` no es válida (%s)" % exc)
    except ValueError as exc:
        raise ValueError("%s. Vuelve a enviarlo añadiendo una línea `asset: regex` o `exclude: texto`"
                         % str(exc).split(". Añade")[0])

    pid = opts.get("id") or uc.slug(canonical.split("/")[1])
    entry = {"repo": canonical, "id": pid}
    for key in ("name", "category"):
        if opts.get(key):
            entry[key] = opts[key]
    if opts.get("asset"):
        entry["asset"] = opts["asset"]
    if exclude:
        entry["exclude"] = exclude
    if prerelease:
        entry["prereleases"] = True

    for src in sources:
        if src["repo"].lower() == canonical.lower() and src.get("asset") == entry.get("asset"):
            raise ValueError("ya estaba en la lista (id `%s`)" % uc.payload_id(src))
    if pid in [uc.payload_id(s) for s in sources]:
        raise ValueError("ya existe otro payload con el id `%s`; envíalo con `id: otro-nombre`" % pid)
    return entry, "`%s` (%s)" % (asset["name"], rel["tag_name"]), notes, meta


def dump_sources(config):
    """JSON con sangría de 2, pero con las listas cortas de texto en una sola línea."""
    text = json.dumps(config, indent=2, ensure_ascii=False)
    string = r'"(?:[^"\\]|\\.)*"'
    pattern = r"\[\s*%s(?:\s*,\s*%s)*\s*\]" % (string, string)
    return re.sub(pattern, lambda m: "[" + ", ".join(re.findall(string, m.group(0))) + "]", text) + "\n"


def load_comments(path):
    """Comentarios del dueño, uno por línea en JSON (lo prepara el workflow). Acepta texto plano antiguo."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        raw = f.read()
    out = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            return [raw]
        if not isinstance(value, str):
            return [raw]
        out.append(value)
    return out


def parse_choice(comments):
    """Número del ÚLTIMO comentario que sea solo un número, o None."""
    for comment in reversed(comments):
        m = CHOICE_RE.match(comment or "")
        if m:
            return int(m.group(1))
    return None


def icon_paths(repo, meta):
    """Rutas del repo que podrían ser su logo, de la más a la menos probable ([] si no hay o no se pudo leer)."""
    branch = meta.get("default_branch", "main")
    try:
        tree = uc.api_json("/repos/%s/git/trees/%s?recursive=1" % (repo, branch)).get("tree", [])
    except Exception:
        return []
    return uc.icon_candidates(tree)


def icon_prompt(repo, meta, paths, avatar, error=None):
    """Comentario con cada candidato numerado y su imagen, para que el dueño responda con un número."""
    base = "https://raw.githubusercontent.com/%s/%s/" % (repo, meta.get("default_branch", "main"))
    lines = []
    if error:
        lines.append("⚠️ %s\n" % error)
    lines.append("🖼️ **%s**: encontré varios iconos posibles. **Responde con el número** del que quieres "
                 "(del más al menos probable). Todavía no lo he añadido.\n" % repo)
    for i, path in enumerate(paths, 1):
        lines.append('**%d.** `%s`\n\n<img src="%s%s" width="96">\n' % (i, path, base, urllib.parse.quote(path)))
    if avatar:
        lines.append('**%d.** Avatar del dueño\n\n<img src="%s" width="96">\n' % (len(paths) + 1, avatar))
    lines.append("_Escribe solo el número, por ejemplo `2`. Si ninguna te sirve, comenta `icon: ruta/de/la/imagen.png` "
                 "(o `icon: false` para dejarlo sin icono)._")
    return "\n".join(lines)


def run(text, comments=(), interactive=False):
    """Procesa el texto; devuelve (nº añadidos, nº a la espera de tu elección, nº errores, líneas del informe)."""
    repos, options = parse_input(text)
    if not repos:
        return 0, 0, 1, ["❌ No encontré ningún link de GitHub en la petición. Usa algo como "
                         "`https://github.com/dueño/repo`."]
    if len(repos) > 1 and options:
        return 0, 0, 1, ["❌ Las opciones (`asset`, `category`...) solo se pueden usar con **un** repo por "
                         "petición. Envía uno por issue o quita las opciones."]
    with open(SOURCES_FILE, encoding="utf-8") as f:
        config = json.load(f)
    sources = config.setdefault("payloads", [])

    report, added, pending, errors = [], 0, 0, 0
    for repo in repos:
        try:
            entry, info, notes, meta = inspect(repo, options, sources)
        except ValueError as exc:
            errors += 1 if "ya estaba" not in str(exc) else 0
            report.append(("⚠️" if "ya estaba" in str(exc) else "❌") + " **%s**: %s." % (repo, exc))
            continue

        icon_info = ""
        if "icon" in options:  # el dueño ya lo indicó: no hay nada que preguntar
            entry["icon"] = False if options["icon"].lower() in FALSE else options["icon"]
            icon_info = "sin icono" if entry["icon"] is False else "`%s`" % options["icon"]
        elif interactive and len(repos) == 1:
            paths = icon_paths(entry["repo"], meta)
            if len(paths) >= 2:  # varios candidatos: que elija el dueño
                avatar = (meta.get("owner") or {}).get("avatar_url")
                choice = parse_choice(comments)
                total = len(paths) + (1 if avatar else 0)
                if choice is not None and 1 <= choice <= total:
                    entry["icon"] = paths[choice - 1] if choice <= len(paths) else avatar
                    icon_info = "`%s`" % ("avatar del dueño" if choice > len(paths) else paths[choice - 1])
                else:
                    err = None if choice is None else \
                        "La opción **%d** no existe: elige un número entre 1 y %d." % (choice, total)
                    pending += 1
                    report.append(icon_prompt(entry["repo"], meta, paths, avatar, err))
                    continue
        sources.append(entry)
        added += 1
        line = "✅ **%s** añadido como `%s`: se descargará %s." % (entry["repo"], entry["id"], info)
        if icon_info:
            line += " Icono: %s." % icon_info
        report.append(line + "".join("\n   - " + n[0].upper() + n[1:] + "." for n in notes))
    if added:
        with open(SOURCES_FILE, "w", encoding="utf-8") as f:
            f.write(dump_sources(config))
        report.append("\nEl catálogo se regenera ahora mismo; en unos minutos lo verás en Payload Manager "
                      "(si no ves el payload, Settings → Repository Cache → Clear Cache).")
    return added, pending, errors, report


def main():
    parts = [os.environ.get(k, "") for k in ("INPUT_REPO", "ISSUE_TITLE", "ISSUE_BODY")]
    comments = load_comments(os.environ.get("COMMENTS_FILE", "owner_comments.txt"))  # tus comentarios, en orden
    text = "\n".join(parts + comments)
    if len(sys.argv) > 1:
        text = " ".join(sys.argv[1:])
    # Solo se pregunta por el icono cuando hay un hilo donde contestar (issue o comentario).
    interactive = os.environ.get("GITHUB_EVENT_NAME") in ("issues", "issue_comment")
    added, pending, errors, report = run(text, comments, interactive)
    body = "\n".join(report)
    print(body)
    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        f.write(body + "\n")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("added=%d\npending=%d\n" % (added, pending))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(body + "\n")
    sys.exit(1 if errors and not added and not pending else 0)


if __name__ == "__main__":
    main()
