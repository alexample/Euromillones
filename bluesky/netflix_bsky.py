#!/usr/bin/env python3
"""Serie al azar de Netflix con su sinopsis (de la Wikipedia en español) y enlace a Netflix. #RandomNetflix

Lista: bluesky/netflix.json (build_netflix.py, desde Wikidata). No repite (bluesky/netflix_publicadas.json).
  python3 netflix_bsky.py --prueba
"""
import argparse, datetime as dt, json, os, re, sys, urllib.parse, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from azar_bsky import RND, llamar, facetas, PDS     # noqa: E402

LISTA = os.path.join(AQUI, "netflix.json")
HECHAS = os.path.join(AQUI, "netflix_publicadas.json")
H = {"User-Agent": "RandomLotteryBot/1.0 (https://github.com/alexample/Euromillones)"}


def resumen(wiki_url):
    titulo = urllib.parse.unquote(wiki_url.rsplit("/wiki/", 1)[-1])
    u = "https://es.wikipedia.org/api/rest_v1/page/summary/" + urllib.parse.quote(titulo, safe="")
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=30))


def ficha_netflix(nid):
    """Datos de la vista previa de la ficha de Netflix (título, sinopsis oficial e imagen), como los ve Bluesky."""
    import html as h
    req = urllib.request.Request(f"https://www.netflix.com/title/{nid}", headers={"User-Agent": "Bluesky Cardyb/1.1", "Accept-Language": "es-ES,es;q=0.9"})
    try: t = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
    except Exception as e: print("netflix:", nid, e); return {}
    og = dict(re.findall(r'<meta[^>]+property="og:(image|title|description)"[^>]+content="([^"]+)"', t))
    return {k: h.unescape(v) for k, v in og.items()} if og.get("image") else {}


def recorta(t, n):
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true")
    prueba = ap.parse_args().prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    todas = [s for s in json.load(open(LISTA, encoding="utf-8")) if s.get("netflix")]
    hechas = json.load(open(HECHAS, encoding="utf-8")) if os.path.exists(HECHAS) else []
    usadas = {h["q"] for h in hechas}
    libres = [s for s in todas if s["q"] not in usadas] or todas
    nf = {}
    for intento in range(20):
        s = RND.choice(libres)
        try: a = resumen(s["wiki"])
        except Exception as e: print("wiki:", e); continue
        if a.get("type") != "standard" or len(a.get("extract") or "") < 100: continue
        nf = ficha_netflix(s["netflix"])
        if nf or intento >= 15: break                   # mejor una que siga en Netflix (con su imagen)
    else:
        raise SystemExit("No encuentro una serie con sinopsis")
    sinopsis = nf.get("description") or a["extract"]
    nombre = re.sub(r"\s*\((?:serie|miniserie|serie de televisión|serie web|telenovela|programa)[^)]*\)$", "", s["titulo"])
    url = f"https://www.netflix.com/es/title/{s['netflix']}"
    cab = f"🎬 Serie al azar de Netflix\n\n{nombre}" + (f" ({s['anyo']})" if s.get("anyo") else "")
    pie = "\n\n▶️ Buscarla en Netflix\n\n#RandomNetflix #Netflix #Series"
    texto = cab + "\n\n" + recorta(sinopsis.replace("\n", " "), 296 - len(cab) - len(pie)) + pie
    print(texto, "\n", url)
    if prueba: return

    h, k = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not h or not k: raise SystemExit("Faltan BSKY_HANDLE / BSKY_APP_PASSWORD")
    ses = llamar("com.atproto.server.createSession", {"identifier": h, "password": k})
    tarjeta = {"uri": url, "title": f"{nombre} | Netflix", "description": recorta(sinopsis, 200)}
    th = nf.get("image") or (a.get("thumbnail") or {}).get("source")
    if th:
        try:
            img = urllib.request.urlopen(urllib.request.Request(th, headers=H), timeout=30).read()
            if len(img) >= 950_000:                       # Bluesky admite ~1 MB: se reduce
                from PIL import Image
                import io
                im = Image.open(io.BytesIO(img)).convert("RGB"); im.thumbnail((1200, 1200))
                b = io.BytesIO(); im.save(b, "JPEG", quality=85); img = b.getvalue()
            if len(img) < 950_000:
                req = urllib.request.Request(f"{PDS}/xrpc/com.atproto.repo.uploadBlob", data=img, headers={
                    "Content-Type": "image/png" if img[:4] == b"\x89PNG" else "image/webp" if img[8:12] == b"WEBP" else "image/jpeg", "Authorization": f"Bearer {ses['accessJwt']}"})
                tarjeta["thumb"] = json.load(urllib.request.urlopen(req, timeout=60))["blob"]
        except Exception as e: print("miniatura:", e)
    ancla = "Buscarla en Netflix"; fa = facetas(texto); i = texto.find(ancla)
    fa.append({"index": {"byteStart": len(texto[:i].encode()), "byteEnd": len(texto[:i + len(ancla)].encode())},
               "features": [{"$type": "app.bsky.richtext.facet#link", "uri": url}]})
    rec = {"$type": "app.bsky.feed.post", "text": texto, "langs": ["es"], "facets": fa,
           "createdAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
           "embed": {"$type": "app.bsky.embed.external", "external": tarjeta}}
    r = llamar("com.atproto.repo.createRecord", {"repo": ses["did"], "collection": "app.bsky.feed.post", "record": rec}, ses["accessJwt"])
    print("→", f"https://bsky.app/profile/{ses['handle']}/post/{r['uri'].rsplit('/', 1)[-1]}")
    hechas.append({"q": s["q"], "titulo": nombre, "dia": dt.date.today().isoformat()})
    json.dump(hechas, open(HECHAS, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
