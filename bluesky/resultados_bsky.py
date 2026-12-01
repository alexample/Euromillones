#!/usr/bin/env python3
"""Publica el resultado del Euromillones y de la Quiniela y lo compara con las combinaciones al azar publicadas.

Lee bluesky/apuestas.json (lo que se publicó), busca los resultados y, para cada sorteo o jornada con resultado
que aún no se haya anunciado, publica el resultado y cómo quedaron nuestras apuestas.
Lo ya anunciado se guarda en bluesky/resultados.json.
  - Euromillones: API de Loterías y Apuestas del Estado (buscadorSorteos, EMIL).
  - Quiniela: data/jornada.json y data/quinielas.json (los mantiene el flujo «Datos quinielas»).

  python3 resultados_bsky.py --prueba [--sorteo 2026-11-27]
"""
import argparse, datetime as dt, json, os, re, sys, urllib.request
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.join(AQUI, "..")
sys.path.insert(0, AQUI)
from azar_bsky import publicar          # noqa: E402
from apuestas import leer               # noqa: E402

HECHOS = os.path.join(AQUI, "resultados.json")
MADRID = ZoneInfo("Europe/Madrid")
DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()
H = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Referer": "https://www.loteriasyapuestas.es/es/resultados/euromillones"}
# Categorías del Euromillones: (aciertos, estrellas) → categoría
CAT_EM = {(5, 2): 1, (5, 1): 2, (5, 0): 3, (4, 2): 4, (4, 1): 5, (3, 2): 6, (4, 0): 7, (2, 2): 8, (3, 1): 9,
          (3, 0): 10, (1, 2): 11, (2, 1): 12, (2, 0): 13}


def fmt(ns): return " ".join(f"{x:02d}" for x in ns)


def euros(x):
    return (f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")).replace(",00", "") + " €"


# ------------------------------------------------------------------ Euromillones
def resultado_em(fecha: str):
    f = fecha.replace("-", "")
    u = (f"https://www.loteriasyapuestas.es/servicios/buscadorSorteos?game_id=EMIL&celebrados=true"
         f"&fechaInicioInclusiva={f}&fechaFinInclusiva={f}")
    try:
        a = json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=40).read().decode("utf-8-sig") or "[]")
    except Exception as e:
        print("Loterías:", e); return None
    if not a: return None
    s = a[0]
    nums = [int(x) for x in re.findall(r"\d+", s.get("combinacion") or "")]
    if len(nums) < 7: return None
    txt = json.dumps(s, ensure_ascii=False)
    millon = re.search(r"\b([A-Z]{3}\s?\d{5})\b", txt)
    premios = {}
    for c in s.get("escrutinio") or []:
        m = re.search(r"(\d)\s*\+\s*(\d)", json.dumps(c, ensure_ascii=False))
        try: p = float(str(c.get("premio", "")).replace(",", "."))
        except ValueError: p = None
        if m and p is not None: premios[(int(m.group(1)), int(m.group(2)))] = p
    return {"n": sorted(nums[:5]), "e": sorted(nums[5:7]), "millon": millon.group(1).replace(" ", "") if millon else None,
            "premios": premios, "bote": s.get("premio_bote")}


def anuncio_em(fecha, r, apuestas):
    d = dt.date.fromisoformat(fecha)
    lineas = [f"🇪🇺 Resultado del Euromillones · {DIAS[d.weekday()]} {d:%d/%m/%Y}",
              f"{fmt(r['n'])}  ⭐ {fmt(r['e'])}" + (f"\nEl Millón: {r['millon']}" if r.get("millon") else ""),
              "Nuestras combinaciones al azar:"]
    mejor = None
    for a in apuestas:
        an = len(set(a["n"]) & set(r["n"])); ae = len(set(a["e"]) & set(r["e"]))
        cat = CAT_EM.get((an, ae))
        res = f"{an}+{ae}"
        if cat:
            p = r["premios"].get((an, ae))
            res += f" ✅ {cat}.ª categoría" + (f" ({euros(p)})" if p else "")
        else:
            res += " ❌"
        lineas.append(f"{fmt(a['n'])} ⭐ {fmt(a['e'])} → {res}")
        mejor = max(mejor or (0, 0), (an, ae))
    lineas.append("Sin premio esta vez." if not any(CAT_EM.get((len(set(a["n"]) & set(r["n"])), len(set(a["e"]) & set(r["e"]))))
                                                       for a in apuestas) else "¡Premio! (simulado: no se jugó de verdad)")
    lineas.append("#RandomLottery #Euromillones")
    t = "\n".join(lineas[:2]) + "\n\n" + "\n".join(lineas[2:-2]) + "\n\n" + "\n".join(lineas[-2:])
    return t


# ------------------------------------------------------------------ Quiniela
def signo(m):
    g = [int(x) for x in re.findall(r"\d+", m or "")]
    if len(g) != 2: return None
    return "1" if g[0] > g[1] else "X" if g[0] == g[1] else "2"


