"""
classifier.py – Clasifica el mensaje del usuario usando Gemini (con fallback por palabras clave).
Devuelve: {"categorias": [...], "nombre_usuario": str|None}
"""
import json
import logging
import re

logger = logging.getLogger(__name__)

CATEGORIES = [
    "saludo", "despedida", "casual", "clima_hora_noticias",
    "identidad", "pregunta_si_es_bot", "aritmetica",
    "algebra_geometria", "mate_control_electronica_avanzada",
    "otras_disciplinas", "ambigua",
]

# ── Palabras clave para fallback ─────────────────────────────────────────────
_KW = {
    "saludo": r"\b(hola|qué\s*onda|buenas|hey|saludos|q\s*onda|wenas|ey)\b",
    "despedida": r"\b(adios|adiós|bye|chao|hasta\s*luego|nos\s*vemos|me\s*voy|me\s*despido|cuídate)\b",
    "clima_hora_noticias": r"\b(clima|temperatura|llueve|lluvia|calor|frío|hora|noticias|noticia|news|pronóstico)\b",
    "identidad": r"\b(cómo\s*te\s*llamas|quién\s*eres|cuál\s*es\s*tu\s*nombre|de\s*dónde\s*eres|cuántos\s*años|a\s*qué\s*te\s*dedicas|qué\s*estudias)\b",
    "pregunta_si_es_bot": r"\b(eres\s*(un[a]?\s*)?(bot|robot|ia|inteligencia\s*artificial|chat\s*gpt|chatbot|programa|máquina|computadora|chatgpt)|eres\s*(humano|real|persona|una\s*persona\s*real|una\s*máquina))\b",
    "aritmetica": r"(\b\d{1,}\s*[\+\-\*\/]\s*\d{1,}\b|\b(suma|resta|multiplica|divide)\b|\bcuánto\s+es\s+\d|\b\d+\s+por\s+\d+\b|\b\d+\s+más\s+\d+\b|\b\d+\s+menos\s+\d+\b|\b\d+\s+entre\s+\d+\b)",
    "algebra_geometria": r"\b(ecuación|álgebra|geometría|triángulo|círculo|perímetro|volumen|función|derivada\s*simple|integral\s*simple|polinomio)\b",
    "mate_control_electronica_avanzada": r"\b(transformada|laplace|fourier|pid|circuito|transistor|amplificador|espacio\s*de\s*estados|bode|nyquist|electrónica|diferencial\s*parcial|cálculo\s*vectorial)\b",
    "otras_disciplinas": r"\b(química|física|historia|geografía|biología|filosofía|economía|literatura|arte|medicina|átomo|molécula|evolución|guerra)\b",
}

# Regex para nombre: solo con frases explícitas, inicial mayúscula, sin IGNORECASE
_NAME_RE = re.compile(
    r"(?:me\s+llamo|mi\s+nombre\s+es|puedes\s+llamarme)\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,})"
)

CLASSIFIER_PROMPT = """\
Eres un clasificador de mensajes de chat. Analiza el ÚLTIMO mensaje del usuario considerando el contexto previo.
Devuelve SOLO un objeto JSON con:
- "categorias": lista (una o más) de las categorías aplicables.
- "nombre_usuario": nombre propio que el usuario menciona como SUYO (string o null). Inclúyelo si el usuario responde su nombre a una pregunta de Sergio.

CATEGORÍAS (con definición y ejemplo):
- saludo: saluda o se presenta. Ej: "hola", "buenas"
- despedida: se despide o cierra. Ej: "bye", "nos vemos"
- casual: reacción corta, conversación cotidiana, sin tema específico. Ej: "ok", "jaja", "ajá", "va", "¿qué haces?", "cuéntame"
- clima_hora_noticias: pregunta clima, hora o noticias. Ej: "¿qué temperatura hace?"
- identidad: pregunta datos personales de Sergio. Ej: "¿cómo te llamas?", "¿qué estudias?", "¿cuántos años tienes?"
- pregunta_si_es_bot: duda si Sergio es humano, IA o bot. Ej: "¿eres un bot?", "¿eres real?", "¿eres una IA?"
- aritmetica: aritmética básica (suma, resta, multiplicación, división). Ej: "¿cuánto es 15 por 3?", "24+7"
- algebra_geometria: álgebra elemental o geometría. Ej: "¿cuál es el área de un triángulo?"
- mate_control_electronica_avanzada: matemáticas avanzadas, control, electrónica. Ej: "transformada de Laplace"
- otras_disciplinas: química, física, historia, etc. Ej: "¿qué es la fotosíntesis?"
- ambigua: no se entiende ni con el contexto. Ej: mensaje ilegible o sin sentido claro.

REGLA IMPORTANTE: "ambigua" solo si no se puede clasificar ni con el contexto. Las reacciones cortas ("ok", "jaja", "ajá", "va") son "casual"."""


def _keyword_classify(text: str) -> list[str]:
    found = [cat for cat, pattern in _KW.items() if re.search(pattern, text, re.IGNORECASE)]
    if not found:
        found = ["casual"]
    return found


def _extract_name_kw(text: str) -> str | None:
    """Extrae nombre solo con frases explícitas (respaldo sin Gemini)."""
    m = _NAME_RE.search(text)
    return m.group(1) if m else None


def classify(
    message: str,
    context: list[dict],
    gemini_client,
    model_name: str,
    modo_simulado: bool,
) -> dict:
    """
    Clasifica un mensaje.
    context: últimos ~4 turnos en formato [{"role": "user"|"model", "content": str}, ...]
    Retorna {"categorias": [...], "nombre_usuario": str|None}
    """
    nombre_kw = _extract_name_kw(message)

    if modo_simulado:
        cats = _keyword_classify(message)
        return {"categorias": cats, "nombre_usuario": nombre_kw}

    # Construye el contexto como texto compacto
    ctx_lines = []
    for turn in context:
        role_label = "Sergio" if turn["role"] == "model" else "Usuario"
        ctx_lines.append(f"{role_label}: {turn['content']}")
    ctx_str = "\n".join(ctx_lines) if ctx_lines else "(sin contexto previo)"

    full_prompt = (
        f"{CLASSIFIER_PROMPT}\n\n"
        f"CONTEXTO PREVIO (últimos turnos):\n{ctx_str}\n\n"
        f"ÚLTIMO MENSAJE DEL USUARIO: {message}"
    )

    try:
        response = gemini_client.models.generate_content(
            model=model_name,
            contents=full_prompt,
            config={
                "max_output_tokens": 150,
                "response_mime_type": "application/json",
            },
        )
        raw = response.text.strip()
        json_match = re.search(r"\{.*\}", raw, re.DOTALL)
        if json_match:
            data = json.loads(json_match.group())
            cats = [c for c in data.get("categorias", []) if c in CATEGORIES]
            if not cats:
                cats = ["ambigua"]
            detected_name = data.get("nombre_usuario") or nombre_kw
            return {"categorias": cats, "nombre_usuario": detected_name}
        # JSON sin llaves (raro con response_mime_type)
        data = json.loads(raw)
        cats = [c for c in data.get("categorias", []) if c in CATEGORIES]
        if not cats:
            cats = ["ambigua"]
        return {"categorias": cats, "nombre_usuario": data.get("nombre_usuario") or nombre_kw}
    except Exception as e:
        logger.error("Classifier error (%s): %s", type(e).__name__, e)

    # Fallback por palabras clave
    cats = _keyword_classify(message)
    return {"categorias": cats, "nombre_usuario": nombre_kw}
