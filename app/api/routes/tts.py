"""Local text-to-speech (Piper, offline) so the DM's replies can be vocalized.

The voice model (~60 MB) is downloaded once from Hugging Face into ``data/voices``
and then everything runs offline on the machine hosting the app.
"""

from __future__ import annotations

import io
import os
import re
import threading
import urllib.request
import wave
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

router = APIRouter(prefix="/tts", tags=["tts"])

VOICES_DIR = Path(__file__).resolve().parents[3] / "data" / "voices"
HF_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/main"

# id -> (path within the piper-voices repo, label)
VOICES = {
    "en_GB-alan-medium": ("en/en_GB/alan/medium", "Alan (British male, narrator)"),
    "en_GB-alba-medium": ("en/en_GB/alba/medium", "Alba (Scottish female)"),
    "en_US-ryan-medium": ("en/en_US/ryan/medium", "Ryan (US male)"),
    "en_US-amy-medium": ("en/en_US/amy/medium", "Amy (US female)"),
}
DEFAULT_VOICE = os.getenv("TTS_VOICE", "en_GB-alan-medium")

_lock = threading.Lock()
_loaded: dict = {}


def piper_available() -> bool:
    try:
        import piper  # noqa: F401
        return True
    except Exception:
        try:
            import piper_tts  # noqa: F401
            return True
        except Exception:
            return False


def clean_for_speech(text: str) -> str:
    """Strip markdown/emoji noise so the voice reads naturally."""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`#>~]+", "", text)
    text = re.sub(r"^\s*[-•]\s+", "", text, flags=re.M)
    text = re.sub(r"[^\x00-\u024F\u2018-\u201F\u2013\u2014\u2026]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def voice_files(voice: str) -> tuple[Path, Path]:
    return VOICES_DIR / f"{voice}.onnx", VOICES_DIR / f"{voice}.onnx.json"


def voice_downloaded(voice: str) -> bool:
    model, cfg = voice_files(voice)
    return model.exists() and cfg.exists()


def download_voice(voice: str) -> None:
    if voice not in VOICES:
        raise HTTPException(status_code=400, detail=f"Unknown voice '{voice}'")
    VOICES_DIR.mkdir(parents=True, exist_ok=True)
    sub = VOICES[voice][0]
    model, cfg = voice_files(voice)
    for dest in (cfg, model):
        if dest.exists():
            continue
        tmp = dest.with_suffix(dest.suffix + ".part")
        urllib.request.urlretrieve(f"{HF_BASE}/{sub}/{dest.name}", tmp)
        tmp.replace(dest)


def _load(voice: str):
    if voice in _loaded:
        return _loaded[voice]
    try:
        from piper import PiperVoice
    except Exception:
        from piper_tts import PiperVoice  # type: ignore
    model, _ = voice_files(voice)
    _loaded[voice] = PiperVoice.load(str(model))
    return _loaded[voice]


def synthesize_wav(text: str, voice: str, speed: float = 1.0) -> bytes:
    if not voice_downloaded(voice):
        download_voice(voice)
    with _lock:
        v = _load(voice)
        buf = io.BytesIO()
        kwargs = {}
        try:
            from piper import SynthesisConfig
            kwargs["syn_config"] = SynthesisConfig(length_scale=1.0 / max(speed, 0.25))
        except Exception:
            pass
        with wave.open(buf, "wb") as wf:
            v.synthesize_wav(text, wf, **kwargs)
        return buf.getvalue()


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=6000)
    voice: Optional[str] = None
    speed: float = Field(default=1.0, ge=0.5, le=2.0)


@router.get("/status")
async def tts_status():
    voices = [
        {"id": vid, "label": label, "downloaded": voice_downloaded(vid)}
        for vid, (_, label) in VOICES.items()
    ]
    return {
        "available": piper_available(),
        "default_voice": DEFAULT_VOICE,
        "voices": voices,
    }


@router.post("/speak")
async def tts_speak(req: SpeakRequest):
    if not piper_available():
        raise HTTPException(
            status_code=503,
            detail="Piper is not installed. Run: pip install piper-tts",
        )
    text = clean_for_speech(req.text)
    if not text:
        raise HTTPException(status_code=400, detail="Nothing to speak")
    voice = req.voice or DEFAULT_VOICE
    if voice not in VOICES:
        raise HTTPException(status_code=400, detail=f"Unknown voice '{voice}'")
    try:
        audio = synthesize_wav(text, voice, req.speed)
    except HTTPException:
        raise
    except Exception as exc:  # download/synthesis failure
        raise HTTPException(status_code=500, detail=f"TTS failed: {exc}")
    return Response(content=audio, media_type="audio/wav")
