"""Reel frame renderer, runnable as an isolated worker process.

``python -I render.py`` reads a JSON plan from stdin and writes raw RGB24 frames
to stdout (piped straight into ffmpeg). This module must NOT import ``app.*``:
the worker runs with an empty environment, so AI code can't reach settings,
the database or secrets.

Every scene may carry AI-generated drawing code (``render_escena``). Defense in
depth: ``ast`` allowlist validation, restricted builtins, SIGALRM time box per
call, and RLIMIT_AS/RLIMIT_CPU on the worker. If a scene's code fails in any
way, only that scene falls back to a built-in animated template.

Plan format::

    {"width": 720, "height": 1280, "fps": 24, "title": "...", "tail": 0.9,
     "allow_code": true,
     "scenes": [{"tipo": "gancho", "texto": "...", "codigo": "...", "duration": 4.2}]}
"""

from __future__ import annotations

import ast
import json
import math
import signal
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from PIL import Image, ImageDraw, ImageFont

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

Color = tuple[int, int, int]
SceneFn = Callable[[ImageDraw.ImageDraw, float, float, int, int], None]

INK: Color = (15, 23, 42)
WHITE: Color = (255, 255, 255)
YELLOW: Color = (253, 224, 71)

FADE_SECONDS = 0.3
CAPTION_ENTER_SECONDS = 0.35
FRAME_TIMEOUT = 0.5  # seconds per AI call; one miss sends the scene to its template
SMOKE_TIMEOUT = 1.0
MAX_CODE_CHARS = 6000
MAX_AST_NODES = 4000
MAX_RANGE = 2000

SCENE_LABELS = {
    "gancho": "¿SABÍAS QUE...?",
    "contexto": "PONTE EN CONTEXTO",
    "explicacion": "ASÍ FUNCIONA",
    "ejemplo": "EJEMPLO",
    "dato": "DATO CURIOSO",
    "cierre": "TU RETO",
}


# Drawing helpers (also exposed to AI code) ----------------------------------
@lru_cache(maxsize=96)
def fuente(size: float) -> ImageFont.FreeTypeFont:
    size = int(max(8, min(size, 320)))
    try:
        return ImageFont.truetype(FONT_BOLD, size)
    except OSError:
        return ImageFont.load_default(size)


def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, value))


def lerp(a: float, b: float, p: float) -> float:
    return a + (b - a) * p


def ease(p: float) -> float:
    """Smoothstep 0..1, for entrances and movements that don't look robotic."""
    p = clamp(p)
    return p * p * (3 - 2 * p)


def mezclar(c1: Color, c2: Color, p: float) -> Color:
    return tuple(int(lerp(x, y, clamp(p))) for x, y in zip(c1, c2))


def fondo(draw: ImageDraw.ImageDraw, c1: Color, c2: Color) -> None:
    """Full-canvas vertical gradient from ``c1`` (top) to ``c2`` (bottom)."""
    width, height = draw.im.size
    bands = 48
    for i in range(bands):
        y0 = height * i / bands
        draw.rectangle(
            [0, y0, width, y0 + height / bands + 1], fill=mezclar(c1, c2, i / (bands - 1))
        )


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: float):
    lines: list[str] = []
    for word in text.split():
        candidate = f"{lines[-1]} {word}" if lines else word
        if lines and draw.textlength(candidate, font=font) <= max_w:
            lines[-1] = candidate
        else:
            lines.append(word)
    return lines or [""]


def texto(
    draw: ImageDraw.ImageDraw,
    txt: Any,
    x: float,
    y: float,
    size: float,
    color: Color = WHITE,
    ancho_max: float | None = None,
) -> None:
    """Centered, auto-wrapped text block around (x, y)."""
    font = fuente(size)
    lines = _wrap(draw, str(txt), font, ancho_max or draw.im.size[0] * 0.85)
    line_h = size * 1.15
    y0 = y - line_h * (len(lines) - 1) / 2
    for i, line in enumerate(lines):
        draw.text((x, y0 + i * line_h), line, font=font, fill=color, anchor="mm")


