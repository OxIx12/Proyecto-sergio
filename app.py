"""
app.py – Servidor Flask para el chatbot Sergio.
"""
import json
import logging
import os
import random
import time
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory

load_dotenv()

# ── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log_werkzeug = logging.getLogger("werkzeug")
log_werkzeug.setLevel(logging.ERROR)
logger = logging.getLogger(__name__)

app = Flask(__name__, static_folder="static", static_url_path="")

MODO_SIMULADO = os.getenv("MODO_SIMULADO", "0") == "1"

# ── Gemini client ────────────────────────────────────────────────────────────
gemini_client = None
if not MODO_SIMULADO:
    try:
        from google import genai
        gemini_client = genai.Client(api_key=os.getenv("GEMINI_API_KEY", ""))
    except Exception as e:
        logger.error("No se pudo crear el cliente Gemini (%s): %s", type(e).__name__, e)

# ── Carga de configs ─────────────────────────────────────────────────────────
CONFIG_DIR = Path(__file__).parent / "config"


def load_configs():
    with open(CONFIG_DIR / "persona.json", encoding="utf-8") as f:
        persona = json.load(f)
    with open(CONFIG_DIR / "estilo.json", encoding="utf-8") as f:
        estilo = json.load(f)
    with open(CONFIG_DIR / "parametros.json", encoding="utf-8") as f:
        params = json.load(f)
    return persona, estilo, params


persona, estilo, params = load_configs()

# ── Importaciones locales ────────────────────────────────────────────────────
import classifier as clf
import behavior as beh
import generator as gen

# ── Verificación de Gemini al arranque ──────────────────────────────────────
if not MODO_SIMULADO and gemini_client is not None:
    try:
        _model_name = params.get("modelo", "gemini-2.0-flash")
        _resp = gemini_client.models.generate_content(
            model=_model_name,
            contents="di hola",
            config={"max_output_tokens": 20},
        )
        logger.info("Gemini OK (%s)", _model_name)
    except Exception as _e:
        logger.error("ERROR Gemini (%s): %s", type(_e).__name__, _e)

# ── Sesión en memoria ────────────────────────────────────────────────────────
# session_id llega en cada petición; el historial vive en _sessions en RAM.
SESSION_TIMEOUT = 1800  # 30 minutos de inactividad

_sessions: dict[str, dict] = {}


def get_session_data(sid: str) -> dict:
    if sid not in _sessions:
        _sessions[sid] = {
            "history": [],
            "nombre_usuario": None,
            "mensaje_count": 0,
            "inicio_ts": None,
            "last_active": time.time(),
            "fase": "activa",
            "cierre_offset": random.choice([2, 3]),
            "ultimo_cierre_en": 0,
            "mensaje_inicial": None,
        }
    else:
        _sessions[sid]["last_active"] = time.time()
    return _sessions[sid]


def clear_session(sid: str):
    _sessions.pop(sid, None)


def _purge_inactive():
    """Elimina sesiones inactivas más de SESSION_TIMEOUT segundos."""
    now = time.time()
    stale = [sid for sid, sd in _sessions.items() if now - sd.get("last_active", now) > SESSION_TIMEOUT]
    for sid in stale:
        _sessions.pop(sid, None)


# ── Helpers ──────────────────────────────────────────────────────────────────
def _factor() -> float:
    return float(params.get("factor_tiempo", 1.0))


def _debe_inducir_cierre(sd: dict) -> bool:
    inicio_cierre = params.get("inicio_cierre_mensaje", 5)
    offset = sd["cierre_offset"]
    cnt = sd["mensaje_count"]
    if cnt < inicio_cierre:
        return False
    return (cnt - sd["ultimo_cierre_en"]) >= offset


def _frase_cierre() -> str:
    frases = estilo.get("frases_cierre", ["¿algo más?"])
    return random.choice(frases)


def _duracion_max() -> int:
    return int(params.get("duracion_max_seg", 300))


def _tiempo_agotado(sd: dict) -> bool:
    if sd["inicio_ts"] is None:
        return False
    return (time.time() - sd["inicio_ts"]) >= _duracion_max()


