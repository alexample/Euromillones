#!/usr/bin/env python3
"""Cupón de la ONCE al azar: Cupón Diario de lunes a jueves y Cuponazo los viernes (sorteos a las 21:00).
Publica el número y la serie en la imagen del cupón (marcada como falsa y simulada) y lo guarda en apuestas.json
para compararlo con el resultado.
  python3 cupon_bsky.py --prueba
"""
import argparse, datetime as dt, os, sys
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from azar_bsky import RND, publicar     # noqa: E402
from cupon import cupon                 # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")
DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()
JUEGOS = {"diario": ("Cupón Diario", "500.000 €", "CupónDiario"), "cuponazo": ("Cuponazo", "6.000.000 €", "Cuponazo")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true"); ap.add_argument("--tipo", choices=list(JUEGOS))
    a = ap.parse_args()
    prueba = a.prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    ahora = dt.datetime.now(MADRID)
    d = ahora.date()
    if ahora.time() >= dt.time(20, 45): d += dt.timedelta(days=1)      # pasado el cierre, el del día siguiente
    while d.weekday() > 4: d += dt.timedelta(days=1)                    # sin sorteo el fin de semana en este bot
    tipo = a.tipo or os.environ.get("TIPO") or ("cuponazo" if d.weekday() == 4 else "diario")
    nombre, premio, tag = JUEGOS[tipo]
    num = f"{RND.randrange(100_000):05d}"; serie = RND.randint(1, 120 if tipo == "diario" else 150)
    texto = (f"🎫 {nombre} de la ONCE · sorteo del {DIAS[d.weekday()]} {d:%d/%m/%Y}\n\n"
             f"Número al azar: {num} · serie {serie:03d}\n"
             f"Premio mayor: {premio} (simulación, no es un cupón real)\n\n#RandomLottery #ONCE #{tag}")
    img = cupon(tipo, num, serie, f"{DIAS[d.weekday()].upper()} {d:%d/%m/%Y}")
    print(texto)
    if prueba:
        open("/tmp/cupon_post.jpg", "wb").write(img); return
    url = publicar(texto, imagen=img, alt=f"{nombre} de la ONCE FALSO y simulado con el número {num}, serie {serie:03d}. No tiene ningún valor.")
    print("→", url)
    from apuestas import guardar
    guardar({"juego": "cupon", "tipo": tipo, "sorteo": d.isoformat(), "num": num, "serie": serie, "post": url.rsplit("/", 1)[-1]})


if __name__ == "__main__":
    main()
