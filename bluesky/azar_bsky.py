#!/usr/bin/env python3
"""Bot de Bluesky que publica números aleatorios.

Uso:
  python3 azar_bsky.py                 # publica una vez con lo que diga config.json
  python3 azar_bsky.py --tipo primitiva
  python3 azar_bsky.py --prueba        # no publica, solo muestra el texto
  python3 azar_bsky.py --cada 60       # en un servidor propio: publica cada 60 minutos sin parar

Credenciales (variables de entorno, nunca en el código):
  BSKY_HANDLE        p. ej. minombre.bsky.social
  BSKY_APP_PASSWORD  contraseña de aplicación (Ajustes > Privacidad y seguridad > Contraseñas de aplicación)

Sin dependencias: solo la biblioteca estándar de Python 3.8+.
"""
import argparse, datetime, json, os, re, secrets, sys, time, urllib.error, urllib.request
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
PDS = os.environ.get("BSKY_PDS", "https://bsky.social")
RND = secrets.SystemRandom()          # azar criptográfico del sistema operativo


# ------------------------------------------------------------------ generadores
def unicos(n, a, b):
    return sorted(RND.sample(range(a, b + 1), n))

def fmt(ns, ancho=2):
    return " ".join(str(x).zfill(ancho) for x in ns)

ULTIMA = {}

def euromillones(_):
    from resguardo import proximo_sorteo, numero_sorteo, DIAS
    n, e = unicos(5, 1, 50), unicos(2, 1, 12)
    d = proximo_sorteo(datetime.datetime.now(ZoneInfo("Europe/Madrid")))
    ULTIMA["euromillones"] = (n, e, d)
    return (f"🇪🇺 Euromillones · sorteo del {DIAS[d.weekday()]} {d:%d/%m/%Y} (nº {numero_sorteo(d):03d})\n"
            f"{fmt(n)}  ⭐ {fmt(e)}"), ["Euromillones"]

def primitiva(_):
    return f"🎯 La Primitiva\n{fmt(unicos(6, 1, 49))}  R {RND.randint(0, 9)}", ["Primitiva"]

def bonoloto(_):
    return f"🎲 Bonoloto\n{fmt(unicos(6, 1, 49))}  R {RND.randint(0, 9)}", ["Bonoloto"]

def gordo(_):
    return f"🟢 El Gordo de la Primitiva\n{fmt(unicos(5, 1, 54))}  clave {RND.randint(0, 9)}", ["ElGordo"]

def navidad(_):
    return f"🎄 Número para la Lotería de Navidad\n{RND.randint(0, 99999):05d}", ["LoteríaDeNavidad"]

def nino(_):
    return f"👶 Número para el Sorteo del Niño\n{RND.randint(0, 99999):05d}", ["LoteríaDelNiño"]

def quiniela(_):
    col = "".join(RND.choice("1X2") for _ in range(14))
    p15 = RND.choice("012M") + "-" + RND.choice("012M")
    filas = " ".join(col[i:i + 4] for i in range(0, 14, 4))
    return f"⚽ Columna de Quiniela\n{filas}  P15 {p15}", ["Quiniela"]

def dado(_):
    caras = "⚀⚁⚂⚃⚄⚅"; n = RND.randint(1, 6)
    return f"Dado: {caras[n - 1]} {n}", ["dado"]

def moneda(_):
    return "Moneda: " + RND.choice(["🪙 CARA", "🪙 CRUZ"]), ["moneda"]

def rango(c):
    a, b, n = int(c.get("min", 1)), int(c.get("max", 100)), int(c.get("cantidad", 1))
    ns = unicos(n, a, b) if c.get("sin_repetir", True) else [RND.randint(a, b) for _ in range(n)]
    return f"🔢 {n} número{'s' if n > 1 else ''} entre {a} y {b}\n{fmt(ns, len(str(b)))}", ["azar"]

TIPOS = {f.__name__: f for f in (euromillones, primitiva, bonoloto, gordo, navidad, nino, quiniela, dado, moneda, rango)}


