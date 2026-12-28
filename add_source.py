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

Si el intento falla, basta con responder en el issue con la corrección (por ejemplo "id: otro-nombre").
Se lee el título, el cuerpo y TODOS los comentarios del dueño, en orden: las correcciones se acumulan y,
si repites una opción, gana la última. (Los comentarios del bot no cuentan.)

Antes de añadir nada comprueba que el repo existe y que su release trae un .elf
identificable; si no, explica el motivo y no toca sources.json.
Escribe add_result.md (para comentar en el issue) y, en GitHub Actions, la salida "added".
"""
import json
import os
import re
import sys
import urllib.error

import update_catalog as uc

SOURCES_FILE = "sources.json"
RESULT_FILE = "add_result.md"
OPTION_KEYS = ("id", "name", "category", "asset", "exclude", "prereleases")
OPTION_RE = re.compile(r"^\s*(%s)\s*[:=]\s*(.+?)\s*$" % "|".join(OPTION_KEYS), re.I)
URL_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)", re.I)
BARE_RE = re.compile(r"^([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)$")
NOT_OWNERS = {"orgs", "sponsors", "settings", "topics", "features", "marketplace", "apps"}
TRUE = ("true", "1", "yes", "si", "sí")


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
    """Valida el repo y devuelve (entrada para sources.json, información)."""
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
    return entry, "`%s` (%s)" % (asset["name"], rel["tag_name"]), notes


def dump_sources(config):
    """JSON con sangría de 2, pero con las listas cortas de texto en una sola línea."""
    text = json.dumps(config, indent=2, ensure_ascii=False)
    string = r'"(?:[^"\\]|\\.)*"'
    pattern = r"\[\s*%s(?:\s*,\s*%s)*\s*\]" % (string, string)
    return re.sub(pattern, lambda m: "[" + ", ".join(re.findall(string, m.group(0))) + "]", text) + "\n"


def run(text):
    """Procesa el texto; devuelve (nº añadidos, nº errores, líneas del informe)."""
    repos, options = parse_input(text)
    if not repos:
        return 0, 1, ["❌ No encontré ningún link de GitHub en la petición. Usa algo como "
                      "`https://github.com/dueño/repo`."]
    if len(repos) > 1 and options:
        return 0, 1, ["❌ Las opciones (`asset`, `category`...) solo se pueden usar con **un** repo por "
                      "petición. Envía uno por issue o quita las opciones."]
    with open(SOURCES_FILE, encoding="utf-8") as f:
        config = json.load(f)
    sources = config.setdefault("payloads", [])

    report, added, errors = [], 0, 0
    for repo in repos:
        try:
            entry, info, notes = inspect(repo, options, sources)
        except ValueError as exc:
            errors += 1 if "ya estaba" not in str(exc) else 0
            report.append(("⚠️" if "ya estaba" in str(exc) else "❌") + " **%s**: %s." % (repo, exc))
            continue
        sources.append(entry)
        added += 1
        line = "✅ **%s** añadido como `%s`: se descargará %s." % (entry["repo"], entry["id"], info)
        report.append(line + "".join("\n   - " + n[0].upper() + n[1:] + "." for n in notes))
    if added:
        with open(SOURCES_FILE, "w", encoding="utf-8") as f:
            f.write(dump_sources(config))
        report.append("\nEl catálogo se regenera ahora mismo; en unos minutos lo verás en Payload Manager "
                      "(si no ves el payload, Settings → Repository Cache → Clear Cache).")
    return added, errors, report


def main():
    parts = [os.environ.get(k, "") for k in ("INPUT_REPO", "ISSUE_TITLE", "ISSUE_BODY")]
    comments = os.environ.get("COMMENTS_FILE", "owner_comments.txt")  # todos tus comentarios del issue, en orden
    if os.path.exists(comments):
        with open(comments, encoding="utf-8") as f:
            parts.append(f.read())
    text = "\n".join(parts)
    if len(sys.argv) > 1:
        text = " ".join(sys.argv[1:])
    added, errors, report = run(text)
    body = "\n".join(report)
    print(body)
    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        f.write(body + "\n")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("added=%d\n" % added)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(body + "\n")
    sys.exit(1 if errors and not added else 0)


if __name__ == "__main__":
    main()
