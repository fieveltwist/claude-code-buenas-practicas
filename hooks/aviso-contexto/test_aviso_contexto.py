"""Correr: python3 -m unittest discover -s hooks/aviso-contexto"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aviso_contexto as av  # noqa: E402

TABLA = {"modelos": {"claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_write_5m": 2.5, "cache_write_1h": 4.0, "cache_read": 0.2}}}
T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc).timestamp()


def linea(t, ctx, modelo="claude-sonnet-5-5", side=False):
    return json.dumps({"timestamp": datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z"),
                       "isSidechain": side, "message": {"role": "assistant", "model": modelo, "id": f"m{t}",
                       "usage": {"input_tokens": 2, "cache_read_input_tokens": ctx - 2, "cache_creation_input_tokens": 0}}})


def transcript(lineas):
    f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
    f.write("\n".join(lineas) + "\n")
    f.close()
    return f.name


class Aviso(unittest.TestCase):
    def test_bajo_umbral_no_avisa(self):
        self.assertIsNone(av.evaluar(transcript([linea(T0, 200_000)]), {}, T0 + 30, TABLA)[0])

    def test_cruza_300k_avisa_una_vez(self):
        r = transcript([linea(T0, 310_000)])
        msg, est = av.evaluar(r, {}, T0 + 30, TABLA)
        self.assertIn("310k", msg)
        self.assertIn("compensa si quedan más de", msg)
        self.assertIsNone(av.evaluar(r, est, T0 + 60, TABLA)[0])

    def test_salta_directo_a_600k_avisa_solo_el_mayor(self):
        msg, est = av.evaluar(transcript([linea(T0, 650_000)]), {}, T0 + 30, TABLA)
        self.assertEqual(msg.count("cruzó"), 1)
        self.assertIn("600k", msg)
        self.assertEqual(est["umbral"], 1)

    def test_pausa_larga_avisa_reescritura_una_sola_vez(self):
        r = transcript([linea(T0, 200_000)])
        msg, est = av.evaluar(r, {}, T0 + 3700, TABLA)
        self.assertIn("venció", msg)
        self.assertIsNone(av.evaluar(r, est, T0 + 3800, TABLA)[0])

    def test_pausa_con_contexto_chico_no_avisa(self):
        self.assertIsNone(av.evaluar(transcript([linea(T0, 50_000)]), {}, T0 + 7200, TABLA)[0])

    def test_ignora_subagentes_y_mensajes_sinteticos(self):
        r = transcript([linea(T0, 400_000, side=True), linea(T0 + 1, 400_000, modelo="<synthetic>")])
        self.assertIsNone(av.evaluar(r, {}, T0 + 30, TABLA)[0])

    def test_modelo_fuera_de_la_tabla_avisa_sin_dolares(self):
        msg, _ = av.evaluar(transcript([linea(T0, 310_000, modelo="claude-nuevo-9")]), {}, T0 + 30, TABLA)
        self.assertIn("310k", msg)
        self.assertNotIn("US$", msg)


if __name__ == "__main__":
    unittest.main()
