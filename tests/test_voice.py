"""Tests for voice/pipeline.py and voice/providers.py settings (no API, no real audio)."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.hybrid import HybridAgent
from agent.log import CallLog
from restaurant.clock import fixed_clock
from restaurant.menu import load_menu
from restaurant.tools import Tools
from restaurant.zones import load_zones
from voice.pipeline import REPEAT_REPLY, VoiceCall
from voice.providers import load_voice_settings

AUDIO = Path("turn01.mp3")  # never opened: the fake STT ignores it


class FakeSTT:
    name = "fake-stt"

    def __init__(self, text="", error=None):
        self.text, self.error = text, error

    def transcribe(self, path):
        if self.error:
            raise self.error
        return self.text


class FakeTTS:
    name = "fake-tts"

    def __init__(self, error=None):
        self.error = error
        self.spoken: list[str] = []

    def synthesize(self, text):
        if self.error:
            raise self.error
        self.spoken.append(text)
        return b"ID3-fake-mp3"


class FakeLLM:
    """Returns scripted text replies; fails the test if called more often than scripted."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.responses = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        return SimpleNamespace(output=[SimpleNamespace(type="message")],
                               output_text=self.replies.pop(0))


@pytest.fixture(scope="module")
def menu():
    return load_menu()


@pytest.fixture(scope="module")
def zd():
    return load_zones()


@pytest.fixture
def make_call(menu, zd, tmp_path):
    def make(stt, tts, *llm_replies):
        log = CallLog(tmp_path / "call.jsonl", quiet=True)
        agent = HybridAgent(Tools(menu, zd, clock=fixed_clock("12:00")), FakeLLM(*llm_replies),
                            "fake-model", log)
        return VoiceCall(agent, stt, tts)
    return make


def events(tmp_path):
    return [json.loads(line) for line in (tmp_path / "call.jsonl").read_text(encoding="utf-8").splitlines()]


def test_turn_runs_stt_agent_tts_and_logs_times(make_call, tmp_path):
    tts = FakeTTS()
    call = make_call(FakeSTT("أبي استلام"), tts, "تمام، المجموع ٤٢ ريال.")
    result = call.handle(AUDIO)
    assert result.transcript == "أبي استلام"
    assert result.reply == "تمام، المجموع ٤٢ ريال."
    assert result.spoken == "تمام، المجموع اثنين وأربعين ريال."  # prepared for TTS
    assert tts.spoken == [result.spoken] and result.audio == b"ID3-fake-mp3"
    voice = [e for e in events(tmp_path) if e["type"] == "voice"][0]
    assert voice["transcript"] == "أبي استلام" and voice["spoken"] == result.spoken
    assert voice["stt"] == "fake-stt" and voice["tts"] == "fake-tts"
    assert all(voice[k] >= 0 for k in ("stt_s", "agent_s", "tts_s"))


def test_order_id_spoken_in_groups(make_call):
    call = make_call(FakeSTT("إيه أكد"), FakeTTS(), "تم تأكيد طلبك، رقمه ٨٠٩٦٨٩.")
    call.agent.tools.state.order_id = "809689"
    assert call.handle(AUDIO).spoken == "تم تأكيد طلبك، رقمه ثمانية صفر تسعة، ستة ثمانية تسعة."


def test_nothing_heard_asks_to_repeat_without_calling_the_agent(make_call):
    call = make_call(FakeSTT(""), FakeTTS())  # no LLM replies scripted: a call would fail
    result = call.handle(AUDIO)
    assert result.reply == REPEAT_REPLY and result.agent_s < 0.1
    assert call.agent.tools.state.version == 0


def test_stt_failure_asks_to_repeat_and_is_logged(make_call, tmp_path):
    call = make_call(FakeSTT(error=TimeoutError("read timeout")), FakeTTS())
    assert call.handle(AUDIO).reply == REPEAT_REPLY
    errors = [e["message"] for e in events(tmp_path) if e["type"] == "error"]
    assert errors == ["STT failed (fake-stt): TimeoutError: read timeout"]


def test_tts_failure_keeps_reply_and_state(make_call, tmp_path):
    call = make_call(FakeSTT("مرحبا"), FakeTTS(error=RuntimeError("HTTP 500")), "هلا والله!")
    result = call.handle(AUDIO)
    assert result.reply == "هلا والله!" and result.audio is None
    assert any(e["type"] == "error" and "TTS failed" in e["message"] for e in events(tmp_path))


def test_greeting_is_only_tts(make_call):
    tts = FakeTTS()
    result = make_call(FakeSTT(), tts).say("هلا والله")
    assert result.audio and tts.spoken == ["هلا والله"]


def test_provider_setting_is_validated(monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", "azure")
    with pytest.raises(ValueError, match="STT_PROVIDER='azure'"):
        load_voice_settings()


def test_provider_setting_is_case_insensitive(monkeypatch):
    monkeypatch.setenv("STT_PROVIDER", "ElevenLabs")
    monkeypatch.setenv("TTS_PROVIDER", "openai")
    assert load_voice_settings().stt_provider == "elevenlabs"


def test_turn_header_is_easy_to_spot():
    from voice.cli import turn_header
    assert turn_header(3, "03.m4a") == "── Turn 3 ── (03.m4a)"


def test_play_calls_afplay_and_waits(tmp_path):
    from voice.cli import play
    calls = []
    play(tmp_path / "01.m4a", run=lambda cmd, check: calls.append((cmd, check)))
    assert calls == [(["afplay", str(tmp_path / "01.m4a")], False)]


def test_arabic_display_fix_is_off_unless_needed(monkeypatch):
    from agent.display import rtl
    monkeypatch.setenv("TERM_PROGRAM", "Apple_Terminal")
    monkeypatch.delenv("ARABIC_DISPLAY", raising=False)
    assert rtl("المطعم: هلا") == "المطعم: هلا"  # terminal handles Arabic itself
    monkeypatch.setenv("ARABIC_DISPLAY", "fix")
    shown = rtl("المطعم: هلا")
    assert shown != "المطعم: هلا" and "هلا" not in shown  # reshaped (joined forms) and reordered


def test_arabic_display_fix_is_on_in_vscode(monkeypatch):
    from agent.display import fix_enabled
    monkeypatch.delenv("ARABIC_DISPLAY", raising=False)
    monkeypatch.setenv("TERM_PROGRAM", "vscode")
    assert fix_enabled()
    monkeypatch.setenv("ARABIC_DISPLAY", "off")
    assert not fix_enabled()
