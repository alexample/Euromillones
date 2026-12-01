#!/usr/bin/env python3
"""Cada hora, un lugar al azar de España con su enlace a Google Street View.

Sale de los 4.121 núcleos de población de GeoLotería (nucleos.csv: nombre;lat;lon;habitantes;comunidad).
El enlace abre Street View en la panorámica más cercana, mirando en una dirección al azar.

  python3 lugar_bsky.py            # publica
  python3 lugar_bsky.py --prueba   # solo muestra el texto
"""
import argparse, csv, math, os, sys, urllib.parse

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from azar_bsky import RND, publicar       # noqa: E402

NUCLEOS = os.path.join(AQUI, "..", "geo", "src", "main", "assets", "nucleos.csv")
CCAA = {"Andalusia": "Andalucía", "Aragon": "Aragón", "Asturias": "Asturias", "Balearic Islands": "Illes Balears",
        "Basque Country": "País Vasco", "Canary Islands": "Canarias", "Cantabria": "Cantabria",
        "Castille and León": "Castilla y León", "Castille-La Mancha": "Castilla-La Mancha", "Catalonia": "Cataluña",
        "Ceuta": "Ceuta", "Extremadura": "Extremadura", "Galicia": "Galicia", "La Rioja": "La Rioja", "Madrid": "Comunidad de Madrid",
        "Melilla": "Melilla", "Murcia": "Región de Murcia", "Navarre": "Navarra", "Valencia": "Comunitat Valenciana"}
RUMBOS = ["norte", "nordeste", "este", "sudeste", "sur", "suroeste", "oeste", "noroeste"]


Z = 17                                    # nivel de zoom de la capa de cobertura (~1 m por píxel en España)


def con_street_view(lat, lon, radio_px=60):
    """Punto con Street View más cercano a (lat, lon) según la capa de cobertura de Google (líneas azules).
    Devuelve (lat, lon) ajustados a la calle fotografiada, o None si no hay cobertura cerca (~60 m)."""
    import io, urllib.request
    from PIL import Image
    n = 2 ** Z
    fx = (lon + 180) / 360 * n
    fy = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    tx, ty = int(fx), int(fy); px, py = (fx - tx) * 256, (fy - ty) * 256
    u = f"https://mts1.googleapis.com/vt?hl=es&lyrs=svv|cb_client:apiv3&style=40,18&x={tx}&y={ty}&z={Z}"
    try:
        datos = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read()
        im = Image.open(io.BytesIO(datos)).convert("RGBA")
    except Exception:
        return None                                   # tesela vacía: no hay nada fotografiado
    a = im.getchannel("A").load()
    mejor = None
    for dy in range(-radio_px, radio_px + 1):
        for dx in range(-radio_px, radio_px + 1):
            x, y = int(px + dx), int(py + dy)
            if 0 <= x < 256 and 0 <= y < 256 and a[x, y] > 100:
                d2 = dx * dx + dy * dy
                if mejor is None or d2 < mejor[0]: mejor = (d2, x, y)
    if not mejor: return None
    _, x, y = mejor
    gx, gy = (tx + (x + 0.5) / 256) / n, (ty + (y + 0.5) / 256) / n
    return math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * gy)))), gx * 360 - 180


def lugar():
    filas = [r for r in csv.reader(open(NUCLEOS, encoding="utf-8"), delimiter=";") if len(r) >= 5]
    for intento in range(40):                          # si no hay Street View, otro sorteo
        nombre, lat, lon, hab, ccaa = RND.choice(filas)
        lat, lon = float(lat), float(lon)
        # un paseo de hasta ~150 m desde el centro, para no caer siempre en la plaza
        d, a = RND.uniform(0, 150), RND.uniform(0, 2 * math.pi)
        lat += d * math.cos(a) / 111_320; lon += d * math.sin(a) / (111_320 * math.cos(math.radians(lat)))
        sv = con_street_view(lat, lon)
        if sv:
            lat, lon = sv; break
        print(f"sin Street View en {nombre} ({lat:.4f}, {lon:.4f}): otro sorteo")
    else:
        raise SystemExit("No encuentro un lugar con Street View")
    rumbo = RND.randrange(360)
    url = (f"https://www.google.com/maps/@?api=1&map_action=pano&viewpoint={lat:.6f},{lon:.6f}"
           f"&heading={rumbo}&pitch=0&fov=90")
    return nombre, int(hab or 0), CCAA.get(ccaa, ccaa), lat, lon, rumbo, url


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true")
    prueba = ap.parse_args().prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    nombre, hab, ccaa, lat, lon, rumbo, url = lugar()
    h = f" · {hab:,} hab.".replace(",", ".") if hab else ""
    texto = (f"🎲📍 Lugar al azar de España: {nombre} ({ccaa}){h}\n"
             f"Mirando al {RUMBOS[round(rumbo / 45) % 8]} desde {lat:.4f}, {lon:.4f}\n\n"
             f"👀 Abrir en Street View\n\n#RandomPlace #StreetView #España")
    print(texto, "\n", url)
    if not prueba:
        print("→", publicar(texto, enlaces={"Abrir en Street View": url},
                           tarjeta={"uri": url, "title": f"Street View · {nombre}",
                                    "description": f"{nombre}, {ccaa}. Un lugar de España elegido al azar."}))


if __name__ == "__main__":
    main()