def estrella(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    color: Color,
    puntas: int = 5,
    giro: float = 0.0,
) -> None:
    points = []
    for i in range(int(clamp(puntas, 3, 12)) * 2):
        radius = r if i % 2 == 0 else r * 0.45
        angle = giro + math.pi * i / puntas - math.pi / 2
        points.append((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    draw.polygon(points, fill=color)


def flecha(
    draw: ImageDraw.ImageDraw,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    color: Color,
    grosor: float = 8,
) -> None:
    draw.line([(x0, y0), (x1, y1)], fill=color, width=int(max(1, grosor)))
    angle = math.atan2(y1 - y0, x1 - x0)
    head = grosor * 3
    draw.polygon(
        [
            (x1 + math.cos(angle) * head * 0.6, y1 + math.sin(angle) * head * 0.6),
            (x1 + math.cos(angle + 2.4) * head, y1 + math.sin(angle + 2.4) * head),
            (x1 + math.cos(angle - 2.4) * head, y1 + math.sin(angle - 2.4) * head),
        ],
        fill=color,
    )


HELPERS: dict[str, Any] = {
    "math": math,
    "fuente": fuente,
    "texto": texto,
    "fondo": fondo,
    "estrella": estrella,
    "flecha": flecha,
    "lerp": lerp,
    "ease": ease,
    "clamp": clamp,
    "mezclar": mezclar,
}


# Built-in templates (no AI, or AI scene failed) -----------------------------
PALETTES: list[tuple[Color, Color, Color]] = [
    ((76, 29, 149), (30, 64, 175), YELLOW),
    ((14, 116, 144), (8, 47, 73), (251, 146, 60)),
    ((190, 24, 93), (88, 28, 135), (134, 239, 172)),
    ((21, 128, 61), (20, 83, 45), (250, 204, 21)),
    ((234, 88, 12), (124, 45, 18), WHITE),
    ((30, 64, 175), (15, 23, 42), (244, 114, 182)),
]


def _confeti(draw, t: float, width: int, height: int, colors: list[Color], n: int = 26) -> None:
    s = width / 720
    for i in range(n):
        x = (i * 97 + math.sin(t * 2 + i) * 30 * s) % width
        y = (t * (140 + (i * 37) % 120) * s + i * 211 * s) % (height * 0.7)
        size = (8 + i % 4 * 3) * s
        draw.rectangle([x, y, x + size, y + size * 1.6], fill=colors[i % len(colors)])


def _tpl_pregunta(draw, t, p, width, height, pal) -> None:
    c1, c2, accent = pal
    fondo(draw, c1, c2)
    s, cx, cy = width / 720, width / 2, height * 0.41
    for i in range(12):
        a = t * 0.6 + i * math.pi / 6
        draw.polygon(
            [
                (cx, cy),
                (cx + math.cos(a - 0.09) * height, cy + math.sin(a - 0.09) * height),
                (cx + math.cos(a + 0.09) * height, cy + math.sin(a + 0.09) * height),
            ],
            fill=mezclar(c1, accent, 0.18),
        )
    pulse = 1 + 0.06 * math.sin(t * 4)
    r = 160 * s * pulse * ease(p * 6)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent)
    texto(draw, "?", cx, cy + 6 * s, 230 * s * pulse * ease(p * 6) + 1, color=c1)


def _tpl_burbujas(draw, t, p, width, height, pal) -> None:
    c1, c2, accent = pal
    fondo(draw, c1, c2)
    s = width / 720
    for i in range(16):
        r = (16 + (i * 37) % 48) * s
        x = (i * 131 * s) % width
        y = height * 0.68 - ((t * (60 + i * 9) + i * 97) * s) % (height * 0.55)
        draw.ellipse([x - r, y - r, x + r, y + r], outline=accent, width=int(4 * s) + 1)
        draw.ellipse([x - r * 0.5, y - r * 0.6, x - r * 0.2, y - r * 0.3], fill=WHITE)
    cx, cy, r = width / 2, height * 0.41, 150 * s
    wobble = math.sin(t * 2) * 0.15
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=WHITE, width=int(18 * s) + 1)
    hx, hy = cx + math.cos(0.8 + wobble) * r, cy + math.sin(0.8 + wobble) * r
    draw.line([(hx, hy), (hx + 110 * s, hy + 110 * s)], fill=WHITE, width=int(30 * s) + 1)


