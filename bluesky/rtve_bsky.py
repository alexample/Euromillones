#!/usr/bin/env python3
"""Un vídeo al azar del Archivo de RTVE Play cada día (series, documentales y programas antiguos).

Elige un programa al azar de bluesky/rtve_archivo.json (lo crea build_rtve.py), un capítulo al azar con la API
pública de RTVE, comprueba que sigue disponible y lo publica con su miniatura. No repite vídeo
(bluesky/rtve_publicados.json).

  python3 rtve_bsky.py --prueba
Variables: YA=1 publica sin mirar la hora (por defecto, solo entre 15:45 y 16:50 de Madrid).
"""
import argparse, datetime as dt, html, json, os, re, sys, urllib.request
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from azar_bsky import RND, llamar, facetas, PDS     # noqa: E402

CAT = os.path.join(AQUI, "rtve_archivo.json")
HECHOS = os.path.join(AQUI, "rtve_publicados.json")
MADRID = ZoneInfo("Europe/Madrid")
API = "https://www.rtve.es/api"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36", "Accept-Language": "es-ES"}


def get_json(u):
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=40).read().decode("utf-8", "replace"))


def limpio(t, n=220):
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t or ""))).strip()
    return t if len(t) <= n else t[:n - 1].rsplit(" ", 1)[0] + "…"


def fecha(v):
    for k in ("dateOfEmission", "fechaEmision", "publicationDate", "dateOfPublication"):
        x = v.get(k)
        if x:
            m = re.search(r"(\d{2})-(\d{2})-(\d{4})", x) or re.search(r"(\d{4})-(\d{2})-(\d{2})", x)
            if m:
                a = m.groups()
                return f"{a[0]}/{a[1]}/{a[2]}" if len(a[0]) == 2 else f"{a[2]}/{a[1]}/{a[0]}"
    m = re.search(r"/(\d{2})-(\d{2})-(\d{4})/", v.get("htmlUrl", ""))       # muchos capítulos del archivo se llaman por su fecha
    return "/".join(m.groups()) if m else None


def elegir(cat, usados):
    for _ in range(25):
        p = RND.choice(cat)
        pag = RND.randint(1, max(1, p["total"]))
        try:
            v = (get_json(f"{API}/programas/{p['id']}/videos.json?size=1&page={pag}").get("page", {}).get("items") or [None])[0]
        except Exception as e:
            print("API:", e); continue
        if not v or v.get("htmlUrl") in usados: continue
        exp = v.get("expirationDate")
        if exp and re.search(r"\d{4}", exp):
            try:
                if dt.datetime.strptime(exp[:10], "%d-%m-%Y").date() < dt.date.today(): continue
            except Exception: pass
        return p, v
    raise SystemExit("No encuentro un vídeo disponible")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true")
    prueba = ap.parse_args().prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    ya = os.environ.get("YA", "").lower() in ("1", "true")
    ahora = dt.datetime.now(MADRID)
    if not prueba and not ya and not (dt.time(15, 45) <= ahora.time() <= dt.time(16, 50)):
        print(f"Son las {ahora:%H:%M} en Madrid: esta ejecución no toca."); return
    hechos = json.load(open(HECHOS, encoding="utf-8")) if os.path.exists(HECHOS) else []
    if not prueba and not ya and hechos and hechos[-1].get("dia") == ahora.date().isoformat():
        print("Ya se publicó hoy."); return

    cat = json.load(open(CAT, encoding="utf-8"))
    p, v = elegir(cat, {h["url"] for h in hechos})
    url = v.get("htmlUrl")
    titulo = limpio(v.get("title") or v.get("longTitle"), 120)
    desc = limpio(v.get("shortDescription") or v.get("description"), 160)
    f = fecha(v)
    mins = round((v.get("duration") or 0) / 60000)
    cab = f"📼 Del Archivo de RTVE · {p['nombre']}"
    # Sin título si solo repite el programa o la fecha (muchos capítulos del archivo se titulan así)
    resto = re.sub(r"[\d/.\-\s]+", " ", titulo.lower().replace(p["nombre"].lower(), "")).strip(" -–·")
    linea = titulo if resto else ""
    datos = " · ".join(x for x in [f"emitido el {f}" if f else "", f"{mins} min" if mins else ""] if x)
    texto = "\n\n".join(x for x in [cab, linea, desc, datos, "▶️ Verlo en RTVE Play", "#RandomVideo #ArchivoRTVE #TVE"] if x)
    while len(texto) > 295 and desc:
        desc = limpio(desc, len(desc) - 30); texto = "\n\n".join(x for x in [cab, linea, desc, datos, "▶️ Verlo en RTVE Play", "#RandomVideo #ArchivoRTVE #TVE"] if x)
    print(texto, "\n", url)
    if prueba: return

    h, k = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not h or not k: raise SystemExit("Faltan BSKY_HANDLE / BSKY_APP_PASSWORD")
    s = llamar("com.atproto.server.createSession", {"identifier": h, "password": k})
    tarjeta = {"uri": url, "title": f"{p['nombre']} — {titulo}"[:200], "description": desc or "Archivo de RTVE Play"}
    img = v.get("imageSEO") or v.get("thumbnail") or v.get("image") or ""
    if isinstance(img, dict): img = img.get("url", "")
    if img:
        try:
            datos_img = urllib.request.urlopen(urllib.request.Request(img, headers=H), timeout=30).read()
            if len(datos_img) < 950_000:
                req = urllib.request.Request(f"{PDS}/xrpc/com.atproto.repo.uploadBlob", data=datos_img,
                                             headers={"Content-Type": "image/jpeg", "Authorization": f"Bearer {s['accessJwt']}"})
                tarjeta["thumb"] = json.load(urllib.request.urlopen(req, timeout=60))["blob"]
        except Exception as e: print("miniatura:", e)
    ancla = "Verlo en RTVE Play"; fa = facetas(texto); i = texto.find(ancla)
    fa.append({"index": {"byteStart": len(texto[:i].encode()), "byteEnd": len(texto[:i + len(ancla)].encode())},
               "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}]})
    rec = {"$type": "app.bsky.feed.post", "text": texto, "langs": ["es"], "facets": fa,
           "createdAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
           "embed": {"$type": "app.bsky.embed.external", "external": tarjeta}}
    r = llamar("com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": rec}, s["accessJwt"])
    print("→", f"https://bsky.app/profile/{s['handle']}/post/{r['uri'].rsplit('/', 1)[-1]}")
    hechos.append({"dia": "manual" if ya else ahora.date().isoformat(), "url": url})
    json.dump(hechos, open(HECHOS, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
