#!/usr/bin/env python3
"""Genera payloads.json (+ icons.json) para PS5 Payload Manager a partir de la
lista de repos de GitHub escrita en sources.json.

Por cada repo:
  - toma la última release ESTABLE (o la más reciente, con "prereleases": true),
  - localiza el .elf, calcula su SHA-256 y, si la release publica un .sha256 o
    un SHA256SUMS, comprueba que coincida,
  - busca un icono: 1) la ruta "icon" de sources.json, 2) una imagen llamada
    icon/icon0/logo/banner en el repo, 3) el avatar del dueño del repo.
    Lo reduce a un cuadrado de hasta 128x128 que quepa en el límite de 12,288
    caracteres que impone Payload Manager.

Requiere Python 3 y (para los iconos) Pillow. Sin Pillow funciona igual, solo
que sin generar iconos nuevos.
"""
import base64
import hashlib
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request

try:
    from PIL import Image
except ImportError:  # los iconos son opcionales
    Image = None

SOURCES_FILE = "sources.json"
CATALOG_FILE = "payloads.json"
ICONS_FILE = "icons.json"
API = "https://api.github.com"
HEX64 = re.compile(r"\b[0-9a-fA-F]{64}\b")
# Campos del catálogo que se pueden fijar a mano desde sources.json
OVERRIDABLE = ("name", "description", "category", "author", "details_url", "source")

# --- iconos ---------------------------------------------------------------
MAX_ICON_CHARS = 12288          # límite de Payload Manager por icono (data URI completo)
MAX_DOWNLOAD = 5_000_000        # no descargar imágenes de más de 5 MB
SIZES = (128, 112, 96, 80, 64)
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".svg")
NAME_RE = re.compile(r"(?:^|[^a-z])(icon0|icon|logo|banner)(?:[^a-z]|$)")
NAME_RANK = {"icon0": 0, "icon": 1, "logo": 2, "banner": 3}
SKIP_DIRS = {"node_modules", "test", "tests", "screenshots", "vendor", "third_party"}
JPEG_BG = (40, 40, 40)          # fondo si hay que pasar a JPEG (no admite transparencia)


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


# --- iconos: búsqueda y conversión ---------------------------------------
def find_icon_path(tree):
    """Elige en el árbol del repo la imagen que más parece un icono o banner."""
    best = None
    for item in tree:
        if item.get("type") != "blob" or item.get("size", 0) > MAX_DOWNLOAD:
            continue
        parts = item["path"].lower().split("/")
        stem, dot, ext = parts[-1].rpartition(".")
        if not dot or "." + ext not in IMG_EXT or SKIP_DIRS.intersection(parts[:-1]):
            continue
        m = NAME_RE.search(stem)
        if not m:
            continue
        rank = (NAME_RANK[m.group(1)], 0 if "assets" in parts[:-1] else 1,
                len(parts), item["path"])
        if best is None or rank < best[0]:
            best = (rank, item["path"])
    return best[1] if best else None


def fetch_image(url):
    data = _open(url).read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("imagen demasiado grande")
    return data


