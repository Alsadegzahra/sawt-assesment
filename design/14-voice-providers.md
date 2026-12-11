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

## Note
The cloud workspace can't call these APIs; the full pipeline runs on the laptop. Keys go in a .env file that is NEVER committed.

## My notes

