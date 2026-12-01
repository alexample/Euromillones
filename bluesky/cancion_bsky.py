#!/usr/bin/env python3
"""Canción del día: un número 1 en España entre 1980 y 2026, con enlace a YouTube.

Sale de bluesky/numeros1.json (listas de Wikipedia, ver build_n1.py) sin repetir hasta agotar la lista
(las publicadas se guardan en bluesky/canciones_publicadas.json). Busca el vídeo en YouTube y publica
el enlace con su miniatura; si no lo encuentra, enlaza la búsqueda.

  python3 cancion_bsky.py --prueba
Variables: YA=1 publica sin mirar la hora (por defecto, solo entre 20:45 y 21:50 de Madrid).
"""
import argparse, datetime as dt, json, os, re, sys, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from azar_bsky import RND, llamar, facetas, PDS     # noqa: E402

LISTA = os.path.join(AQUI, "numeros1.json")
HECHAS = os.path.join(AQUI, "canciones_publicadas.json")
MADRID = ZoneInfo("Europe/Madrid")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
      "Accept-Language": "es-ES,es;q=0.9"}


def youtube(artista, cancion):
    q = f"{artista} {cancion}"
    busca = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": q})
    try:
        t = urllib.request.urlopen(urllib.request.Request(busca, headers=UA), timeout=30).read().decode("utf-8", "replace")
        m = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})".*?"title":\{"runs":\[\{"text":"(.*?)"\}', t)
        if m: return f"https://www.youtube.com/watch?v={m.group(1)}", m.group(1), json.loads(f'"{m.group(2)}"')
    except Exception as e:
        print("YouTube:", e)
    return busca, None, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true")
    prueba = ap.parse_args().prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    ya = os.environ.get("YA", "").lower() in ("1", "true")
    ahora = dt.datetime.now(MADRID)
    if not prueba and not ya and not (dt.time(20, 45) <= ahora.time() <= dt.time(21, 50)):
        print(f"Son las {ahora:%H:%M} en Madrid: esta ejecución no toca."); return

    todas = json.load(open(LISTA, encoding="utf-8"))
    hechas = json.load(open(HECHAS, encoding="utf-8")) if os.path.exists(HECHAS) else []
    if not prueba and not ya and hechas and hechas[-1].get("dia") == ahora.date().isoformat():
        print("Ya se publicó hoy."); return
    clave = lambda c: f"{c['artista']}|{c['cancion']}"
    usadas = {h["clave"] for h in hechas}
    libres = [c for c in todas if clave(c) not in usadas] or todas
    c = RND.choice(libres)
    url, vid, titulo_yt = youtube(c["artista"], c["cancion"])
    MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
    mes = c.get("mes")
    mismo = [x for x in todas if x["anyo"] == c["anyo"]]
    if mes == 12 and mismo.index(c) < 2: mes = 1        # la 1.ª semana del año a veces lleva fecha de finales de diciembre
    cuando = f"{MESES[mes - 1]} de {c['anyo']}" if mes else str(c["anyo"])
    texto = (f"🎵 Canción del día · Número 1 en España en {cuando}\n\n"
             f"{c['artista']} — «{c['cancion']}»\n\n"
             f"▶️ {'Escúchala en YouTube' if vid else 'Búscala en YouTube'}\n\n#RandomMusic #Número1 #Música #{c['anyo']}")
    print(texto, "\n", url, titulo_yt)
    if prueba: return

    h, k = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not h or not k: raise SystemExit("Faltan BSKY_HANDLE / BSKY_APP_PASSWORD")
    s = llamar("com.atproto.server.createSession", {"identifier": h, "password": k})
    tarjeta = {"uri": url, "title": titulo_yt or f"{c['artista']} — {c['cancion']}",
               "description": f"Número 1 en España en {cuando}"}
    if vid:   # miniatura del vídeo para la tarjeta
        try:
            img = urllib.request.urlopen(urllib.request.Request(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", headers=UA), timeout=30).read()
            req = urllib.request.Request(f"{PDS}/xrpc/com.atproto.repo.uploadBlob", data=img,
                                         headers={"Content-Type": "image/jpeg", "Authorization": f"Bearer {s['accessJwt']}"})
            tarjeta["thumb"] = json.load(urllib.request.urlopen(req, timeout=60))["blob"]
        except Exception as e: print("miniatura:", e)
    ancla = "Escúchala en YouTube" if vid else "Búscala en YouTube"
    f = facetas(texto); i = texto.find(ancla)
    f.append({"index": {"byteStart": len(texto[:i].encode()), "byteEnd": len(texto[:i + len(ancla)].encode())},
              "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}]})
    rec = {"$type": "app.bsky.feed.post", "text": texto, "langs": ["es"], "facets": f,
           "createdAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
           "embed": {"$type": "app.bsky.embed.external", "external": tarjeta}}
    r = llamar("com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": rec}, s["accessJwt"])
    print("→", f"https://bsky.app/profile/{s['handle']}/post/{r['uri'].rsplit('/', 1)[-1]}")
    hechas.append({"dia": ahora.date().isoformat() if not ya else "manual", "clave": clave(c), "url": url})
    json.dump(hechas, open(HECHAS, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