def _tpl_pasos(draw, t, p, width, height, pal) -> None:
    c1, c2, accent = pal
    fondo(draw, c1, c2)
    s, cy = width / 720, height * 0.41
    xs = [width * 0.2, width * 0.5, width * 0.8]
    for i, x in enumerate(xs):
        appear = ease((p - i * 0.22) * 4)
        if appear <= 0:
            continue
        r = 85 * s * appear
        y = cy + math.sin(t * 3 + i) * 12 * s
        draw.ellipse([x - r, y - r, x + r, y + r], fill=accent if i == 2 else WHITE)
        texto(draw, i + 1, x, y, 90 * s * appear + 1, color=c1)
        if i < 2 and ease((p - i * 0.22 - 0.12) * 4) > 0.5:
            flecha(draw, x + 95 * s, y, xs[i + 1] - 105 * s, cy, WHITE, 8 * s)


def _tpl_idea(draw, t, p, width, height, pal) -> None:
    c1, c2, accent = pal
    fondo(draw, c1, c2)
    s, cx, cy = width / 720, width / 2, height * 0.38
    for k in range(3):
        r = (170 + k * 60 + 20 * math.sin(t * 3 + k)) * s
        draw.ellipse(
            [cx - r, cy - r, cx + r, cy + r],
            outline=mezclar(accent, c1, 0.4 + k * 0.2),
            width=int(6 * s) + 1,
        )
    for i in range(10):
        a = i * math.pi / 5 + t * 0.4
        r0, r1 = 140 * s, (190 + 20 * math.sin(t * 6 + i)) * s
        draw.line(
            [
                (cx + math.cos(a) * r0, cy + math.sin(a) * r0),
                (cx + math.cos(a) * r1, cy + math.sin(a) * r1),
            ],
            fill=accent,
            width=int(10 * s) + 1,
        )
    r = 115 * s
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent)
    draw.rounded_rectangle(
        [cx - 55 * s, cy + 95 * s, cx + 55 * s, cy + 190 * s], radius=int(18 * s), fill=WHITE
    )


def _tpl_estrellas(draw, t, p, width, height, pal) -> None:
    c1, c2, accent = pal
    fondo(draw, c1, c2)
    s = width / 720
    for i in range(9):
        x = width * (0.1 + (i * 0.37) % 0.8)
        y = height * (0.18 + (i * 0.23) % 0.45)
        estrella(
            draw, x, y, (20 + i % 3 * 10) * s * (1 + 0.3 * math.sin(t * 5 + i)), WHITE, giro=t + i
        )
    pulse = 1 + 0.08 * math.sin(t * 5)
    estrella(draw, width / 2, height * 0.41, 190 * s * pulse * ease(p * 5), accent, giro=t * 0.5)
    texto(draw, "!", width / 2, height * 0.42, 150 * s * ease(p * 5) + 1, color=c1)


def _tpl_meta(draw, t, p, width, height, pal) -> None:
    c1, c2, accent = pal
    fondo(draw, c1, c2)
    s, cx, cy = width / 720, width / 2, height * 0.41
    _confeti(draw, t, width, height, [accent, WHITE, YELLOW, (244, 114, 182)])
    r = 170 * s * ease(p * 4)
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=WHITE)
    draw_p = ease((p - 0.15) * 2.5)
    a, b, c = (cx - 80 * s, cy), (cx - 20 * s, cy + 65 * s), (cx + 95 * s, cy - 70 * s)
    if draw_p > 0:
        first = min(1.0, draw_p * 2)
        mid = (lerp(a[0], b[0], first), lerp(a[1], b[1], first))
        draw.line([a, mid], fill=c1, width=int(30 * s) + 1)
    if draw_p > 0.5:
        second = (draw_p - 0.5) * 2
        end = (lerp(b[0], c[0], second), lerp(b[1], c[1], second))
        draw.line([b, end], fill=c1, width=int(30 * s) + 1)


