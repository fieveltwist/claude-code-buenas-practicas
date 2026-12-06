# Lecciones sobre transcripts, tokens y caché

Todo esto salió de medir transcripts reales de Claude Code. Verifícalo en tu versión: los formatos cambian.

## Leer el uso de tokens
- Cada línea del `.jsonl` trae `message.usage` con `input_tokens`, `output_tokens`, `cache_read_input_tokens`
  y `cache_creation_input_tokens` (con desglose `cache_creation.ephemeral_5m_input_tokens` / `ephemeral_1h_input_tokens`).
- **Se escribe una línea por bloque de contenido con el mismo `message.id` y el mismo `usage`.** Si sumas
  líneas sin deduplicar por `message.id`, el total sale de 2x a 3x.
- Subagentes: viven bajo `<sesion>/subagents/agent-<id>.jsonl` y sus líneas traen `isSidechain: true`.
  Para el contexto de la conversación principal, ignóralos.
- Contexto de una llamada = `input + cache_read + cache_creation`. Eso es lo que "relee" cada llamada.
- Hay mensajes sintéticos con modelo `<synthetic>`: ignóralos.

## Por qué importa un contexto largo
- Cada llamada vuelve a leer todo el contexto desde el caché a la tarifa de `cache_read`. Una sesión de 600k
  cuesta, por llamada, diez veces lo que una de 60k aunque trabajes en lo mismo.
- Si pasas más tiempo del TTL del caché sin escribir, la siguiente llamada **reescribe** todo el contexto a la
  tarifa de `cache_write`, más cara que la lectura. Mide el TTL de tu instalación (en la nuestra, el 99 % de las
  escrituras caía en el bucket de 1 hora) y ajusta `AVISO_TTL_S`.
- Cambiar de tema a mitad de una sesión enorme casi nunca compensa: un relevo (resumen corto) y sesión nueva sale
  más barato si quedan más de unas pocas llamadas. El hook `aviso-contexto` calcula ese punto de equilibrio.

## Diseño de hooks que no estorban
- **Falla abierto:** ante cualquier excepción, registra y `exit 0`. Un hook roto no debe detener tu trabajo.
- **Empieza en modo aviso.** Calibra con el log unas semanas antes de pasar a bloqueo; en nuestras mediciones, 7 de 59
  subagentes legítimos superaban un techo de 250k.
- **Estado con candado:** si dos hooks corren a la vez (subagentes en paralelo), usa `fcntl.flock` sobre el
  archivo de estado.
- **Un hook que bloquea debe explicar y ofrecer salida** (por ejemplo, dejar pasar un último `Write` para guardar
  el entregable), o el agente queda con trabajo a medias.
- **Apagado por variable de entorno** (`AVISO_CONTEXTO=off`): siempre una salida de emergencia.
- Mide en tokens, no en dólares, dentro de los hooks; los dólares verifícalos con `/cost`.

## Subagentes
- Techo explícito en cada delegación; el modelo más caro, en secuencia; los que leen contenido no confiable de
  Internet, con escritura restringida a una carpeta de salidas.
