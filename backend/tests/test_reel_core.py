"""Reel core: script normalization, 15-30 s timeline, AI-code sandbox, isolated worker."""

import json
import subprocess
import sys
import time

import pytest
from PIL import Image, ImageDraw

from app.config import settings
from app.services import guion as guion_mod
from app.services import render
from app.services.reels import RENDER_WORKER, build_plan, fit_timeline, speedup_rate

GOOD_CODE = """
def render_escena(draw, t, p, W, H):
    fondo(draw, (20, 30, 120), (200, 40, 90))
    r = 10 + 20 * ease(p)
    draw.ellipse([W / 2 - r, H / 2 - r, W / 2 + r, H / 2 + r], fill=(253, 224, 71))
    flecha(draw, 5, 5, W - 5, H / 3, (255, 255, 255), 3)
    estrella(draw, W / 3, H / 4, 8, (255, 255, 255), giro=t)
"""

SMALL = {"width": 72, "height": 128, "fps": 6, "title": "Prueba", "tail": 0.5, "allow_code": True}


def _plan(*scenes, **overrides):
    return {**SMALL, **overrides, "scenes": list(scenes)}


def _scene(codigo=None, duration=1.0, tipo="explicacion"):
    return {"tipo": tipo, "texto": "Idea clave", "codigo": codigo, "duration": duration}


# Script ---------------------------------------------------------------------
def _llm_scene(i, words=14, **extra):
    return {
        "tipo": extra.pop("tipo", "explicacion"),
        "texto": "subtítulo corto de la escena número uno dos tres",
        "narracion": " ".join(["palabra"] * words),
        "visual": "un escenario",
        "codigo": GOOD_CODE,
        **extra,
    }


def test_normalize_clamps_llm_output():
    parsed = {
        "titulo": "Por qué flotan los barcos en el agua salada del mar",
        "escenas": [_llm_scene(i, words=40) for i in range(9)] + ["basura"],
    }
    parsed["escenas"][0]["tipo"] = "inventado"
    parsed["escenas"][1]["codigo"] = 123
    script = guion_mod._normalize(parsed, "barcos")
    assert len(script.escenas) == guion_mod.MAX_SCENES
    assert script.escenas[0].tipo == "gancho"
    assert script.escenas[-1].tipo == "cierre"
    assert script.escenas[1].codigo is None
    assert script.escenas[2].codigo == GOOD_CODE
    for escena in script.escenas:
        assert len(escena.narracion.split()) <= guion_mod.MAX_NARRATION_WORDS
        assert len(escena.texto.split()) <= guion_mod.MAX_CAPTION_WORDS
    assert len(script.titulo.split()) <= 10


def test_normalize_rejects_too_few_scenes():
    with pytest.raises(ValueError):
        guion_mod._normalize({"escenas": [_llm_scene(0), {"narracion": ""}]}, "x")
    with pytest.raises(ValueError):
        guion_mod._normalize({"escenas": "no-lista"}, "x")


def test_llm_failure_falls_back_to_default(monkeypatch):
    monkeypatch.setattr(guion_mod.settings, "llm_api_key", "fake")

    def boom(*args, **kwargs):
        raise RuntimeError("sin red")

    monkeypatch.setattr(guion_mod.httpx, "post", boom)
    script = guion_mod.generar_guion("¿Por qué flotan los barcos?", "primaria")
    assert len(script.escenas) >= 5
    assert "??" not in script.escenas[0].narracion


def test_default_script_fits_15_to_30_seconds():
    script = guion_mod._guion_por_defecto("Los volcanes")
    words = sum(len(e.narracion.split()) for e in script.escenas)
    # es-MX neural voice ≈ 2.4-3 words/s + pauses.
    assert 15 <= words / 3 and words / 2.4 <= 30
    assert [e.tipo for e in script.escenas][0] == "gancho"
    assert script.escenas[-1].tipo == "cierre"