TEMPLATES = {
    "gancho": _tpl_pregunta,
    "contexto": _tpl_burbujas,
    "explicacion": _tpl_pasos,
    "ejemplo": _tpl_idea,
    "dato": _tpl_estrellas,
    "cierre": _tpl_meta,
}
TEMPLATE_CYCLE = [_tpl_pregunta, _tpl_burbujas, _tpl_pasos, _tpl_idea, _tpl_estrellas, _tpl_meta]


def template_for(tipo: str | None, index: int) -> SceneFn:
    tpl = TEMPLATES.get(tipo or "", TEMPLATE_CYCLE[index % len(TEMPLATE_CYCLE)])
    palette = PALETTES[index % len(PALETTES)]
    return lambda draw, t, p, width, height: tpl(draw, t, p, width, height, palette)


# Sandbox for AI scene code ---------------------------------------------------
class SceneTimeout(Exception):
    pass


@contextmanager
def time_limit(seconds: float) -> Iterator[None]:
    """SIGALRM-based time box. Only possible on the main thread (the worker)."""
    usable = hasattr(signal, "setitimer") and threading.current_thread() is threading.main_thread()
    if not usable:
        yield
        return

    def _raise(signum, frame):
        raise SceneTimeout()

    previous = signal.signal(signal.SIGALRM, _raise)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _safe_range(*args: int) -> range:
    r = range(*args)
    if len(r) > MAX_RANGE:
        raise ValueError("range demasiado grande")
    return r


SAFE_BUILTINS: dict[str, Any] = {
    "range": _safe_range,
    **{
        fn.__name__: fn
        for fn in (
            len,
            min,
            max,
            abs,
            round,
            int,
            float,
            str,
            bool,
            list,
            tuple,
            dict,
            enumerate,
            zip,
            sum,
            sorted,
            reversed,
            any,
            all,
        )
    },
}

_BANNED_NODES = tuple(
    getattr(ast, name)
    for name in (
        "Import",
        "ImportFrom",
        "While",
        "ClassDef",
        "AsyncFunctionDef",
        "Await",
        "Yield",
        "YieldFrom",
        "Global",
        "Nonlocal",
        "With",
        "AsyncWith",
        "AsyncFor",
        "Delete",
        "Raise",
        "Try",
        "TryStar",
        "Match",
    )
    if hasattr(ast, name)
)
# Introspection attributes that lead back to frames, globals or builtins.
_BANNED_ATTR_PREFIXES = ("_", "gi_", "f_", "co_", "tb_", "cr_", "ag_")
_BANNED_ATTRS = frozenset({"format", "format_map", "mro"})


def is_safe_code(tree: ast.Module) -> bool:
    """Allowlist-style check of AI code. Rejects anything outside plain drawing math."""
    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_AST_NODES:
        return False
    for stmt in tree.body:
        if isinstance(stmt, ast.Expr) and not isinstance(stmt.value, ast.Constant):
            return False  # no top-level calls at definition time
        if not isinstance(stmt, (ast.FunctionDef, ast.Assign, ast.Expr)):
            return False
    if not any(isinstance(s, ast.FunctionDef) and s.name == "render_escena" for s in tree.body):
        return False
    for node in nodes:
        if isinstance(node, _BANNED_NODES):
            return False
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            return False
        if isinstance(node, (ast.FunctionDef, ast.arg)):
            name = node.name if isinstance(node, ast.FunctionDef) else node.arg
            if name.startswith("_"):
                return False
        if isinstance(node, ast.Attribute) and (
            node.attr.startswith(_BANNED_ATTR_PREFIXES) or node.attr in _BANNED_ATTRS
        ):
            return False
        if isinstance(node, ast.Constant):
            value = node.value
            if isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) > 1e6:
                return False
            if isinstance(value, (str, bytes)) and len(value) > 300:
                return False
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, (ast.LShift, ast.RShift)):
                return False
            if isinstance(node.op, ast.Pow) and not (
                isinstance(node.right, ast.Constant)
                and isinstance(node.right.value, (int, float))
                and abs(node.right.value) <= 8
            ):
                return False
    return True


