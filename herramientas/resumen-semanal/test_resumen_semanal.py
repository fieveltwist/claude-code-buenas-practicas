"""Correr: python3 -m unittest discover -s herramientas/resumen-semanal"""
import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resumen_semanal as rs  # noqa: E402


class Resumen(unittest.TestCase):
    def test_variacion(self):
        self.assertEqual(rs.variacion(150, 100), 50)
        self.assertIsNone(rs.variacion(10, 0))

    def test_salida_valida_rechaza_herramientas_y_texto_sin_cifras(self):
        self.assertFalse(rs.salida_valida("<invoke name='x'>" + "a" * 100))
        self.assertFalse(rs.salida_valida("Todo bien esta semana " * 10))
        self.assertTrue(rs.salida_valida("Gasto de la semana: US$ 12.00, sube 10 % frente a la anterior. " * 3))

    def test_salud_jobs_marca_atrasado_y_sin_dato(self):
        d = tempfile.mkdtemp()
        viejo, nuevo = Path(d, "viejo"), Path(d, "nuevo")
        viejo.write_text("x"); nuevo.write_text("x")
        os.utime(viejo, (time.time() - 10 * 86400,) * 2)
        jobs = Path(d, "jobs.json")
        jobs.write_text(json.dumps([{"nombre": "a", "cada_dias": 7, "archivo": str(viejo)},
                                    {"nombre": "b", "cada_dias": 7, "archivo": str(nuevo)},
                                    {"nombre": "c", "cada_dias": 7, "archivo": str(Path(d, "no-existe"))}]))
        est = {n: e for n, e, _ in rs.salud_jobs(str(jobs), datetime.now(rs.TZ))}
        self.assertEqual(est, {"a": "ATRASADO", "b": "ok", "c": "SIN DATO"})


if __name__ == "__main__":
    unittest.main()
