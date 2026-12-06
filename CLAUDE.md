# Reglas para editar este repo con Claude Code

Este repo es un kit público de buenas prácticas (hooks, herramientas, una skill, plantillas y docs) para quienes
usan Claude Code. Estas reglas valen para cualquier sesión de Claude Code abierta aquí. El README explica qué
es el repo; este archivo explica cómo trabajar en él.

## Lo más importante: nada personal entra al repo
Todo lo que se sube es público. Antes de escribir o modificar un archivo, comprueba que NO contiene:
- Nombres de personas, empresas, clientes o proyectos reales, ni correos, teléfonos o direcciones.
- Rutas absolutas del equipo de quien edita (`/Users/<nombre>/...`); usa `~` o variables de entorno.
- Claves, tokens, contraseñas, ni siquiera de prueba o caducadas. Los ejemplos usan marcadores (`TU_USUARIO`).
- Nombres de agentes, skills, prompts o reglas propias de un negocio concreto.
- Contenido de transcripts, chats o memorias reales. Si necesitas un ejemplo, invéntalo.
- Cifras de gasto o consumo reales de quien edita.

Antes de cada commit corre este barrido y revisa cada coincidencia (ajusta los términos a tu caso y añade tu
propio nombre y el de tus clientes):
```bash
grep -rIn -i -E "/Users/[a-z]|@gmail|@hotmail|sk-ant|api[_-]?key|secret|password" . --exclude-dir=.git | grep -v "^./LICENSE"
```
Una coincidencia en un marcador o en una expresión regular de ejemplo es normal; una real, no.

## Cómo está organizado
- `hooks/<nombre>/`: un hook por carpeta, con su código, una configuración `*.ejemplo.*` y sus pruebas.
- `herramientas/<nombre>/`: scripts de solo lectura que se ejecutan a mano o programados.
- `skills/<nombre>/SKILL.md`: skills de Claude Code.
- `plantillas/` y `docs/`: texto para copiar y notas con lo aprendido.

## Reglas de diseño que no se rompen
1. **Los hooks fallan abiertos.** Ante cualquier error: registrar y salir con 0. Un hook roto no puede detener a nadie.
2. **Nuevo comportamiento que bloquea empieza en modo aviso**, con una variable de entorno o `modo: off` para apagarlo.
3. **Solo biblioteca estándar** de Python 3 y `bash`. No añadas dependencias sin una razón escrita en el README.
4. **Solo lectura por defecto** sobre `~/.claude/projects/`: nunca modificar ni borrar transcripts.
5. **Nada de red ni de envío de datos** salvo lo documentado (el resumen semanal puede llamar a `claude -p`, y tiene `--sin-llm`).
6. **Las cifras de los docs salen de mediciones.** Si afirmas algo sobre tokens, caché o precios, di cómo se midió o márcalo
   como no verificado. Los precios de `precios.ejemplo.json` caducan: no los presentes como vigentes.

## Pruebas
Toda pieza con lógica lleva pruebas, y se corren todas antes de cada commit:
```bash
python3 -m unittest discover -s hooks/aviso-contexto
python3 -m unittest discover -s hooks/gate-techos
python3 -m unittest discover -s herramientas/resumen-semanal
bash hooks/guardia-lexico/test_guardia.sh
```
Si cambias un hook, añade o ajusta la prueba que lo cubre. No des por bueno un cambio sin ver las pruebas en verde.

## Estilo
- Escribe en español neutro, claro y directo, tuteando. Sin voseo ni regionalismos marcados en los textos del repo.
- Explica el porqué de cada decisión de diseño en el propio archivo; este repo también sirve para aprender.
- Código con comentarios que digan el motivo, no lo que la línea ya dice.
- No uses rayas largas (em dash) en documentación ni mensajes de commit.

## Git
- Mensajes de commit descriptivos, en español, sin `Co-Authored-By` ni otras atribuciones automáticas.
- Antes de hacer `git push` o cambiar la visibilidad del repo, pide confirmación a la persona, salvo que ya haya
  dicho explícitamente que lo hagas en esta tarea.
- No hagas commits de `__pycache__`, logs, estados (`estado*.json`), `.env` ni archivos `.jsonl`.