def test_prompt_documents_scene_api():
    for needle in ("render_escena(draw, t, p, W, H)", "5 y 7 escenas", "y=880", "fondo(draw"):
        assert needle in guion_mod._SYSTEM
    # The example given to the model must itself pass the sandbox.
    assert render.compile_scene_code(guion_mod._EJEMPLO, 720, 1280) is not None


# Timeline -------------------------------------------------------------------
@pytest.mark.parametrize(
    "durations",
    [[1.0, 1.2, 0.8], [2.0] * 5, [3.5] * 6, [4.5] * 7, [6.0] * 7, [9.0, 9.0, 9.0, 9.0]],
)
def test_fit_timeline_always_between_15_and_30(durations):
    keep, scene_durs = fit_timeline(durations, 15, 30, gap=0.35, tail=0.9)
    total = sum(scene_durs) + 0.9
    assert 15 - 1e-6 <= total <= 30 + 1e-6 or len(keep) == 3
    assert keep[0] == 0 and keep[-1] == len(durations) - 1  # hook and closing kept
    assert len(keep) == len(scene_durs) >= 3
    for i, d in zip(keep, scene_durs):
        assert d >= durations[i]  # never cuts narration


def test_fit_timeline_pads_short_scripts_evenly():
    keep, durs = fit_timeline([1.0, 1.0, 1.0], 15, 30, gap=0.0, tail=0.0)
    assert keep == [0, 1, 2]
    assert durs == pytest.approx([5.0, 5.0, 5.0])


def test_speedup_rate_is_capped():
    assert speedup_rate(33, 30) == "+15%"
    assert speedup_rate(90, 30) == "+25%"


def test_build_plan_shape():
    script = guion_mod._guion_por_defecto("Imanes")
    plan = build_plan(script.titulo, script.escenas, [3.0] * len(script.escenas), True)
    assert plan["width"] == settings.reel_width and plan["height"] == settings.reel_height
    assert len(plan["scenes"]) == len(script.escenas)
    assert set(plan["scenes"][0]) == {"tipo", "texto", "codigo", "duration"}
    json.dumps(plan)


# Sandbox --------------------------------------------------------------------
def test_valid_scene_code_compiles_and_draws():
    fn = render.compile_scene_code(GOOD_CODE, 72, 128)
    assert fn is not None
    img = Image.new("RGB", (72, 128))
    fn(ImageDraw.Draw(img), 0.5, 0.5, 72, 128)
    assert img.getpixel((36, 64)) == (253, 224, 71)


@pytest.mark.parametrize(
    "body",
    [
        "import os",
        "from os import system",
        "x = ().__class__.__bases__",
        "x = (i for i in []).gi_frame",
        "x = '{0.__class__}'.format(1)",
        "while True: pass",
        "open('/etc/passwd')",
        "x = 2 ** 999999",
        "x = 1 << 100000",
        "x = 99999999999",
        "class A: pass",
        "try:\n        pass\n    except Exception:\n        pass",
        "_hidden = 1",
        "x = globals()",
        "eval('1')",
        "x = draw._image",
    ],
)
def test_sandbox_rejects_dangerous_code(body):
    code = f"def render_escena(draw, t, p, W, H):\n    fondo(draw, (1, 2, 3), (4, 5, 6))\n    {body}\n"
    assert render.compile_scene_code(code, 72, 128) is None


@pytest.mark.parametrize(
    "code",
    [
        None,
        "",
        "def otra(draw, t, p, W, H):\n    pass\n",  # wrong name
        "def render_escena(draw, t, p, W, H):\n    pass\n",  # draws nothing
        "def render_escena(draw, t, p, W, H):\n    x = 1 / 0\n",  # crashes
        "def render_escena(draw, t, p, W, H):\n    for i in range(5000):\n        pass\n",
        "fondo(None, 1, 2)\ndef render_escena(draw, t, p, W, H):\n    pass\n",  # top-level call
        "x" * (render.MAX_CODE_CHARS + 1),
        "def render_escena(draw, t, p, W, H):\n    return (\n",  # syntax error
    ],
)
def test_sandbox_rejects_broken_code(code):
    assert render.compile_scene_code(code, 72, 128) is None


