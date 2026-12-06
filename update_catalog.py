#!/usr/bin/env python3
"""Genera payloads.json (catálogo para PS5 Payload Manager) a partir de la lista
de repos de GitHub escrita en sources.json.

Para cada repo toma la última release ESTABLE (o la más reciente, con
"prereleases": true), localiza el .elf, calcula su SHA-256 y, si la release
trae un .sha256 o un SHA256SUMS, comprueba que coincida antes de aceptarlo.

Solo usa la librería estándar de Python.
"""
import hashlib
import json
import os
import re
import sys
import urllib.request

SOURCES_FILE = "sources.json"
CATALOG_FILE = "payloads.json"
API = "https://api.github.com"
HEX64 = re.compile(r"\b[0-9a-fA-F]{64}\b")
# Campos del catálogo que se pueden fijar a mano desde sources.json
OVERRIDABLE = ("name", "description", "category", "author", "details_url", "source", "icon_key")


def _open(url, accept=None):
    headers = {"User-Agent": "payload-catalog-updater"}
    if accept:
        headers["Accept"] = accept
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith(API + "/"):
        headers["Authorization"] = "Bearer " + token
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120)


def api_json(path):
    return json.load(_open(API + path, "application/vnd.github+json"))


def slug(text):
    return re.sub(r"[^a-z0-9._-]+", "-", text.lower()).strip("-.") or "payload"


def payload_id(src):
    return src.get("id") or slug(src["repo"].split("/")[-1])


def get_release(repo, prereleases):
    if not prereleases:
        return api_json("/repos/%s/releases/latest" % repo)
    for rel in api_json("/repos/%s/releases?per_page=10" % repo):
        if not rel.get("draft"):
            return rel
    raise ValueError("el repo no tiene releases")


def pick_asset(assets, pattern, exclude):
    if pattern:
        rx = re.compile(pattern)
        cands = [a for a in assets if rx.search(a["name"])]
    else:
        cands = [a for a in assets if a["name"].lower().endswith(".elf")]
    cands = [a for a in cands if not any(x.lower() in a["name"].lower() for x in exclude)]
    names = ", ".join(a["name"] for a in assets) or "(ninguno)"
    if not cands:
        raise ValueError("no encontré el archivo del payload. Archivos de la release: %s. "
                         "Añade \"asset\" (regex) en sources.json" % names)
    if len(cands) > 1:
        raise ValueError("hay varios candidatos (%s). Añade \"asset\" (regex) o \"exclude\" "
                         "en sources.json" % ", ".join(a["name"] for a in cands))
    return cands[0]


def expected_hash(assets, name):
    """SHA-256 publicado por el desarrollador (<archivo>.sha256 o SHA256SUMS), si existe."""
    for a in assets:
        n = a["name"]
        is_side = n == name + ".sha256"
        is_sums = n.lower().startswith("sha256sums")
        if not (is_side or is_sums):
            continue
        text = _open(a["browser_download_url"]).read().decode("utf-8", "replace")
        for line in text.splitlines():
            m = HEX64.search(line)
            if m and (is_side or name in line):
                return m.group(0).lower()
    return None


def load_existing():
    try:
        with open(CATALOG_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, ValueError):
        return {}
    items = data["payloads"] if isinstance(data, dict) else data
    return {p["id"]: p for p in items if isinstance(p, dict) and "id" in p}


def build_entry(src, existing):
    repo = src["repo"]
    pid = payload_id(src)
    rel = get_release(repo, src.get("prereleases", False))
    assets = rel.get("assets", [])
    asset = pick_asset(assets, src.get("asset"), src.get("exclude", []))
    version = rel["tag_name"]
    url = asset["browser_download_url"]

    prev = existing.get(pid)
    if prev and prev.get("version") == version and prev.get("url") == url and prev.get("checksum"):
        digest = prev["checksum"]  # misma versión: no hace falta volver a descargar
    else:
        digest = hashlib.sha256(_open(url).read()).hexdigest()
        wanted = expected_hash(assets, asset["name"])
        if wanted and wanted != digest:
            raise ValueError("el SHA-256 calculado (%s) no coincide con el publicado (%s)"
                             % (digest, wanted))

    meta = api_json("/repos/%s" % repo)
    entry = {
        "id": pid,
        "name": repo.split("/")[-1],
        "filename": asset["name"],
        "url": url,
        "version": version,
        "last_update": (rel.get("published_at") or "")[:10],
        "checksum": digest,
        "author": (meta.get("owner") or {}).get("login", ""),
        "details_url": "https://raw.githubusercontent.com/%s/%s/README.md"
                       % (repo, meta.get("default_branch", "main")),
        "source": meta.get("html_url", "https://github.com/" + repo),
    }
    if meta.get("description"):
        entry["description"] = meta["description"]
    for key in OVERRIDABLE:
        if key in src:
            entry[key] = src[key]
    return entry


def main():
    with open(SOURCES_FILE, encoding="utf-8") as f:
        config = json.load(f)
    sources = config["payloads"]

    ids = [payload_id(s) for s in sources]
    dups = sorted({i for i in ids if ids.count(i) > 1})
    if dups:
        sys.exit("ids repetidos en sources.json: " + ", ".join(dups))

    existing = load_existing()
    entries, failures = [], 0
    for src in sources:
        repo, pid = src["repo"], payload_id(src)
        try:
            entry = build_entry(src, existing)
            entries.append(entry)
            print("OK   %-28s %s" % (repo, entry["version"]))
        except Exception as exc:  # un repo roto no debe tumbar a los demás
            failures += 1
            print("::warning::%s: %s" % (repo, exc))
            if pid in existing:  # conserva la entrada anterior
                entries.append(existing[pid])

    catalog = {"name": config.get("catalog_name", "Mis payloads"), "payloads": entries}
    new = json.dumps(catalog, indent=2, ensure_ascii=False) + "\n"
    try:
        with open(CATALOG_FILE, encoding="utf-8") as f:
            old = f.read()
    except FileNotFoundError:
        old = None
    if new != old:
        with open(CATALOG_FILE, "w", encoding="utf-8") as f:
            f.write(new)
        print("payloads.json actualizado (%d payloads)." % len(entries))
    else:
        print("Sin cambios.")
    if failures:
        sys.exit("%d repo(s) con problemas; revisa los avisos de arriba." % failures)


if __name__ == "__main__":
    main()
