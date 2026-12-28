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

Avisos por Discord (opcional):
  python update_catalog.py            genera el catálogo y apunta las novedades en updates.json
  python update_catalog.py --notify   envía esas novedades al webhook guardado en la variable
                                      de entorno DISCORD_WEBHOOK_URL (secreto de GitHub Actions)
  python update_catalog.py --test-notify   envía un aviso de PRUEBA (no toca el catálogo)
Solo se avisa de payloads que YA estaban en el catálogo y cambiaron de versión.

En los avisos de Discord el icono del payload (el de icons.json) se muestra como miniatura; se puede
desactivar con "notify": {"icons": false} en sources.json.
Los iconos se generan una vez por versión; para rehacerlos antes (por ejemplo tras cambiar la
ruta "icon" en sources.json) usa la casilla "Regenerar iconos" del workflow (REFRESH_ICONS=true).

Requiere Python 3 y (para los iconos) Pillow. Sin Pillow funciona igual, solo
que sin generar iconos nuevos.
"""
import base64
import datetime
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

try:
    from PIL import Image
except ImportError:  # los iconos son opcionales
    Image = None

SOURCES_FILE = "sources.json"
CATALOG_FILE = "payloads.json"
ICONS_FILE = "icons.json"
UPDATES_FILE = "updates.json"   # novedades de esta ejecución (no se sube al repo)
API = "https://api.github.com"
WEBHOOK_PREFIXES = ("https://discord.com/api/webhooks/", "https://discordapp.com/api/webhooks/",
                    "https://ptb.discord.com/api/webhooks/", "https://canary.discord.com/api/webhooks/")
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
# Nombre "limpio": logo, icon, app-icon, logo_512, icon-128x128... (sin palabras extra detrás).
# Así se distingue el logo real de los iconos de interfaz como icon_about o icon_download.
STRONG_RE = re.compile(r"^(?:[a-z0-9]+[-_.])*(icon0|icon|logo|banner)(?:[-_.]?\d+(?:x\d+)?)?$")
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


SIDECAR_SUFFIXES = (".sha256", ".sha512", ".md5", ".sig", ".asc", ".txt")  # nunca son el payload


def explain_missing_release(repo, prereleases):
    """El 404 de GitHub no dice por qué: se averigua para que el aviso sea útil."""
    try:
        api_json("/repos/%s" % repo)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return ("el repo ya no existe, cambió de nombre o ahora es privado: revisa el link y, si ya no sirve, "
                    "borra su entrada de sources.json")
        return "GitHub respondió HTTP %s al consultar el repo (suele ser pasajero)" % exc.code
    try:
        has_releases = bool(api_json("/repos/%s/releases?per_page=1" % repo))
    except urllib.error.HTTPError:
        has_releases = False
    if has_releases and not prereleases:
        return ("no tiene ninguna release ESTABLE (solo pre-releases): añade \"prereleases\": true a su entrada "
                "en sources.json")
    return "el repo existe pero no tiene releases publicadas: sin release no hay .elf que descargar"


def pick_asset(assets, pattern, exclude):
    assets = [a for a in assets if not a["name"].lower().endswith(SIDECAR_SUFFIXES)]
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
SOURCE_DIRS = {"src", "source", "sources", "lib", "libs", "include", "vendor", "third_party"}


def _icon_matches(tree):
    """[(rango, ruta)] de las imágenes del repo que parecen un icono o logo, ya filtradas."""
    out = []
    for item in tree:
        if item.get("type") != "blob" or item.get("size", 0) > MAX_DOWNLOAD:
            continue
        parts = item["path"].lower().split("/")
        stem, dot, ext = parts[-1].rpartition(".")
        if not dot or "." + ext not in IMG_EXT or SKIP_DIRS.intersection(parts[:-1]):
            continue
        strong = STRONG_RE.match(stem)
        m = strong or NAME_RE.search(stem)
        if not m:
            continue
        if not strong and m.group(1) in ("icon", "icon0"):
            continue  # icon_about, icon_download...: iconos de la interfaz, no el logo
        rank = (0 if strong else 1, NAME_RANK[m.group(1)], 0 if "assets" in parts[:-1] else 1,
                len(parts), item["path"])
        out.append((rank, item["path"]))
    return out


def find_icon_path(tree):
    """Elige en el árbol del repo la imagen que más parece el logo del proyecto."""
    matches = _icon_matches(tree)
    return min(matches)[1] if matches else None


def icon_candidates(tree, limit=8):
    """Todas las imágenes que podrían ser el logo, de la más a la menos probable (para que el dueño elija).
    Mismo criterio que find_icon_path, salvo que lo que está dentro de carpetas de código (src, lib...)
    pasa después: suele ser el icono de otro proyecto, no el logo del repo."""
    def key(match):
        rank, path = match
        in_code = 1 if SOURCE_DIRS.intersection(path.lower().split("/")[:-1]) else 0
        return (rank[0], in_code) + rank[1:]
    return [path for _, path in sorted(_icon_matches(tree), key=key)[:limit]]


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


def default_name(repo, pid, shared):
    """Nombre visible por defecto. Si el MISMO repo aparece varias veces (por ejemplo dos .elf distintos),
    se distingue por el id para no tener dos tarjetas idénticas: 'LiveShell' y 'LiveShell (fast)'."""
    base = repo.split("/")[-1]
    if repo.lower() not in shared:
        return base
    prefix = slug(base)
    rest = pid[len(prefix):].lstrip("-_.") if pid.startswith(prefix) else pid
    return "%s (%s)" % (base, rest) if rest else base


def build_entry(src, existing, shared=frozenset()):
    """Devuelve (entrada, meta del repo, ¿es nueva versión?, release de GitHub)."""
    repo = src["repo"]
    pid = payload_id(src)
    try:
        rel = get_release(repo, src.get("prereleases", False))
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise ValueError("GitHub respondió HTTP %s al pedir las releases (suele ser pasajero)" % exc.code)
        raise ValueError(explain_missing_release(repo, src.get("prereleases", False)))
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
        "name": default_name(repo, pid, shared),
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
    return entry, meta, changed, rel


# --- avisos por Discord ---------------------------------------------------
# Límites de Discord: 4096 caracteres por embed, 6000 entre todos los embeds de un mensaje
# y 10 embeds por mensaje. Dejamos margen en los tres.
NOTES_CHUNK = 3800     # tamaño máximo de cada trozo de las notas
NOTES_MAX = 12000      # tope por payload (3-4 trozos); el resto se lee en la release
MSG_CHARS = 5500       # texto total de embeds por mensaje


def split_notes(text, limit):
    """Parte las notas en trozos que quepan en un embed, cortando por párrafos o líneas
    y cerrando/reabriendo los bloques de código ``` que queden partidos."""
    chunks = []
    while len(text) > limit:
        cut = -1
        for sep in ("\n\n", "\n", " "):
            cut = text.rfind(sep, 0, limit)
            if cut >= limit // 2:
                break
        if cut < limit // 2:
            cut = limit
        chunks.append(text[:cut].rstrip())
        text = text[cut:].lstrip("\n ")
    chunks.append(text)
    fixed, reopen = [], False
    for chunk in chunks:
        if reopen:
            chunk = "```\n" + chunk
        reopen = chunk.count("```") % 2 == 1
        if reopen:
            chunk += "\n```"
        fixed.append(chunk)
    return fixed