def _has_content(img: Image.Image) -> bool:
    colors = img.getcolors(maxcolors=2)
    return colors is None or len(colors) > 1


def compile_scene_code(code: str | None, width: int, height: int) -> SceneFn | None:
    """Return the AI ``render_escena`` if it is safe, fast and draws something."""
    if not code or len(code) > MAX_CODE_CHARS:
        return None
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return None
    if not is_safe_code(tree):
        return None
    namespace: dict[str, Any] = {"__builtins__": SAFE_BUILTINS, **HELPERS}
    try:
        with time_limit(SMOKE_TIMEOUT):
            exec(compile(tree, "<escena>", "exec"), namespace)  # noqa: S102 (sandboxed)
        fn = namespace.get("render_escena")
        if not callable(fn):
            return None
        drew = False
        for t, p in ((0.0, 0.0), (1.5, 0.5), (3.0, 1.0)):
            img = Image.new("RGB", (width, height))
            with time_limit(SMOKE_TIMEOUT):
                fn(ImageDraw.Draw(img), t, p, width, height)
            drew = drew or _has_content(img)
    except Exception:
        return None
    return fn if drew else None


class SceneRenderer:
    """Draws one scene; on the first AI failure it switches to the template for good."""

    def __init__(self, ai_fn: SceneFn | None, fallback: SceneFn, label: str) -> None:
        self.ai_fn = ai_fn
        self.fallback = fallback
        self.label = label
        self.used_fallback = ai_fn is None

    def draw(self, draw: ImageDraw.ImageDraw, t: float, p: float, width: int, height: int) -> None:
        if self.ai_fn is not None:
            try:
                with time_limit(FRAME_TIMEOUT):
                    self.ai_fn(draw, t, p, width, height)
                return
            except Exception as exc:
                log(f"{self.label}: código IA falló en t={t:.2f} ({type(exc).__name__}); plantilla")
                self.ai_fn = None
                self.used_fallback = True
                draw.rectangle([0, 0, width, height], fill=(0, 0, 0))
        self.fallback(draw, t, p, width, height)


