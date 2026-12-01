#!/usr/bin/env python3
"""Sorteo virtual de la Lotería de Navidad, retransmitido en Bluesky a la hora real.

Cada mañana:
  08:00  apertura del salón · 08:30 constitución de la mesa · examen de bolas · carga y cierre de los bombos
  09:05  señal del presidente · 09:09 primera bola
  09:09-13:25  cada premio mayor (con su décimo) a su hora, cierre de cada tabla y relevo de niños
  13:25  fin del sorteo, resumen y lista completa (se guarda en bluesky/sorteos/)

Uso:
  python3 navidad_bsky.py             # retransmisión de hoy (espera hasta cada hora)
  python3 navidad_bsky.py --prueba    # simula y lo enseña todo de golpe, sin publicar (guarda los décimos en /tmp)
  python3 navidad_bsky.py --ya 20     # empieza ya y comprime todo el acto en 20 minutos (publicando)
"""
import argparse, datetime as dt, glob, json, os, re, subprocess, sys, time
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from azar_bsky import RND, llamar, facetas, PDS     # noqa: E402
from decimo import decimo                         # noqa: E402

MADRID = ZoneInfo("Europe/Madrid")
REPO = os.environ.get("GITHUB_REPOSITORY", "alexample/Euromillones")

# Premios por décimo (la serie son 10 décimos)
PREMIOS = {  # clave: (nombre, cuántos, € al décimo, peso de celebración en el reloj)
    "G": ("El Gordo", 1, 400_000, 6.0),
    "2": ("Segundo premio", 1, 125_000, 5.0),
    "3": ("Tercer premio", 1, 50_000, 4.2),
    "4": ("Cuarto premio", 2, 20_000, 3.0),
    "5": ("Quinto premio", 8, 6_000, 2.2),
    "P": ("Pedrea", 1794, 100, 0.0),
}
TOTAL = sum(v[1] for v in PREMIOS.values())        # 1807
POR_ALAMBRE, ALAMBRES = 20, 10                       # 200 bolas por tabla


# ------------------------------------------------------------------ números en letras
U = "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve".split()
D = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta", 9: "noventa"}
C = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos", 6: "seiscientos",
     7: "setecientos", 8: "ochocientos", 9: "novecientos"}