ICON_MIMES = {"image/png": ".png", "image/jpeg": ".jpg"}  # Discord no muestra SVG como miniatura


def decode_icon(uri):
    """data URI de icons.json -> (mime, bytes), o None si no es un PNG/JPEG válido."""
    m = re.match(r"^data:(image/[a-z+]+);base64,(.+)$", uri or "", re.S)
    if not m or m.group(1) not in ICON_MIMES:
        return None
    try:
        return m.group(1), base64.b64decode(m.group(2), validate=True)
    except ValueError:
        return None


def encode_multipart(payload, files):
    """Cuerpo multipart/form-data para enviar el mensaje junto con sus imágenes adjuntas."""
    boundary = "catalog" + uuid.uuid4().hex
    body = ("--%s\r\nContent-Disposition: form-data; name=\"payload_json\"\r\n"
            "Content-Type: application/json\r\n\r\n" % boundary).encode("utf-8")
    body += json.dumps(payload).encode("utf-8") + b"\r\n"
    for i, (name, mime, data) in enumerate(files):
        body += ("--%s\r\nContent-Disposition: form-data; name=\"files[%d]\"; filename=\"%s\"\r\n"
                 "Content-Type: %s\r\n\r\n" % (boundary, i, name, mime)).encode("utf-8")
        body += data + b"\r\n"
    body += ("--%s--\r\n" % boundary).encode("utf-8")
    return body, "multipart/form-data; boundary=" + boundary


