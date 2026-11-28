"""Catálogo pedagógico: la única fuente de rúbrica, materias, niveles y ayudas.

El front lo consume desde `GET /api/v1/catalogo`; no define estos valores.
"""

from app.models import Materia

# Cada criterio de la rúbrica es también un campo de la propuesta del alumno.
CRITERIOS = [
    {
        "clave": "comprension", "nombre": "Comprensión", "habilidad": "Comprensión del problema",
        "maximo": 2, "campo": "Qué pide el reto",
        "ayuda": "Escribe con tus palabras qué debes resolver.",
        "pista": "Escriban con sus palabras qué pregunta deben responder.",
    },
    {
        "clave": "datos", "nombre": "Datos", "habilidad": "Uso de datos",
        "maximo": 2, "campo": "Datos que usarás",
        "ayuda": "Anota las cantidades, información o evidencias relevantes.",
        "pista": "¿Qué dato del enunciado cambia su decisión? ¿Qué necesitan verificar?",
    },
    {
        "clave": "operaciones", "nombre": "Operaciones", "habilidad": "Operaciones y estrategia",
        "maximo": 3, "campo": "Estrategia, operaciones o pasos",
        "ayuda": "Describe qué harías, en qué orden y por qué.",
        "pista": "Elijan un primer paso y expliquen por qué los acerca a la respuesta.",
    },
    {
        "clave": "conclusion", "nombre": "Conclusión", "habilidad": "Conclusión y justificación",
        "maximo": 3, "campo": "Resultado esperado o conclusión",
        "ayuda": "Escribe qué esperas obtener y cómo lo comprobarías.",
        "pista": "Escriban qué esperan obtener y cómo lo comprobarían.",
    },
]
PISTA_FINAL = "¿Qué dato respalda su conclusión? Compárenla con otra opción antes de entregarla."

NIVELES = ("Bajo", "Medio-bajo", "Medio", "Alto")
CORTES_NIVEL = (0, 45, 60, 75)  # puntaje mínimo (0-100) de cada nivel

AYUDAS = [
    {"clave": "none", "nombre": "Sin asistente"},
    {"clave": "hints", "nombre": "Solo pistas"},
    {"clave": "calculator", "nombre": "Pistas y calculadora"},
]

MODALIDADES = ["Individual", "Por equipos"]


def catalogo(periodo_actual: str) -> dict:
    return {
        "criterios": [
            {k: c[k] for k in ("clave", "nombre", "habilidad", "maximo", "campo", "ayuda")} for c in CRITERIOS
        ],
        "puntaje_maximo": sum(c["maximo"] for c in CRITERIOS),
        "materias": [m.value for m in Materia],
        "niveles": [{"nombre": n, "minimo": m} for n, m in zip(NIVELES, CORTES_NIVEL)],
        "ayudas": AYUDAS,
        "modalidades": MODALIDADES,
        "periodo_actual": periodo_actual,
    }
