<div align="center">

# 🎮 PS5 Payloads · Catálogo propio

**Un repositorio que se mantiene solo.** Vigila los repos de tus payloads favoritos, arma el catálogo para
[PS5 Payload Manager](https://github.com/itsPLK/ps5-payload-manager), prepara sus iconos y te avisa por Discord
cuando sale una versión nueva.

![GitHub Actions](https://img.shields.io/badge/automatizado%20con-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)
![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)
![Discord](https://img.shields.io/badge/avisos-Discord-5865F2?logo=discord&logoColor=white)
![Payload Manager](https://img.shields.io/badge/PS5-Payload%20Manager-003791?logo=playstation&logoColor=white)

</div>

---

## 🧭 ¿Qué necesitas hacer?

| Quiero… | Ve a |
|---|---|
| ➕ Agregar un payload nuevo | [Agregar un payload](#agregar) |
| 🛠️ Arreglar un error que respondió el bot | [Cuando el bot responde con error](#errores-bot) |
| 🖼️ Elegir o cambiar un icono | [Iconos](#iconos) |
| 🎯 Entender `asset`, `exclude` o `prereleases` | [Elegir el archivo del payload](#archivo) |
| 🔔 Configurar o probar Discord | [Avisos de Discord](#discord) |
| ✅ Comprobar que todo funciona | [Validación rápida](#validar) |
| 🩺 Algo no funciona | [Solución de problemas](#problemas) |
| 🗑️ Quitar un payload | [Eliminar o cambiar un payload](#eliminar) |
| 🏗️ Montar todo desde cero | [Puesta en marcha](#instalar) |
| 📁 Saber qué hace cada archivo | [Archivos del repo](#archivos) |

---

## ⚡ Cómo funciona (30 segundos)

```mermaid
flowchart LR
    A["📝 sources.json<br/>lista de repos"] --> B["⚙️ update_catalog.py<br/>GitHub Actions, cada 6 h"]
    B --> C["📦 payloads.json"]
    B --> D["🖼️ icons.json"]
    C --> E["🎮 Payload Manager<br/>en tu PS5"]
    D --> E
    B -->|"versión nueva"| F["🔔 Discord"]
    G["🧾 Issue «add: link»"] -->|"add_source.py"| A
```

1. **Tú solo decides qué repos vigilar** (`sources.json`), y lo haces pegando un link en un issue.
2. **Cada 6 horas** (y cada vez que cambia `sources.json`) el script consulta la última release de cada repo, localiza el archivo del payload, calcula su SHA-256 y regenera `payloads.json` e `icons.json`.
3. **Payload Manager** lee esos dos archivos como si fueran un repositorio más, y ahí ves y actualizas tus payloads.
4. Si un payload que **ya estaba** en el catálogo cambia de versión, llega un **aviso a Discord**.

---

<a id="archivos"></a>
## 📁 Archivos del repo

| Archivo | Para qué sirve | ¿Lo editas? |
|---|---|---|
| `sources.json` | **La lista de repos que vigilas** y la configuración de avisos | ✍️ Sí (o lo hace el bot por ti) |
| `payloads.json` | Catálogo que lee Payload Manager | ⛔ No, se genera solo |
| `icons.json` | Iconos de los payloads (imágenes en base64) | ⛔ No, se genera solo |
| `update_catalog.py` | Motor: consulta GitHub, arma el catálogo, iconos y avisos | Solo para cambiar el funcionamiento |
| `add_source.py` | Añade repos a `sources.json` desde issues o desde *Run workflow* | Solo para cambiar el funcionamiento |
| `.github/workflows/update-catalog.yml` | Workflow que **actualiza el catálogo** y avisa a Discord | Solo para cambiar el funcionamiento |
| `.github/workflows/add-payload.yml` | Workflow que **añade payloads** desde issues y comentarios | Solo para cambiar el funcionamiento |
| `.github/ISSUE_TEMPLATE/add-payload.md` | Plantilla del issue «Añadir payload» | Opcional |
| `README.md` | Esta guía | — |

> [!NOTE]
> Durante una ejecución aparecen archivos temporales (`updates.json`, `owner_comments.txt`, `add_result.md`). Viven solo en el servidor de GitHub y **no se suben** al repo.

---

<a id="instalar"></a>
## 🏗️ Puesta en marcha desde cero

- [ ] Sube los archivos de la tabla anterior a su ruta (los dos workflows van en `.github/workflows/`, la plantilla en `.github/ISSUE_TEMPLATE/`).
- [ ] Repo → **Settings → Actions → General → Workflow permissions** → *Read and write permissions* → Save.
- [ ] *(Opcional, para Discord)* crea el secreto `DISCORD_WEBHOOK_URL` (ver [Avisos de Discord](#discord)).
- [ ] **Actions → Update payload catalog → Run workflow** para generar `payloads.json` e `icons.json` por primera vez.
- [ ] En la PS5, en **Payload Manager → Settings → Manage Sources**, agrega como fuente la URL *raw* de tu catálogo:

```text
https://raw.githubusercontent.com/<USUARIO>/<REPO>/main/payloads.json
```

> [!TIP]
> Para obtener esa URL: abre `payloads.json` en GitHub y pulsa **Raw**. Si tu rama no se llama `main`, cámbiala en la URL.

El formato del catálogo está descrito en la guía oficial de Payload Manager: [CUSTOM_REPOSITORIES.md](https://github.com/itsPLK/ps5-payload-manager/blob/main/CUSTOM_REPOSITORIES.md).

---

<a id="agregar"></a>
## ➕ Agregar un payload

> [!IMPORTANT]
> El payload debe publicar su archivo (normalmente un `.elf`) **como archivo adjunto de una release de GitHub**. Si el desarrollador solo lo sube al código del repo, no se puede usar.

### Opción A · Con un issue (la recomendada)

1. **Issues → New issue → «Añadir payload»**.
2. En el **título** deja `add: ` y pega el link:
   `add: https://github.com/dueño/repo`
3. *(Solo si hace falta)* en el cuerpo escribe el valor **al final de la misma línea** de la opción (ver tabla de abajo). Las líneas que dejes vacías se ignoran.
4. **Submit new issue** y espera 1 o 2 minutos.
5. El bot responde con ✅ y **cierra el issue**. Después regenera el catálogo solo.

### Opción B · Desde Actions

**Actions → Add payload source → Run workflow** y pega el link en el campo. Para opciones, sepáralas con `;`:

```text
https://github.com/dueño/repo ; asset=PS5\.elf$ ; category=Games
```

> [!NOTE]
> Por esta vía no hay hilo donde contestar, así que **no te pregunta el icono**: usa el automático (o añade `icon=ruta`).

### Opción C · A mano en `sources.json`

Añade un bloque al arreglo `payloads` (cuida las comas) y guarda. El workflow se ejecuta solo:

```json
{ "repo": "dueño/repo", "id": "mi-payload", "asset": "PS5\\.elf$", "category": "Games" }
```

> [!WARNING]
> Dentro del JSON la barra invertida se escribe **doble** (`\\.`). En un issue o comentario se escribe **simple** (`\.`).

### Opciones disponibles

| Opción | Qué hace | Si no la pones |
|---|---|---|
| `repo` (solo JSON) | `dueño/repo` de GitHub. **Obligatoria** | — |
| `id` | Identificador **estable** del payload. De él cuelgan tu autoload y tus favoritos. Conviene usar minúsculas, números, `.`, `_` y `-` | Nombre del repo en minúsculas |
| `name` | Nombre visible en Payload Manager | Nombre del repo |
| `category` | Categoría en Payload Manager | Sin categoría |
| `asset` | Regex del archivo a descargar ([ver ejemplos](#archivo)) | El único `.elf` de la release |
| `exclude` | Texto(s) a descartar entre los archivos candidatos. En JSON es una lista: `["probe"]`; en un issue, separados por comas | — |
| `prereleases` | `true` = también usa pre-releases | Solo versiones estables |
| `icon` | Imagen del repo (`docs/logo.png`), una URL o `false` (sin icono) | Automático ([ver Iconos](#iconos)) |
| `description` | Descripción visible | La del repo en GitHub |
| `author`, `details_url`, `source` | Datos informativos | Dueño del repo, README del repo, link al repo |

> [!TIP]
> Un mismo repo puede aparecer **varias veces** si publica varios archivos (por ejemplo `liveshell.elf` y `liveshell-fast.elf`): crea una entrada por archivo, con `id` y `asset` distintos. El nombre visible se distingue solo: `LiveShell` y `LiveShell (fast)`.

### Quién puede usarlo

Solo el **dueño** del repo, con un título que **empiece por `add`**. Los issues o comentarios de cualquier otra persona se ignoran (así nadie puede meter payloads en tu catálogo).

---

<a id="errores-bot"></a>
## 🛠️ Cuando el bot responde con un error

**Para reintentar no hace falta abrir otro issue.** Escribe un **comentario** en el mismo issue con la corrección, o **reábrelo** si ya estaba cerrado.

- El bot lee el **título + el cuerpo + todos tus comentarios**, en orden (los suyos no cuentan). Si repites una opción, **gana la última**.
- *Editar* el issue **no** lo vuelve a ejecutar. Edita y después escribe un comentario corto, por ejemplo «reintenta».
- Los comentarios solo se procesan en issues **abiertos**.

| El bot dice… | Qué significa | Qué comentar |
|---|---|---|
| ❌ *No encontré ningún link de GitHub* | No hay link reconocible | Pega `https://github.com/dueño/repo` |
| ❌ *Las opciones … solo se pueden usar con un repo por petición* | Varios links y opciones a la vez | Un issue por repo |
| ❌ *El repo no existe o es privado* | Link mal escrito, repo borrado o privado | Corrige el link (edita el título + comenta «reintenta») |
| ❌ *GitHub respondió HTTP …* | Fallo pasajero de GitHub | «reintenta» |
| ❌ *No tiene releases publicadas* | El repo no publica releases con archivos | Nada que hacer desde aquí |
| ❌ *Hay varios candidatos (a.elf, b.elf)* | La release trae más de un `.elf` | `asset: regex` o `exclude: texto` |
| ❌ *No encontré el archivo del payload* | Tu `asset` no coincide con nada (te lista los archivos reales) | `asset:` con una regex que coincida con uno de ellos |
| ❌ *La regex de `asset` no es válida* | Error de sintaxis en la regex | Escribe otra |
| ❌ *Ya existe otro payload con el id …* | Ese `id` está ocupado | `id: otro-nombre` |
| ⚠️ *Ya estaba en la lista* | Ya lo habías añadido (informativo) | Nada |
| ⚠️ *No pude guardar `sources.json`* | Falló el guardado en el repo | «reintenta» |
| ⚠️ *Quedó guardado, pero no pude lanzar la actualización* | Se añadió, pero no arrancó el catálogo | **Actions → Update payload catalog → Run workflow** |

> [!NOTE]
> Si pides varios repos en un issue y solo algunos son válidos, añade los válidos, cierra el issue y te dice cuáles fallaron. Para esos, abre otro issue.

---

<a id="archivo"></a>
## 🎯 Elegir el archivo del payload

**Por defecto** el script toma el único `.elf` de la release. Los archivos de comprobación (`.sha256`, `.sha512`, `.md5`, `.sig`, `.asc`, `.txt`) se ignoran siempre.

Si hay **más de un candidato**, usa `asset` (regex que debe coincidir con **un solo** archivo) o `exclude` (descarta por texto).

| Regex | Coincide con | No coincide con |
|---|---|---|
| `PS5\.elf$` | `nexHEN-PS5.elf` | `nexHEN-PS4.elf` |
| `PS5.*\.elf$` | `PS5-XXXX-X.elf` (cualquier nombre que empiece con PS5) | `PS4-XXXX-X.elf` |
| `PS5.elf$` | `nexHEN-PS5.elf` | **`PS5-XXXX-X.elf`** (el `.` solo cubre **un** carácter) |
| `(?i)ps5.*\.elf$` | `PS5-a.elf`, `ps5-a.elf` (ignora mayúsculas) | `PS4-a.elf` |
| `fast.elf$` | `liveshell-fast.elf` | `liveshell.elf` |

**Reglas de la regex**

- **Distingue mayúsculas** de minúsculas. Para ignorarlas empieza con `(?i)`.
- `.` = cualquier carácter · `.*` = cualquier cosa · `\.` = un punto de verdad · `$` = «termina ahí».
- **Sé flexible con la versión y estricto con la plataforma:** `PS5.*\.elf$` aguanta que el autor cambie el número de versión del nombre.
- Si el autor **renombra** el archivo y la regex deja de coincidir, el job avisa con la lista de archivos reales y **conserva la entrada anterior** (nada se rompe). Corrige el `asset` en `sources.json`.

### `prereleases`

| Con… | El script toma… |
|---|---|
| Nada (lo normal) | Solo la última release **estable** |
| `"prereleases": true` | La release **más reciente**, sea estable o pre-release (mira las últimas 10) |

Úsalo cuando el repo **solo publica pre-releases** (sin él, GitHub responde 404). El alta por issue lo detecta y lo activa solo. **No lo uses** en repos que mezclan estables y betas, o recibirás las betas como actualizaciones.

---

<a id="iconos"></a>
## 🖼️ Iconos

### De dónde sale el icono (por orden de prioridad)

1. **`icon` en `sources.json`** → una ruta del repo (`docs/logo.png`), una URL, o `false` para no poner icono.
2. **Una imagen del repo** llamada `icon0`, `icon`, `logo` o `banner` (también valen variantes como `app-icon`, `logo_512` o `icon-128x128`).
   Se ignoran `icon_algo.png` (suelen ser iconos de la interfaz) y las carpetas `test`, `screenshots`, `vendor` y `node_modules`. Se prefieren las carpetas `assets`.
3. **El avatar del dueño** del repo.

### Cómo se prepara

Se reduce a un **cuadrado de hasta 128×128** (si es un banner panorámico, recorte central) y se comprime a **PNG con transparencia** o **JPEG** hasta caber en el límite de Payload Manager: **12,288 caracteres** por icono. Un SVG pequeño pasa tal cual.

### Cuando hay varios candidatos, eliges tú

Si al agregar **por issue** (un repo por issue) el repo tiene **2 o más** imágenes que podrían ser el logo:

1. El bot **no añade nada todavía y el issue queda abierto**. Comenta una lista numerada, con la imagen de cada candidato y el avatar del dueño como última opción.
2. La lista va **del más al menos probable**; lo que está en carpetas de código (`src`, `source`, `lib`, `include`, `vendor`) va después, porque suele ser el icono de *otro* proyecto.
3. Responde con un comentario que sea **solo el número**: `2`, `#2`, `2.`, `opción 2` o `número 2`. Si mandas varios, gana el último.
4. El bot añade el payload con esa imagen (queda guardada como `"icon"`), te confirma la ruta y cierra el issue.

| Situación | ¿Pregunta? |
|---|---|
| 2 o más candidatos, un repo, desde issue | ✅ Sí |
| 0 o 1 candidato | ❌ No (usa el automático) |
| Ya pusiste `icon: ruta` / `icon: false` | ❌ No (usa lo que dijiste) |
| Desde *Run workflow* | ❌ No (no hay hilo) |
| Varios repos en un issue | ❌ No |
| Hay otro error antes (p. ej. dos `.elf`) | ❌ Primero se resuelve ese error |

Si el número no existe, te avisa y repite la lista. Si ninguna imagen sirve, comenta `icon: ruta/de/la/imagen.png` o `icon: false`.

### Rehacer iconos

Los iconos se generan **una vez por versión** del payload. Si cambias `icon` en un payload que ya existía, o quieres rehacerlos todos:

**Actions → Update payload catalog → Run workflow → marca «Volver a buscar y generar TODOS los iconos»**.

(Si algún icono falla en esa pasada, se conserva el que ya había.)

> [!IMPORTANT]
> **Payload Manager guarda los iconos en caché** por fuente durante **7 días**, y solo vuelve a pedirlos antes si **falta una clave** o cambia `icons_url`. Si el icono cambia pero la clave (el `id`) es la misma, **la PS5 puede seguir mostrando el viejo**.
> **Solución:** en la PS5 → **Settings → Repository Cache → Clear Cache**. Borra catálogos e iconos en caché, pero **conserva** tus payloads instalados, fuentes, favoritos y autoload.

---

<a id="discord"></a>
## 🔔 Avisos de Discord

### Activarlo

1. **Discord:** canal → *Editar canal → Integraciones → Webhooks → Nuevo webhook* → copia la URL.
2. **GitHub:** repo → *Settings → Secrets and variables → Actions → New repository secret*
   - Nombre: `DISCORD_WEBHOOK_URL`
   - Valor: la URL del webhook.

> [!CAUTION]
> La URL del webhook es **una llave secreta**. Nunca la pegues en el código, en un issue, en un commit ni en una captura. Si se expone, elimina ese webhook en Discord y crea otro.

Sin el secreto, el aviso se **omite en silencio** y todo lo demás funciona igual.

### Cuándo avisa

- Solo de payloads que **ya estaban en el catálogo** y cambian de **versión** (o de archivo recompilado).
- **No** avisa al añadir un payload nuevo.
- El aviso sale **después** de guardar el catálogo en el repo, así que no hay avisos repetidos. Si el guardado falla, se reenvía en la siguiente ejecución.

### Cómo se ve

```text
@TuRol                                  ← mención (opcional)
┌──────────────────────────────────────────────┐
│ Nombre del payload actualizado        [icono]│
│ v1.2.0 → v1.3.0                              │
└──────────────────────────────────────────────┘
┌──────────────────────────────────────────────┐
│ Notas de la release, completas y a ancho     │
│ total (en recuadros de continuación si son   │
│ largas)…                                     │
│ Nombre del catálogo · hoy 8:56               │
└──────────────────────────────────────────────┘
```

- El **icono** va en un recuadro de cabecera aparte: así las notas ocupan todo el ancho.
- Las notas se muestran **completas**, repartidas en varios recuadros o mensajes si hace falta (tope: 12,000 caracteres por payload; el resto, en el link de la release).
- Un aviso de **recompilación** (mismo número de versión, archivo distinto) se indica como tal.

### Personalizarlo (bloque `notify` en `sources.json`)

```json
"notify": {
  "username": "Mi bot",
  "avatar_url": "https://ejemplo.com/avatar.png",
  "mention": "<@&ID_DEL_ROL>",
  "icons": true
}
```

| Campo | Efecto |
|---|---|
| `username` | Nombre con el que publica el aviso |
| `avatar_url` | Imagen del emisor |
| `mention` | Rol (`<@&ID>`) o usuario (`<@ID>`) a mencionar, **solo en el primer mensaje**. Solo se avisa a lo que pongas aquí; un `@everyone` dentro de las notas no pinguea a nadie |
| `icons` | `false` quita el icono de los avisos |

Todos son opcionales. Pon `"mention"` **dentro** del bloque `notify`, y cuida la coma entre bloques del JSON.

### Probarlo

**Actions → Update payload catalog → Run workflow → marca «Solo enviar un aviso de PRUEBA a Discord»**. Llega un mensaje «**[PRUEBA] Payload de ejemplo actualizado**» con tu formato, tu mención y el primer icono del catálogo, sin tocar el catálogo. Si falta el secreto o no es un webhook de Discord, **falla con un mensaje claro** (no queda en verde engañoso).

> [!NOTE]
> La prueba **sí menciona al rol** si lo configuraste. Para probar sin pinguear, quita `mention` un momento.

---

## 🤖 Cuándo se ejecuta cada cosa

| Qué | Cuándo |
|---|---|
| **Update payload catalog** | Cada 6 horas (00:17, 06:17, 12:17 y 18:17 UTC) · al cambiar `sources.json` o `update_catalog.py` · a mano desde Actions · justo después de añadir un payload |
| **Add payload source** | Al **abrir o reabrir** un issue «add: …» tuyo · al **comentar** en uno abierto · a mano desde Actions |

**Cómo se comporta**

- **Una sola cola** (`catalog-writes`): ambos workflows nunca escriben en el repo a la vez.
- **Guardado con reintentos:** si mientras corría llegó otro commit, integra lo nuevo y reintenta hasta 3 veces.
- **Un repo roto no frena a los demás:** el job termina en **rojo** (para que te enteres), pero guarda lo que sí funcionó y conserva la última entrada buena del repo que falló.
- **Verificación del archivo:** calcula el **SHA-256** de cada descarga y, si la release publica un `.sha256` o un `SHA256SUMS`, comprueba que **coincidan** antes de aceptarlo.
- Cuando un repo falla con 404, el aviso explica **por qué**: repo desaparecido o renombrado, solo pre-releases (y qué línea añadir), o sin releases.

---

<a id="validar"></a>
## ✅ Validación rápida · ¿funciona todo?

| Quiero comprobar… | Cómo | Resultado esperado |
|---|---|---|
| **Que el catálogo se genera** | Actions → *Update payload catalog* → *Run workflow* | Ejecución en verde. Si hubo cambios, un commit «Update payload catalog». `payloads.json` trae `version`, `url` y `checksum` por payload |
| **Que la PS5 lo ve** | PS5 → Settings → Repository Cache → **Clear Cache**; luego *Get Payloads* | Aparecen los payloads de tu fuente |
| **Que Discord funciona** | *Run workflow* con la casilla de **PRUEBA** | Mensaje «[PRUEBA] Payload de ejemplo actualizado» |
| **Detección real de versión nueva** (de punta a punta) | En `payloads.json`, cambia el `"version"` de un payload a `"v0"`, guarda y lanza *Update payload catalog* | Aviso `v0 → versión real` en Discord, y el JSON vuelve solo a la versión correcta. ⚠️ Es un aviso **real** (con mención) |
| **Añadir por issue** | New issue → *Añadir payload* → `add: <link de un repo con release>` | Comentario ✅, issue cerrado y el payload en `sources.json` |
| **Reintento por comentario** | En un issue con error, comenta `id: otro-nombre` | Respuesta nueva del bot, ya con ✅ |
| **Elección de icono** | Añade un repo con 2 o más imágenes tipo logo | Lista numerada con imágenes y el issue **abierto** |
| **Iconos** | *Run workflow* con **«Volver a buscar y generar TODOS los iconos»** | `icons.json` actualizado y cada payload con su `icon_key` |
| **Estado general** | Pestaña **Actions** y pestaña **Issues** | Sin ejecuciones en rojo ni issues `add:` colgados |

> [!TIP]
> **Chequeo de 10 segundos:** pestaña *Actions* → la última ejecución de *Update payload catalog* debe ser verde y reciente (menos de 6 horas). Si no, mira [Solución de problemas](#problemas).

---

<a id="problemas"></a>
## 🩺 Solución de problemas

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| **El job sale en rojo por un repo** (`HTTP Error 404`) | Repo borrado, renombrado o privado; o solo tiene pre-releases | Abre `github.com/dueño/repo/releases`. ¿Etiqueta «Pre-release»? → añade `"prereleases": true`. ¿404? → borra su entrada o corrige el link |
| **«Push rechazado»** en *Guardar cambios* | Llegó otro commit mientras corría (otra ejecución o una edición tuya) | Ya reintenta solo. Si persiste, vuelve a lanzar el workflow |
| **Un payload no aparece en la PS5** | Caché de Payload Manager | **Clear Cache**. Comprueba que esté en `payloads.json` |
| **La PS5 muestra el icono viejo** | La PS5 cachea iconos 7 días por `id` | **Clear Cache** (si además cambiaste `icon`, antes: *Regenerar iconos*) |
| **Salió un icono equivocado** | El automático eligió otra imagen | Añádelo por issue y elige por número, o pon `"icon": "ruta"` y ejecuta *Regenerar iconos* |
| **Dos payloads del mismo repo se ven iguales** | Mismo nombre | El nombre ya se distingue por el `id`; o fija `"name"` a mano |
| **No llegan avisos a Discord** | Falta el secreto, webhook borrado, o no hubo cambio de versión | Haz la **prueba** de Discord. Recuerda: solo avisa de payloads que ya estaban y cambian de versión |
| **El bot ignora mi issue** | No eres el dueño, el título no empieza por `add`, o es un comentario en un issue cerrado | Revisa esas tres condiciones. Reabre el issue para reintentar |
| **Editó el issue y no pasó nada** | Editar no lo dispara | Comenta «reintenta» |
| **No pregunta el icono** | Vino de *Run workflow*, hay varios repos, hay 0–1 candidatos o ya pusiste `icon` | Ver la tabla de [Iconos](#iconos) |
| **Dejó de actualizarse** | GitHub puede pausar los workflows programados si el repo pasa mucho tiempo sin actividad | Actions → reactiva el workflow y lánzalo a mano |
| **El `asset` ya no coincide** | El autor renombró el archivo | El job avisa con los archivos reales: corrige `asset` en `sources.json` |

---

<a id="eliminar"></a>
## 🗑️ Eliminar o cambiar un payload

**Eliminar (o volver a añadirlo desde cero)**

1. `sources.json` → lápiz de editar → **borra el bloque completo** del payload (de `{` a `}`), cuidando las comas: si no era el último, borra también la coma que lo sigue; si era el último, quita la del bloque anterior. Guarda.
2. Espera a que *Update payload catalog* termine en **verde** (si sale en rojo, casi seguro sobra o falta una coma). El payload desaparece de `payloads.json` y su icono de `icons.json`.
3. En la PS5: **Clear Cache**. Si estaba instalado, bórralo también de tus payloads instalados.
4. Para volver a añadirlo, abre un issue **nuevo**. Si reabres el viejo, el bot reutiliza tus comentarios de entonces (incluido el número de icono).

> [!NOTE]
> Mientras siga en `sources.json`, el bot responde «ya estaba en la lista». Y si reinstalas con el **mismo `id`**, conservas favoritos y autoload.

**Cambiar algo sin borrar:** edita el campo en su bloque de `sources.json` (`asset`, `category`, `icon`…). El workflow corre solo. Para el icono, ejecuta además *Regenerar iconos*.

---

## 🛡️ Seguridad y confianza

- 🔑 **El webhook es un secreto:** solo en *Secrets*, nunca en el código ni en capturas.
- 👤 **Solo el dueño** puede añadir payloads (issues y comentarios de otras personas se ignoran).
- 🧐 **Cada repo que añades es un voto de confianza.** El SHA-256 que calcula el script detecta descargas corruptas, **no protege contra un desarrollador malicioso**. Añade solo repos en los que confíes.
- 🔒 Quien pueda **editar los workflows** podría llegar a leer los secretos: limita los colaboradores con permiso de escritura.
- 📝 El texto de los issues llega a los scripts por variables de entorno y archivos, nunca dentro del código del workflow.

---

## 📌 Apuntes de payloads ya probados

> Según los README de cada proyecto. Revísalos antes de activar nada en el autoload.

| Payload | Detalle útil |
|---|---|
| **octet** | La release trae también `octet-probe.elf` → `"exclude": ["probe"]` |
| **nexHEN** | Trae `nexHEN-PS4.elf` y `nexHEN-PS5.elf` → `"asset": "PS5\\.elf$"`. Es un HEN completo: al cargarse **toma el lugar** de etaHEN, PIZZA-HEN u onionHEN; no actives dos a la vez |
| **LiveShell** | Dos archivos (`liveshell.elf` y `liveshell-fast.elf`) → **dos entradas** con `id` y `asset` distintos |
| **LPZ Framegen** | Su README pide **no usar otro desbloqueador de FPS** a la vez (por ejemplo, GTA VI FPS Unlocker), y está pensado para PS5 base, no Pro |

---

## 🧱 Límites conocidos

- Solo funciona con payloads publicados como **archivo de una release de GitHub**.
- Cada entrada descarga **un** archivo por release (para varios, crea varias entradas).
- Icono: máximo **12,288 caracteres** por imagen; la lista de elección muestra hasta **8** candidatos más el avatar.
- Discord: notas de hasta **12,000 caracteres** por payload y **10 recuadros** por mensaje.
- El icono solo se **pregunta** al añadir por issue con un repo; los iconos se generan **una vez por versión**.
- Payload Manager tarda hasta 7 días en refrescar los iconos por sí solo (usa *Clear Cache*).

---

## 🔌 Extra · API de Payload Manager (opcional, no se usa hoy)

Payload Manager (v0.6.5 y posteriores) ofrece una pequeña API HTTP para que otros payloads consulten e instalen sus actualizaciones: `http://<ip-de-la-ps5>:8084/api/v1/` con los endpoints `info`, `status`, `update` y `launch`. Los `POST` exigen la cabecera `X-PLDMGR-Request: 1` y se rechazan peticiones con `Origin` o `Referer` de otro sitio. Solo actualiza copias instaladas desde un catálogo (no las subidas a mano) y se puede desactivar en los ajustes. Detalles en [PAYLOAD_API.md](https://github.com/itsPLK/ps5-payload-manager/blob/v0.6.5/PAYLOAD_API.md).

---

<div align="center">

Hecho con ☕ y automatizado con **GitHub Actions** · Catálogo para [PS5 Payload Manager](https://github.com/itsPLK/ps5-payload-manager)

</div>
