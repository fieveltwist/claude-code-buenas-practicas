# Claude Code: buenas prácticas con hooks y herramientas

Un kit pequeño y probado de hooks, scripts, una skill y plantillas para usar Claude Code con más control sobre el costo
del contexto, los subagentes y el estilo de lo que escribe. Nació de trabajo real y se limpió de datos
personales: aquí solo hay diseño replicable.

> Estado: material de estudio compartido entre compañeros de maestría. Léelo antes de instalarlo: un hook
> corre código en tu máquina con tus permisos. Todo está en texto plano y es corto a propósito.

## Qué incluye

| Pieza | Para qué sirve | Riesgo si falla |
|---|---|---|
| [`hooks/aviso-contexto`](hooks/aviso-contexto) | Te avisa en una línea cuando la sesión supera 300k y 600k tokens (configurable) o cuando vuelves tras una pausa que venció el caché. Calcula cuántas llamadas deben quedar para que reiniciar con un relevo compense. | Ninguno: solo informa, falla abierto. |
| [`hooks/gate-techos`](hooks/gate-techos) | Para subagentes: exige un techo explícito en cada delegación, vigila los tokens por subagente (aviso al 80 %, bloqueo al techo con un último `Write` de gracia), lanza el modelo caro en secuencia y restringe dónde pueden escribir los agentes que leen Internet. | En modo `bloqueo` niega herramientas: empieza en `aviso`. |
| [`hooks/guardia-lexico`](hooks/guardia-lexico) | Detecta palabras o formas que no quieres en lo que Claude escribe (una variante regional, jerga, muletillas) y bloquea el `git commit` o avisa tras editar un archivo. | Puede dar falsos positivos: la lista es tuya. |
| [`herramientas/costos-sesiones`](herramientas/costos-sesiones) | Lee tus transcripts locales y calcula el costo equivalente de API por carpeta, día o modelo. Solo lectura. | Ninguno. |
| [`herramientas/resumen-semanal`](herramientas/resumen-semanal) | Cada semana compara tu gasto por carpeta contra la anterior, revisa que tus tareas programadas hayan corrido (opcional) y, si quieres, pide a un modelo ligero una lectura de 10 líneas con `claude -p`. Incluye un ejemplo de `launchd`. | Ninguno; con `--sin-llm` nada sale de tu equipo. |
| [`skills/relevo-sesion`](skills/relevo-sesion) | Skill que escribe un documento de relevo (qué se hizo y con qué evidencia, qué falta, siguiente paso) para cerrar una sesión larga y retomarla limpia. Es la acción natural cuando salta el aviso de contexto. | Ninguno. |
| [`docs/buenas-practicas-ia-universal.md`](docs/buenas-practicas-ia-universal.md) | Guía para cualquier modelo (Claude, ChatGPT, Gemini): bloque de instrucciones para pegar, hábitos de uso y puesta en marcha de una cuenta. | Ninguno. |
| [`plantillas`](plantillas) | `CLAUDE.md` base (hora real, autonomía, delegación, reportes, archivos vivos) y un `settings` de ejemplo con los hooks. | Ninguno. |
| [`docs`](docs) | Retención de sesiones (`cleanupPeriodDays`), formato de los transcripts, caché y diseño de hooks. | Ninguno. |

## Cómo no perder información entre sesiones

Una sesión nueva de Claude Code no recibe la conversación anterior. Lo que no quede escrito en un archivo, o en la
memoria que Claude Code guarda por su cuenta, hay que reconstruirlo. Estas dos prácticas se complementan:

| | Archivos vivos | Relevo de sesión |
|---|---|---|
| Qué guarda | Lo que sirve para tareas futuras: fixes, lecciones, estado de proyectos, dependencias | El estado de la tarea en curso: qué se hizo, qué está verificado, qué falta |
| Cuándo se escribe | Al cerrar cada tarea de desarrollo | Al cortar una sesión con trabajo pendiente |
| Cuánto dura | Se mantiene y se corrige con el tiempo | Hasta que la tarea termina |
| Dónde está | Sección "Archivos vivos" de [`plantillas/CLAUDE.md.plantilla`](plantillas/CLAUDE.md.plantilla) | [`skills/relevo-sesion`](skills/relevo-sesion) |

Para activarlas:

1. Copia la sección "Archivos vivos" de la plantilla a tu `~/.claude/CLAUDE.md` y reemplaza `[carpeta]` por una ruta tuya.
   Pide ahí también que se lean al empezar a trabajar: un archivo que nadie lee no evita nada.
2. Instala la skill: `mkdir -p ~/.claude/skills && cp -r skills/relevo-sesion ~/.claude/skills/`
3. Antes de cerrar una sesión con pendientes, di "haz el relevo". En la sesión nueva, usa la frase de arranque que
   queda escrita en el archivo.

Son instrucciones, no una garantía: Claude puede omitir una actualización. Revisa de vez en cuando que los archivos
reflejen lo que pasó, borra lo vencido y no escribas en ellos claves ni datos de terceros.

## Instalación rápida (aviso de contexto)

1. Copia el hook: `cp hooks/aviso-contexto/aviso_contexto.py ~/.claude/hooks/`
2. (Opcional, para ver dólares) copia `precios.ejemplo.json` como `~/.claude/buenas-practicas/precios.json`,
   **verifica los precios en la página oficial** y exporta `AVISO_PRECIOS=~/.claude/buenas-practicas/precios.json`.
3. Fusiona el bloque `UserPromptSubmit` de [`plantillas/settings.hooks.ejemplo.json`](plantillas/settings.hooks.ejemplo.json)
   en tu `~/.claude/settings.json`.
4. Reinicia Claude Code. Para probar sin esperar a 300k: `AVISO_UMBRALES=50000,100000`.

Para la skill de relevo: `mkdir -p ~/.claude/skills && cp -r skills/relevo-sesion ~/.claude/skills/` y dile a Claude "haz el relevo".

Apagar: `AVISO_CONTEXTO=off`. Cada pieza trae su propia sección de configuración en la cabecera del archivo.

## Pruebas

```bash
python3 -m unittest discover -s hooks/aviso-contexto
python3 -m unittest discover -s hooks/gate-techos
bash hooks/guardia-lexico/test_guardia.sh
python3 -m unittest discover -s herramientas/resumen-semanal
```

Solo biblioteca estándar de Python 3 (y `bash`). Probado en macOS; los hooks usan `fcntl`, así que en Windows
requieren WSL.

## Principios de diseño

1. **Fallar abierto.** Un hook roto nunca debe detener tu trabajo.
2. **Primero avisar, después bloquear.** Calibra con el log antes de negar nada.
3. **Medir antes de creer.** Las cifras de los docs salen de transcripts reales; verifícalas en tu versión.
4. **Salida de emergencia.** Cada hook se apaga con una variable de entorno o con `modo: off`.
5. **Sin datos tuyos en el repo.** Rutas, nombres de agentes y reglas personales viven en tu `~/.claude`, no aquí.

## Qué NO está aquí, a propósito

Agentes, skills y prompts de un negocio concreto, rutas de proyectos, credenciales, datos de clientes y
automatizaciones atadas a servicios propios. Si adaptas una pieza, no subas tus configuraciones.

## Licencia

MIT. Ver [`LICENSE`](LICENSE).
