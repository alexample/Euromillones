#!/usr/bin/env python3
"""Publica en Bluesky la última matrícula asignada por la DGT (fuente: matricula-smv.com, microdatos de la DGT).

Se lanza sobre las 18:00 (hora de Madrid), cuando no hay sorteo virtual en marcha.
Guarda el último dato en bluesky/matricula.json para contar cuánto ha avanzado la serie.

  python3 matricula_bsky.py            # publica (solo entre 17:45 y 20:00, una vez al día)
  python3 matricula_bsky.py --prueba   # muestra el texto y guarda la imagen en /tmp/matricula.png
  python3 matricula_bsky.py --ya       # publica ya, sin mirar la hora
"""
import argparse, datetime as dt, html, io, json, os, re, sys, urllib.request
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from azar_bsky import llamar, facetas, PDS     # noqa: E402

URL = "https://www.matricula-smv.com/ultima-matricula-asignada"
ESTADO = os.path.join(AQUI, "matricula.json")
MADRID = ZoneInfo("Europe/Madrid")
LETRAS = "BCDFGHJKLMNPRSTVWXYZ"          # 20 consonantes (sin vocales, Ñ ni Q)


def leer_web():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
                                               "Accept-Language": "es-ES,es;q=0.9"})
    t = urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
    def span(i):
        m = re.search(rf'id="{i}"[^>]*>\s*([^<]+?)\s*<', t)
        return html.unescape(m.group(1)).strip() if m else None
    placa = span("mmmat") or span("tmmat")
    fecha = span("tfmat")
    if not placa:
        m = re.search(r"\b(\d{4})\s?([B-DF-HJ-NP-TV-Z]{3})\b", t)
        placa = f"{m.group(1)} {m.group(2)}" if m else None
    if not placa: raise SystemExit("No encuentro la matrícula en la página")
    txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", "", t, flags=re.S))))
    coche = re.search(r"Vehículo de referencia del fichero:\s*(.+?)\s+Provincia", txt)
    prov = re.search(r"Provincia del registro de referencia:\s*(.+?)\s+Consultar", txt)
    return {"placa": placa.replace(" ", " "), "fecha": fecha,
            "coche": coche.group(1).strip() if coche else None, "provincia": prov.group(1).strip() if prov else None}


def indice(placa):
    n, l = placa.split()
    k = 0
    for c in l: k = k * 20 + LETRAS.index(c)
    return k * 10_000 + int(n)


def ddmmaaaa(s):
    try: return dt.datetime.strptime(s, "%d/%m/%Y").date()
    except Exception: return None


def imagen(placa, fecha):
    """Matrícula española: fondo blanco, banda azul de la UE con la E, letras negras."""
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1040, 230
    im = Image.new("RGB", (W + 60, H + 110), (238, 241, 245))
    d = ImageDraw.Draw(im)
    x0, y0 = 30, 30
    d.rounded_rectangle((x0 - 4, y0 - 4, x0 + W + 4, y0 + H + 4), 22, fill=(30, 30, 30))
    d.rounded_rectangle((x0, y0, x0 + W, y0 + H), 18, fill=(252, 252, 250))
    d.rounded_rectangle((x0, y0, x0 + 120, y0 + H), 18, fill=(0, 51, 153))
    d.rectangle((x0 + 100, y0, x0 + 120, y0 + H), fill=(0, 51, 153))
    import math
    cx, cy, r = x0 + 60, y0 + 70, 38
    for k in range(12):                                   # las 12 estrellas
        a = k * math.pi / 6
        sx, sy = cx + r * math.cos(a), cy + r * math.sin(a)
        pts = [(sx + 7 * math.cos(-math.pi / 2 + j * math.pi / 5) * (1 if j % 2 == 0 else 0.45),
                sy + 7 * math.sin(-math.pi / 2 + j * math.pi / 5) * (1 if j % 2 == 0 else 0.45)) for j in range(10)]
        d.polygon(pts, fill=(255, 204, 0))
    fb = os.path.join(AQUI, "fuentes", "DejaVuSerif-Bold.ttf")
    ft = os.path.join(AQUI, "fuentes", "FjallaOne.ttf")
    f = ImageFont.truetype(ft, 64)
    l, t, rr, b = d.textbbox((0, 0), "E", font=f); d.text((cx - (l + rr) / 2, y0 + 180 - (t + b) / 2), "E", font=f, fill="white")
    f = ImageFont.truetype(ft, 190)
    l, t, rr, b = d.textbbox((0, 0), placa, font=f)
    d.text((x0 + 120 + (W - 120) / 2 - (l + rr) / 2, y0 + H / 2 - (t + b) / 2), placa, font=f, fill=(15, 15, 15))
    pie = f"Última serie publicada por la DGT · {fecha}"
    f = ImageFont.truetype(ft, 40)
    l, t, rr, b = d.textbbox((0, 0), pie, font=f)
    d.text(((W + 60) / 2 - (l + rr) / 2, y0 + H + 22), pie, font=f, fill=(70, 70, 80))
    out = io.BytesIO(); im.save(out, "PNG", optimize=True)
    return out.getvalue(), im.size