def build_discord_messages(data, icons=None):
    """Convierte las novedades en mensajes de webhook. Las notas se muestran completas
    (repartidas en varios embeds/mensajes si hace falta); la mención va primero.
    Si hay icono del payload, va como miniatura adjunta (clave privada "_files" de cada mensaje)."""
    cfg = data.get("notify", {}) or {}
    icons = (icons or {}) if cfg.get("icons", True) else {}
    files = {}  # nombre de archivo -> (mime, bytes)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    footer = {"text": data.get("catalog_name", "Catálogo de payloads")}
    color = 0x5865F2
    units = []  # cada unidad = embeds que deben viajar juntos en el mismo mensaje
    for up in data.get("updates", []):
        old, new = up.get("old_version", ""), up.get("new_version", "")
        header = "`%s` → `%s`" % (old, new) if old and old != new \
            else "Archivo recompilado (`%s`)." % new
        notes = (up.get("notes") or "").strip()
        if len(notes) > NOTES_MAX:
            notes = notes[:NOTES_MAX].rstrip() + "\n\n… *(notas completas en la release)*"
        chunks = split_notes(notes, NOTES_CHUNK) if notes else []
        title = "%s actualizado" % up["name"]
        icon = decode_icon(icons.get(up.get("id")))
        if icon:
            # Con miniatura, Discord reserva una columna a la derecha para TODO el recuadro y estrecha
            # el texto hasta el final. Por eso la cabecera (título + versión + icono) va sola y las notas
            # van en recuadros aparte, a ancho completo.
            thumb = slug(str(up["id"])) + ICON_MIMES[icon[0]]
            files[thumb] = icon
            embeds = [{"title": title, "url": up.get("url"), "description": header, "color": color,
                       "thumbnail": {"url": "attachment://" + thumb}}]
            embeds += [{"description": chunk, "color": color} for chunk in chunks[:1]]
            glue = len(embeds)       # cabecera y primer trozo de notas no se separan entre mensajes
            rest = chunks[1:]
        else:
            embeds = [{"title": title, "url": up.get("url"),
                       "description": header + ("\n\n" + chunks[0] if chunks else ""), "color": color}]
            glue = 1
            rest = chunks[1:]
        for chunk in rest:  # continuación de las notas: mismo color para que se lea como un bloque
            embeds.append({"title": "%s — continuación" % up["name"], "url": up.get("url"),
                           "description": chunk, "color": color})
        embeds[-1]["footer"] = footer  # pie y hora, una sola vez y al final de cada aviso
        embeds[-1]["timestamp"] = now
        units.append(embeds[:glue])
        units.extend([e] for e in embeds[glue:])

    groups, cur, size = [], [], 0   # reparte las unidades respetando los límites por mensaje
    for unit in units:
        n = sum(len(e.get("title", "")) + len(e["description"]) + len(e.get("footer", {}).get("text", ""))
                for e in unit)
        if cur and (len(cur) + len(unit) > 10 or size + n > MSG_CHARS):
            groups.append(cur)
            cur, size = [], 0
        cur.extend(unit)
        size += n
    if cur:
        groups.append(cur)

    mention = cfg.get("mention", "")
    allowed = {"parse": [],  # solo se avisa a lo que TÚ pongas en "mention"
               "roles": re.findall(r"<@&(\d+)>", mention),
               "users": re.findall(r"<@!?(\d+)>", mention)}
    messages = []
    for i, group in enumerate(groups):
        msg = {"embeds": group, "allowed_mentions": allowed}
        if cfg.get("username"):
            msg["username"] = cfg["username"]
        if cfg.get("avatar_url"):
            msg["avatar_url"] = cfg["avatar_url"]
        if mention and i == 0:  # la mención es lo primero del primer mensaje
            msg["content"] = mention
        names = [e["thumbnail"]["url"][len("attachment://"):] for e in group if "thumbnail" in e]
        if names:
            msg["_files"] = [(n,) + files[n] for n in names]
        messages.append(msg)
    return messages


