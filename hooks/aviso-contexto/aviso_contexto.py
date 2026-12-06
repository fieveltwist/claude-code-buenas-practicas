#!/usr/bin/env python3
"""Aviso de costo de contexto para Claude Code (hook UserPromptSubmit).

Solo informa con UNA línea; nunca decide ni bloquea; falla abierto (ante cualquier error no estorba).
Mide el contexto de la última llamada del asistente en el transcript (input + cache_read + cache_creation)
y avisa en dos casos:
  1. La sesión cruza un umbral por primera vez (por defecto 300k y 600k tokens).
  2. Vuelves tras una pausa mayor al TTL del caché y el contexto ya es grande: la próxima llamada
     reescribe todo el contexto en caché.

Configuración por variables de entorno (todas opcionales):
  AVISO_CONTEXTO=off          apaga el hook
  AVISO_UMBRALES=300000,600000  umbrales en tokens, separados por coma
  AVISO_TTL_S=3600            vida del caché en segundos (mídelo en tu instalación: ver docs/)
  AVISO_PRECIOS=ruta.json     tabla de precios (formato de precios.ejemplo.json); sin ella el aviso omite dólares
  AVISO_DIR=ruta              carpeta de estado y log (por defecto ~/.claude/buenas-practicas/aviso-contexto)
"""
import fcntl
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

UMBRALES = tuple(int(x) for x in os.environ.get("AVISO_UMBRALES", "300000,600000").split(","))
TTL_S = int(os.environ.get("AVISO_TTL_S", "3600"))
UMBRAL_PAUSA_CTX = 150_000      # contexto mínimo para avisar de una reescritura tras pausa
BASE_REINICIO = 60_000          # estimación: base fría de una sesión nueva + relevo/resumen
SALIDA_RESUMEN = 5_000          # tokens de salida para escribir el relevo
COLA_BYTES = 400_000            # solo se lee el final del transcript
DIR = Path(os.environ.get("AVISO_DIR") or Path.home() / ".claude" / "buenas-practicas" / "aviso-contexto")


def cargar_precios():
    ruta = os.environ.get("AVISO_PRECIOS")
    if not ruta:
        return None
    try:
        return json.loads(Path(ruta).expanduser().read_text())
    except (OSError, ValueError):
        return None


def normalizar(modelo):
    """Quita proveedor de nube, sufijo [1m] y sufijo de fecha. No empareja por prefijo: un modelo nuevo
    podría tener otro precio, así que si no figura en la tabla se avisa sin dólares."""
    m = (modelo or "").strip().lower()
    m = re.sub(r"\[.*?\]$", "", m)
    m = re.sub(r"^(us\.|eu\.|global\.)?anthropic\.", "", m)
    m = re.sub(r"[-@]\d{8}$", "", m)
    return re.sub(r"-v\d+:\d+$", "", m)