def goles15(m):
    g = [int(x) for x in re.findall(r"\d+", m or "")]
    if len(g) != 2: return None
    return "-".join("M" if x >= 3 else str(x) for x in g)


def resultado_q(fecha):
    """(14 signos, pleno al 15, partidos) si la jornada de esa fecha está completa."""
    try:
        for q in json.load(open(os.path.join(RAIZ, "data", "quinielas.json"), encoding="utf-8")):
            if q.get("f") == fecha and len(q.get("s", "")) == 14 and q.get("p15"):
                return q["s"].upper(), q["p15"].upper().replace(" ", ""), [(p[0], p[1]) for p in (q.get("e") or [])]
    except Exception as e: print("quinielas.json:", e)
    try:
        for p in json.load(open(os.path.join(RAIZ, "data", "jornada.json"), encoding="utf-8"))["proximas"]:
            if p["f"] != fecha: continue
            ps = p["partidos"]
            if len(ps) < 15 or any(not x.get("marcador") for x in ps): return None
            s = "".join((x.get("signo") or signo(x["marcador"]) or "?")[0].upper() for x in ps[:14])
            return s, goles15(ps[14]["marcador"]), [(x["local"], x["visitante"]) for x in ps]
    except Exception as e: print("jornada.json:", e)
    return None


def anuncio_q(a, r):
    s, p15, partidos = r
    d = dt.date.fromisoformat(a["fecha"])
    cats = {14: "1.ª", 13: "2.ª", 12: "3.ª", 11: "4.ª", 10: "5.ª"}
    lin = [f"⚽ Resultado de la Quiniela · jornada {a.get('j')} (nº {a.get('n')}, {DIAS[d.weekday()]} {d:%d/%m})",
           "Real: " + " ".join(s[i:i + 4] for i in range(0, 14, 4)) + f"  P15 {p15}", "Nuestras columnas al azar:"]
    premio = False
    for k, c in enumerate(a["cols"]):
        ac = sum(1 for x, y in zip(c, s) if x == y)
        txt = f"{k + 1}.ª {' '.join(c[i:i + 4] for i in range(0, 14, 4))} → {ac} aciertos"
        if ac == 14 and a.get("p15") == p15: txt += " 🏆 ¡PLENO AL 15!"; premio = True
        elif ac >= 10: txt += f" ✅ premio de {cats[ac]} categoría"; premio = True
        else: txt += " ❌"
        lin.append(txt)
    lin.append(f"Pleno al 15: dijimos {a.get('p15')} → {'✅' if a.get('p15') == p15 else '❌'}")
    lin.append("¡Premio! (simulado: no se jugó de verdad)" if premio else "Sin premio esta vez.")
    return "\n".join(lin[:2]) + "\n\n" + "\n".join(lin[2:]) + "\n\n#RandomLottery #Quiniela"


# ------------------------------------------------------------------ principal
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true"); ap.add_argument("--sorteo", help="probar un sorteo de Euromillones concreto")
    a = ap.parse_args()
    a.sorteo = a.sorteo or os.environ.get("SORTEO") or None
    prueba = a.prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    hechos = json.load(open(HECHOS, encoding="utf-8")) if os.path.exists(HECHOS) else []
    ya = {(h["juego"], h["clave"]) for h in hechos}
    hoy = dt.datetime.now(MADRID).date().isoformat()
    todas = leer()

    if a.sorteo:      # prueba con un sorteo pasado y una combinación cualquiera
        r = resultado_em(a.sorteo); print(json.dumps(r, default=str)[:600])
        if r: print(anuncio_em(a.sorteo, r, [{"n": [1, 2, 3, 4, 5], "e": [1, 2]}]))
        return

    pendientes = {}
    for x in todas:
        clave = x.get("sorteo") or x.get("fecha")
        if clave and clave <= hoy and (x["juego"], clave) not in ya:
            pendientes.setdefault((x["juego"], clave), []).append(x)
    for (juego, clave), lista in sorted(pendientes.items(), key=lambda kv: kv[0][1]):
        if juego == "euromillones":
            r = resultado_em(clave)
            if not r: print("Sin resultado aún:", juego, clave); continue
            texto = anuncio_em(clave, r, lista)
        else:
            r = resultado_q(clave)
            if not r: print("Jornada sin terminar:", clave); continue
            texto = "\n\n".join(anuncio_q(x, r) for x in lista[:1])
        if len(texto) > 300:                                  # demasiadas apuestas: se quitan las líneas que sobran
            while len(texto) > 296 and "\n" in texto:
                partes = texto.split("\n"); del partes[-4]; texto = "\n".join(partes)
        print(texto, "\n", "-" * 30)
        if prueba: continue
        print("→", publicar(texto))
        hechos.append({"juego": juego, "clave": clave, "publicado": dt.datetime.now(MADRID).isoformat(timespec="minutes")})
        json.dump(hechos, open(HECHOS, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


if __name__ == "__main__":
    main()
