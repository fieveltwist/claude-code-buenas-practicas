#!/usr/bin/env bash
# Prueba rápida: bash hooks/guardia-lexico/test_guardia.sh
set -u
D="$(cd "$(dirname "$0")" && pwd)"; T="$(mktemp -d)"
export GUARDIA_LEXICO="$D/lexico-prohibido.ejemplo.txt"
printf 'Hola, vos tenés que revisar esto.\n' > "$T/malo.txt"; printf 'Hola, tienes que revisar esto.\n' > "$T/bueno.txt"
run() { printf '{"tool_input":{"file_path":"%s"}}' "$1" | bash "$D/guardia_lexico.sh" post-edit 2>/dev/null; echo $?; }
[ "$(run "$T/malo.txt")" = 2 ] && echo "OK malo detectado" || { echo "FALLA: no detectó"; exit 1; }
[ "$(run "$T/bueno.txt")" = 0 ] && echo "OK bueno pasa" || { echo "FALLA: falso positivo"; exit 1; }
[ "$(printf '{}' | GUARDIA_LEXICO=/no/existe bash "$D/guardia_lexico.sh" post-edit; echo $?)" = 0 ] && echo "OK sin archivo no hace nada"
