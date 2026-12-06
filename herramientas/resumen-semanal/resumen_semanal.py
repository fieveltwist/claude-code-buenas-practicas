#!/usr/bin/env python3
"""Resumen semanal de gasto de Claude Code por carpeta de proyecto, con lectura opcional de un modelo barato.

Qué hace: suma el costo equivalente de API de los últimos 7 días contra los 7 anteriores (usa costos_sesiones.py,
de la carpeta vecina), opcionalmente revisa que tus tareas programadas hayan corrido (jobs.json) y escribe un
markdown. Si hay `claude` instalado, le pide a un modelo ligero una lectura de 10 líneas (claude -p, sin
herramientas, con tope de gasto); si falla o lo apagas con --sin-llm, el resumen sale igual, solo con datos.
Solo lectura sobre los transcripts. No envía nada fuera de tu equipo salvo la tabla de datos al modelo (nombres
de carpeta y cifras): revisa que los nombres de tus carpetas no contengan nada sensible, o usa --sin-llm.

Uso:
  python3 resumen_semanal.py --precios precios.json [--sin-llm] [--notificar] [--salida carpeta] [--jobs jobs.json]

Variables: RESUMEN_TZ (zona horaria, por defecto la del sistema), RESUMEN_MODELO (por defecto claude-haiku-5-5),
RESUMEN_TOPE_USD (por defecto 0.25), CLAUDE_BIN (ruta de claude si no está en el PATH).

jobs.json (opcional): [{"nombre": "respaldo", "cada_dias": 7, "archivo": "~/ruta/al/archivo-de-estado"}].
Se considera la fecha de modificación del archivo como "última corrida"; ATRASADO si pasó cada_dias + 1.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "costos-sesiones"))
import costos_sesiones as cs  # noqa: E402

TZ = ZoneInfo(os.environ["RESUMEN_TZ"]) if os.environ.get("RESUMEN_TZ") else datetime.now().astimezone().tzinfo
MODELO = os.environ.get("RESUMEN_MODELO", "claude-haiku-5-5")
TOPE = os.environ.get("RESUMEN_TOPE_USD", "0.25")

PROMPT = """Escribe en español neutro, tuteando. Con los DATOS de abajo redacta un resumen de lectura rápida de máximo
10 líneas, en markdown, en este orden:
1) Una línea con el gasto de la semana y la variación contra la anterior.
2) En qué se fue: las 3 carpetas que más pesan, con cifra y porcentaje.
3) Alertas: carpetas que suben con fuerza, carpetas nuevas y toda tarea programada ATRASADA o SIN DATO (nómbrala).
4) Una sugerencia concreta, solo si los datos la respaldan; si no, no inventes ninguna.
Reglas: no uses herramientas ni ejecutes comandos; usa únicamente cifras de los DATOS y no inventes causas;
los costos son dólares equivalentes de API, no la cuota de un plan; no uses rayas largas.