def notify(test=False):
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not webhook:
        if test:  # en una prueba, que falle con ruido: un "verde" sin enviar nada engaña
            sys.exit("DISCORD_WEBHOOK_URL no está definido: crea el secreto en Settings > "
                     "Secrets and variables > Actions.")
        print("DISCORD_WEBHOOK_URL no está definido: no se envían avisos.")
        return
    if not webhook.startswith(WEBHOOK_PREFIXES):
        sys.exit("DISCORD_WEBHOOK_URL no parece un webhook de Discord.")  # no se muestra el valor
    icons = (_load_json(ICONS_FILE) or {}).get("icons", {})
    if test:
        config = _load_json(SOURCES_FILE) or {}
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        data = {
            "catalog_name": config.get("catalog_name", "Catálogo de payloads"),
            "notify": config.get("notify", {}),  # mismo nombre, avatar y mención que un aviso real
            "updates": [{
                "id": next(iter(icons), "prueba"),  # usa el primer icono del catálogo para verlo en la prueba
                "name": "[PRUEBA] Payload de ejemplo",
                "old_version": "v1.0",
                "new_version": "v1.1",
                "url": "https://github.com/" + repo if repo else "https://github.com",
                "notes": "Si ves este mensaje, el webhook, el formato y la mención funcionan. "
                         "No es una actualización real.",
            }],
        }
    else:
        data = _load_json(UPDATES_FILE) or {}
        if not data.get("updates"):
            print("Sin novedades que avisar.")
            return
    sent = 0
    for msg in build_discord_messages(data, icons):
        attached = msg.pop("_files", [])
        if attached:
            body, ctype = encode_multipart(msg, attached)
        else:
            body, ctype = json.dumps(msg).encode("utf-8"), "application/json"
        req = urllib.request.Request(
            webhook, data=body, method="POST",
            headers={"Content-Type": ctype, "User-Agent": "payload-catalog-updater"})
        try:
            urllib.request.urlopen(req, timeout=30).close()
        except urllib.error.HTTPError as exc:
            sys.exit("Discord rechazó el aviso (HTTP %s)." % exc.code)
        except Exception as exc:
            sys.exit("No pude contactar con Discord (%s)." % type(exc).__name__)
        sent += 1
    print("Avisos enviados a Discord: %d mensaje(s)." % sent)


def main():
    with open(SOURCES_FILE, encoding="utf-8") as f:
        config = json.load(f)
    sources = config["payloads"]

    ids = [payload_id(s) for s in sources]
    repos_lower = [s["repo"].lower() for s in sources]
    shared = {r for r in repos_lower if repos_lower.count(r) > 1}  # repos con más de un payload
    dups = sorted({i for i in ids if ids.count(i) > 1})
    if dups:
        sys.exit("ids repetidos en sources.json: " + ", ".join(dups))

    existing = load_existing()
    old_icons = (_load_json(ICONS_FILE) or {}).get("icons", {})
    # REFRESH_ICONS=true (casilla del workflow): vuelve a buscar TODOS los iconos aunque no haya
    # versión nueva. Si algún icono falla, se conserva el que ya había.
    refresh_icons = os.environ.get("REFRESH_ICONS", "").strip().lower() == "true"
    if Image is None:
        print("::warning::Pillow no está instalado: no se generarán iconos nuevos.")

    entries, icons, updates, failures = [], {}, [], 0
    for src in sources:
        repo, pid = src["repo"], payload_id(src)
        try:
            entry, meta, changed, rel = build_entry(src, existing, shared)
        except Exception as exc:  # un repo roto no debe tumbar a los demás
            failures += 1
            print("::warning::%s: %s" % (repo, exc))
            if pid in existing:  # conserva la entrada anterior (y su icono)
                entries.append(existing[pid])
                if pid in old_icons:
                    icons[pid] = old_icons[pid]
            continue

        prev = existing.get(pid)
        if prev and (prev.get("version") != entry["version"]
                     or prev.get("checksum") != entry["checksum"]):
            updates.append({
                "id": pid,
                "name": entry["name"],
                "old_version": prev.get("version", ""),
                "new_version": entry["version"],
                "filename": entry["filename"],
                "url": rel.get("html_url") or entry["source"],
                "notes": (rel.get("body") or "").strip(),
            })

        origin = ""
        if src.get("icon") is not False:  # "icon": false desactiva el icono de este payload
            if pid in old_icons and not changed and not refresh_icons:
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
    with open(UPDATES_FILE, "w", encoding="utf-8") as f:  # se reescribe siempre: nada rancio
        json.dump({"catalog_name": catalog["name"], "notify": config.get("notify", {}),
                   "updates": updates}, f, ensure_ascii=False, indent=2)
    if updates:
        print("Novedades detectadas: %s" % ", ".join(u["name"] for u in updates))
    if failures:
        sys.exit("%d repo(s) con problemas; revisa los avisos de arriba." % failures)


if __name__ == "__main__":
    if "--test-notify" in sys.argv[1:]:
        notify(test=True)
    elif "--notify" in sys.argv[1:]:
        notify()
    else:
        main()
