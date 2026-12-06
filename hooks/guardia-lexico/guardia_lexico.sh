#!/usr/bin/env bash
# Guardia de léxico para Claude Code: detecta palabras o formas que NO quieres en lo que Claude escribe
# (una variante regional del idioma, jerga de empresa, marcas, muletillas). Lee las expresiones de un archivo.
#
# Modos:
#   guardia_lexico.sh pre-commit   (PreToolUse sobre Bash)    BLOQUEA `git commit` si el diff staged agrega
#                                                              una coincidencia. exit 2.
#   guardia_lexico.sh post-edit    (PostToolUse sobre Write|Edit) AVISA sobre el archivo recién escrito. exit 2
#                                                              (feedback para Claude; no deshace nada).
#
# Archivo de expresiones (una regex extendida por línea; # comenta): env GUARDIA_LEXICO, o por defecto
# ~/.claude/buenas-practicas/lexico-prohibido.txt. Sin archivo, no hace nada.
# Líneas que HABLAN del tema (documentación, reglas) y citan las formas como ejemplo se excluyen con la regex
# de env GUARDIA_META (por defecto 'lexico-prohibido|guardia').
# Falla abierto: si algo no se puede leer, deja pasar.
set -uo pipefail
MODE="${1:-post-edit}"
INPUT="$(cat)"
ARCHIVO="${GUARDIA_LEXICO:-$HOME/.claude/buenas-practicas/lexico-prohibido.txt}"
META="${GUARDIA_META:-lexico-prohibido|guardia}"
[ -f "$ARCHIVO" ] || exit 0
PATRON="$(grep -vE '^\s*(#|$)' "$ARCHIVO" | paste -sd'|' -)"
[ -n "$PATRON" ] || exit 0
PATRON="\\b($PATRON)\\b"

_field() {  # $1 = clave dentro de tool_input
  printf '%s' "$INPUT" | python3 -c "import sys,json;print(json.load(sys.stdin).get('tool_input',{}).get('$1',''))" 2>/dev/null || true
}

if [ "$MODE" = "pre-commit" ]; then
  case "$(_field command)" in *"git commit"*) : ;; *) exit 0 ;; esac
  # Excluye cualquier raw/ (fuente cruda que nunca se reescribe y puede citar texto de terceros).
  HITS="$(git diff --cached --unified=0 -- . ':(exclude)raw/**' ':(exclude)**/raw/**' 2>/dev/null \
          | grep -E '^\+[^+]' | grep -ivE "$META" | grep -inE "$PATRON" || true)"
  if [ -n "$HITS" ]; then
    printf 'Léxico no deseado en el diff staged. Corrige y vuelve a commitear:\n%s\n' "$HITS" >&2
    exit 2
  fi
  exit 0
fi

FP="$(_field file_path)"
[ -f "$FP" ] || exit 0
case "$FP" in "$ARCHIVO"|*/guardia_lexico.sh) exit 0 ;; esac
HITS="$(grep -invE "$META" "$FP" | grep -inE "$PATRON" || true)"
if [ -n "$HITS" ]; then
  printf 'Posible léxico no deseado en %s (números de línea aproximados):\n%s\n' "$FP" "$HITS" >&2
  exit 2
fi
exit 0
