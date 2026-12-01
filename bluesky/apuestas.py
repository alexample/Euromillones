"""Registro de las combinaciones publicadas (bluesky/apuestas.json) para compararlas luego con el resultado."""
import json, os

FICHERO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apuestas.json")


def leer():
    return json.load(open(FICHERO, encoding="utf-8")) if os.path.exists(FICHERO) else []


def guardar(apuesta: dict):
    a = leer(); a.append(apuesta)
    json.dump(a, open(FICHERO, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
