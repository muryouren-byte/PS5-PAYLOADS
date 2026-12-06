#!/usr/bin/env python3
"""Regenera payloads.json (catálogo para PS5 Payload Manager) a partir de la
última release ESTABLE de octet (las pre-releases se ignoran).

- Solo usa la librería estándar de Python.
- Descarga el .elf, calcula su SHA-256 y, si la release trae un archivo
  .sha256, comprueba que coincidan antes de escribir nada.
- Conserva otras entradas que ya tengas en payloads.json (solo toca id "octet").
"""
import hashlib
import json
import os
import re
import sys
import urllib.request

UPSTREAM = "sub0x00001/octet"
CATALOG_FILE = "payloads.json"
CATALOG_NAME = "Mis payloads"
PAYLOAD_ID = "octet"  # id estable: no lo cambies nunca (autoload, favoritos y API lo usan)
ASSET_RE = re.compile(r"^octet-.+\.elf$")  # octet-2.0.0.elf
EXCLUDE = ("probe",)                       # ignora octet-probe.elf


def _open(url, accept=None):
    headers = {"User-Agent": "octet-catalog-updater"}
    if accept:
        headers["Accept"] = accept
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = "Bearer " + token
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120)


def pick_asset(assets):
    for a in sorted(assets, key=lambda x: x["name"]):
        name = a["name"]
        if ASSET_RE.match(name) and not any(x in name for x in EXCLUDE):
            return a
    return None


def sidecar_hash(assets, name):
    for a in assets:
        if a["name"] == name + ".sha256":
            text = _open(a["browser_download_url"]).read().decode("utf-8", "replace")
            m = re.search(r"\b[0-9a-fA-F]{64}\b", text)
            return m.group(0).lower() if m else None
    return None


def load_catalog():
    try:
        with open(CATALOG_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {"name": CATALOG_NAME, "payloads": []}
    if isinstance(data, list):  # formato "array simple" -> objeto
        data = {"name": CATALOG_NAME, "payloads": data}
    data.setdefault("name", CATALOG_NAME)
    data.setdefault("payloads", [])
    return data


def main():
    rel = json.load(_open(
        "https://api.github.com/repos/%s/releases/latest" % UPSTREAM,
        "application/vnd.github+json"))
    assets = rel.get("assets", [])
    asset = pick_asset(assets)
    if not asset:
        sys.exit("No encontré un octet-*.elf en la última release estable.")

    version = rel["tag_name"]
    url = asset["browser_download_url"]

    catalog = load_catalog()
    current = next((p for p in catalog["payloads"] if p.get("id") == PAYLOAD_ID), None)
    if current and current.get("version") == version and current.get("url") == url \
            and current.get("checksum"):
        print("Sin cambios: octet %s ya está en el catálogo." % version)
        return

    data = _open(url).read()
    digest = hashlib.sha256(data).hexdigest()
    expected = sidecar_hash(assets, asset["name"])
    if expected and expected != digest:
        sys.exit("El SHA-256 calculado (%s) no coincide con el .sha256 de la release (%s)."
                 % (digest, expected))

    entry = {
        "id": PAYLOAD_ID,
        "name": "octet",
        "filename": asset["name"],
        "url": url,
        "description": "8BitDo Ultimate 2C, 8BitDo USB Wireless Adapter 2 y otros mandos "
                       "como DualSense virtuales en una PS5 con jailbreak.",
        "version": version,
        "last_update": (rel.get("published_at") or "")[:10],
        "category": "Controllers",
        "checksum": digest,
        "author": "sub0x00001",
        "details_url": "https://raw.githubusercontent.com/%s/main/README.md" % UPSTREAM,
        "source": "https://github.com/%s" % UPSTREAM,
    }

    others = [p for p in catalog["payloads"] if p.get("id") != PAYLOAD_ID]
    catalog["payloads"] = [entry] + others
    with open(CATALOG_FILE, "w", encoding="utf-8") as f:
        json.dump(catalog, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("Catálogo actualizado: octet %s (sha256 %s)" % (version, digest))


if __name__ == "__main__":
    main()
