# Voice providers (working pipeline)

## Decision
- LLM: OpenAI (most examples/tutorials); provider kept as a setting so Claude can be compared
- STT and TTS: compare ElevenLabs vs OpenAI on Saturday; winner per layer
- Azure skipped (account setup blocked; time). Pronunciation of numbers/codes handled in our own code instead of SSML. Azure + SSML = worth testing before real customers.

## Why
- ElevenLabs: Saudi-accent voices, strong Arabic STT claims, one account for both
- Azure: ar-SA STT, Saudi voices, SSML for precise reading of numbers and codes, free tier
- OpenAI LLM: reliable tool calling, many examples

## Design rule
Each layer is behind a small interface with a provider setting (e.g. STT_PROVIDER=elevenlabs|azure).
Swapping a provider = changing one setting, not code.

## Accounts to create
- [ ] OpenAI API key (+ $5-10 credit)
- [ ] ElevenLabs API key (free tier / small credit)
- [x] Azure: skipped

## Built (Sat 12 Dec)
- `voice/cli.py`: `uv run python -m voice.cli FILE_OR_FOLDER [--stt X] [--tts Y]` (one audio file per caller turn). Replies saved to `out/voice-<timestamp>/` (gitignored).
- `voice/providers.py`: STT_PROVIDER / TTS_PROVIDER = openai | elevenlabs. Defaults: OpenAI `gpt-4o-transcribe` + `gpt-4o-mini-tts` (voice sage, Najdi-style instructions); ElevenLabs `scribe_v1` + `eleven_multilingual_v2` with a premade voice (no Saudi voice on the account yet).
- `voice/pronounce.py`: numbers to Arabic words, IDs digit by digit in groups of 3, times on the 12-hour clock, letters the Saudi way ("C" -> "سي"). Minutes agree with feminine دقيقة ("خمس عشرة دقيقة"); other nouns use the default (masculine) form, which fits ريال.
- `voice/pipeline.py`: STT fails or hears nothing -> ask to repeat, agent not called; TTS fails -> text kept, logged. STT, agent and TTS times logged separately (`voice` events).
- `samples/caller/`: synthetic caller turns (OpenAI TTS voice onyx), for the pipeline demo only, not for the STT benchmark.
- First observations: OpenAI STT heard "النرجس" as "المرجس" once (the agent asked "تقصد حي النرجس؟", no guess); OpenAI STT wrote "كذا" as Egyptian "كده"; ElevenLabs Scribe turned Saudi wording into MSA ("أبي توصيل لحي" -> "أريد توصيل إلى"). Per turn: STT 0.8-3.4 s, agent 2.3-8.3 s, TTS 1.2-3.7 s.

## Future improvement: streaming (not built)
Today each turn waits for the whole step before the next one starts: full STT, then the full agent turn, then the full TTS file. Measured per turn: STT 0.8-3.4 s, agent 2.3-8.3 s, TTS 1.2-3.7 s.
- Streaming TTS: start playing audio while the rest is still being made (both OpenAI and ElevenLabs can stream audio). Saves most of the TTS time before the caller hears the first word.
- Sentence-by-sentence: send the reply's first sentence to TTS as soon as it is ready. Pronunciation prep must run per sentence; it already works on any piece of text.
- Streaming STT (or realtime models) for live calls instead of finished audio files.
- Limit: the guards check the whole reply before it is spoken, so streaming the LLM text itself would need the guards to run before the first sentence is released.

## Note
The cloud workspace can't call these APIs; the full pipeline runs on the laptop. Keys go in a .env file that is NEVER committed.

## My notes

