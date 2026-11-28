"""
tests_basicos.py – Pruebas sin llamadas a Gemini (MODO_SIMULADO implícito).
"""
import sys
import os
import json
import re

# ── Setup ────────────────────────────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(__file__))
os.environ["MODO_SIMULADO"] = "1"
os.environ["GEMINI_API_KEY"] = "fake"

import classifier as clf
import behavior as beh
import generator as gen

with open("config/parametros.json", encoding="utf-8") as f:
    PARAMS = json.load(f)
with open("config/estilo.json", encoding="utf-8") as f:
    ESTILO = json.load(f)

PASSED = 0
FAILED = 0


def check(desc: str, cond: bool):
    global PASSED, FAILED
    if cond:
        print(f"  OK  {desc}")
        PASSED += 1
    else:
        print(f"FAIL  {desc}")
        FAILED += 1


# ── 1. Fallback del clasificador ─────────────────────────────────────────────
print("\n=== 1. Clasificador (fallback por palabras clave) ===")

def kw(text):
    return clf.classify(text, [], None, "fake", True)["categorias"]

check("hola -> saludo",        "saludo" in kw("hola"))
check("bye -> despedida",      "despedida" in kw("bye"))
check("¿cuánto es 15 por 3? -> aritmetica",  "aritmetica" in kw("cuánto es 15 por 3"))
check("24+7 -> aritmetica",    "aritmetica" in kw("24+7"))
check("5 * 12 -> aritmetica",  "aritmetica" in kw("5 * 12"))
check("transformada de Laplace -> mate_avanzada",
      "mate_control_electronica_avanzada" in kw("transformada de Laplace"))
check("¿eres una IA? -> pregunta_si_es_bot",
      "pregunta_si_es_bot" in kw("eres una IA"))
check("¿eres una persona real? -> pregunta_si_es_bot",
      "pregunta_si_es_bot" in kw("eres una persona real"))
check("¿eres una máquina? -> pregunta_si_es_bot",
      "pregunta_si_es_bot" in kw("eres una máquina"))
check("¿qué estudias? -> identidad",
      "identidad" in kw("qué estudias"))
check('"qué haces" NO es identidad (es casual)',
      "identidad" not in kw("qué haces"))
check('"tiempo libre" NO es clima',
      "clima_hora_noticias" not in kw("tiempo libre"))
check('"área de trabajo" NO es geometría',
      "algebra_geometria" not in kw("cuál es tu área de trabajo"))
check("ok -> casual",          "casual" in kw("ok"))
check("jaja -> casual",        "casual" in kw("jaja"))

# ── 2. Nombre del usuario ─────────────────────────────────────────────────────
print("\n=== 2. Extracción de nombre ===")

_NAME_RE = re.compile(
    r"(?:me\s+llamo|mi\s+nombre\s+es|puedes\s+llamarme)\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,})"
)

def nombre_kw(text):
    m = _NAME_RE.search(text)
    return m.group(1) if m else None

check('"me llamo Carlos" -> Carlos', nombre_kw("me llamo Carlos") == "Carlos")
check('"mi nombre es Ana" -> Ana',   nombre_kw("mi nombre es Ana") == "Ana")
check('"soy estudiante" -> None',    nombre_kw("soy estudiante") is None)
check('"soy muy feliz" -> None',     nombre_kw("soy muy feliz") is None)
check('"soy Carlos" -> None (soy no cuenta)', nombre_kw("soy Carlos") is None)

# ── 3. Lógica _actualizar_nombre en app ───────────────────────────────────────
print("\n=== 3. No sobrescribir nombre ya guardado ===")

# Importar solo la función (sin arrancar el servidor completo)
import importlib, types
app_mod = importlib.import_module("app")
_actualizar_nombre = app_mod._actualizar_nombre
_EXPLICIT_NAME_RE = app_mod._EXPLICIT_NAME_RE

sd_a = {"nombre_usuario": None}
_actualizar_nombre(sd_a, "Carlos", "carlos")
check("Sin nombre guardado: detectado por Gemini se guarda", sd_a["nombre_usuario"] == "Carlos")

sd_b = {"nombre_usuario": "Carlos"}
_actualizar_nombre(sd_b, "Ana", "jaja")  # sin frase explícita
check("Con nombre guardado, sin frase explícita: NO sobrescribe", sd_b["nombre_usuario"] == "Carlos")

sd_c = {"nombre_usuario": "Carlos"}
_actualizar_nombre(sd_c, "Ana", "me llamo Ana")  # frase explícita
check("Con nombre guardado, frase 'me llamo X': SÍ sobrescribe", sd_c["nombre_usuario"] == "Ana")

# ── 4. Retardos de behavior.py ────────────────────────────────────────────────
print("\n=== 4. Rangos de retardo (factor 1.0) ===")

FACTOR = 1.0

for _ in range(30):
    b = beh.decide(["saludo"], PARAMS, FACTOR)
    check_delay = 5 * 0.7 <= b["delay_seg"] <= 5 * 1.3
# Solo reporta la última
check("saludo delay en [3.5, 6.5]", check_delay)

min_checks_arit = []
for _ in range(30):
    b = beh.decide(["aritmetica"], PARAMS, FACTOR)
    min_checks_arit.append(b["delay_seg"] >= 10.0)
check("aritmetica delay siempre >= 10 s", all(min_checks_arit))

min_checks_alg = []
for _ in range(30):
    b = beh.decide(["algebra_geometria"], PARAMS, FACTOR)
    min_checks_alg.append(b["delay_seg"] >= 30.0)
check("algebra_geometria delay siempre >= 30 s", all(min_checks_alg))

pereza_counts = {"pereza_avanzada": 0, "responder_avanzada": 0}
for _ in range(100):
    b = beh.decide(["mate_control_electronica_avanzada"], PARAMS, FACTOR)
    for k in pereza_counts:
        if k in b["comportamiento"]:
            pereza_counts[k] += 1
check("mate_avanzada: pereza ~80% (60-95%)", 60 <= pereza_counts["pereza_avanzada"] <= 95)

# ── 5. Error de dedo no cambia números ────────────────────────────────────────
print("\n=== 5. Error de dedo no toca números ===")

def has_number_change(original: str, modified: str) -> bool:
    orig_nums = re.findall(r"\d+", original)
    mod_nums  = re.findall(r"\d+", modified)
    return orig_nums != mod_nums

sample = "cuánto es 42 más 15 wey"
prob_typo = 1.0  # siempre aplica para el test
changed_number = False
for _ in range(50):
    result = gen._apply_typo(sample, prob_typo)
    if has_number_change(sample, result):
        changed_number = True
        break
check("Error de dedo no modifica números", not changed_number)

# ── Resumen ───────────────────────────────────────────────────────────────────
print(f"\n{'='*40}")
print(f"Resultado: {PASSED} pasados, {FAILED} fallados")
sys.exit(0 if FAILED == 0 else 1)
