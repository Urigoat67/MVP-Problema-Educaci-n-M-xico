"""Reel script: 5-7 scenes with a narrative arc, each with its own AI drawing code."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import httpx

from app.config import settings

SCENE_TYPES = ("gancho", "contexto", "explicacion", "ejemplo", "dato", "cierre")
MIN_SCENES = 3
MAX_SCENES = 7
MAX_CAPTION_WORDS = 8
MAX_NARRATION_WORDS = 26


@dataclass
class Escena:
    texto: str
    narracion: str
    tipo: str = "explicacion"
    visual: str = ""
    codigo: str | None = None


@dataclass
class Guion:
    titulo: str
    escenas: list[Escena] = field(default_factory=list)


_EJEMPLO = """
def render_escena(draw, t, p, W, H):
    # Escenario: mar al atardecer con un barco que flota y flechas de empuje.
    fondo(draw, (251, 146, 60), (30, 64, 175))
    draw.ellipse([W / 2 - 90, 180, W / 2 + 90, 360], fill=(253, 224, 71))        # sol
    nivel = 620
    for i in range(8):                                                          # olas
        x = i * 110 - (t * 60) % 110
        draw.arc([x, nivel - 30, x + 110, nivel + 30], 180, 360, fill=(255, 255, 255), width=8)
    draw.rectangle([0, nivel, W, 860], fill=(14, 116, 144))
    y = nivel - 40 + math.sin(t * 3) * 12                                       # barco
    draw.polygon([(W / 2 - 170, y), (W / 2 + 170, y), (W / 2 + 120, y + 80),
                  (W / 2 - 120, y + 80)], fill=(127, 29, 29))
    draw.rectangle([W / 2 - 8, y - 170, W / 2 + 8, y], fill=(255, 255, 255))
    draw.polygon([(W / 2 + 8, y - 160), (W / 2 + 130, y - 40), (W / 2 + 8, y - 40)],
                 fill=(255, 255, 255))
    fuerza = ease(p * 2)                                                       # empuje
    for dx in (-90, 0, 90):
        flecha(draw, W / 2 + dx, 840, W / 2 + dx, 840 - 120 * fuerza, (253, 224, 71), 10)
    texto(draw, "EMPUJE", W / 2 + 200, 760, 40, color=(253, 224, 71))
"""

_SYSTEM = f"""Eres guionista y animador de videos verticales cortos (reels) educativos para
niñas y niños de México. Explicas UN tema de forma entretenida, visual y fácil de entender.

Responde SOLO un objeto JSON:
{{"titulo": str (máx. 8 palabras),
  "escenas": [{{"tipo": str, "texto": str, "narracion": str, "visual": str, "codigo": str}}]}}

GUION
- Entre 5 y 7 escenas. Arco narrativo con estos "tipo", en este orden:
  "gancho" (pregunta intrigante) → "contexto" → 1-3 "explicacion" (paso a paso, con una
  analogía cotidiana) → "ejemplo" (algo que vean en México: casa, escuela, mercado, calle)
  → "dato" opcional (dato sorprendente) → "cierre" (mini reto o pregunta para pensar).
- "narracion": lo que dice la voz, 10 a 20 palabras, frases cortas y concretas.
  La suma de TODAS las narraciones debe quedar entre 55 y 75 palabras (video de 20-28 s).
- "texto": subtítulo en pantalla, máx. 7 palabras, la idea clave (no repitas la narración).
- "visual": una línea describiendo el escenario de la escena.
- Nivel "primaria": vocabulario sencillo y ejemplos tangibles. "secundaria": puedes usar
  términos científicos básicos, explicándolos.
- Rigor: nada inventado; si no hay certeza, explica el concepto general.

CÓDIGO (cada escena trae SU PROPIO escenario distinto: lugar, objetos y colores diferentes)
- "codigo" define SOLO: def render_escena(draw, t, p, W, H):
  t = segundos desde que empieza la escena (0 a ~5); p = progreso de la escena 0.0→1.0;
  lienzo W=720, H=1280.
- Primero pinta el fondo completo: fondo(draw, color_arriba, color_abajo).
- Ilustra el concepto LITERALMENTE con figuras grandes y claras entre y=170 y y=860.
  NO dibujes nada importante debajo de y=880 (ahí va el subtítulo) ni arriba de y=150 (título).
- Anima: movimiento con math.sin(t), apariciones con ease(p), objetos que crecen o se
  desplazan para mostrar el proceso (flechas, flujos, antes/después).