def publicar(texto, img, tam, alt):
    h, c = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
    if not h or not c: raise SystemExit("Faltan BSKY_HANDLE / BSKY_APP_PASSWORD")
    s = llamar("com.atproto.server.createSession", {"identifier": h, "password": c})
    req = urllib.request.Request(f"{PDS}/xrpc/com.atproto.repo.uploadBlob", data=img,
                                 headers={"Content-Type": "image/png", "Authorization": f"Bearer {s['accessJwt']}"})
    blob = json.load(urllib.request.urlopen(req, timeout=60))["blob"]
    rec = {"$type": "app.bsky.feed.post", "text": texto, "langs": ["es"],
           "createdAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
           "embed": {"$type": "app.bsky.embed.images", "images": [{"alt": alt, "image": blob,
                                                                    "aspectRatio": {"width": tam[0], "height": tam[1]}}]}}
    f = facetas(texto)
    if f: rec["facets"] = f
    r = llamar("com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": rec}, s["accessJwt"])
    return f"https://bsky.app/profile/{s['handle']}/post/{r['uri'].rsplit('/', 1)[-1]}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true"); ap.add_argument("--ya", action="store_true")
    a = ap.parse_args()
    prueba = a.prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    ya = a.ya or os.environ.get("YA", "").lower() in ("1", "true")
    ahora = dt.datetime.now(MADRID)
    previo = json.load(open(ESTADO, encoding="utf-8")) if os.path.exists(ESTADO) else {}

    if not prueba and not ya:
        if not (dt.time(17, 45) <= ahora.time() <= dt.time(20, 0)):
            print(f"Son las {ahora:%H:%M} en Madrid: esta ejecución no toca."); return
        if previo.get("publicado") == ahora.date().isoformat():
            print("Ya se publicó hoy."); return

    d = leer_web()
    placa, fecha = d["placa"], d["fecha"] or ahora.strftime("%d/%m/%Y")
    lineas = [f"🚗 Última matrícula asignada en España: {placa}", f"Serie oficial de la DGT: {placa.split()[1]} · datos del {fecha}"]
    if previo.get("placa") and previo["placa"] != placa:
        avance = indice(placa) - indice(previo["placa"])
        f0, f1 = ddmmaaaa(previo.get("fecha") or ""), ddmmaaaa(fecha)
        dias = (f1 - f0).days if f0 and f1 else 0
        extra = f" en {dias} día{'s' if dias != 1 else ''} (≈{avance // dias:,} al día)".replace(",", ".") if dias > 0 else ""
        lineas.append(f"📈 Desde la anterior ({previo['placa']}): +{avance:,} matrículas{extra}.".replace(",", "."))
    elif previo.get("placa") == placa:
        lineas.append("La DGT no ha publicado fichero nuevo desde el último aviso.")
    if d.get("coche") or d.get("provincia"):
        lineas.append(f"Referencia del fichero: {d.get('coche') or '¿?'}{', ' + d['provincia'] if d.get('provincia') else ''}.")
    lineas.append("Las letras son el dato oficial; los números, orientativos.\n#matrículas #DGT")
    texto = "\n\n".join(lineas[:2]) + "\n" + "\n".join(lineas[2:])
    if len(texto) > 295: texto = texto.replace("Las letras son el dato oficial; los números, orientativos.\n", "")
    img, tam = imagen(placa, fecha)
    print(texto)
    if prueba:
        open("/tmp/matricula.png", "wb").write(img); return
    print("→", publicar(texto, img, tam, f"Matrícula española {placa}, última serie publicada por la DGT el {fecha}."))
    estado = {"placa": placa, "fecha": fecha}
    estado["publicado"] = previo.get("publicado") if ya else ahora.date().isoformat()   # las manuales no cuentan
    json.dump(estado, open(ESTADO, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
