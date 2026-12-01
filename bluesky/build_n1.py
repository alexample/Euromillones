#!/usr/bin/env python3
"""Construye bluesky/numeros1.json: canciones número 1 en España (1980-2026) a partir de las listas de Wikipedia
«List of number-one singles of AAAA (Spain)» (fuentes: AFYVE/PROMUSICAE y, antes, Fernando Salaverri «Sólo éxitos»).
Formato: [{"anyo":1985, "fecha":"7 January", "artista":"...", "cancion":"..."}], una entrada por canción y año.
"""
import html, json, os, re, time, urllib.parse, urllib.request
from html.parser import HTMLParser

MESES_EN = "January February March April May June July August September October November December".split()
H = {"User-Agent": "RandomLotteryBot/1.0 (github.com/alexample/Euromillones)"}
AQUI = os.path.dirname(os.path.abspath(__file__))


def api(**p):
    u = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({**p, "format": "json", "formatversion": 2})
    for k in range(6):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=60))
        except Exception as e: print("reintento", e); time.sleep(15 * (k + 1))
    return {}


class Tablas(HTMLParser):
    """Tablas wikitable con rowspan/colspan expandidos: lista de filas (cada fila, lista de celdas de texto)."""
    def __init__(self):
        super().__init__(); self.tablas = []; self.pila = []; self.celda = None; self.fila = None; self.ignora = 0
    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == "table": self.pila.append({"wiki": "wikitable" in (a.get("class") or ""), "filas": [], "pend": {}})
        elif not self.pila: return
        elif tag == "tr": self.fila = []
        elif tag in ("td", "th") and self.fila is not None:
            self.celda = {"t": "", "rs": int(re.sub(r"\D", "", a.get("rowspan", "1")) or 1),
                          "cs": int(re.sub(r"\D", "", a.get("colspan", "1")) or 1), "th": tag == "th"}
        elif tag in ("sup", "style"): self.ignora += 1
        elif tag == "br" and self.celda: self.celda["t"] += " "
    def handle_endtag(self, tag):
        if not self.pila: return
        if tag in ("sup", "style"): self.ignora = max(0, self.ignora - 1)
        elif tag in ("td", "th") and self.celda is not None:
            self.fila.append(self.celda); self.celda = None
        elif tag == "tr" and self.fila is not None:
            t = self.pila[-1]; fila = []; pend = t["pend"]; col = 0; cs = list(self.fila)
            while cs or col in pend:
                if col in pend:
                    txt, rest, th = pend[col]; fila.append((txt, th))
                    if rest <= 1: del pend[col]
                    else: pend[col] = (txt, rest - 1, th)
                    col += 1; continue
                c = cs.pop(0); txt = re.sub(r"\s+", " ", html.unescape(c["t"])).strip()
                for _ in range(c["cs"]):
                    fila.append((txt, c["th"]))
                    if c["rs"] > 1: pend[col] = (txt, c["rs"] - 1, c["th"])
                    col += 1
            t["filas"].append(fila); self.fila = None
        elif tag == "table":
            t = self.pila.pop()
            if t["wiki"]: self.tablas.append(t["filas"])
    def handle_data(self, d):
        if self.celda is not None and not self.ignora: self.celda["t"] += d


def canciones(anyo, titulo):
    h = api(action="parse", page=titulo, prop="text").get("parse", {}).get("text", "")
    p = Tablas(); p.feed(h)
    out = []
    for filas in p.tablas:
        cab = [i for i, f in enumerate(filas) if any(th for _, th in f) and any(re.search(r"song|single|title", x, re.I) for x, _ in f)]
        if not cab: continue
        heads = [x for x, _ in filas[cab[-1]]]
        # con dos cabeceras (p. ej. ventas / radio) se usan las columnas de la primera lista
        ic = next((i for i, x in enumerate(heads) if re.search(r"song|single|title", x, re.I)), None)
        ia = next((i for i, x in enumerate(heads) if re.search(r"artist", x, re.I)), None)
        idf = next((i for i, x in enumerate(heads) if re.search(r"date|week|issue|chart", x, re.I)), 0)
        if ic is None or ia is None: continue
        desfase = len(filas[cab[0]]) - len(heads) if len(cab) > 1 else 0
        for f in filas[cab[-1] + 1:]:
            if len(f) <= max(ic, ia) + desfase: continue
            c = f[ic + desfase][0].strip(' "“”'); a = f[ia + desfase][0].strip()
            c = re.split(r'"\s*\(', c)[0].strip(' "“”')          # quita la traducción entre paréntesis
            fecha = f[idf + desfase][0] if idf + desfase < len(f) else ""
            if not re.search(r"[A-Z][a-z]+", fecha):            # la columna de fecha es otra: se busca en toda la fila
                fecha = " ".join(x for x, _ in f[:max(ic, ia) + desfase])
            m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)", fecha)
            mes = MESES_EN.index(m.group(1)) + 1 if m else None
            if c and a and len(c) < 120 and not re.fullmatch(r"[\d\W]+", c):
                out.append({"anyo": anyo, "mes": mes, "artista": a, "cancion": c})
        if out: break
    return out


def main():
    L = api(action="parse", page="List of number-one hits (Spain)", prop="links").get("parse", {}).get("links", [])
    paginas = {}
    for l in L:
        m = re.fullmatch(r"List of number-one (?:singles|hits) of (\d{4}) \(Spain\)", l["title"])
        if m and 1980 <= int(m.group(1)) <= 2026: paginas[int(m.group(1))] = l["title"]
    todas, vistas = [], set()
    for anyo in sorted(paginas):
        cs = canciones(anyo, paginas[anyo])
        n = 0
        for c in cs:
            k = (c["cancion"].lower(), c["artista"].lower())
            if k in vistas: continue
            vistas.add(k); todas.append(c); n += 1
        print(anyo, n, cs[:1])
        time.sleep(3)
    json.dump(todas, open(os.path.join(AQUI, "numeros1.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("total", len(todas), "años", len({c["anyo"] for c in todas}), "con mes", sum(1 for c in todas if c.get("mes")))


if __name__ == "__main__":
    main()