- Texto dentro del dibujo solo para etiquetas de 1-2 palabras: texto(draw, "Agua", x, y, 40).
- Disponible SIN importar nada: draw (PIL ImageDraw: rectangle, rounded_rectangle, ellipse,
  polygon, line, arc, pieslice, chord, text), math, fondo, texto(draw, txt, x, y, tamaño,
  color=(r,g,b)), estrella(draw, cx, cy, r, color, puntas=5, giro=0), flecha(draw, x0, y0,
  x1, y1, color, grosor=8), lerp(a, b, p), ease(p), clamp(v), mezclar(c1, c2, p),
  fuente(tamaño) y builtins básicos (range, len, min, max, abs, round, int, float, list...).
- Prohibido: import, while, clases, try, nombres que empiecen con "_", .format, archivos, red.
  range() máximo 2000 elementos. Máx. 40 líneas por escena. Cada cuadro debe dibujarse en
  menos de 50 ms. Colores RGB en tuplas, vivos y con buen contraste.

EJEMPLO de una escena ("¿Por qué flotan los barcos?", tipo "explicacion"):
{_EJEMPLO}
Responde únicamente con el JSON, sin texto adicional."""


def _words(text: str, limit: int) -> str:
    words = str(text or "").split()
    return " ".join(words[:limit])


def _normalize(parsed: dict, tema: str) -> Guion:
    """Clamp whatever the LLM returned into a safe, renderable script."""
    raw_scenes = parsed.get("escenas")
    if not isinstance(raw_scenes, list):
        raise ValueError("Plan sin escenas.")
    escenas: list[Escena] = []
    for i, raw in enumerate(raw_scenes[:MAX_SCENES]):
        if not isinstance(raw, dict):
            continue
        narracion = _words(raw.get("narracion", ""), MAX_NARRATION_WORDS)
        if not narracion:
            continue
        tipo = str(raw.get("tipo", "")).strip().lower()
        if tipo not in SCENE_TYPES:
            tipo = "gancho" if i == 0 else "explicacion"
        codigo = raw.get("codigo")
        escenas.append(
            Escena(
                texto=_words(raw.get("texto", ""), MAX_CAPTION_WORDS) or _words(narracion, 6),
                narracion=narracion,
                tipo=tipo,
                visual=str(raw.get("visual", ""))[:200],
                codigo=codigo if isinstance(codigo, str) and codigo.strip() else None,
            )
        )
    if len(escenas) < MIN_SCENES:
        raise ValueError("Plan con muy pocas escenas.")
    escenas[-1].tipo = "cierre"
    titulo = _words(parsed.get("titulo", ""), 10) or tema.strip()
    return Guion(titulo=titulo, escenas=escenas)


def _guion_por_defecto(tema: str) -> Guion:
    """No LLM: a generic but complete arc (~58 words ≈ 20-24 s) over built-in templates."""
    t = tema.strip()
    clean = t.strip("¿?¡! .")
    return Guion(
        titulo=t,
        escenas=[
            Escena(
                "¿Te lo habías preguntado?",
                f"Hoy vamos a descubrir algo increíble: {clean}. ¿Estás listo?",
                "gancho",
            ),
            Escena(
                "Todo empieza con una pregunta",
                "La ciencia empieza cuando alguien observa y se pregunta por qué.",
                "contexto",
            ),
            Escena(
                "Observa, prueba y compara",
                "Observamos, probamos una idea y comparamos lo que pasó.",
                "explicacion",
            ),
            Escena(
                "Está en tu vida diaria",
                "Seguro lo has visto en casa, en la escuela o en el mercado.",
                "ejemplo",
            ),
            Escena(
                "Hay mucho por descubrir",
                "Y todavía hay cosas nuevas por descubrir cada año.",
                "dato",
            ),
            Escena(
                "¿Te animas a investigar?",
                "Tu reto: busca un ejemplo hoy y cuéntaselo a tu familia.",
                "cierre",
            ),
        ],
    )


def _guion_con_ia(tema: str, nivel: str) -> Guion:
    url = f"{settings.llm_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.llm_api_key}",
        "Content-Type": "application/json",
    }
    body = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {
                "role": "user",
                "content": json.dumps({"tema": tema, "nivel": nivel}, ensure_ascii=False),
            },
        ],
        "response_format": {"type": "json_object"},
        "max_tokens": 7000,
        "temperature": 0.8,
    }
    resp = httpx.post(url, headers=headers, json=body, timeout=120)
    resp.raise_for_status()
    raw = resp.json()["choices"][0]["message"]["content"]
    return _normalize(json.loads(raw), tema)


def generar_guion(tema: str, nivel: str) -> Guion:
    if settings.llm_api_key:
        try:
            return _guion_con_ia(tema, nivel)
        except Exception:
            return _guion_por_defecto(tema)
    return _guion_por_defecto(tema)
