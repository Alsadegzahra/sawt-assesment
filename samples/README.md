# Sample caller audio

Synthetic caller turns, made with OpenAI TTS (`gpt-4o-mini-tts`, voice `onyx`) from the
scripted turns in `evals/scenarios.py`. They exist to demo the voice pipeline:

    uv run python -m voice.cli samples/caller/delivery_to_pickup

They are NOT real Saudi speech, so they are not used to judge STT accuracy (the
benchmark in design/13-testing.md uses real recorded clips).
