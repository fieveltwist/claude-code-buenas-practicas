#!/usr/bin/env python3
"""Costo equivalente de API de tus sesiones de Claude Code, leyendo los transcripts locales. Solo lectura.

Uso:
  python3 costos_sesiones.py --precios precios.json [--dias 7] [--por carpeta|dia|modelo]

Lee ~/.claude/projects/<carpeta>/<sesion>.jsonl (y subagentes en <sesion>/subagents/). Nunca imprime
prompts, respuestas ni títulos: solo agregados numéricos y nombres de carpeta.

Reglas de cálculo (aprendidas midiendo contra /cost):
  * Claude Code escribe UNA LÍNEA POR BLOQUE de contenido con el mismo message.id y el mismo usage:
    hay que deduplicar por message.id (la última línea gana) o el total sale de 2x a 3x.
  * El costo es derivado (tokens x tabla de precios): es un equivalente en dólares de API, no tu cuota
    del plan. Para el total oficial de una sesión usa /cost.
  * Un modelo que no figura en la tabla se cuenta aparte ("sin precio"); no se adivina por prefijo.
"""
import argparse
import collections
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path.home() / ".claude" / "projects"


def normalizar(m):
    m = (m or "").strip().lower()
    m = re.sub(r"\[.*?\]$", "", m)
    m = re.sub(r"^(us\.|eu\.|global\.)?anthropic\.", "", m)
    m = re.sub(r"[-@]\d{8}$", "", m)
    return re.sub(r"-v\d+:\d+$", "", m)


def costo(u, ficha):
    cc = u.get("cache_creation") or {}
    w5 = cc.get("ephemeral_5m_input_tokens", 0) or 0
    w1 = cc.get("ephemeral_1h_input_tokens", 0) or 0
    if not (w5 or w1):
        w5 = u.get("cache_creation_input_tokens", 0) or 0
    return ((u.get("input_tokens", 0) or 0) * ficha["input"] + (u.get("output_tokens", 0) or 0) * ficha["output"]
            + (u.get("cache_read_input_tokens", 0) or 0) * ficha["cache_read"]
            + w5 * ficha["cache_write_5m"] + w1 * ficha["cache_write_1h"]) / 1e6


def leer(ruta):
    """{message.id: (timestamp_iso, modelo, usage)} con la última línea de cada id."""
    por_id = {}
    with open(ruta, errors="replace") as f:
        for linea in f:
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            m = d.get("message") or {}
            if m.get("role") == "assistant" and m.get("usage") and d.get("timestamp"):
                por_id[m.get("id") or d.get("uuid") or linea[:40]] = (d["timestamp"], m.get("model") or "", m["usage"])
    return por_id


def agregar(tabla, desde, hasta=None, por="carpeta"):
    """Suma el costo equivalente por 'carpeta', 'dia' o 'modelo' entre dos datetimes con zona.
    Devuelve (Counter de costos, Counter de modelos sin precio, set de archivos usados)."""
    total, sin_precio, archivos = collections.Counter(), collections.Counter(), set()
    for ruta in RAIZ.glob("*/**/*.jsonl"):
        carpeta = ruta.relative_to(RAIZ).parts[0]
        for ts, modelo, u in leer(ruta).values():
            t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if t < desde or (hasta and t >= hasta):
                continue
            ficha = tabla.get(normalizar(modelo))
            if not ficha:
                sin_precio[normalizar(modelo) or "(vacío)"] += 1
                continue
            clave = {"carpeta": carpeta, "dia": t.astimezone().strftime("%Y-%m-%d"), "modelo": normalizar(modelo)}[por]
            total[clave] += costo(u, ficha)
            archivos.add(ruta.name)
    return total, sin_precio, archivos


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--precios", required=True, help="JSON con {'modelos': {id: {input, output, cache_read, cache_write_5m, cache_write_1h}}} en USD por MTok")
    ap.add_argument("--dias", type=int, default=7)
    ap.add_argument("--por", choices=("carpeta", "dia", "modelo"), default="carpeta")
    a = ap.parse_args()
    tabla = json.loads(Path(a.precios).expanduser().read_text())["modelos"]
    total, sin_precio, archivos = agregar(tabla, datetime.now(timezone.utc) - timedelta(days=a.dias), None, a.por)
    print(f"Costo equivalente de API, últimos {a.dias} días, por {a.por} ({len(archivos)} archivos de sesión)")
    for k, v in sorted(total.items(), key=lambda x: -x[1])[:25]:
        print(f"  US${v:>9,.2f}  {k}")
    print(f"  US${sum(total.values()):>9,.2f}  TOTAL")
    if sin_precio:
        print("Sin precio en la tabla (no se cuentan):", dict(sin_precio))
    return 0


if __name__ == "__main__":
    sys.exit(main())
