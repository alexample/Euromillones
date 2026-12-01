#!/usr/bin/env python3
"""Catálogo del Archivo de RTVE Play → bluesky/rtve_archivo.json: [{id, nombre, slug, total}]
Recorre la portada del archivo y sus colecciones (décadas, documentales, series, concursos, música, NO-DO…),
saca los programas, su id en la API de RTVE y cuántos vídeos tiene cada uno."""
import json, os, re, time, urllib.request

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36", "Accept-Language": "es-ES"}
AQUI = os.path.dirname(os.path.abspath(__file__))
API = "https://www.rtve.es/api"


def get(u, intentos=3):
    for k in range(intentos):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=40).read().decode("utf-8", "replace")
        except Exception as e:
            if k == intentos - 1: print("  ✗", u, e); return ""
            time.sleep(3 * (k + 1))


def main():
    portada = get("https://www.rtve.es/play/archivo/")
    colecciones = sorted(set(re.findall(r'href="(https://www\.rtve\.es/play/colecciones/[^"]+/\d+/)"', portada)))
    slugs = set(re.findall(r'href="https://www\.rtve\.es/play/videos/([a-z0-9-]+)/', portada))
    for c in colecciones:
        t = get(c)
        for p in range(2, 6):                               # algunas colecciones paginan
            m = get(f"{c}?page={p}") if t else ""
            if not m or m == t: break
            t += m
        nuevos = set(re.findall(r'href="https://www\.rtve\.es/play/videos/([a-z0-9-]+)/', t)) - slugs
        print(c, "+", len(nuevos)); slugs |= nuevos; time.sleep(0.5)
    slugs.discard("directo")
    out = []
    for s in sorted(slugs):
        t = get(f"https://www.rtve.es/play/videos/{s}/")
        m = (re.search(r'/api/programas/(\d+)', t) or re.search(r'rtve\.es/pr/(\d+)', t)
             or re.search(r'"idPrograma"\s*:\s*"?(\d+)', t) or re.search(r'data-(?:program|programa)-?id="(\d+)"', t))
        if not m: print("  sin id:", s); continue
        pid = m.group(1)
        try:
            j = json.loads(get(f"{API}/programas/{pid}/videos.json?size=1") or "{}")
            total = j.get("page", {}).get("total", 0)
            nombre = (json.loads(get(f"{API}/programas/{pid}.json") or "{}").get("page", {}).get("items") or [{}])[0].get("name") or s
        except Exception as e:
            print("  ✗", s, e); continue
        if total: out.append({"id": pid, "nombre": nombre, "slug": s, "total": total})
        print(f"{s}: {pid} {nombre} · {total} vídeos", flush=True)
        time.sleep(0.4)
    json.dump(out, open(os.path.join(AQUI, "rtve_archivo.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("programas:", len(out), "vídeos:", sum(x["total"] for x in out))


if __name__ == "__main__":
    main()