def letras(n: int) -> str:
    if n < 30: return U[n]
    if n < 100: return D[n // 10] + ("" if n % 10 == 0 else " y " + U[n % 10])
    if n == 100: return "cien"
    if n < 1000: return C[n // 100] + ("" if n % 100 == 0 else " " + letras(n % 100))
    if n >= 1_000_000:
        mm, r = divmod(n, 1_000_000)
        w = "un millón" if mm == 1 else (letras(mm)[:-1] if letras(mm).endswith("uno") else letras(mm)) + " millones"
        return w + ("" if r == 0 else " " + letras(r))
    m, r = divmod(n, 1000)
    if m == 1: pre = "mil"
    else:
        w = letras(m)
        if w.endswith("veintiuno"): w = w[:-9] + "veintiún"
        elif w.endswith("uno"): w = w[:-1]
        pre = w + " mil"
    return pre + ("" if r == 0 else " " + letras(r))

def canto(num: str) -> str:
    """Como lo cantan los niños: los ceros iniciales se dicen."""
    ceros = len(num) - len(num.lstrip("0"))
    resto = int(num) if num.strip("0") else 0
    return " ".join(["cero"] * ceros + ([letras(resto)] if resto or not ceros else []))

def euros(n: int) -> str:
    return f"{n:,}".replace(",", ".") + " €"


# ------------------------------------------------------------------ el sorteo
def sortear():
    bolas = [f"{n:05d}" for n in RND.sample(range(100_000), TOTAL)]
    premios = [k for k, v in PREMIOS.items() for _ in range(v[1])]
    RND.shuffle(premios)
    out = []
    for i, (n, p) in enumerate(zip(bolas, premios)):
        t, r = divmod(i, POR_ALAMBRE * ALAMBRES)
        out.append({"i": i + 1, "num": n, "premio": p, "tabla": t + 1, "alambre": r // POR_ALAMBRE + 1, "bola": r % POR_ALAMBRE + 1,
                    "serie": RND.randint(1, 180), "fraccion": RND.randint(1, 10)})
    return out


def horario(ext, inicio: dt.datetime, fin: dt.datetime):
    """Reparte las extracciones entre la primera bola y el final con el ritmo real (celebraciones, giros y relevos)."""
    pesos = []
    for e in ext:
        w = 1.0 + PREMIOS[e["premio"]][3]
        if e["bola"] == 1: w += 1.0                                         # giro de bombos al empezar alambre
        if e["bola"] == 1 and e["alambre"] == 1 and e["tabla"] > 1: w += 18  # cierre de tabla y relevo
        pesos.append(w)
    total = sum(pesos); seg = (fin - inicio).total_seconds(); acc = 0.0
    for e, w in zip(ext, pesos):
        acc += w
        e["hora"] = inicio + dt.timedelta(seconds=seg * (acc - w * 0.3) / total)


# ------------------------------------------------------------------ memoria: premios de otros sorteos
def memoria():
    """Números con premio mayor en sorteos virtuales anteriores y en los reales de Navidad y Niño."""
    m = {}
    for f in sorted(glob.glob(os.path.join(AQUI, "sorteos", "*.json"))):
        try: d = json.load(open(f, encoding="utf-8"))
        except Exception: continue
        for e in d.get("mayores", []):
            m.setdefault(e["num"], []).append(f"{PREMIOS[e['premio']][0].lower()} del sorteo virtual del {d['fecha']}")
    reales = os.path.join(AQUI, "..", "bombos", "src", "main", "assets", "reales.json")
    if os.path.exists(reales):
        nombres = {"1": "1.er premio", "2": "2.º premio", "3": "3.er premio", "4": "4.º premio"}
        for s in json.load(open(reales, encoding="utf-8")):
            for k, nums in s.get("premios", {}).items():
                for n in nums:
                    m.setdefault(n, []).append(f"{nombres.get(k, k)} real del {s['sorteo']} {s['anyo']}")
    return m


# ------------------------------------------------------------------ guion de la retransmisión
ETIQUETA = "#RandomLottery"

def etiqueta(texto):
    """Todas las publicaciones del sorteo llevan #RandomLottery (se acorta el texto si hace falta)."""
    t = texto.rstrip()
    if ETIQUETA not in t: t = t.replace("\n\n#LoteríaDeNavidad", f"\n\n{ETIQUETA} #LoteríaDeNavidad") if "#LoteríaDeNavidad" in t else t + "\n\n" + ETIQUETA
    for quita, por in ((r" · [\d.]+ € a la serie", ""), (r" —[a-záéíóúñ ]+—", ""), (r"Los niños cantan el", "Sale el"),
                       (r"\n⚠️ Simulación, no es el sorteo oficial\.", "\n⚠️ Simulación"), (r"Tabla \d+, alambre \d+\. ", "")):
        if len(t) <= 296: break
        t = re.sub(quita, por, t, count=1)
    return t
FRASES_5 = ["Va saliendo otro quinto.", "¡Un quinto más!", "Otro quinto premio a la tabla.", "Se reparte otro quinto."]

def guion(ext, hoy: dt.date, base: dt.datetime, mem):
    h = lambda hh, mm: base.replace(hour=hh, minute=mm, second=0)
    ev = []
    def post(cuando, texto, img=None, alt=""):
        if texto != "LISTA": texto = etiqueta(texto)
        ev.append({"t": cuando, "texto": texto, "img": img, "alt": alt})

    post(h(8, 0), f"🎄 SORTEO VIRTUAL DE LA LOTERÍA DE NAVIDAD · {hoy:%d/%m/%Y}\n\n"
         "Buenos días. Se abren las puertas del salón y el público ocupa sus asientos. "
         "Retransmitimos el acto en este hilo, a la hora real.\n\n⚠️ Es una SIMULACIÓN: los números no son los del sorteo oficial.\n\n#LoteríaDeNavidad #SorteoVirtual")
    post(h(8, 30), "🏛️ Se constituye la mesa que preside el sorteo: presidente, interventor y vocales ocupan su sitio "
         "en el estrado. Junto a ellos, el jefe de sorteos y el notario darán fe de todo lo que ocurra.")
    post(h(8, 38), "🔍 Varios asistentes suben al escenario a examinar las bolas, con permiso del presidente. "
         "Son 100.000 bolas de números y 1.807 de premios, de boj, con la cifra grabada a láser.")
    post(h(8, 47), "🎡 Se cuelgan las liras de los «paraguas» y las bolas caen por las tolvas transparentes: "
         "100.000 al bombo grande y 1.807 al pequeño. El público aplaude cuando cae la última.")
    post(h(9, 1), "🔒 Se cierran las compuertas de los dos bombos. Los niños y niñas de San Ildefonso ya están en sus puestos, "
         "con las tablas y los alambres preparados.")
    post(h(9, 5), "🔔 A la señal del presidente, los dos bombos empiezan a girar. ¡Comienza el sorteo!")

    p1 = ext[0]
    post(p1["hora"], f"🎱 Primera bola: el {p1['num']} ({canto(p1['num'])}), "
         + ("pedrea de 100 € al décimo." if p1["premio"] == "P" else f"¡y nada menos que con el {PREMIOS[p1['premio']][0].lower()}!")
         + " Tabla 1, alambre 1.")

    vistos = {k: 0 for k in PREMIOS}
    pedreas_tabla = 0
    for e in ext:
        k = e["premio"]; vistos[k] += 1
        if k == "P": pedreas_tabla += 1
        if k != "P":
            nombre, cuantos, imp, _ = PREMIOS[k]
            orden = f" ({vistos[k]}.º de {cuantos})" if cuantos > 1 else ""
            intro = {"G": "💥💥 ¡¡EL GORDO!! 💥💥", "2": "🥈 ¡SEGUNDO PREMIO!", "3": "🥉 ¡TERCER PREMIO!",
                     "4": "🎉 ¡Cuarto premio!", "5": "✨ " + RND.choice(FRASES_5)}[k]
            txt = (f"{intro}{orden}\n⚠️ Simulación, no es el sorteo oficial.\n\nTabla {e['tabla']}, alambre {e['alambre']}. Los niños cantan el {e['num']}"
                   f" —{canto(e['num'])}— … ¡{letras(imp * 10)}{' de' if imp * 10 % 1_000_000 == 0 else ''} euros!\n\n{euros(imp)} al décimo · {euros(imp * 10)} a la serie.")
            if k == "G": txt += f"\nReintegro para los terminados en {e['num'][-1]}."
            if e["num"] in mem:
                txt += f"\n\n🔁 ¡Este número ya fue {mem[e['num']][0]}!"
            if len(txt) > 295: txt = txt.replace(f" · {euros(imp * 10)} a la serie", "")
            if len(txt) > 295: txt = txt.replace(f" —{canto(e['num'])}—", "")
            if len(txt) > 295: txt = txt.replace("Los niños cantan el", "Sale el")
            post(e["hora"], txt,
                 img=(e["num"], nombre, f"{euros(imp)} al décimo", hoy, e["serie"], e["fraccion"]),
                 alt=f"Décimo de Navidad (simulado) con el número {e['num']}: {nombre}, {euros(imp)} al décimo.")
        fin_tabla = e["alambre"] == ALAMBRES and e["bola"] == POR_ALAMBRE
        if fin_tabla:
            quedan = {kk: PREMIOS[kk][1] - vistos[kk] for kk in "G2345" if PREMIOS[kk][1] - vistos[kk] > 0}
            nom = {"G": ("el Gordo", "el Gordo"), "2": ("el segundo", "el segundo"), "3": ("el tercero", "el tercero"),
                   "4": ("un cuarto", "{} cuartos"), "5": ("un quinto", "{} quintos")}
            q = ", ".join((nom[kk][0] if v == 1 else nom[kk][1].format(v)) for kk, v in quedan.items()) or "ningún premio mayor"
            post(e["hora"] + dt.timedelta(seconds=20),
                 f"📋 Se cierra la tabla {e['tabla']} ante el presidente y el interventor ({pedreas_tabla} pedreas en ella). "
                 f"Relevo: salen cuatro niños de San Ildefonso y entran cuatro nuevos.\n\n"
                 f"Van {e['i']} de {TOTAL} premios. Quedan en el bombo: {q}.")
            pedreas_tabla = 0

    ult = ext[-1]
    fin = ult["hora"] + dt.timedelta(seconds=40)
    post(fin, f"🏁 Sale la última bola, el {ult['num']}, y el bombo de premios queda vacío. ¡Termina el sorteo virtual de hoy! "
         f"{TOTAL} premios repartidos en {ult['tabla']} tablas. En unos 45 minutos estaría la lista oficial.")
    may = sorted([e for e in ext if e["premio"] != "P"], key=lambda e: "G2345".index(e["premio"]))
    g = may[0]["num"]
    lin = []
    for kk in "G2345":
        nums = [e["num"] for e in may if e["premio"] == kk]
        corto = {"G": "Gordo", "2": "2.º", "3": "3.º", "4": "4.º", "5": "5.º"}[kk]
        lin.append(f"{corto}: {' · '.join(nums)}")
    post(fin + dt.timedelta(seconds=30), "📜 RESUMEN (simulación)\n\n" + "\n".join(lin) + f"\n\nReintegro: {g[-1]}")
    post(fin + dt.timedelta(seconds=60), "LISTA", None)        # se rellena con el enlace al final
    ev.sort(key=lambda x: x["t"])
    return ev


# ------------------------------------------------------------------ Bluesky: hilo con imágenes
class Hilo:
    def __init__(self, idioma="es"):
        self.root = self.parent = None; self.idioma = idioma; self.sesion = None; self.t_sesion = 0

    def _token(self):
        if not self.sesion or time.time() - self.t_sesion > 3000:      # el token caduca: se renueva cada 50 min
            h, c = os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD")
            if not h or not c: raise SystemExit("Faltan BSKY_HANDLE / BSKY_APP_PASSWORD")
            self.sesion = llamar("com.atproto.server.createSession", {"identifier": h, "password": c}); self.t_sesion = time.time()
        return self.sesion

    def _blob(self, datos: bytes, s):
        import urllib.request
        req = urllib.request.Request(f"{PDS}/xrpc/com.atproto.repo.uploadBlob", data=datos,
                                     headers={"Content-Type": "image/jpeg", "Authorization": f"Bearer {s['accessJwt']}"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)["blob"]

    def publicar(self, texto, img=None, alt=""):
        s = self._token()
        rec = {"$type": "app.bsky.feed.post", "text": texto, "langs": [self.idioma],
               "createdAt": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")}
        f = facetas(texto)
        if f: rec["facets"] = f
        if img:
            blob = self._blob(img, s)
            rec["embed"] = {"$type": "app.bsky.embed.images",
                            "images": [{"alt": alt, "image": blob, "aspectRatio": {"width": 1439, "height": 795}}]}
        if self.root:
            rec["reply"] = {"root": self.root, "parent": self.parent}
        r = llamar("com.atproto.repo.createRecord", {"repo": s["did"], "collection": "app.bsky.feed.post", "record": rec}, s["accessJwt"])
        ref = {"uri": r["uri"], "cid": r["cid"]}
        if not self.root: self.root = ref
        self.parent = ref
        return f"https://bsky.app/profile/{s['handle']}/post/{r['uri'].rsplit('/', 1)[-1]}"


# ------------------------------------------------------------------ guardar resultados
def guardar(ext, hoy, carpeta=os.path.join(AQUI, "sorteos"), nombre=None):
    os.makedirs(carpeta, exist_ok=True)
    base = os.path.join(carpeta, nombre or hoy.isoformat())
    may = [e for e in ext if e["premio"] != "P"]
    json.dump({"fecha": hoy.isoformat(),
               "mayores": [{"num": e["num"], "premio": e["premio"], "hora": e["hora"].strftime("%H:%M:%S")} for e in may],
               "pedrea": sorted(e["num"] for e in ext if e["premio"] == "P")},
              open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    with open(base + ".md", "w", encoding="utf-8") as fh:
        fh.write(f"# Sorteo virtual de la Lotería de Navidad · {hoy:%d/%m/%Y}\n\n*Simulación: no es un sorteo oficial.*\n\n")
        fh.write("| Premio | Número | € al décimo | Hora | Tabla / alambre |\n|---|---|---|---|---|\n")
        for e in sorted(may, key=lambda e: "G2345".index(e["premio"])):
            n, _, imp, _ = PREMIOS[e["premio"]]
            fh.write(f"| {n} | **{e['num']}** | {euros(imp)} | {e['hora']:%H:%M:%S} | {e['tabla']} / {e['alambre']} |\n")
        g = next(e["num"] for e in may if e["premio"] == "G")
        fh.write(f"\nReintegro: **{g[-1]}**\n\n## Pedrea (1.794 premios de 100 € al décimo)\n\n")
        ped = sorted(e["num"] for e in ext if e["premio"] == "P")
        for i in range(0, len(ped), 10):
            fh.write(" · ".join(ped[i:i + 10]) + "  \n")
    return base


def subir(hoy, nombre):
    """Guarda la lista en el repositorio (solo en GitHub Actions)."""
    if not os.environ.get("GITHUB_ACTIONS"): return None
    cmds = [["git", "config", "user.name", "github-actions[bot]"],
            ["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"],
            ["git", "add", "bluesky/sorteos"], ["git", "commit", "-qm", f"Sorteo virtual de Navidad {hoy}"]]
    for c in cmds: subprocess.run(c, cwd=os.path.join(AQUI, ".."))
    for _ in range(4):
        subprocess.run(["git", "pull", "-q", "--rebase", "origin", "main"], cwd=os.path.join(AQUI, ".."))
        if subprocess.run(["git", "push", "-q", "origin", "HEAD:main"], cwd=os.path.join(AQUI, "..")).returncode == 0:
            return f"https://github.com/{REPO}/blob/main/bluesky/sorteos/{nombre}.md"
        time.sleep(5)
    return None


# ------------------------------------------------------------------ principal
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prueba", action="store_true")
    ap.add_argument("--ejemplo", action="store_true", help="publica solo un Gordo de muestra")
    ap.add_argument("--ya", type=float, default=0, help="empezar ya, comprimiendo el acto en estos minutos")
    a = ap.parse_args()
    prueba = a.prueba or os.environ.get("PRUEBA", "").lower() in ("1", "true")
    ya = a.ya or float(os.environ.get("YA") or 0)
    if a.ejemplo or os.environ.get("EJEMPLO", "").lower() in ("1", "true"):
        # Una sola publicación de muestra: el Gordo de un sorteo simulado ahora mismo
        hoy = dt.date.today(); base = dt.datetime.now(MADRID).replace(hour=0, minute=0, second=0, microsecond=0)
        ext = sortear(); horario(ext, base.replace(hour=9, minute=9), base.replace(hour=13, minute=25))
        e = next(x for x in guion(ext, hoy, base, memoria()) if "GORDO" in x["texto"])
        texto = "🧪 EJEMPLO del sorteo virtual semanal (domingos a las 8:00)\n\n" + e["texto"]
        texto = etiqueta(texto)
        print(texto)
        if not prueba: print("→", Hilo().publicar(texto, decimo(*e["img"]), e["alt"]))
        return

    ahora = dt.datetime.now(MADRID); hoy = ahora.date()
    if not prueba and not ya:
        # Lo lanzan dos programaciones (horario de invierno y de verano): solo vale la que cae entre 7:15 y 9:30
        if not (dt.time(7, 15) <= ahora.time() <= dt.time(9, 30)):
            print(f"Son las {ahora:%H:%M} en Madrid: esta ejecución no toca."); return
        if os.path.exists(os.path.join(AQUI, "sorteos", hoy.isoformat() + ".json")):
            print("El sorteo de hoy ya está hecho."); return

    base = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    ext = sortear()
    horario(ext, base.replace(hour=9, minute=9), base.replace(hour=13, minute=25))
    ev = guion(ext, hoy, base, memoria())

    # Reloj: real, o comprimido para pruebas (--ya)
    t0 = ev[0]["t"]; dur = (ev[-1]["t"] - t0).total_seconds()
    def cuando(e):
        if ya: return ahora + dt.timedelta(seconds=(e["t"] - t0).total_seconds() / dur * ya * 60)
        return e["t"]

    hilo = Hilo()
    for n, e in enumerate(ev):
        if e["texto"] == "LISTA":
            nombre = hoy.isoformat() + (f"-{dt.datetime.now(MADRID):%H%M}" if ya else "")   # las pruebas no cuentan como el de hoy
            guardar(ext, hoy, "/tmp/sorteos" if prueba else os.path.join(AQUI, "sorteos"), nombre)
            url = None if prueba else subir(hoy, nombre)
            e["texto"] = etiqueta(("📄 Lista completa con los 1.807 premios (y la pedrea):\n" + url) if url else
                "📄 La lista completa queda guardada en el repositorio. ¡El domingo que viene, otro sorteo virtual a las 8:00!")
        if not prueba:
            espera = (cuando(e) - dt.datetime.now(MADRID)).total_seconds()
            if espera > 0: time.sleep(espera)
        img = decimo(*e["img"]) if e["img"] else None
        print(f"[{cuando(e):%H:%M:%S}] {e['texto']}{'  [+décimo]' if img else ''}\n", flush=True)
        if prueba:
            if img: open(f"/tmp/decimo_{n:02d}.jpg", "wb").write(img)
            continue
        for intento in range(3):
            try: print("  →", hilo.publicar(e["texto"], img, e["alt"]), flush=True); break
            except SystemExit as x: print("  ! ", x, flush=True); time.sleep(20)
            except Exception as x: print("  ! ", x, flush=True); time.sleep(20)


if __name__ == "__main__":
    main()
