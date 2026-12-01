#!/usr/bin/env python3
"""Series de Netflix con artículo en la Wikipedia en español → bluesky/netflix.json (consulta a Wikidata).
Una serie entra si su cadena/plataforma original (P449) es Netflix o tiene identificador de Netflix (P1874)."""
import json, os, urllib.parse, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
Q = """
SELECT DISTINCT ?s ?titulo ?art ?nid (MIN(YEAR(?ini)) AS ?anyo) WHERE {
  ?s wdt:P31/wdt:P279* wd:Q5398426 .
  { ?s wdt:P449 wd:Q907311 } UNION { ?s wdt:P1874 [] }
  ?art schema:about ?s ; schema:isPartOf <https://es.wikipedia.org/> ; schema:name ?titulo .
  OPTIONAL { ?s wdt:P1874 ?nid }
  OPTIONAL { ?s wdt:P580 ?ini }
} GROUP BY ?s ?titulo ?art ?nid
"""
H = {"User-Agent": "RandomLotteryBot/1.0 (https://github.com/alexample/Euromillones)", "Accept": "application/sparql-results+json"}
u = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": Q})
d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=120))
vistos, out = set(), []
for b in d["results"]["bindings"]:
    q = b["s"]["value"].rsplit("/", 1)[-1]
    if q in vistos: continue
    vistos.add(q)
    out.append({"q": q, "titulo": b["titulo"]["value"], "wiki": b["art"]["value"],
                "netflix": b.get("nid", {}).get("value"), "anyo": int(b["anyo"]["value"]) if b.get("anyo") else None})
out.sort(key=lambda x: x["titulo"])
json.dump(out, open(os.path.join(AQUI, "netflix.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
print("series:", len(out), "con enlace de Netflix:", sum(1 for x in out if x["netflix"]))
print(out[:5])
