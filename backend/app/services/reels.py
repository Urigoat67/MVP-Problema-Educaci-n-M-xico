"""Reel pipeline: script (LLM) -> narration (edge-tts) -> frames (isolated worker) -> mp4."""

from __future__ import annotations

import json
import logging
import math
import os
import shutil
import subprocess
import threading
import sys
import tempfile
from pathlib import Path

from pydub import AudioSegment
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import MediaAsset, MediaCategory, Reel, Usuario
from app.services import render
from app.services.guion import Escena, generar_guion
from app.services.storage import build_object_key, get_storage_backend
from app.services.tts import sintetizar

logger = logging.getLogger(__name__)

GAP = 0.35  # pause after each scene's narration
TAIL = 0.9  # extra hold on the last scene
MAX_SPEEDUP_PCT = 25
MIN_KEPT_SCENES = 3

RENDER_WORKER = Path(render.__file__)
# The worker runs AI code: give it nothing (no SECRET_KEY, DATABASE_URL, S3 keys...).
_WORKER_ENV = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8"}


class RenderError(RuntimeError):
    pass


# Renders queue here (pending) instead of running side by side and exhausting RAM.
_RENDER_SLOTS = threading.BoundedSemaphore(max(1, settings.reel_max_concurrent))

# If memory still runs out, the kernel must kill the render, never the API server.
_EXPENDABLE = '{ echo 1000 > /proc/self/oom_score_adj; } 2>/dev/null; exec "$@"'


def _expendable(cmd: list[str]) -> list[str]:
    """Run ``cmd`` as the first candidate for the OOM killer (Linux; no-op elsewhere)."""
    return ["/bin/sh", "-c", _EXPENDABLE, "render", *cmd]


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg no está disponible.")
    return exe


# Duration -------------------------------------------------------------------
def speedup_rate(total: float, max_total: float) -> str:
    """edge-tts ``rate`` needed to bring ``total`` under ``max_total`` (capped)."""
    pct = math.ceil(round((total / max_total - 1) * 100, 6)) + 5
    return f"+{max(0, min(MAX_SPEEDUP_PCT, pct))}%"


def fit_timeline(
    audio_durations: list[float],
    min_total: float,
    max_total: float,
    gap: float = GAP,
    tail: float = TAIL,
) -> tuple[list[int], list[float]]:
    """Choose which scenes to keep and how long each one lasts.

    Too long: drop scenes before the closing one (hook and closing always stay).
    Too short: spread the missing time as extra hold over every scene.
    Returns ``(kept_indices, scene_durations)``; total = sum(durations) + tail.
    """
    keep = list(range(len(audio_durations)))

    def total() -> float:
        return sum(audio_durations[i] + gap for i in keep) + tail

    while total() > max_total and len(keep) > MIN_KEPT_SCENES:
        del keep[-2]
    durations = [audio_durations[i] + gap for i in keep]
    missing = min_total - total()
    if missing > 0:
        durations = [d + missing / len(durations) for d in durations]
    return keep, durations


def _narrate(escenas: list[Escena], tmp: Path, rate: str) -> list[AudioSegment]:
    clips = []
    for i, escena in enumerate(escenas):
        mp3 = tmp / f"escena_{i}.mp3"
        sintetizar(escena.narracion, str(mp3), rate=rate)
        clips.append(AudioSegment.from_mp3(mp3))
    return clips


def _soundtrack(clips: list[AudioSegment], durations: list[float], tail: float) -> AudioSegment:
    track = AudioSegment.silent(duration=0)
    for clip, duration in zip(clips, durations):
        track += clip + AudioSegment.silent(
            duration=max(0, int((duration - clip.duration_seconds) * 1000))
        )
    return track + AudioSegment.silent(duration=int(tail * 1000))


# Rendering --------------------------------------------------------------------
def build_plan(
    titulo: str, escenas: list[Escena], durations: list[float], allow_code: bool
) -> dict:
    return {
        "width": settings.reel_width,
        "height": settings.reel_height,
        "fps": settings.reel_fps,
        "title": titulo,
        "tail": TAIL,
        "allow_code": allow_code,
        "scenes": [
            {"tipo": e.tipo, "texto": e.texto, "codigo": e.codigo, "duration": round(d, 3)}
            for e, d in zip(escenas, durations)
        ],
    }


def _ffmpeg_cmd(audio_path: Path, salida: Path) -> list[str]:
    return [
        _ffmpeg(), "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{settings.reel_width}x{settings.reel_height}",
        "-r", str(settings.reel_fps),
        "-i", "pipe:0",
        "-i", str(audio_path),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-preset", settings.reel_x264_preset, "-tune", "zerolatency", "-crf", str(settings.reel_crf),
        "-threads", str(settings.reel_ffmpeg_threads),
        "-c:a", "aac", "-b:a", "128k",
        "-shortest", "-t", f"{settings.reel_max_duration:.2f}",
        "-movflags", "+faststart",
        str(salida),
    ]  # fmt: skip


def _tail_text(fh) -> str:
    fh.seek(0)
    return fh.read()[-600:].decode("utf-8", errors="replace").strip()


