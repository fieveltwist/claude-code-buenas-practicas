"""Pruebas de humo: el hook falla abierto y responde lo esperado. Correr: python3 -m unittest discover -s hooks/gate-techos"""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

HOOK = str(Path(__file__).with_name("gate_techos.py"))


def correr(cfg, evento, env_extra=None):
    d = tempfile.mkdtemp()
    cfg = {**json.load(open(Path(__file__).with_name("techos.ejemplo.json"))), "log": f"{d}/log.jsonl", "estado": f"{d}/est.json", **cfg}
    cp = f"{d}/cfg.json"
    json.dump(cfg, open(cp, "w"))
    r = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(evento), text=True, capture_output=True,
                       env={**os.environ, "GATE_CONFIG": cp, **(env_extra or {})})
    return r, d


class Gate(unittest.TestCase):
    def test_prompt_sin_techo_avisa_en_modo_aviso(self):
        r, _ = correr({"modo": "aviso"}, {"hook_event_name": "PreToolUse", "tool_name": "Agent", "session_id": "s",
                      "tool_input": {"subagent_type": "general-purpose", "model": "sonnet", "prompt": "investiga X"}})
        self.assertIn("techo explícito", r.stdout)
        self.assertNotIn("deny", r.stdout)

    def test_prompt_sin_techo_se_niega_en_bloqueo_con_modelo_bloqueable(self):
        r, _ = correr({"modo": "bloqueo"}, {"hook_event_name": "PreToolUse", "tool_name": "Agent", "session_id": "s",
                      "tool_input": {"subagent_type": "general-purpose", "model": "opus", "prompt": "investiga X"}})
        self.assertIn('"permissionDecision": "deny"', r.stdout)

    def test_prompt_con_techo_pasa_sin_ruido(self):
        r, _ = correr({"modo": "bloqueo"}, {"hook_event_name": "PreToolUse", "tool_name": "Agent", "session_id": "s",
                      "tool_input": {"subagent_type": "general-purpose", "model": "sonnet", "prompt": "investiga X. Techo: 150k tokens."}})
        self.assertEqual(r.stdout.strip(), "")

    def test_modo_off_no_hace_nada(self):
        r, _ = correr({"modo": "off"}, {"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_input": {"prompt": "x"}})
        self.assertEqual((r.stdout.strip(), r.returncode), ("", 0))

    def test_falla_abierto_con_entrada_rota(self):
        r = subprocess.run([sys.executable, "-I", HOOK], input="no es json", text=True, capture_output=True,
                           env={**os.environ, "GATE_CONFIG": "/no/existe.json"})
        self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