def _to_square(img):
    w, h = img.size
    if 0.75 <= w / h <= 1.34:  # casi cuadrada: se completa con transparencia
        side = max(w, h)
        canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        canvas.paste(img, ((side - w) // 2, (side - h) // 2))
        return canvas
    side = min(w, h)           # panorámica (banner): recorte central
    left, top = (w - side) // 2, (h - side) // 2
    return img.crop((left, top, left + side, top + side))


def _data_uri(mime, raw):
    return "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode("ascii"))


def to_data_uri(raw, filename):
    """Convierte la imagen a un data URI que quepa en el límite, o None si no se puede."""
    if filename.lower().endswith(".svg"):
        uri = _data_uri("image/svg+xml", raw)
        return uri if len(uri) <= MAX_ICON_CHARS else None
    img = Image.open(io.BytesIO(raw))
    img.load()
    img = _to_square(img.convert("RGBA"))
    lanczos = getattr(getattr(Image, "Resampling", Image), "LANCZOS")
    octree = getattr(getattr(Image, "Quantize", Image), "FASTOCTREE")
    for size in SIZES:
        small = img.resize((size, size), lanczos)
        for colors in (256, 64):  # PNG con paleta: conserva la transparencia
            buf = io.BytesIO()
            small.quantize(colors=colors, method=octree).save(buf, "PNG", optimize=True)
            uri = _data_uri("image/png", buf.getvalue())
            if len(uri) <= MAX_ICON_CHARS:
                return uri
        flat = Image.new("RGB", small.size, JPEG_BG)
        flat.paste(small, mask=small.split()[3])
        for quality in (85, 70, 55, 40):  # JPEG para imágenes tipo foto
            buf = io.BytesIO()
            flat.save(buf, "JPEG", quality=quality, optimize=True)
            uri = _data_uri("image/jpeg", buf.getvalue())
            if len(uri) <= MAX_ICON_CHARS:
                return uri
    return None


def make_icon(src, meta, repo):
    """Devuelve (data_uri, origen) o (None, motivo). Orden: ruta manual, imagen del repo, avatar."""
    branch = meta.get("default_branch", "main")
    raw_base = "https://raw.githubusercontent.com/%s/%s/" % (repo, branch)
    candidates = []
    explicit = src.get("icon")
    if explicit:
        url = explicit if explicit.startswith(("http://", "https://")) \
            else raw_base + urllib.parse.quote(explicit)
        candidates.append(("ruta indicada", url, explicit))
    else:
        try:
            tree = api_json("/repos/%s/git/trees/%s?recursive=1" % (repo, branch)).get("tree", [])
            path = find_icon_path(tree)
            if path:
                candidates.append(("imagen del repo", raw_base + urllib.parse.quote(path), path))
        except Exception as exc:
            print("::warning::%s: no pude explorar el repo en busca de un icono: %s" % (repo, exc))
    avatar = (meta.get("owner") or {}).get("avatar_url")
    if avatar:
        sep = "&" if "?" in avatar else "?"
        candidates.append(("avatar del dueño", avatar + sep + "s=256", "avatar.png"))

    for origin, url, name in candidates:
        try:
            uri = to_data_uri(fetch_image(url), name)
            if uri:
                return uri, origin
            print("::warning::%s: %s (%s) no cabe en el límite de tamaño" % (repo, origin, name))
        except Exception as exc:
            print("::warning::%s: falló %s (%s): %s" % (repo, origin, name, exc))
    return None, "sin icono disponible"


# --- catálogo --------------------------------------------------------------
def _load_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return None


def load_existing():
    data = _load_json(CATALOG_FILE)
    if data is None:
        return {}
    items = data["payloads"] if isinstance(data, dict) else data
    return {p["id"]: p for p in items if isinstance(p, dict) and "id" in p}


def build_entry(src, existing):
    """Devuelve (entrada, meta del repo, ¿es nueva versión?)."""
    repo = src["repo"]
    pid = payload_id(src)
    rel = get_release(repo, src.get("prereleases", False))
    assets = rel.get("assets", [])
    asset = pick_asset(assets, src.get("asset"), src.get("exclude", []))
    version = rel["tag_name"]
    url = asset["browser_download_url"]

    prev = existing.get(pid)
    changed = not (prev and prev.get("version") == version and prev.get("url") == url
                   and prev.get("checksum"))
    if not changed:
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
    return entry, meta, changed


def main():
    with open(SOURCES_FILE, encoding="utf-8") as f:
        config = json.load(f)
    sources = config["payloads"]

    ids = [payload_id(s) for s in sources]
    dups = sorted({i for i in ids if ids.count(i) > 1})
    if dups:
        sys.exit("ids repetidos en sources.json: " + ", ".join(dups))

    existing = load_existing()
    old_icons = (_load_json(ICONS_FILE) or {}).get("icons", {})
    if Image is None:
        print("::warning::Pillow no está instalado: no se generarán iconos nuevos.")

    entries, icons, failures = [], {}, 0
    for src in sources:
        repo, pid = src["repo"], payload_id(src)
        try:
            entry, meta, changed = build_entry(src, existing)
        except Exception as exc:  # un repo roto no debe tumbar a los demás
            failures += 1
            print("::warning::%s: %s" % (repo, exc))
            if pid in existing:  # conserva la entrada anterior (y su icono)
                entries.append(existing[pid])
                if pid in old_icons:
                    icons[pid] = old_icons[pid]
            continue

        origin = ""
        if src.get("icon") is not False:  # "icon": false desactiva el icono de este payload
            if pid in old_icons and not changed:
                icons[pid] = old_icons[pid]           # sin novedades: se reutiliza
            elif Image is not None:
                uri, origin = make_icon(src, meta, repo)
                if uri:
                    icons[pid] = uri
                elif pid in old_icons:
                    icons[pid] = old_icons[pid]
            elif pid in old_icons:
                icons[pid] = old_icons[pid]
        if pid in icons:
            entry["icon_key"] = pid
        entries.append(entry)
        print("OK   %-28s %-12s icono: %s" % (repo, entry["version"],
                                              origin or ("reutilizado" if pid in icons else "no")))

    catalog = {"name": config.get("catalog_name", "Mis payloads")}
    if icons:
        catalog["icons_url"] = ICONS_FILE  # ruta relativa: icons.json junto a payloads.json
    catalog["payloads"] = entries

    outputs = {CATALOG_FILE: catalog}
    if icons:
        outputs[ICONS_FILE] = {"icons": icons}
    for path, data in outputs.items():
        new = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        try:
            with open(path, encoding="utf-8") as f:
                old = f.read()
        except FileNotFoundError:
            old = None
        if new != old:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new)
            print("%s actualizado." % path)
        else:
            print("%s sin cambios." % path)
    if failures:
        sys.exit("%d repo(s) con problemas; revisa los avisos de arriba." % failures)


if __name__ == "__main__":
    main()