def _get_context(sd: dict, n: int = 4) -> list[dict]:
    """Devuelve los últimos n turnos del historial (incluido el mensaje_inicial como primer turno model)."""
    ctx = []
    if sd.get("mensaje_inicial"):
        ctx.append({"role": "model", "content": sd["mensaje_inicial"]})
    ctx.extend(sd["history"])
    return ctx[-(n):]  # últimos n


# ── Regla de nombre: solo actualizar si frase explícita ─────────────────────
_EXPLICIT_NAME_RE = __import__("re").compile(
    r"(?:me\s+llamo|mi\s+nombre\s+es)\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,})"
)


def _actualizar_nombre(sd: dict, nombre_detectado: str | None, texto_usuario: str):
    """
    Actualiza nombre_usuario solo si:
    - Aún no hay nombre guardado, O
    - El texto contiene una frase explícita 'me llamo X' / 'mi nombre es X'.
    """
    if not nombre_detectado:
        return
    if sd["nombre_usuario"] is None:
        sd["nombre_usuario"] = nombre_detectado
    elif _EXPLICIT_NAME_RE.search(texto_usuario):
        sd["nombre_usuario"] = nombre_detectado


# ── Rutas ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/api/recargar-config", methods=["POST"])
def recargar_config():
    global persona, estilo, params
    try:
        persona, estilo, params = load_configs()
        return jsonify({"ok": True})
    except Exception as e:
        logger.error("recargar-config error: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/mensaje-inicial", methods=["POST"])
def mensaje_inicial():
    """Devuelve el mensaje inicial y el tiempo máximo de conversación."""
    _purge_inactive()
    sid = (request.json or {}).get("session_id", "default")
    sd = get_session_data(sid)
    msg = estilo.get("mensaje_inicial", "qué onda, ¿cómo estas?")
    sd["mensaje_inicial"] = msg
    retardo = float(params.get("retardo_inicial", 5)) * _factor()
    return jsonify({
        "texto": msg,
        "delay": retardo,
        "duracion_max_seg": _duracion_max(),
    })


