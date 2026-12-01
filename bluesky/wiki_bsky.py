#!/usr/bin/env python3
"""Artículo al azar de la Wikipedia en español, cada día a las 14:00.

Usa la API pública de Wikipedia (page/random/summary). Descarta desambiguaciones y esbozos sin apenas texto,
y prefiere los que tienen imagen. Publica el resumen con la tarjeta del artículo (miniatura incluida).

  python3 wiki_bsky.py --prueba
Variables: YA=1 publica sin mirar la hora (por defecto, solo entre 13:45 y 14:50 de Madrid).
"""
import argparse, datetime as dt, json, os, sys, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from azar_bsky import llamar, facetas, PDS     # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")
H = {"User-Agent": "RandomLotteryBot/1.0 (https://github.com/alexample/Euromillones)"}


def get(u, crudo=False):
    d = urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=30).read()
    return d if crudo else json.loads(d)


def elegir():
    mejor = None
    for i in range(15):
        a = get("https://es.wikipedia.org/api/rest_v1/page/random/summary")
        if a.get("type") != "standard": continue                       # fuera desambiguaciones
        ext = (a.get("extract") or "").strip()
        if len(ext) < 120: continue                                      # fuera esbozos de una línea
        if a.get("thumbnail"): return a
        mejor = mejor or a
        if i >= 8 and mejor: return mejor
    return mejor


def recorta(t, n):
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true")
    prueba = ap.parse_args().prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    ya = os.environ.get("YA", "").lower() in ("1", "true")
    ahora = dt.datetime.now(MADRID)
    if not prueba and not ya and not (dt.time(13, 45) <= ahora.time() <= dt.time(14, 50)):
        print(f"Son las {ahora:%H:%M} en Madrid: esta ejecución no toca."); return

    a = elegir()
    if not a: raise SystemExit("Wikipedia no ha devuelto ningún artículo útil")
    titulo = a["title"]; url = a["content_urls"]["desktop"]["page"]
    cab = f"📚 Artículo al azar de la Wikipedia\n\n{titulo}"
    pie = "\n\n📖 Leer en Wikipedia\n\n#RandomWiki #Wikipedia"
    texto = cab + "\n\n" + recorta(a["extract"].replace("\n", " "), 296 - len(cab) - len(pie)) + pie
    print(texto, "\n", url)
    if prueba: return

    h, k = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not h or not k: raise SystemExit("Faltan BSKY_HANDLE / BSKY_APP_PASSWORD")
    s = llamar("com.atproto.server.createSession", {"identifier": h, "password": k})
    tarjeta = {"uri": url, "title": titulo, "description": recorta(a.get("description") or a["extract"], 200)}
    th = (a.get("thumbnail") or {}).get("source")
    if th:
        try:
            img = get(th, crudo=True)
            if len(img) < 950_000:
                tipo = "image/png" if th.lower().endswith(".png") else "image/jpeg"
                req = urllib.request.Request(f"{PDS}/xrpc/com.atproto.repo.uploadBlob", data=img,
                                             headers={"Content-Type": tipo, "Authorization": f"Bearer {s['accessJwt']}"})
                tarjeta["thumb"] = json.load(urllib.request.urlopen(req, timeout=60))["blob"]
        except Exception as e: print("miniatura:", e)
    ancla = "Leer en Wikipedia"; fa = facetas(texto); i = texto.find(ancla)
    fa.append({"index": {"byteStart": len(texto[:i].encode()), "byteEnd": len(texto[:i + len(ancla)].encode())},
               "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}]})
    rec = {"$type": "app.bsky.feed.post", "text": texto, "langs": ["es"], "facets": fa,
           "createdAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
           "embed": {"$type": "app.bsky.embed.external", "external": tarjeta}}
    r = llamar("com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": rec}, s["accessJwt"])
    print("→", f"https://bsky.app/profile/{s['handle']}/post/{r['uri'].rsplit('/', 1)[-1]}")


if __name__ == "__main__":
    main()
