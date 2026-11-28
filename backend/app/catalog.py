"""Pedagogical catalog: single source of the rubric, subjects, levels and activity options.

The frontend reads it from ``GET /api/v1/catalog``; it never defines these values.
User-facing labels are in Spanish (es-MX).
"""

SUBJECTS = ["Matemáticas", "Ciencias", "Lengua"]

# Each rubric criterion is also a field of the student's proposal.
CRITERIA = [
    {
        "key": "understanding", "name": "Comprensión", "skill": "Comprensión del problema",
        "max": 2, "field": "Qué pide el reto",
        "help": "Escribe con tus palabras qué debes resolver.",
        "hint": "Escriban con sus palabras qué pregunta deben responder.",
    },
    {
        "key": "data", "name": "Datos", "skill": "Uso de datos",
        "max": 2, "field": "Datos que usarás",
        "help": "Anota las cantidades, información o evidencias relevantes.",
        "hint": "¿Qué dato del enunciado cambia su decisión? ¿Qué necesitan verificar?",
    },
    {
        "key": "strategy", "name": "Operaciones", "skill": "Operaciones y estrategia",
        "max": 3, "field": "Estrategia, operaciones o pasos",
        "help": "Describe qué harías, en qué orden y por qué.",
        "hint": "Elijan un primer paso y expliquen por qué los acerca a la respuesta.",
    },
    {
        "key": "conclusion", "name": "Conclusión", "skill": "Conclusión y justificación",
        "max": 3, "field": "Resultado esperado o conclusión",
        "help": "Escribe qué esperas obtener y cómo lo comprobarías.",
        "hint": "Escriban qué esperan obtener y cómo lo comprobarían.",
    },
]
RUBRIC: dict[str, int] = {c["key"]: c["max"] for c in CRITERIA}
MAX_SCORE = sum(RUBRIC.values())
FINAL_HINT = "¿Qué dato respalda su conclusión? Compárenla con otra opción antes de entregarla."

LEVELS = ("Bajo", "Medio-bajo", "Medio", "Alto")
LEVEL_MINIMUMS = (0, 45, 60, 75)  # minimum 0-100 score of each level
NO_DATA = "Sin datos"

AIDS = [
    {"key": "none", "name": "Sin asistente"},
    {"key": "hints", "name": "Solo pistas"},
    {"key": "calculator", "name": "Pistas y calculadora"},
]
MODES = ["Individual", "Por equipos"]


def catalog(current_period: str) -> dict:
    return {
        "criteria": [
            {k: c[k] for k in ("key", "name", "skill", "max", "field", "help")} for c in CRITERIA
        ],
        "max_score": MAX_SCORE,
        "subjects": SUBJECTS,
        "levels": [{"name": n, "min": m} for n, m in zip(LEVELS, LEVEL_MINIMUMS)],
        "aids": AIDS,
        "modes": MODES,
        "current_period": current_period,
    }