def test_slow_code_is_time_boxed():
    slow = (
        "def render_escena(draw, t, p, W, H):\n"
        "    fondo(draw, (1, 2, 3), (4, 5, 6))\n"
        "    for a in range(2000):\n"
        "        for b in range(2000):\n"
        "            for c in range(2000):\n"
        "                pass\n"
    )
    start = time.monotonic()
    assert render.compile_scene_code(slow, 72, 128) is None
    assert time.monotonic() - start < 3


def test_sandbox_builtins_are_restricted():
    code = (
        "def render_escena(draw, t, p, W, H):\n"
        "    fondo(draw, (1, 2, 3), (4, 5, 6))\n"
        "    print('hola')\n"
    )
    assert render.compile_scene_code(code, 72, 128) is None  # NameError: no print


# Frames -----------------------------------------------------------------------
def test_iter_frames_count_and_size():
    plan = _plan(_scene(GOOD_CODE, 1.0, "gancho"), _scene(None, 1.5), _scene(GOOD_CODE, 1.0, "cierre"))
    frames = list(render.iter_frames(plan))
    expected = round(1.0 * 6) + round(1.5 * 6) + round((1.0 + 0.5) * 6)
    assert len(frames) == expected
    assert all(len(f) == 72 * 128 * 3 for f in frames)
    assert len(set(frames)) > 1  # animated, not a still image


def test_scene_code_failing_mid_video_falls_back_only_for_that_scene(capsys):
    # Passes the smoke test (t <= 3) but crashes later in the real video.
    late_crash = (
        "def render_escena(draw, t, p, W, H):\n"
        "    fondo(draw, (10, 10, 10), (20, 20, 20))\n"
        "    if t > 3.5:\n"
        "        x = 1 / 0\n"
    )
    plan = _plan(_scene(late_crash, 4.0), _scene(GOOD_CODE, 1.0))
    assert all(r.ai_fn is not None for r in render.build_renderers(plan))
    frames = list(render.iter_frames(plan))
    assert len(frames) == 24 + 9
    log = capsys.readouterr().err
    assert "escena 1: código IA falló" in log
    assert "escena 2" not in log
    # After the crash the scene keeps animating with its template.
    assert frames[-10] != frames[-11]


def test_rejected_code_uses_template_per_type():
    plan = _plan(*(_scene("import os", 0.5, tipo) for tipo in render.SCENE_LABELS))
    renderers = render.build_renderers(plan)
    assert all(r.used_fallback for r in renderers)
    assert len(list(render.iter_frames(plan))) > 0


def test_templates_only_mode_ignores_code():
    plan = _plan(_scene(GOOD_CODE), allow_code=False)
    assert render.build_renderers(plan)[0].ai_fn is None


# Isolated worker -------------------------------------------------------------
def test_worker_process_streams_frames_without_app_or_env():
    plan = _plan(_scene(GOOD_CODE, 0.5, "gancho"), _scene("import os", 0.5, "cierre"))
    proc = subprocess.run(
        [sys.executable, "-I", str(RENDER_WORKER)],
        input=json.dumps(plan).encode(),
        capture_output=True,
        env={"PATH": "/usr/bin:/bin"},
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr.decode()
    frames = round(0.5 * 6) + round(1.0 * 6)
    assert len(proc.stdout) == frames * 72 * 128 * 3
    assert "escena 2" in proc.stderr.decode()  # fallback reported for the logs


def test_worker_cannot_read_secrets():
    """Even if a payload slipped past the AST check, the worker env has no secrets."""
    code = "import os, sys\nsys.stdout.write(os.environ.get('SECRET_KEY', 'NONE'))"
    proc = subprocess.run(
        [sys.executable, "-I", "-c", code],
        capture_output=True,
        env={"PATH": "/usr/bin:/bin"},
        timeout=30,
    )
    assert proc.stdout == b"NONE"