def _run_pipeline(plan: dict, audio_path: Path, salida: Path) -> None:
    """render worker (python -I, no env) --raw frames--> ffmpeg --> mp4."""
    with tempfile.TemporaryFile() as worker_err, tempfile.TemporaryFile() as ffmpeg_err:
        worker = subprocess.Popen(
            _expendable([sys.executable, "-I", str(RENDER_WORKER)]),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=worker_err,
            env=_WORKER_ENV,
        )
        try:
            ffmpeg = subprocess.Popen(
                _expendable(_ffmpeg_cmd(audio_path, salida)),
                stdin=worker.stdout,
                stdout=subprocess.DEVNULL,
                stderr=ffmpeg_err,
            )
        except Exception:
            worker.kill()
            worker.wait()
            raise
        worker.stdout.close()  # ffmpeg owns the read end now
        try:
            worker.stdin.write(json.dumps(plan).encode("utf-8"))
            worker.stdin.close()
            worker.wait(timeout=settings.reel_render_timeout)
            ffmpeg.wait(timeout=120)
        except (subprocess.TimeoutExpired, BrokenPipeError) as exc:
            for proc in (worker, ffmpeg):
                proc.kill()
                proc.wait()
            raise RenderError("El render excedió el tiempo límite.") from exc

        notes = _tail_text(worker_err)
        if notes:
            logger.info("render worker: %s", notes)
        if ffmpeg.returncode != 0:
            raise RenderError(f"ffmpeg: {_tail_text(ffmpeg_err)}")
        if worker.returncode != 0:
            raise RenderError(f"render: {notes}")


def encode_reel(
    titulo: str, escenas: list[Escena], durations: list[float], audio_path: Path, salida: Path
) -> None:
    """Render with AI scene code; if the whole worker dies, retry with templates only."""
    attempts = [True, False] if any(e.codigo for e in escenas) else [False]
    for allow_code in attempts:
        try:
            _run_pipeline(build_plan(titulo, escenas, durations, allow_code), audio_path, salida)
            return
        except RenderError:
            if not allow_code:
                raise
            logger.warning("Render con código IA falló; reintentando solo con plantillas.")


def store_reel_video(db: Session, reel: Reel, mp4_path: Path) -> MediaAsset:
    """Push the rendered mp4 to the StorageBackend and link its pointer to the reel."""
    author = db.get(Usuario, reel.user_id) if reel.user_id else None
    plantel_id = author.plantel_id if author else None
    storage = get_storage_backend()
    object_key = build_object_key(plantel_id, MediaCategory.REEL_VIDEO.value, "mp4")
    storage.save_file(object_key, mp4_path, "video/mp4")
    asset = MediaAsset(
        plantel_id=plantel_id,
        owner_id=reel.user_id,
        category=MediaCategory.REEL_VIDEO.value,
        entity_type="reel",
        entity_id=str(reel.id),
        storage_provider=storage.provider_name,
        bucket=storage.bucket_name,
        object_key=object_key,
        original_filename=f"reel-{reel.id}.mp4",
        mime_type="video/mp4",
        size_bytes=mp4_path.stat().st_size,
        title=reel.titulo or reel.tema,
    )
    db.add(asset)
    db.flush()
    reel.media_asset_id = asset.id
    reel.media_asset = asset
    reel.file_path = object_key
    return asset


def generar_reel(reel_id: int) -> None:
    """Background task. Waits its turn (stays ``pending``) while another reel renders."""
    with _RENDER_SLOTS:
        _generate(reel_id)


def _generate(reel_id: int) -> None:
    db = SessionLocal()
    try:
        reel = db.get(Reel, reel_id)
        if not reel:
            return
        reel.status = "processing"
        db.commit()

        try:
            guion = generar_guion(reel.tema, reel.nivel)
            min_total, max_total = settings.reel_min_duration, settings.reel_max_duration

            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td)
                clips = _narrate(guion.escenas, tmp, rate="+0%")
                spoken = sum(c.duration_seconds + GAP for c in clips) + TAIL
                if spoken > max_total:
                    clips = _narrate(guion.escenas, tmp, rate=speedup_rate(spoken, max_total))

                keep, durations = fit_timeline(
                    [c.duration_seconds for c in clips], min_total, max_total
                )
                escenas = [guion.escenas[i] for i in keep]
                audio_path = tmp / "audio.mp3"
                _soundtrack([clips[i] for i in keep], durations, TAIL).export(
                    audio_path, format="mp3"
                )

                salida = tmp / "reel.mp4"
                encode_reel(guion.titulo, escenas, durations, audio_path, salida)

                reel.titulo = guion.titulo
                store_reel_video(db, reel, salida)
                reel.duracion = round(min(sum(durations) + TAIL, max_total), 2)
                reel.status = "ready"
                reel.error = None
        except Exception as exc:  # noqa: BLE001
            logger.exception("Reel %s falló", reel_id)
            reel.status = "error"
            reel.error = str(exc)[:500]

        db.commit()
    finally:
        db.close()