@app.route("/api/mensaje", methods=["POST"])
def mensaje():
    _purge_inactive()
    data = request.json or {}
    sid = data.get("session_id", "default")
    texto = (data.get("texto") or "").strip()

    if not texto:
        return jsonify({"error": "mensaje vacío"}), 400

    sd = get_session_data(sid)

    # ── Fase: esperando respuesta final ──────────────────────────────────────
    if sd["fase"] == "esperando_respuesta_final":
        sd["fase"] = "terminada"
        return jsonify({
            "tipo": "revelacion",
            "texto_revelacion": params.get("texto_revelacion", ""),
            "texto_privacidad": params.get("texto_privacidad", ""),
            "espera_restante_seg": 0,
        })

    if sd["fase"] == "terminada":
        return jsonify({"error": "conversación terminada"}), 400

    t_start = time.time()

    # ── Primer mensaje: registra timestamp ───────────────────────────────────
    if sd["inicio_ts"] is None:
        sd["inicio_ts"] = t_start

    sd["mensaje_count"] += 1
    sd["history"].append({"role": "user", "content": texto})

    # ── Tiempo agotado ────────────────────────────────────────────────────────
    if _tiempo_agotado(sd):
        sd["fase"] = "esperando_respuesta_final"
        despedida_txt = params.get("texto_despedida_forzada", "ya tengo que irme, fue un gusto hablar contigo.")
        pregunta_final = params.get("pregunta_final", "¿Te da la impresión de que soy humano o un sistema automatizado?")
        despedida = f"{despedida_txt} {pregunta_final}"
        sd["history"].append({"role": "model", "content": despedida})
        retardo = float(params.get("retardo_inicial", 5)) * _factor()
        elapsed = time.time() - t_start
        return jsonify({
            "tipo": "respuesta",
            "texto": despedida,
            "espera_restante_seg": max(0.0, retardo - elapsed),
            "fase": "esperando_respuesta_final",
        })

    # ── Clasificación ─────────────────────────────────────────────────────────
    model_name = params.get("modelo", "gemini-2.0-flash")
    context = _get_context(sd, n=4)
    # El mensaje del usuario ya está en sd["history"]; context no incluye el último
    context_sin_ultimo = context[:-1] if context and context[-1]["role"] == "user" else context
    clasificacion = clf.classify(texto, context_sin_ultimo, gemini_client, model_name, MODO_SIMULADO)
    categorias = clasificacion["categorias"]
    nombre_detectado = clasificacion.get("nombre_usuario")
    _actualizar_nombre(sd, nombre_detectado, texto)

    # ── Comportamiento y retardo ──────────────────────────────────────────────
    beh_result = beh.decide(categorias, params, _factor())
    delay_total = beh_result["delay_seg"]
    comportamiento = beh_result["comportamiento"]

    es_despedida = "despedida" in categorias

    # ── ¿Inducir cierre? ──────────────────────────────────────────────────────
    inducir_cierre = _debe_inducir_cierre(sd) and not es_despedida
    if inducir_cierre:
        sd["ultimo_cierre_en"] = sd["mensaje_count"]
        sd["cierre_offset"] = random.choice([2, 3])
        comportamiento += "+inducir_cierre"

    # ── Generación ────────────────────────────────────────────────────────────
    respuesta = gen.generate(
        messages=sd["history"],
        comportamiento=comportamiento,
        persona=persona,
        estilo=estilo,
        params=params,
        nombre_usuario=sd["nombre_usuario"],
        gemini_client=gemini_client,
        modo_simulado=MODO_SIMULADO,
        mensaje_inicial=sd.get("mensaje_inicial"),
    )

    # Añade frase de cierre como oración aparte
    if inducir_cierre:
        respuesta = respuesta.rstrip() + " " + _frase_cierre()

    # ── [[SALIR]]: excepción de seguridad ─────────────────────────────────────
    if respuesta.startswith("[[SALIR]]"):
        respuesta = respuesta[len("[[SALIR]]"):].lstrip()
        sd["fase"] = "terminada"
        sd["history"].append({"role": "model", "content": respuesta})
        elapsed = time.time() - t_start
        return jsonify({
            "tipo": "respuesta",
            "texto": respuesta,
            "espera_restante_seg": 0,
            "fase": "terminada",
        })

    # ── Despedida: agrega pregunta final ──────────────────────────────────────
    if es_despedida:
        sd["fase"] = "esperando_respuesta_final"
        pregunta_final = params.get("pregunta_final", "¿Te da la impresión de que soy humano o un sistema automatizado?")
        respuesta = respuesta.rstrip(" .") + " " + pregunta_final

    sd["history"].append({"role": "model", "content": respuesta})

    elapsed = time.time() - t_start
    espera_restante = max(0.0, delay_total - elapsed)

    return jsonify({
        "tipo": "respuesta",
        "texto": respuesta,
        "espera_restante_seg": espera_restante,
        "fase": sd["fase"],
    })


@app.route("/api/tiempo-agotado", methods=["POST"])
def tiempo_agotado():
    """El frontend llama a este endpoint cuando se cumple duracion_max_seg."""
    data = request.json or {}
    sid = data.get("session_id", "default")
    sd = get_session_data(sid)

    if sd["fase"] not in ("activa",):
        return jsonify({"error": "fase no válida"}), 400

    sd["fase"] = "esperando_respuesta_final"
    despedida_txt = params.get("texto_despedida_forzada", "ya tengo que irme, fue un gusto hablar contigo.")
    pregunta_final = params.get("pregunta_final", "¿Te da la impresión de que soy humano o un sistema automatizado?")
    despedida = f"{despedida_txt} {pregunta_final}"
    sd["history"].append({"role": "model", "content": despedida})
    retardo = float(params.get("retardo_inicial", 5)) * _factor()
    return jsonify({
        "tipo": "respuesta",
        "texto": despedida,
        "espera_restante_seg": retardo,
        "fase": "esperando_respuesta_final",
    })


@app.route("/api/nueva-sesion", methods=["POST"])
def nueva_sesion():
    data = request.json or {}
    sid = data.get("session_id", "default")
    clear_session(sid)
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
