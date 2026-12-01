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

# ------------------------------------------------------------------ plan del día
# Todo es azar, también la hora: cada día se sortea a qué hora sale cada publicación, respetando su frecuencia.
# El sorteo usa la fecha como semilla, así que si el reloj se relanza a mitad de día el plan es el mismo.
#   (flujo, entradas, «familia»): dos publicaciones de la misma familia nunca salen a menos de FAMILIA_H horas
# (flujo, entradas, familia, veces al día, días de la semana o None, (inicio, fin) en minutos o None)
DIARIAS = [
    ("wiki-bsky.yml", {"ya": "true"}, "wiki", 5, None, None),
    ("rtve-bsky.yml", {"ya": "true"}, "video", 5, None, None),
    ("cancion-bsky.yml", {"ya": "true"}, "musica", 5, None, None),
    ("netflix-bsky.yml", {}, "netflix", 5, None, None),
    ("bluesky-azar.yml", {}, "loteria", 1, None, None),                                   # Euromillones
    ("matricula-bsky.yml", {"ya": "true"}, "matricula", 1, None, None),
    ("cupon-bsky.yml", {}, "loteria", 1, {0, 1, 2, 3, 4}, (9 * 60, 20 * 60 + 30)),       # ONCE: L-J diario, V cuponazo
]
VENTANA = (8 * 60, 23 * 60 + 50)         # las diarias, entre las 8:00 y las 23:50
SEPARACION_MIN = 20                      # entre dos publicaciones cualesquiera del plan
FAMILIA_H = 3                            # entre dos de lotería (Euromillones, cupón, quiniela)
SORTEO_DOMINGO = (7 * 60 + 50, 13 * 60 + 35)
QUINIELA_VIERNES = (9 * 60, 13 * 60)     # viernes por la mañana
MARGEN = 45                              # minutos para recuperar una cita si el reloj llega tarde
DIA_SORTEO = 6


def plan(dia: dt.date):
    """[(minuto del día, flujo, entradas)] para ese día. Las que salen varias veces se reparten a lo largo del día
    (una en cada tramo, a una hora al azar dentro del tramo), y ninguna queda a menos de SEPARACION_MIN de otra."""
    import random
    r = random.Random(f"random-lottery-{dia.isoformat()}")
    ini = VENTANA[0] if dia.weekday() != DIA_SORTEO else SORTEO_DOMINGO[1] + 20       # el domingo, tras el sorteo
    fijas = []
    if dia.weekday() == DIA_SORTEO:
        fijas.append((SORTEO_DOMINGO[0], "navidad-bsky.yml", {}))
    # 1) lotería: pocas y separadas FAMILIA_H horas entre sí
    loto = [("quiniela-bsky.yml", {"ya": "true"}, QUINIELA_VIERNES)] if dia.weekday() == 4 else []
    loto += [(f, e, v or (VENTANA[0], VENTANA[1])) for f, e, fam, n, dias, v in DIARIAS
             if fam == "loteria" and (dias is None or dia.weekday() in dias)]
    for _ in range(5000):
        ts = [r.randint(max(ini, a), b) for _, _, (a, b) in loto]
        if all(abs(x - y) >= FAMILIA_H * 60 for k, x in enumerate(ts) for y in ts[k + 1:]): break
    citas = [(t, f, e) for t, (f, e, _) in zip(ts, loto)] if loto else []
    base = citas
    mejor, nota = None, -1
    for _ in range(300):                  # se prueban varios repartos y se queda el que más separa las iguales
        citas = list(base)
        # 2) el resto, repartidas en tramos iguales
        for f, e, fam, n, dias, v in DIARIAS:
            if fam == "loteria" or (dias is not None and dia.weekday() not in dias): continue
            a, b = v or (ini, VENTANA[1]); a = max(a, ini); tramo = (b - a) / n
            citas += [(int(a + tramo * (k + r.uniform(0.15, 0.85))), f, e) for k in range(n)]
        # 3) separación mínima entre todas (se empujan hacia delante y, si se pasan del final, hacia atrás)
        citas.sort()
        for k in range(1, len(citas)):
            if citas[k][0] < citas[k - 1][0] + SEPARACION_MIN:
                citas[k] = (citas[k - 1][0] + SEPARACION_MIN,) + citas[k][1:]
        for k in range(len(citas) - 1, -1, -1):
            tope = VENTANA[1] if k == len(citas) - 1 else citas[k + 1][0] - SEPARACION_MIN
            if citas[k][0] > tope: citas[k] = (tope,) + citas[k][1:]
        huecos = [min((y[0] - x[0] for x, y in zip(cs, cs[1:])), default=999)
                  for cs in ([c for c in citas if c[1] == f] for f in {c[1] for c in citas})]
        n_ = min(huecos)
        if n_ > nota: mejor, nota = citas, n_
        if nota >= 100: break
    return sorted(fijas + mejor)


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
    medianoche = hoy.replace(hour=0, minute=0)
    out = []
    for m, flujo, ent in plan(ahora.date()):
        t = medianoche + dt.timedelta(minutes=m)
        if t <= ahora <= t + dt.timedelta(minutes=MARGEN if flujo != "navidad-bsky.yml" else 80): out.append((flujo, t, ent))
    t = hoy.replace(minute=7)                                      # lugar al azar, cada hora a y 7
    en_sorteo = ahora.weekday() == DIA_SORTEO and SORTEO_DOMINGO[0] <= t.hour * 60 + t.minute <= SORTEO_DOMINGO[1]
    if t <= ahora <= t + dt.timedelta(minutes=40) and not en_sorteo:
        out.append(("lugar-bsky.yml", t, {}))
    for h, m in ((10, 35), (22, 35), (23, 35)):                    # resultados de Euromillones y Quiniela
        t = hoy.replace(hour=h, minute=m)
        if t <= ahora <= t + dt.timedelta(minutes=30): out.append(("resultados-bsky.yml", t, {}))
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
    ahora = dt.datetime.now(MADRID)
    print("Reloj en marcha:", ahora.strftime("%d/%m %H:%M"), flush=True)
    for d in (ahora.date(), ahora.date() + dt.timedelta(days=1)):
        print(f"Plan del {d:%d/%m}:", ", ".join(f"{m // 60:02d}:{m % 60:02d} {f.split('.')[0]}" for m, f, _ in plan(d)), flush=True)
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
