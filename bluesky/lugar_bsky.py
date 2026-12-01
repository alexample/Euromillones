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


def lugar():
    filas = [r for r in csv.reader(open(NUCLEOS, encoding="utf-8"), delimiter=";") if len(r) >= 5]
    nombre, lat, lon, hab, ccaa = RND.choice(filas)
    lat, lon = float(lat), float(lon)
    # un paseo de hasta ~150 m desde el centro, para no caer siempre en la plaza
    d, a = RND.uniform(0, 150), RND.uniform(0, 2 * math.pi)
    lat += d * math.cos(a) / 111_320; lon += d * math.sin(a) / (111_320 * math.cos(math.radians(lat)))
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
