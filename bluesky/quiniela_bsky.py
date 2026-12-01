#!/usr/bin/env python3
"""Todos los días a las 17:00, una quiniela al azar para la próxima jornada, en el boleto de 1984 de la app.

Lee la próxima jornada de data/jornada.json (la mantiene al día el flujo «Datos quinielas»), rellena dos
columnas al azar (el mínimo de un boleto) y el pleno al 15, dibuja el boleto con la plantilla de la app
(bluesky/boleto/Render.kt, el mismo Boleto80.kt) y lo publica.

  python3 quiniela_bsky.py --prueba    # genera /tmp/quiniela.jpg sin publicar
Variables: RENDER = orden para dibujar (p. ej. "java -cp r:kotlin-stdlib.jar RenderKt"), YA=1 para no mirar la hora.
"""
import argparse, datetime as dt, io, json, os, shlex, subprocess, sys, tempfile, urllib.request
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.join(AQUI, "..")
sys.path.insert(0, AQUI)
from azar_bsky import RND, llamar, facetas, PDS     # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")
DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()


def proxima():
    d = json.load(open(os.path.join(RAIZ, "data", "jornada.json"), encoding="utf-8"))
    ahora = dt.datetime.now(MADRID).strftime("%Y-%m-%d %H:%M")
    for p in sorted(d["proximas"], key=lambda x: x["f"]):
        ps = p["partidos"]
        if len(ps) < 15 or any(x.get("marcador") for x in ps): continue
        inicio = min((x.get("fecha") or "")[:16] for x in ps) or p["f"]
        if inicio > ahora: return p
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true")
    prueba = ap.parse_args().prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    ya = os.environ.get("YA", "").lower() in ("1", "true")
    ahora = dt.datetime.now(MADRID)
    if not prueba and not ya and not (dt.time(16, 45) <= ahora.time() <= dt.time(17, 50)):
        print(f"Son las {ahora:%H:%M} en Madrid: esta ejecución no toca."); return

    p = proxima()
    if not p:
        print("La próxima jornada aún no está publicada: hoy no hay quiniela."); return
    ps = p["partidos"]
    cols = ["".join(RND.choice("1X2") for _ in range(14)) for _ in range(2)]
    p15 = f"{RND.choice('012M')}-{RND.choice('012M')}"
    numero = RND.randint(1000, 99999)

    # Boleto con la plantilla de la app
    with tempfile.TemporaryDirectory() as tmp:
        ent, png = os.path.join(tmp, "in.txt"), os.path.join(tmp, "boleto.png")
        with open(ent, "w", encoding="utf-8") as fh:
            fh.write(f"{p.get('j') or ''}|{p['f']}|{numero}\n")
            for x in ps[:15]: fh.write(f"{x['local']}|{x['visitante']}\n")
            for c in cols: fh.write(c + "\n")
        orden = shlex.split(os.environ.get("RENDER", "java -cp /tmp/kt/r:/opt/gradle-8.14.3/lib/kotlin-stdlib-2.0.21.jar RenderKt"))
        subprocess.run(orden + [ent, png, os.path.join(RAIZ, "quinielas", "src", "main", "res", "font")],
                       check=True, env={**os.environ, "JAVA_TOOL_OPTIONS": "-Djava.awt.headless=true"})
        from PIL import Image
        im = Image.open(png).convert("RGB")
        out = io.BytesIO(); im.save(out, "JPEG", quality=87, optimize=True); jpg = out.getvalue(); tam = im.size

    f = dt.date.fromisoformat(p["f"])
    filas = lambda c: " ".join(c[i:i + 4] for i in range(0, 14, 4))
    texto = (f"🎫 Quiniela al azar · Jornada {p.get('j')} (nº {p.get('n')}, {DIAS[f.weekday()]} {f:%d/%m})\n"
             f"Dos columnas a lápiz, sin estudiar nada: puro azar.\n\n"
             f"1.ª  {filas(cols[0])}\n2.ª  {filas(cols[1])}\n"
             f"Pleno al 15 ({ps[14]['local']}-{ps[14]['visitante']}): {p15}\n\n#RandomLottery #Quiniela #LaLiga")
    print(texto, len(texto))
    alt = (f"Boleto de quiniela de estilo 1984, jornada {p.get('j')}, con dos columnas marcadas a lápiz. "
           + " ".join(f"{i + 1}. {x['local']}-{x['visitante']}: {cols[0][i]} y {cols[1][i]}." for i, x in enumerate(ps[:14])))[:1900]
    if prueba:
        open("/tmp/quiniela.jpg", "wb").write(jpg); print("→ /tmp/quiniela.jpg"); return

    h, c = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not h or not c: raise SystemExit("Faltan BSKY_HANDLE / BSKY_APP_PASSWORD")
    s = llamar("com.atproto.server.createSession", {"identifier": h, "password": c})
    req = urllib.request.Request(f"{PDS}/xrpc/com.atproto.repo.uploadBlob", data=jpg,
                                 headers={"Content-Type": "image/jpeg", "Authorization": f"Bearer {s['accessJwt']}"})
    blob = json.load(urllib.request.urlopen(req, timeout=60))["blob"]
    rec = {"$type": "app.bsky.feed.post", "text": texto, "langs": ["es"],
           "createdAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
           "embed": {"$type": "app.bsky.embed.images",
                     "images": [{"alt": alt, "image": blob, "aspectRatio": {"width": tam[0], "height": tam[1]}}]}}
    fa = facetas(texto)
    if fa: rec["facets"] = fa
    r = llamar("com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": rec}, s["accessJwt"])
    print("→", f"https://bsky.app/profile/{s['handle']}/post/{r['uri'].rsplit('/', 1)[-1]}")
    from apuestas import guardar                       # para compararla con el resultado de la jornada
    guardar({"juego": "quiniela", "fecha": p["f"], "n": p.get("n"), "j": p.get("j"), "cols": cols, "p15": p15,
             "post": r["uri"].rsplit("/", 1)[-1]})


if __name__ == "__main__":
    main()