def ultima_llamada(ruta, cola=COLA_BYTES):
    """(timestamp_s, modelo, contexto) de la última llamada del asistente con usage, o None."""
    tam = os.path.getsize(ruta)
    with open(ruta, "rb") as f:
        f.seek(max(0, tam - cola))
        datos = f.read().decode("utf-8", errors="replace")
    for linea in reversed(datos.splitlines()):
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        m = d.get("message") or {}
        u = m.get("usage")
        if m.get("role") != "assistant" or not u or d.get("isSidechain") or not d.get("timestamp"):
            continue
        if (m.get("model") or "").startswith("<"):      # mensajes sintéticos del propio Claude Code
            continue
        ctx = sum(u.get(k, 0) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        if ctx <= 0:
            continue
        t = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
        return t, m.get("model") or "", ctx
    return None


def _k(n):
    return f"{n / 1000:,.0f}k"


def _usd(x):
    return f"US${x:,.2f}" if x >= 0.01 else "menos de US$0.01"


def mensaje_umbral(ctx, ficha, umbral):
    base = f"Contexto de esta sesión: {_k(ctx)} tokens (cruzó {_k(umbral)})."
    if not ficha:
        return base + " Si la tarea cambió de tema, conviene un relevo y una sesión nueva."
    llamada = ctx * ficha["cache_read"] / 1e6
    nueva = BASE_REINICIO * ficha["cache_read"] / 1e6
    ahorro = llamada - nueva
    reiniciar = llamada + BASE_REINICIO * ficha["cache_write_1h"] / 1e6 + SALIDA_RESUMEN * ficha["output"] / 1e6
    txt = (f"{base} Cada llamada relee todo: ~{_usd(llamada)} de caché contra ~{_usd(nueva)} en una sesión "
           f"nueva de ~{_k(BASE_REINICIO)}.")
    if ahorro > 0:
        txt += (f" Reiniciar (relevo + sesión limpia) cuesta ~{_usd(reiniciar)} y compensa si quedan más de "
                f"~{max(1, round(reiniciar / ahorro))} llamadas; tú sabes cuántas faltan. "
                "Son dólares equivalentes de API, no cuota de tu plan.")
    return txt


def mensaje_pausa(ctx, pausa_s, ficha):
    minutos = round(pausa_s / 60)
    dur = f"{minutos} min" if minutos < 120 else f"{round(minutos / 60)} h"
    txt = f"Volviste tras {dur} y el caché venció: la próxima llamada reescribe ~{_k(ctx)} tokens"
    if ficha:
        txt += f" (~{_usd(ctx * ficha['cache_write_1h'] / 1e6)})"
    return txt + ". Si vas a cambiar de tema, un relevo con sesión nueva sale más barato."


def evaluar(ruta, estado_sesion, ahora=None, tabla=None):
    """Devuelve (mensaje_o_None, estado_nuevo). estado = {"umbral": índice ya avisado, "pausa_avisada_de": ts}."""
    ahora = ahora or time.time()
    est = dict(estado_sesion or {})
    ll = ultima_llamada(ruta)
    if not ll:
        return None, est
    t, modelo, ctx = ll
    ficha = ((tabla or {}).get("modelos") or {}).get(normalizar(modelo))
    ya = est.get("umbral", -1)
    nuevos = [i for i, u in enumerate(UMBRALES) if ctx >= u and i > ya]
    msgs = []
    if nuevos:
        est["umbral"] = nuevos[-1]               # si salta dos umbrales de golpe, avisa solo el mayor
        msgs.append(mensaje_umbral(ctx, ficha, UMBRALES[nuevos[-1]]))
    if ahora - t > TTL_S and ctx >= UMBRAL_PAUSA_CTX and est.get("pausa_avisada_de") != t:
        est["pausa_avisada_de"] = t              # un aviso por llamada conocida: no repite si reenvías sin llamada nueva
        msgs.append(mensaje_pausa(ctx, ahora - t, ficha))
    return (" ".join(msgs) if msgs else None), est


def main():
    if os.environ.get("AVISO_CONTEXTO") == "off":
        return
    d = json.load(sys.stdin)
    if d.get("hook_event_name") != "UserPromptSubmit" or not d.get("transcript_path"):
        return
    sid = d.get("session_id", "?")
    DIR.mkdir(parents=True, exist_ok=True)
    with open(DIR / "estado.json", "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            st = json.loads(f.read() or "{}")
        except ValueError:
            st = {}
        msg, nuevo = evaluar(d["transcript_path"], st.get(sid), tabla=cargar_precios())
        nuevo["visto"] = time.time()
        st[sid] = nuevo
        for k in [k for k, v in st.items() if k != sid and time.time() - v.get("visto", 0) > 14 * 86400]:
            st.pop(k)                            # estado de sesiones viejas fuera
        f.seek(0)
        f.truncate()
        f.write(json.dumps(st))
    if msg:
        with open(DIR / "avisos.jsonl", "a") as lg:
            lg.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "sesion": sid, "mensaje": msg}, ensure_ascii=False) + "\n")
        print(json.dumps({"systemMessage": "[aviso-contexto] " + msg}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # nunca estorbar al usuario
        try:
            DIR.mkdir(parents=True, exist_ok=True)
            with open(DIR / "avisos.jsonl", "a") as lg:
                lg.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "error": repr(e)}) + "\n")
        except Exception:
            pass
        sys.exit(0)
