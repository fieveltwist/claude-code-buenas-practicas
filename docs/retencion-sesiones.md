# Retención de sesiones: no pierdas tu historial sin darte cuenta

Claude Code guarda cada conversación como un archivo en `~/.claude/projects/<ruta-codificada>/<id-de-sesion>.jsonl`
(los subagentes, en `<id-de-sesion>/subagents/`). Esos archivos se purgan según `cleanupPeriodDays` en
`~/.claude/settings.json`.

## Lo que nos pasó
- En nuestra instalación el valor efectivo era 30 días: de 367 sesiones solo 43 conservaban su transcript.
- Subirlo a `"cleanupPeriodDays": 365` frena la purga **hacia adelante**; no recupera lo ya borrado.
- Probamos recuperarlo desde fuera: la exportación de datos de claude.ai (Settings > Privacy > Export data)
  **no incluye sesiones de Claude Code**. Trae tus chats de claude.ai, memorias, proyectos y, de Code en la
  nube, solo la configuración de las routines y sus corridas (con id de sesión, sin transcript). La única
  copia completa de tus sesiones de Code es la carpeta local.

## Qué hacer
1. Revisa `cleanupPeriodDays` hoy, antes de necesitar un historial.
2. Haz un respaldo periódico de `~/.claude/projects/` (un `tar.gz` mensual basta).
3. Si renombras sesiones para encontrarlas luego, hazlo con `claude -p "/rename <título>" --resume <id>`
   desde la carpeta (`cwd`) original de esa sesión.

## Si pides la exportación igual
Los enlaces del manifiesto son de un solo uso y caducan a las 24 h; Cloudflare bloquea `curl` (403), así que se
abren en el navegador con sesión iniciada, **de uno en uno** y confirmando que el archivo llegó antes de abrir el
siguiente. Abrirlos en lote los marca como usados sin guardar el archivo.
