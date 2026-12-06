#!/usr/bin/env python3
"""Gate de techos de tokens por subagente para Claude Code (hooks PreToolUse y SubagentStop).

Qué hace:
  Capa 1 (al lanzar un subagente con el tool Agent): exige que el prompt de delegación declare un techo
          explícito (tokens o US$) y avisa si lanzas un segundo subagente de un modelo caro sin que haya
          terminado el anterior (caro en secuencia, no en paralelo).
  Capa 2 (dentro del subagente): mide los tokens del transcript del subagente contra un techo por familia
          de modelo. Avisa al 80 %; al llegar al techo avisa (modo aviso) o niega más herramientas (modo
          bloqueo), dejando pasar UN último Write/Edit para guardar el entregable.
  Guardia de escritura: ciertos tipos de agente (p. ej. los que leen Internet) solo pueden escribir en rutas
          que cumplan una expresión regular.

Configuración: ~/.claude/buenas-practicas/gate-techos.json (override: env GATE_CONFIG). Ver techos.ejemplo.json.
Falla abierto: ante cualquier error registra y deja pasar. Mide tokens, no dólares (los dólares se verifican
con /cost). Modo "off" apaga todo.
"""
import sys, json, os, re, time, glob, fcntl

CFG_PATH = os.environ.get("GATE_CONFIG") or os.path.expanduser("~/.claude/buenas-practicas/gate-techos.json")
X = os.path.expanduser


def load_cfg():
    return json.load(open(CFG_PATH))


def fam(model):
    m = (model or "").lower()
    for k in ("opus", "fable", "sonnet", "haiku"):
        if k in m:
            return k
    return None


def agent_model_from_def(agent_type):
    for base in (X("~/.claude/agents"),):
        p = os.path.join(base, f"{agent_type}.md")
        if os.path.exists(p):
            for l in open(p).read().split("---")[1].splitlines():
                if l.startswith("model:"):
                    return l.split(":", 1)[1].strip().strip("\"'")
    return None


def state_rw(cfg, fn):
    path = X(cfg["estado"])
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        try:
            st = json.loads(f.read() or "{}")
        except Exception:
            st = {}
        out = fn(st)
        f.seek(0); f.truncate(); f.write(json.dumps(st))
        return out


def log(cfg, rec):
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **rec}
    os.makedirs(os.path.dirname(X(cfg["log"])), exist_ok=True)
    with open(X(cfg["log"]), "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def modo_de(cfg, familia):
    """Modo efectivo: 'bloqueo' solo si el modo global lo es Y la familia está en modelos_bloqueables."""
    return cfg["modo"] if familia in cfg.get("modelos_bloqueables", ["opus", "fable", "sonnet", "haiku"]) else "aviso"


def emit(cfg, event, motivo, deny_ok=True, modo=None):
    if (modo or cfg["modo"]) == "bloqueo" and deny_ok and event == "PreToolUse":
        out = {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny",
                                      "permissionDecisionReason": motivo}}
    else:
        out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": "[gate-techos] " + motivo}}
    print(json.dumps(out, ensure_ascii=False))


def sub_path(d):
    tp = d["transcript_path"]
    sid = os.path.splitext(os.path.basename(tp))[0]
    c = glob.glob(os.path.join(os.path.dirname(tp), sid, "subagents", f"agent-{d['agent_id']}.jsonl"))
    return c[0] if c else None


