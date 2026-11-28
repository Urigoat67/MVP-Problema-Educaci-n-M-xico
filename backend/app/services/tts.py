import asyncio

from app.config import settings


def sintetizar(texto: str, salida: str, voice: str | None = None, rate: str = "+0%") -> None:
    """``rate`` like ``"+15%"`` speeds the voice up (used to fit the reel duration)."""
    import edge_tts  # lazy: ~10 MB that only video rendering needs

    voz = voice or settings.edge_tts_voice

    async def _run() -> None:
        comm = edge_tts.Communicate(texto, voz, rate=rate)
        await comm.save(salida)

    asyncio.run(_run())
