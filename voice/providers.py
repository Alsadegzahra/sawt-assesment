"""Speech-to-text and text-to-speech behind one setting each (docs/notes/14-voice-providers.md).

    STT_PROVIDER=openai|elevenlabs     TTS_PROVIDER=openai|elevenlabs

Swapping a provider = changing one setting, not code. Each provider is a small
class with one method: transcribe(path) -> text, or synthesize(text) -> mp3 bytes.
API keys are read from the environment (.env) and never printed.
"""
import os
from dataclasses import dataclass
from pathlib import Path

import httpx2
from dotenv import load_dotenv
from openai import OpenAI

PROVIDERS = ("openai", "elevenlabs")
ELEVENLABS_URL = "https://api.elevenlabs.io/v1"

# How the OpenAI TTS voice should sound (gpt-4o-mini-tts accepts style instructions).
OPENAI_TTS_INSTRUCTIONS = (
    "Speak Saudi Arabic with a natural Najdi accent, like a friendly restaurant employee on "
    "the phone: warm, clear, medium pace."
)


@dataclass(frozen=True)
class VoiceSettings:
    stt_provider: str
    tts_provider: str
    openai_stt_model: str
    openai_tts_model: str
    openai_tts_voice: str
    elevenlabs_stt_model: str
    elevenlabs_tts_model: str
    elevenlabs_voice_id: str
    timeout_s: float


def load_voice_settings() -> VoiceSettings:
    load_dotenv()
    settings = VoiceSettings(
        stt_provider=os.getenv("STT_PROVIDER", "openai").strip().lower(),
        tts_provider=os.getenv("TTS_PROVIDER", "openai").strip().lower(),
        openai_stt_model=os.getenv("OPENAI_STT_MODEL", "gpt-4o-transcribe"),
        openai_tts_model=os.getenv("OPENAI_TTS_MODEL", "gpt-4o-mini-tts"),
        openai_tts_voice=os.getenv("OPENAI_TTS_VOICE", "sage"),
        elevenlabs_stt_model=os.getenv("ELEVENLABS_STT_MODEL", "scribe_v1"),
        elevenlabs_tts_model=os.getenv("ELEVENLABS_TTS_MODEL", "eleven_multilingual_v2"),
        # A premade multilingual voice; replace with a Saudi voice from the voice library.
        elevenlabs_voice_id=os.getenv("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb"),
        timeout_s=float(os.getenv("VOICE_TIMEOUT_S", "30")),
    )
    for name, value in (("STT_PROVIDER", settings.stt_provider), ("TTS_PROVIDER", settings.tts_provider)):
        if value not in PROVIDERS:
            raise ValueError(f"{name}={value!r}: choose one of {', '.join(PROVIDERS)}")
    return settings


# --- speech to text --------------------------------------------------------------------

class OpenAISTT:
    def __init__(self, model: str, timeout_s: float):
        self.name = f"openai/{model}"
        self.model = model
        self.client = OpenAI(timeout=timeout_s, max_retries=1)

    def transcribe(self, path: Path) -> str:
        with open(path, "rb") as f:
            result = self.client.audio.transcriptions.create(model=self.model, file=f, language="ar")
        return result.text.strip()


class ElevenLabsSTT:
    def __init__(self, model: str, timeout_s: float):
        self.name = f"elevenlabs/{model}"
        self.model = model
        self.timeout_s = timeout_s

    def transcribe(self, path: Path) -> str:
        with open(path, "rb") as f:
            response = httpx2.post(
                f"{ELEVENLABS_URL}/speech-to-text", headers=_elevenlabs_headers(),
                data={"model_id": self.model, "language_code": "ara"},
                files={"file": (path.name, f)}, timeout=self.timeout_s)
        _raise_for_status(response)
        return response.json()["text"].strip()


# --- text to speech --------------------------------------------------------------------

class OpenAITTS:
    def __init__(self, model: str, voice: str, timeout_s: float):
        self.name = f"openai/{model}/{voice}"
        self.model, self.voice = model, voice
        self.client = OpenAI(timeout=timeout_s, max_retries=1)

    def synthesize(self, text: str) -> bytes:
        response = self.client.audio.speech.create(
            model=self.model, voice=self.voice, input=text,
            instructions=OPENAI_TTS_INSTRUCTIONS, response_format="mp3")
        return response.read()


class ElevenLabsTTS:
    def __init__(self, model: str, voice_id: str, timeout_s: float):
        self.name = f"elevenlabs/{model}/{voice_id}"
        self.model, self.voice_id = model, voice_id
        self.timeout_s = timeout_s

    def synthesize(self, text: str) -> bytes:
        response = httpx2.post(
            f"{ELEVENLABS_URL}/text-to-speech/{self.voice_id}",
            params={"output_format": "mp3_44100_128"}, headers=_elevenlabs_headers(),
            json={"text": text, "model_id": self.model, "language_code": "ar"},
            timeout=self.timeout_s)
        _raise_for_status(response)
        return response.content


def make_stt(s: VoiceSettings):
    if s.stt_provider == "openai":
        return OpenAISTT(s.openai_stt_model, s.timeout_s)
    return ElevenLabsSTT(s.elevenlabs_stt_model, s.timeout_s)


def make_tts(s: VoiceSettings):
    if s.tts_provider == "openai":
        return OpenAITTS(s.openai_tts_model, s.openai_tts_voice, s.timeout_s)
    return ElevenLabsTTS(s.elevenlabs_tts_model, s.elevenlabs_voice_id, s.timeout_s)


def _elevenlabs_headers() -> dict:
    key = os.getenv("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY is missing in .env")
    return {"xi-api-key": key}


class ProviderError(RuntimeError):
    pass


def _raise_for_status(response) -> None:
    """Short error with the provider's message (the response never contains our key)."""
    if response.status_code >= 400:
        raise ProviderError(f"HTTP {response.status_code}: {response.text[:300]}")
