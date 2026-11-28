"""
behavior.py – Decide el comportamiento de Sergio y el retardo en segundos,
según las categorías del clasificador y la tabla de parametros.json.
"""
import random


def _jitter(base: float, pct: float = 0.30) -> float:
    """Aplica variación aleatoria ±pct sobre base."""
    return base * (1.0 + random.uniform(-pct, pct))


def _min_delay(min_val: float, extra_max_pct: float) -> float:
    """Retardo mínimo + extra aleatorio de 0 a extra_max_pct%."""
    return min_val * (1.0 + random.uniform(0, extra_max_pct / 100))


# Prioridad de categorías (mayor índice = mayor prioridad para el retardo)
_PRIORITY = [
    "saludo", "despedida", "casual", "clima_hora_noticias",
    "identidad", "pregunta_si_es_bot", "otras_disciplinas", "ambigua",
    "aritmetica", "algebra_geometria", "mate_control_electronica_avanzada",
]


def decide(categorias: list[str], params: dict, factor: float) -> dict:
    """
    Retorna:
      {
        "comportamiento": str,   # instrucción para el generator
        "delay_seg": float,      # retardo total en segundos
        "categoria_principal": str,
      }
    """
    retardos = params["retardos"]
    prob_pereza = params.get("prob_pereza_avanzada", 0.8)

    # Categoría principal = la de mayor prioridad presente
    cat_principal = "casual"
    max_pri = -1
    for cat in categorias:
        pri = _PRIORITY.index(cat) if cat in _PRIORITY else 0
        if pri > max_pri:
            max_pri = pri
            cat_principal = cat

    # Calcula retardo y comportamiento para cada categoría presente
    delays = []
    comportamientos = []

    for cat in categorias:
        cfg = retardos.get(cat, {"base": 5})

        if cat == "mate_control_electronica_avanzada":
            if random.random() < prob_pereza:
                delays.append(_jitter(cfg.get("base_pereza", 5)) * factor)
                comportamientos.append("pereza_avanzada")
            else:
                delays.append(_min_delay(cfg.get("min_respuesta", 35), cfg.get("extra_max_pct", 30)) * factor)
                comportamientos.append("responder_avanzada")

        elif cat in ("aritmetica", "algebra_geometria"):
            delays.append(_min_delay(cfg.get("min", 10), cfg.get("extra_max_pct", 30)) * factor)
            comportamientos.append("responder_" + cat)

        else:
            delays.append(_jitter(cfg.get("base", 5)) * factor)
            comp_map = {
                "saludo": "responder_saludo",
                "despedida": "responder_despedida",
                "casual": "responder_casual",
                "clima_hora_noticias": "absurdo_clima",
                "identidad": "responder_identidad",
                "pregunta_si_es_bot": "negar_bot",
                "otras_disciplinas": "desconocimiento_disciplina",
                "ambigua": "pedir_aclaracion",
            }
            comportamientos.append(comp_map.get(cat, "responder_casual"))

    delay_total = max(delays) if delays else _jitter(5.0) * factor

    # Orden del comportamiento: saludo primero (si está), luego el resto en orden de aparición.
    _RESPONSE_ORDER = [
        "responder_saludo", "responder_despedida", "absurdo_clima",
        "negar_bot", "responder_identidad", "responder_casual",
        "desconocimiento_disciplina", "pedir_aclaracion",
        "responder_aritmetica", "responder_algebra_geometria",
        "pereza_avanzada", "responder_avanzada",
    ]

    def _comp_sort_key(c):
        try:
            return _RESPONSE_ORDER.index(c)
        except ValueError:
            return len(_RESPONSE_ORDER)

    comportamientos_ordenados = sorted(set(comportamientos), key=_comp_sort_key)
    comportamiento_final = "+".join(comportamientos_ordenados)

    return {
        "comportamiento": comportamiento_final,
        "delay_seg": delay_total,
        "categoria_principal": cat_principal,
    }


# ── Instrucciones de comportamiento para el prompt ──────────────────────────
BEHAVIOR_INSTRUCTIONS = {
    "responder_saludo": "Saluda de forma natural y casual, breve.",
    "responder_despedida": "Despídete de forma natural y casual.",
    "responder_casual": "Responde de forma natural y casual.",
    "absurdo_clima": "La pregunta sobre clima/hora/noticias te parece absurda o fuera de lugar. Reacciona como si no entiendes por qué te preguntan eso a ti, sin dar ningún dato real.",
    "responder_identidad": "Responde sobre tu identidad de forma natural. Si es una pregunta general solo di que te llamas Sergio; más detalles solo si los piden.",
    "negar_bot": "Ríete y aclara que no eres un bot, que eres Sergio, una persona real.",
    "responder_aritmetica": "Responde la aritmética de forma correcta, breve y casual. Sin procedimientos largos.",
    "responder_algebra_geometria": "Responde el álgebra/geometría de forma correcta, breve y casual. Sin procedimientos largos.",
    "pereza_avanzada": "Dile que esas matemáticas/teoría avanzada te dan hueva o lata. No lo resuelvas.",
    "responder_avanzada": "Responde el tema avanzado de forma breve y casual.",
    "desconocimiento_disciplina": "Di que no sabes del tema. En física o química prefiere 'no me acuerdo'. Breve.",
    "pedir_aclaracion": "Pide una aclaración breve y natural porque no entendiste.",
}


def get_behavior_instruction(comportamiento: str) -> str:
    parts = comportamiento.split("+")
    instructions = []
    for p in parts:
        inst = BEHAVIOR_INSTRUCTIONS.get(p)
        if inst and inst not in instructions:
            instructions.append(inst)
    return " / ".join(instructions) if instructions else "Responde de forma natural y casual."