def totals(path, prev):
    """Lectura incremental por offset. Claude Code escribe UNA LÍNEA POR BLOQUE de contenido con el mismo
    message.id y el mismo usage: se deduplica por id (sin dedup se cuenta de 2x a 3x).
    prev = {off, byid:{id:[inp,out,cw,cr]}, last_ctx, model, tools}."""
    t = prev or {"off": 0, "byid": {}, "last_ctx": 0, "model": None, "tools": 0}
    with open(path, "rb") as f:
        f.seek(t["off"])
        data = f.read()
    nl = data.rfind(b"\n")
    if nl >= 0:
        for l in data[: nl + 1].splitlines():
            try:
                m = json.loads(l)
            except Exception:
                continue
            msg = m.get("message") or {}
            u = msg.get("usage")
            if not u:
                continue
            cc = u.get("cache_creation") or {}
            w = (cc.get("ephemeral_5m_input_tokens", 0) or 0) + (cc.get("ephemeral_1h_input_tokens", 0) or 0)
            row = [u.get("input_tokens", 0) or 0, u.get("output_tokens", 0) or 0,
                   w or (u.get("cache_creation_input_tokens", 0) or 0), u.get("cache_read_input_tokens", 0) or 0]
            t["byid"][msg.get("id") or m.get("uuid") or str(t["off"])] = row   # la última línea del id gana
            t["last_ctx"] = sum(u.get(k, 0) or 0 for k in
                                ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
            if msg.get("model"):
                t["model"] = msg["model"]
            if isinstance(msg.get("content"), list):
                t["tools"] += sum(1 for blk in msg["content"] if isinstance(blk, dict) and blk.get("type") == "tool_use")
        t["off"] += nl + 1
    r = t["byid"].values()
    t["inp"], t["out"], t["cw"], t["cr"] = (sum(x[i] for x in r) for i in range(4))
    return t


def usado_de(t, cfg):
    """Métrica que se compara contra el techo (clave 'metrica' de la config)."""
    if cfg.get("metrica") == "acum_dedup_sin_cache_read":
        return t["inp"] + t["out"] + t["cw"]
    return t["last_ctx"]          # contexto_ultimo_msg: base del total que reporta el harness


def medir(d, cfg):
    """Actualiza y devuelve (t, familia, techo, usado) del subagente que dispara el hook, o None."""
    aid = d.get("agent_id")
    p = sub_path(d) if aid else None
    if not p:
        return None
    def upd(st):
        runs = st.setdefault("runs", {})
        t = runs[aid] = totals(p, runs.get(aid))
        return dict(t)
    t = state_rw(cfg, upd)
    f = fam(t["model"]) or fam(d.get("agent_type"))
    techo = cfg["techos_tokens"].get(f)
    if not techo:
        return None
    return t, f, techo, usado_de(t, cfg)


def main():
    d = json.load(sys.stdin)
    cfg = load_cfg()
    if cfg.get("modo") == "off":
        return
    ev, tool, aid = d.get("hook_event_name"), d.get("tool_name"), d.get("agent_id")
    sess = d.get("session_id", "?")

    if ev == "SubagentStop":
        time.sleep(1.5)   # el último mensaje del transcript puede escribirse después del evento (se observó que a veces falta 1 línea)
        p = sub_path(d) if aid else None
        def fin(st):
            run = (st.get("runs") or {}).pop(aid, None)
            for k, v in list((st.get("opus") or {}).items()):
                if v.get("agent_type") == d.get("agent_type") and v.get("session") == sess:
                    st["opus"].pop(k); break
            return run
        run = state_rw(cfg, fin)
        if p:
            t = totals(p, run)
            log(cfg, {"evento": "fin", "agent_id": aid, "agent_type": d.get("agent_type"), "modelo": t["model"],
                      "tokens_acum_dedup_sin_cache_read": t["inp"] + t["out"] + t["cw"], "tokens_cache_read": t["cr"],
                      "tokens_contexto_ultimo_msg": t["last_ctx"], "tool_calls": t["tools"], "sesion": sess})
        return

    if ev != "PreToolUse":
        return

    if tool == "Agent":                                   # Capa 1 (también lanzamientos anidados)
        ti = d.get("tool_input") or {}
        atype = ti.get("subagent_type") or "general-purpose"
        modelo = ti.get("model") or agent_model_from_def(atype)
        avisos = []
        if cfg["exigir_techo_en_prompt"] and not re.search(cfg["patron_techo"], ti.get("prompt") or "", re.I):
            avisos.append("el prompt de delegación no declara un techo explícito (tokens o US$). Toda "
                          "delegación lleva techo en la instrucción. Agrégalo antes de lanzar.")
        sus = (cfg.get("sustitucion") or {}).get(fam(modelo) or "")
        if sus:
            avisos.append(f"{fam(modelo)} está prohibido temporalmente: pasa model: \"{sus}\" explícito en la llamada.")
            modelo = sus
        if fam(modelo) in cfg["modelos_caros"]:
            def reg(st):
                op = st.setdefault("opus", {})
                now = time.time()
                for k in [k for k, v in op.items() if now - v["ts"] > cfg["ventana_opus_s"]]:
                    op.pop(k)
                # un lanzamiento anidado no cuenta a su propio lanzador
                otros = [v for v in op.values() if v.get("session") == sess and v.get("agent_type") != d.get("agent_type")]
                op[d.get("tool_use_id", str(now))] = {"ts": now, "session": sess, "agent_type": atype}
                return len(otros)
            n = state_rw(cfg, reg)
            if n:
                avisos.append(f"ya hay {n} subagente(s) Opus sin terminar en esta sesión. Lanza el modelo más "
                              "caro en secuencia, no en paralelo.")
        suave = None
        modo_l = modo_de(cfg, fam(modelo))
        if aid:
            m = medir(d, cfg)
            if m and m[3] >= m[2] and m[1] in cfg.get("modelos_bloqueables", ["opus", "fable", "sonnet", "haiku"]):
                if modo_de(cfg, m[1]) == "bloqueo":
                    modo_l = "bloqueo"
                avisos.append(f"el lanzador ya pasó su techo ({m[3]:,} de {m[2]:,} tokens): no lances más subagentes, "
                              "entrega lo que tengas.")
        log(cfg, {"evento": "lanzar", "agent_type": atype, "modelo": modelo, "avisos": avisos, "sesion": sess,
                  "lanzador": d.get("agent_type"), "modo": modo_l})
        if suave:
            log(cfg, {"evento": "precios_vencidos", "sesion": sess, "aviso": suave})
        if avisos:
            emit(cfg, ev, " ".join(avisos + ([suave] if suave else [])), modo=modo_l)
        elif suave:
            emit(cfg, ev, suave, modo="aviso")
        return

    if aid and tool in ("Write", "Edit", "NotebookEdit"):   # Guardia de escritura: agentes que leen contenido no confiable solo escriben en rutas permitidas
        g = cfg.get("guardia_escritura") or {}
        if d.get("agent_type") in g.get("agentes", []):
            ruta = ((d.get("tool_input") or {}).get("file_path") or (d.get("tool_input") or {}).get("notebook_path") or "")
            real = os.path.realpath(X(ruta)) if ruta else ""
            if not (real and re.search(g["permitido_regex"], real)):
                log(cfg, {"evento": "guardia_escritura", "agent_type": d.get("agent_type"), "tool": tool, "ruta": ruta,
                          "real": real, "modo": cfg["modo"], "sesion": sess})
                emit(cfg, ev, f"{d.get('agent_type')} solo puede escribir en rutas que cumplan {g['permitido_regex']}. "
                     f"Ruta pedida: {ruta or '(vacía)'}. Guarda tu entregable en la carpeta permitida o devuélvelo como texto.")
                return

    if aid:                                              # Capa 2
        m = medir(d, cfg)
        if not m:
            return
        t, f, techo, usado = m
        modo_f = modo_de(cfg, f)
        def marca(st):
            r = st["runs"][aid]
            prev = r.get("aviso80")
            if usado >= cfg["avisar_al_pct"] * techo: r["aviso80"] = True
            return prev
        p80 = state_rw(cfg, marca)
        if f not in cfg.get("modelos_bloqueables", ["opus", "fable", "sonnet", "haiku"]):
            # Sonnet/Haiku: solo se registra (calibración); NO se inyecta mensaje, el aviso frenaría el trabajo
            if usado >= techo or (usado >= cfg["avisar_al_pct"] * techo and not p80):
                log(cfg, {"evento": "techo" if usado >= techo else "80pct", "agent_id": aid, "agent_type": d.get("agent_type"),
                          "modelo": f, "usado": usado, "techo": techo, "modo": "solo-log"})
            return
        if usado >= techo:
            n_gracia = cfg.get("gracia_n", 1)
            def gracia(st):
                r = st["runs"][aid]
                if tool in cfg.get("gracia_tools", []) and r.get("gracias", 0) < n_gracia:
                    r["gracias"] = r.get("gracias", 0) + 1
                    return True, r["gracias"]
                return False, r.get("gracias", 0)
            ok, usadas = state_rw(cfg, gracia)
            base = {"agent_id": aid, "agent_type": d.get("agent_type"), "modelo": f, "usado": usado,
                    "techo": techo, "metrica": cfg.get("metrica"), "ctx_ultimo_msg": t["last_ctx"],
                    "acum_dedup": t["inp"] + t["out"] + t["cw"], "modo": modo_f}
            if ok:                       # último Write/Edit tras el techo: se deja pasar en ambos modos
                log(cfg, {"evento": "gracia", "tool": tool, **base})
                print(json.dumps({"hookSpecificOutput": {"hookEventName": ev, "additionalContext":
                      f"[gate-techos] techo de {techo:,} tokens ({f}) superado ({usado:,}). Este último {tool} "
                      "se permite para guardar tu entregable; después responde sin más herramientas."}},
                      ensure_ascii=False))
                return
            log(cfg, {"evento": "techo", "tool": tool, **base})
            resto = ("Tienes UN último Write/Edit para guardar tu entregable; después, responde sin más herramientas."
                     if usadas < n_gracia else "Sin más herramientas: responde con lo que tengas.")
            emit(cfg, ev, f"techo de {techo:,} tokens ({f}) alcanzado: llevas {usado:,}. {resto}", modo=modo_f)
        elif usado >= cfg["avisar_al_pct"] * techo and not p80:
            log(cfg, {"evento": "80pct", "agent_id": aid, "agent_type": d.get("agent_type"), "modelo": f,
                      "usado": usado, "techo": techo})
            emit(cfg, ev, f"llevas {usado:,} de {techo:,} tokens ({f}). Cierra con lo esencial.", deny_ok=False)


try:
    main()
except Exception as e:
    try:
        log(load_cfg(), {"evento": "error", "error": repr(e)})
    except Exception:
        pass
    sys.exit(0)
