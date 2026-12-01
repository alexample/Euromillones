#!/usr/bin/env python3
"""Reloj de Random Lottery: lanza cada publicación a su hora (hora de Madrid).

Las programaciones «schedule» de GitHub Actions se saltan o retrasan muchas ejecuciones, así que este reloj
corre sin parar dentro de Actions: mira la hora cada 30 s, lanza los flujos con workflow_dispatch y,
antes de llegar al límite de 6 h, se relanza a sí mismo. Un cron de respaldo lo arranca si la cadena se rompe.
Nunca lanza dos veces la misma cita: antes comprueba si ya hay una ejecución creada desde la hora de esa cita.
"""
import datetime as dt, json, os, sys, time, urllib.request
from zoneinfo import ZoneInfo

REPO = os.environ["GITHUB_REPOSITORY"]; TOKEN = os.environ["GITHUB_TOKEN"]; YO = os.environ.get("GITHUB_RUN_ID", "")
MADRID = ZoneInfo("Europe/Madrid")
DURACION = 5 * 3600 + 40 * 60          # se relanza a las 5 h 40 min

# (flujo, hora, minuto, margen en minutos para recuperar si el reloj llega tarde, entradas[, días de la semana 0=lunes])
DIARIAS = [
    ("navidad-bsky.yml", 7, 50, 80, {}, {6}),        # una vez a la semana: domingo
    ("wiki-bsky.yml", 14, 0, 45, {}),
    ("rtve-bsky.yml", 16, 0, 45, {}),
    ("quiniela-bsky.yml", 17, 0, 45, {}, {4}),       # una vez a la semana: viernes
    ("matricula-bsky.yml", 18, 0, 90, {}),
    ("bluesky-azar.yml", 19, 0, 45, {}),
    ("cancion-bsky.yml", 21, 0, 45, {}),
]
SORTEO = (dt.time(7, 55), dt.time(13, 35))   # sin lugares mientras se retransmite el sorteo (los domingos)
DIA_SORTEO = 6


def gh(metodo, ruta, cuerpo=None):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{ruta}", method=metodo,
                                 data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28"})
    with urllib.request.urlopen(req, timeout=30) as r:
        t = r.read()
        return json.loads(t) if t else {}


def ya_lanzado(flujo, desde):
    iso = desde.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = gh("GET", f"actions/workflows/{flujo}/runs?per_page=5&created=%3E%3D{iso}")
    return r.get("total_count", 0) > 0


def lanzar(flujo, entradas=None):
    gh("POST", f"actions/workflows/{flujo}/dispatches", {"ref": "main", "inputs": entradas or {}})
    print(f"{dt.datetime.now(MADRID):%d/%m %H:%M:%S} → {flujo} {entradas or ''}", flush=True)


def citas(ahora):
    """Citas pendientes ahora mismo: (flujo, hora de la cita, entradas)."""
    hoy = ahora.replace(second=0, microsecond=0)
    out = []
    for flujo, h, m, margen, ent, *dias in DIARIAS:
        if dias and ahora.weekday() not in dias[0]: continue
        t = hoy.replace(hour=h, minute=m)
        if t <= ahora <= t + dt.timedelta(minutes=margen): out.append((flujo, t, ent))
    t = hoy.replace(minute=7)                                      # lugar al azar, cada hora a y 7
    en_sorteo = ahora.weekday() == DIA_SORTEO and SORTEO[0] <= t.time() <= SORTEO[1]
    if t <= ahora <= t + dt.timedelta(minutes=40) and not en_sorteo:
        out.append(("lugar-bsky.yml", t, {}))
    if ahora.hour % 2 == 0:                                        # datos de quinielas, cada 2 h
        t = hoy.replace(minute=17)
        if t <= ahora <= t + dt.timedelta(minutes=60): out.append(("datos-quinielas.yml", t, None))
    return out


def otro_reloj():
    r = gh("GET", "actions/workflows/reloj.yml/runs?per_page=10")
    return [x for x in r.get("workflow_runs", []) if str(x["id"]) != YO and x["status"] in ("in_progress", "queued", "waiting")]


def main():
    # Si ya hay un reloj en marcha, este sobra (espera un poco por si el anterior está terminando de relanzarse)
    for _ in range(8):
        if not otro_reloj(): break
        time.sleep(20)
    else:
        print("Ya hay un reloj en marcha."); return
    inicio = time.time(); hecho = set()
    print("Reloj en marcha:", dt.datetime.now(MADRID).strftime("%d/%m %H:%M"), flush=True)
    while time.time() - inicio < DURACION:
        ahora = dt.datetime.now(MADRID)
        for flujo, t, ent in citas(ahora):
            clave = (flujo, t.isoformat())
            if clave in hecho: continue
            try:
                if not ya_lanzado(flujo, t - dt.timedelta(minutes=1)):
                    lanzar(flujo, ent)
                hecho.add(clave)
            except Exception as e:
                print("error", flujo, e, flush=True)
        time.sleep(30)
    lanzar("reloj.yml")      # relevo


if __name__ == "__main__":
    main()