# ------------------------------------------------------------------ Bluesky (AT Protocol)
def llamar(metodo, cuerpo, token=None):
    req = urllib.request.Request(f"{PDS}/xrpc/{metodo}", data=json.dumps(cuerpo).encode(),
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Bluesky respondió {e.code} en {metodo}: {e.read().decode(errors='replace')[:300]}")

def facetas(texto):
    """Hace clicables los #hashtags y los enlaces (Bluesky exige posiciones en bytes UTF-8)."""
    out, b = [], texto.encode()
    for m in re.finditer(r"https?://\S+", texto):
        out.append({"index": {"byteStart": len(texto[:m.start()].encode()), "byteEnd": len(texto[:m.end()].encode())},
                    "features": [{"$type": "app.bsky.richtext.facet#link", "uri": m.group(0)}]})
    for m in re.finditer(r"(?<![\w/=&?#])#(\w+)", texto):
        ini = len(texto[:m.start()].encode()); fin = len(texto[:m.end()].encode())
        out.append({"index": {"byteStart": ini, "byteEnd": fin},
                    "features": [{"$type": "app.bsky.richtext.facet#tag", "tag": m.group(1)}]})
    return out

def publicar(texto, idioma="es", enlaces=None, tarjeta=None, imagen=None, alt=""):
    """enlaces: {texto del ancla: url} para enlazar palabras; tarjeta: {uri, title, description} (vista previa)."""
    handle, clave = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not handle or not clave:
        falta = [n for n, v in (("BSKY_HANDLE", handle), ("BSKY_APP_PASSWORD", clave)) if not v]
        print(f"::warning::Falta {' y '.join(falta)}: no se publica nada.")
        sys.exit(0)
    s = llamar("com.atproto.server.createSession", {"identifier": handle, "password": clave})
    post = {"$type": "app.bsky.feed.post", "text": texto, "langs": [idioma],
            "createdAt": datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")}
    f = facetas(texto)
    for ancla, url in (enlaces or {}).items():
        i = texto.find(ancla)
        if i >= 0:
            f.append({"index": {"byteStart": len(texto[:i].encode()), "byteEnd": len(texto[:i + len(ancla)].encode())},
                      "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}]})
    if f: post["facets"] = f
    if tarjeta: post["embed"] = {"$type": "app.bsky.embed.external", "external": tarjeta}
    if imagen:
        from PIL import Image
        import io
        w, h = Image.open(io.BytesIO(imagen)).size
        req = urllib.request.Request(f"{PDS}/xrpc/com.atproto.repo.uploadBlob", data=imagen,
                                     headers={"Content-Type": "image/jpeg", "Authorization": f"Bearer {s['accessJwt']}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            blob = json.load(r)["blob"]
        post["embed"] = {"$type": "app.bsky.embed.images", "images": [{"alt": alt, "image": blob, "aspectRatio": {"width": w, "height": h}}]}
    r = llamar("com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": post}, s["accessJwt"])
    rkey = r["uri"].rsplit("/", 1)[-1]
    return f"https://bsky.app/profile/{s['handle']}/post/{rkey}"


# ------------------------------------------------------------------ montaje del mensaje
def componer(cfg, tipo=None):
    tipo = tipo or cfg.get("tipo", "euromillones")
    if tipo == "rotar":                          # cada publicación, uno distinto de la lista
        lista = cfg.get("rotacion") or list(TIPOS)
        tipo = lista[int(time.time() // 3600) % len(lista)] if cfg.get("rotar_en_orden") else RND.choice(lista)
    if tipo not in TIPOS:
        raise SystemExit(f"Tipo desconocido «{tipo}». Disponibles: {', '.join(TIPOS)}, rotar")
    cuerpo, tags = TIPOS[tipo](cfg.get("rango", {}))
    ahora = datetime.datetime.now(ZoneInfo(cfg.get("zona", "Europe/Madrid")))
    partes = [cfg.get("cabecera", "").strip(), cuerpo]
    if cfg.get("con_fecha", True): partes.append(ahora.strftime("%d/%m/%Y %H:%M"))
    if cfg.get("pie"): partes.append(cfg["pie"].strip())
    etiquetas = cfg.get("hashtags", True)
    if etiquetas:
        extra = etiquetas if isinstance(etiquetas, list) else []
        partes.append(" ".join("#" + t for t in dict.fromkeys(["RandomLottery"] + tags + extra)))
    texto = "\n\n".join(p for p in partes if p)
    if len(texto) > 300: texto = texto[:297] + "…"    # límite de Bluesky
    return texto


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tipo", help=f"{', '.join(TIPOS)} o rotar")
    ap.add_argument("--config", default=os.path.join(AQUI, "config.json"))
    ap.add_argument("--prueba", action="store_true", help="no publica, solo muestra")
    ap.add_argument("--cada", type=float, default=0, help="minutos entre publicaciones (modo servidor)")
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding="utf-8")) if os.path.exists(a.config) else {}
    tipo = a.tipo or os.environ.get("TIPO") or None
    prueba = a.prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true", "si", "sí")
    ventana = os.environ.get("VENTANA")          # p. ej. "18:45-19:50": solo publica en esa franja (hora de Madrid)
    if ventana:
        ahora = datetime.datetime.now(ZoneInfo("Europe/Madrid")).strftime("%H:%M")
        a0, a1 = ventana.split("-")
        if not (a0 <= ahora <= a1):
            print(f"Son las {ahora} en Madrid: esta ejecución no toca."); return
    while True:
        texto = componer(cfg, tipo)
        print(texto, "\n" + "-" * 40, flush=True)
        img = alt = None
        if "euromillones" in ULTIMA and cfg.get("resguardo", True):
            from resguardo import resguardo
            n, e, dia = ULTIMA.pop("euromillones")
            millon = "".join(RND.choice("BCDFGHJKLMNPRSTVWXYZ") for _ in range(3)) + f"{RND.randint(0, 99999):05d}"
            img = resguardo([(n, e)], dia, millon)
            alt = f"Resguardo de Euromillones FALSO y simulado con la combinación {fmt(n)} y estrellas {fmt(e)}. No tiene ningún valor."
            if prueba: open("/tmp/resguardo_post.jpg", "wb").write(img)
        if not prueba:
            url = publicar(texto, cfg.get("idioma", "es"), imagen=img, alt=alt or "")
            print("Publicado:", url, flush=True)
            if img:                                    # se guarda para compararla con el resultado del sorteo
                from apuestas import guardar
                guardar({"juego": "euromillones", "sorteo": dia.isoformat(), "n": n, "e": e, "post": url.rsplit("/", 1)[-1]})
        if a.cada <= 0: break
        time.sleep(a.cada * 60)

if __name__ == "__main__":
    main()