# Overlay: title, caption, scene label, progress (always legible) -------------
def _overlay(
    draw: ImageDraw.ImageDraw,
    title: str,
    scene: dict,
    t_scene: float,
    progress: float,
    width: int,
    height: int,
) -> None:
    s = width / 720
    # Title pill.
    font = fuente(34 * s)
    lines = _wrap(draw, title, font, width * 0.78)[:2]
    pill_h = (28 + 42 * len(lines)) * s
    draw.rounded_rectangle(
        [width * 0.06, height * 0.03, width * 0.94, height * 0.03 + pill_h],
        radius=int(pill_h / 2),
        fill=INK,
    )
    for i, line in enumerate(lines):
        draw.text(
            (width / 2, height * 0.03 + (35 + 42 * i) * s), line, font=font, fill=WHITE, anchor="mm"
        )

    # Caption with slide-up entrance.
    size = 60 * s
    while True:
        font = fuente(size)
        lines = _wrap(draw, scene.get("texto", ""), font, width * 0.78)
        if len(lines) <= 3 or size <= 34 * s:
            break
        size -= 6 * s
    line_h = size * 1.2
    pad = 34 * s
    box_h = pad * 2 + line_h * len(lines)
    dy = (1 - ease(t_scene / CAPTION_ENTER_SECONDS)) * 80 * s
    y0 = height * 0.805 - box_h / 2 + dy
    x0, x1 = width * 0.07, width * 0.93
    draw.rounded_rectangle(
        [x0 + 8 * s, y0 + 10 * s, x1 + 8 * s, y0 + box_h + 10 * s], radius=int(40 * s), fill=INK
    )
    draw.rounded_rectangle([x0, y0, x1, y0 + box_h], radius=int(40 * s), fill=WHITE)
    for i, line in enumerate(lines):
        draw.text(
            (width / 2, y0 + pad + line_h * (i + 0.5)), line, font=font, fill=INK, anchor="mm"
        )

    label = SCENE_LABELS.get(scene.get("tipo") or "")
    if label:
        font = fuente(30 * s)
        w = draw.textlength(label, font=font) + 44 * s
        ly = y0 - 26 * s
        draw.rounded_rectangle(
            [width / 2 - w / 2, ly - 24 * s, width / 2 + w / 2, ly + 24 * s],
            radius=int(24 * s),
            fill=YELLOW,
        )
        draw.text((width / 2, ly), label, font=font, fill=INK, anchor="mm")

    # Watermark + global progress bar.
    draw.text(
        (width / 2, height * 0.945), "Aula de Retos", font=fuente(28 * s), fill=WHITE, anchor="mm"
    )
    bar_y = height * 0.975
    draw.rounded_rectangle(
        [width * 0.1, bar_y - 5 * s, width * 0.9, bar_y + 5 * s], radius=int(5 * s) + 1, fill=INK
    )
    draw.rounded_rectangle(
        [width * 0.1, bar_y - 5 * s, width * (0.1 + 0.8 * clamp(progress)), bar_y + 5 * s],
        radius=int(5 * s) + 1,
        fill=YELLOW,
    )


# Frame loop -------------------------------------------------------------------
def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def build_renderers(plan: dict) -> list[SceneRenderer]:
    width, height = plan["width"], plan["height"]
    renderers = []
    for i, scene in enumerate(plan["scenes"]):
        ai_fn = None
        if plan.get("allow_code", True) and scene.get("codigo"):
            ai_fn = compile_scene_code(scene["codigo"], width, height)
            if ai_fn is None:
                log(f"escena {i + 1}: código IA rechazado; plantilla")
        renderers.append(
            SceneRenderer(ai_fn, template_for(scene.get("tipo"), i), f"escena {i + 1}")
        )
    return renderers


def iter_frames(plan: dict) -> Iterator[bytes]:
    width, height, fps = plan["width"], plan["height"], plan["fps"]
    scenes = plan["scenes"]
    durations = [float(sc["duration"]) for sc in scenes]
    durations[-1] += float(plan.get("tail", 0.0))
    total_frames = sum(max(1, round(d * fps)) for d in durations)
    renderers = build_renderers(plan)
    fade = max(1, round(FADE_SECONDS * fps))
    title = str(plan.get("title", ""))

    done = 0
    previous: Image.Image | None = None
    for scene, renderer, duration in zip(scenes, renderers, durations):
        n = max(1, round(duration * fps))
        img = None
        for f in range(n):
            t = f / fps
            img = Image.new("RGB", (width, height))
            draw = ImageDraw.Draw(img)
            renderer.draw(draw, t, f / max(1, n - 1), width, height)
            _overlay(draw, title, scene, t, (done + f) / total_frames, width, height)
            if previous is not None and f < fade:
                img = Image.blend(previous, img, (f + 1) / (fade + 1))
            yield img.tobytes()
        done += n
        previous = img


def _limit_resources() -> None:
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (1536 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (300, 300))
    except (ImportError, ValueError, OSError):
        pass


def main() -> int:
    _limit_resources()
    plan = json.loads(sys.stdin.buffer.read())
    out = sys.stdout.buffer
    try:
        for frame in iter_frames(plan):
            out.write(frame)
        out.flush()
    except BrokenPipeError:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
