---
name: relevo-sesion
description: Escribe un documento de relevo para cerrar una sesión larga de Claude Code y retomarla limpia en otra nueva sin releer la conversación. Úsala cuando el contexto ya es grande (el aviso de contexto superó 300k o 600k), cuando cambia el tema de trabajo o antes de cerrar un día de trabajo con tareas abiertas. Disparadores: "haz el relevo", "cierra la sesión con relevo", "resume para retomar", "relevo de sesión".
---

# Relevo de sesión

Un relevo es un archivo corto que permite a una sesión nueva retomar el trabajo **sin releer esta conversación**.
Cada llamada de una sesión larga vuelve a leer todo el contexto; un relevo bien hecho cuesta una fracción de eso
y evita que la sesión nueva arranque a ciegas.

## Reglas
1. **Un relevo no es un resumen de la conversación.** Es el estado del trabajo: qué existe, qué está verificado, qué falta.
2. **Distingue siempre tres estados:** `hecho y verificado` (con la evidencia), `hecho sin verificar` y `pendiente`.
   No marques como verificado nada que no hayas comprobado en esta sesión.
3. **Cada afirmación remite a un lugar:** una ruta, un comando, un commit o una URL. Si no remite a nada, no sirve.
4. **No pongas secretos.** Ni claves, ni tokens, ni contraseñas, ni datos de terceros. Si el trabajo depende de uno,
   escribe solo dónde está guardado (por ejemplo, "en el gestor de contraseñas, entrada X").
5. **No inventes.** Si no sabes dónde quedó algo, escríbelo así. Lee los archivos y `git status`/`git log` antes de afirmarlo.
6. **Usa la hora real del sistema** para el nombre del archivo y el encabezado; no la deduzcas.

## Procedimiento
1. Lee el estado real: `git status`, `git log --oneline -10` y los archivos que se tocaron en esta sesión.
2. Averigua la fecha y hora con un comando (`date` o `python3 -c "from datetime import datetime; print(datetime.now())"`).
3. Escribe `relevo-AAAA-MM-DD-tema.md` en la carpeta del proyecto (o en la carpeta de relevos que uses) con esta plantilla:

```markdown
# Relevo: <tema> (<AAAA-MM-DD HH:MM>)

Frase de arranque para la sesión nueva: "Lee <ruta de este archivo> y continúa desde 'Siguiente paso'."

## Objetivo
<Una o dos frases: qué se quiere lograr con este trabajo.>

## Qué se hizo
| Qué | Estado | Dónde / evidencia |
|---|---|---|
| ... | hecho y verificado / hecho sin verificar | ruta, commit o comando |

## Decisiones tomadas (y por qué)
- <Decisión>: <motivo>. <Alternativa descartada y por qué, si importa.>

## Dónde quedamos
<Qué estaba en curso exactamente: archivo, función, error actual, comando que falló.>

## Siguiente paso
1. <El primer paso concreto, ejecutable sin preguntar nada.>
2. ...

## Pendientes y riesgos
- <Lo que falta, lo que no se pudo verificar y por qué.>

## Contexto mínimo para empezar
- Carpeta de trabajo: <ruta>
- Archivos clave: <lista corta>
- Comandos útiles: <cómo correr, probar o desplegar>
- Trampas conocidas: <lo que costó descubrir>
```

4. Revísalo como si fueras la sesión nueva: ¿podría ejecutar "Siguiente paso" sin hacer ninguna pregunta?
   Si no, completa lo que falta.
5. Dile a la persona dónde quedó el archivo, y sugiérele abrir la sesión nueva con la frase de arranque.
   Si hay cambios sin commit, avísalo; no hagas commit ni push sin que lo pida.

## Cuándo NO hacer relevo
- Si la tarea está terminada y verificada: basta un reporte de cierre.
- Si la sesión es corta (menos de ~100k de contexto) y sigue el mismo tema: continúa en la misma.
