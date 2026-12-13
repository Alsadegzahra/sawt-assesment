"""One caller turn by voice: audio -> STT -> agent -> pronunciation prep -> TTS -> audio.

Each stage is timed separately and logged as a `voice` event. Failures never act on a
guess (docs/notes/12-failure-handling.md):
- STT fails or hears nothing -> the agent is NOT called; the caller is asked to repeat
- TTS fails -> the reply text is still returned and logged, just without audio
"""
import time
from dataclasses import dataclass
from pathlib import Path

from agent.hybrid import HybridAgent
from voice.pronounce import prepare_for_tts

REPEAT_REPLY = "المعذرة، ما سمعتك زين. ممكن تعيد؟"


@dataclass
class TurnResult:
    transcript: str  # what STT heard ("" if nothing)
    reply: str  # the agent's text
    spoken: str  # the text sent to TTS (after pronunciation prep)
    audio: bytes | None  # mp3, or None if TTS failed
    stt_s: float
    agent_s: float
    tts_s: float


class VoiceCall:
    def __init__(self, agent: HybridAgent, stt, tts):
        self.agent, self.stt, self.tts = agent, stt, tts
        self.log = agent.log

    def say(self, reply: str) -> TurnResult:
        """Only TTS (e.g. the greeting)."""
        spoken, audio, tts_s = self._speak(reply)
        return TurnResult("", reply, spoken, audio, 0.0, 0.0, tts_s)

    def handle(self, audio_path: Path) -> TurnResult:
        start = time.time()
        try:
            transcript = self.stt.transcribe(audio_path)
        except Exception as e:  # network, timeout, bad file, provider error
            self.log.error(f"STT failed ({self.stt.name}): {type(e).__name__}: {e}")
            transcript = ""
        stt_s = time.time() - start

        start = time.time()
        if transcript:
            reply = self.agent.turn(transcript)
        else:  # never act on a guess
            reply = REPEAT_REPLY
        agent_s = time.time() - start

        spoken, audio, tts_s = self._speak(reply)
        self.log.voice(audio_file=audio_path.name, stt=self.stt.name, tts=self.tts.name,
                       transcript=transcript, spoken=spoken,
                       stt_s=stt_s, agent_s=agent_s, tts_s=tts_s)
        return TurnResult(transcript, reply, spoken, audio, stt_s, agent_s, tts_s)

    def _speak(self, reply: str) -> tuple[str, bytes | None, float]:
        state = self.agent.tools.state
        ids = (state.order_id or "", state.complaint.ticket_id if state.complaint else "")
        spoken = prepare_for_tts(reply, ids)
        start = time.time()
        try:
            audio = self.tts.synthesize(spoken)
        except Exception as e:
            self.log.error(f"TTS failed ({self.tts.name}): {type(e).__name__}: {e}")
            audio = None
        return spoken, audio, time.time() - start