DATOS:
"""


def variacion(actual, previo):
    return None if previo <= 0 else 100 * (actual / previo - 1)


def salud_jobs(ruta_jobs, ahora):
    if not ruta_jobs:
        return []
    filas = []
    for j in json.loads(Path(ruta_jobs).expanduser().read_text()):
        try:
            ultima = datetime.fromtimestamp(Path(j["archivo"]).expanduser().stat().st_mtime, TZ)
        except OSError as e:
            filas.append((j["nombre"], "SIN DATO", f"no pude leer el estado ({type(e).__name__})"))
            continue
        dias = (ahora - ultima).total_seconds() / 86400
        filas.append((j["nombre"], "ATRASADO" if dias > j["cada_dias"] + 1 else "ok",
                      f"última corrida hace {dias:.1f} días (esperado cada {j['cada_dias']})"))
    return filas


def texto_datos(hoy, esta, previa, jobs):
    t_e, t_p = sum(esta.values()), sum(previa.values())
    v = variacion(t_e, t_p)
    L = [f"Semana: {(hoy - timedelta(days=6)).isoformat()} a {hoy.isoformat()}",
         f"TOTAL esta semana: US$ {t_e:,.2f} | semana previa: US$ {t_p:,.2f} | variación: "
         + (f"{v:+.0f}%" if v is not None else "sin base de comparación"),
         "", "Carpeta | esta semana US$ | previa US$ | % del total | variación"]
    for k, c in sorted(esta.items(), key=lambda kv: -kv[1])[:8]:
        p = previa.get(k, 0.0)
        vv = variacion(c, p)
        L.append(f"{k} | {c:,.2f} | {p:,.2f} | {100 * c / (t_e or 1):.0f}% | " + (f"{vv:+.0f}%" if vv is not None else "nueva esta semana"))
    if jobs:
        L += ["", "Salud de las tareas programadas:"] + [f"- {n}: {e} ({d})" for n, e, d in jobs]
    return "\n".join(L)


def salida_valida(txt):
    """Descarta salidas que no son una lectura: llamadas a herramientas, etiquetas o texto sin cifras."""
    return "<" not in txt and "invoke" not in txt.lower() and "US$" in txt and len(txt) > 80


def llamar_claude(datos, cwd):
    claude = os.environ.get("CLAUDE_BIN") or shutil.which("claude")
    if not claude:
        raise RuntimeError("no encontré `claude`")
    r = subprocess.run([claude, "-p", "--model", MODELO, "--no-session-persistence", "--strict-mcp-config",
                        "--disable-slash-commands", "--tools", "", "--max-budget-usd", TOPE],
                       input=PROMPT + datos, capture_output=True, text=True, timeout=300, cwd=cwd)
    if r.returncode != 0 or not r.stdout.strip():
        raise RuntimeError((r.stderr or r.stdout or "sin salida")[:300])
    if not salida_valida(r.stdout):
        raise RuntimeError("la salida del modelo no es una lectura válida")
    return r.stdout.strip()


def notificar(titulo, msg):
    """Notificación de macOS; en otros sistemas no hace nada."""
    if sys.platform == "darwin":
        msg = msg.replace('"', "'").replace("\n", " ")[:220]
        subprocess.run(["/usr/bin/osascript", "-e", f'display notification "{msg}" with title "{titulo}"'], check=False)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--precios", required=True)
    ap.add_argument("--salida", default=str(Path.home() / ".claude" / "buenas-practicas" / "resumenes"))
    ap.add_argument("--jobs")
    ap.add_argument("--sin-llm", action="store_true")
    ap.add_argument("--notificar", action="store_true")
    ap.add_argument("--hoy", help="AAAA-MM-DD (pruebas)")
    a = ap.parse_args()
    ahora = datetime.now(TZ)
    hoy = datetime.fromisoformat(a.hoy).date() if a.hoy else ahora.date()
    tabla = json.loads(Path(a.precios).expanduser().read_text())["modelos"]

    def rango(ini, fin):
        d = lambda x: datetime.combine(x, datetime.min.time(), tzinfo=TZ).astimezone(timezone.utc)
        return cs.agregar(tabla, d(ini), d(fin + timedelta(days=1)), "carpeta")[0]

    esta = rango(hoy - timedelta(days=6), hoy)
    previa = rango(hoy - timedelta(days=13), hoy - timedelta(days=7))
    datos = texto_datos(hoy, esta, previa, salud_jobs(a.jobs, ahora))
    salida = Path(a.salida).expanduser()
    salida.mkdir(parents=True, exist_ok=True)
    aviso = ""
    try:
        if a.sin_llm:
            raise RuntimeError("--sin-llm")
        narrativa = llamar_claude(datos, str(salida))
    except (RuntimeError, subprocess.TimeoutExpired, OSError) as e:
        narrativa = "(Sin lectura del modelo esta semana; abajo van los datos.)"
        aviso = f" [llm: {e}]"
    out = salida / f"resumen-{hoy.isoformat()}.md"
    out.write_text(f"# Resumen semanal de costos ({hoy.isoformat()})\n\n{narrativa}\n\n---\n\n## Datos\n\n```\n{datos}\n```\n")
    if a.notificar:
        primera = next((ln.lstrip("#*- ").strip() for ln in narrativa.splitlines() if ln.strip()), "Resumen listo")
        notificar("Resumen semanal", f"{primera} | {out.name}")
    print(f"{out}{aviso}")


if __name__ == "__main__":
    main()
