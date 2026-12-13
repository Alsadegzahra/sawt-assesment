# EVALUATION.md (DRAFT: review, check sources, rewrite in your own words)

The working demo uses hosted APIs (OpenAI LLM; OpenAI / ElevenLabs STT and TTS). This document picks the open-source or open-weight model I'd choose for each layer if Sawt wanted to self-host (data in the Kingdom, cost control), and explains how I'd test each one before trusting it.

Important caveat: most numbers below are **reported by the model developers**. Several models are only weeks or months old, so independent results are limited. That's why every choice comes with a test plan on our own restaurant data.

---

## 1. Speech-to-text (STT)

### Choice: Jais-ASR (IFM / MBZUAI), `IFM/Jais-ASR`, released Oct 2026, Apache 2.0

**Why it fits Arabic and this use case**
- Built for spoken Arabic: Modern Standard Arabic and dialects from 19 countries, with built-in language identification. [1]
- Supports **code-switching** (Arabic + English in one sentence), which our callers do ("أبي large meal بدون صوص"). [1]
- Apache 2.0: allowed for commercial use.

**Evidence**
- Lowest average error on the Open Universal Arabic ASR Leaderboard: 22.85% WER, 8.37% CER, ahead of the open models it was compared with and of Speechmatics and ElevenLabs. [2]
- On code-switched recordings: 35.4% WER vs 37.1% for ElevenLabs and 45.9–48.8% for other open models. [1]
- Developer-reported. The leaderboard covers read, broadcast and conversational dialect speech, but not restaurant phone calls.

**Hardware and latency**
- ~11.4 GB weights in bf16; about 12 GB of GPU memory. Quantised versions (FP8, 4-bit AWQ) exist with a small accuracy cost (22.91% and 24.02% WER). [1][2]
- Supports vLLM serving. Real-time/streaming latency: **not published; must be measured**.

**How I would test it**
- **Data:** (a) SADA, the standard Saudi TV-speech test set [3]; (b) SaudiTalk (multi-source Saudi dialect speech) [3]; (c) our own set: 100+ short Saudi restaurant-call clips recorded at phone quality (8 kHz), with menu items, quantities, areas, digits, national address codes and code-switching.
- **Metrics:** WER and CER after the same normalisation our agent uses (diacritics, أ/ا, ة/ه, digits); **key-information accuracy** (dish, quantity, size, area, code correct?) which matters more than WER for ordering; latency per utterance and real-time factor.
- **Edge cases:** Najdi vs Hijazi vs Gulf speakers; Arabic vs Western digits; English words (large, meal, sauce); noisy background; very short answers ("إيه", "لا").
- **Pass criteria (proposed):** key-information accuracy ≥ 95% on our set; no worse than our current hosted STT on the same clips; latency under ~1 s per short utterance on the target GPU.

**Alternative considered: Cohere Transcribe Arabic (Apache 2.0, 2B, July 2026)**
- Best open model on the Hugging Face Arabic ASR leaderboard at release (25.87% WER), with dialect and Arabic-English support. [4]
- Trade-off: smaller (2B), so cheaper and likely faster to serve; but Jais-ASR reports lower error, especially on code-switching (Jais-ASR's own comparison shows a ~9.5-point WER gap). [1] I'd benchmark both on our clips, because the leaderboards differ.

---

## 2. Large language model (LLM)

### Choice: Jais-3-7B (IFM / Inception42), released 15 Oct 2026, Apache 2.0

**Why it fits Arabic and this use case**
- Arabic-centric model with **tool calling supported at every size**, which our agent depends on. [5]
- 512K context: plenty for our prompt, state block, tool definitions and history.
- 7B is small enough to serve cheaply with low latency, which matters for a phone call.

**Evidence (developer-reported, vs similar-size models)** [5]

| Benchmark | Jais-3-7B | ALLaM 7B | Qwen3.5-9B |
|---|---|---|---|
| Arabic MMLU | 85.2 | 71.2 | 80.9 |
| Dialect ID (QADI) | 69.0 | 42.8 | 35.7 |
| Arabic IFBench (instruction following) | 91.6 | 18.9 | 58.3 |
| AraGen v3 | 55.0 | 44.9 | 55.7 |

- Instruction following matters most for us: the agent must obey hard rules (never invent prices, read back before confirming).
- General finding: tool-calling accuracy drops ~5–10% when users speak Arabic, so this must be tested in Arabic, not assumed. [6]

**Hardware and latency**
- ~18 GB weights in bf16; reference setup is one 80 GB GPU; 4-bit quantised versions from ~5.6 GB. [5]
- Time to first token and tokens/second: **not published for our setup; must be measured**.

**How I would test it**
- **Data:** our existing evaluation set (9 scenarios: delivery→pickup, location change, change after total, early info + corrections, complaint + human mid-order, info-only, out of zone, closed branch, cancel), run 5× each, plus Saudi short-answer and code-switching cases.
- **Metrics:** scenario pass rate; tool-call accuracy (right tool, valid arguments, no hallucinated item IDs); invalid-output rate; guard events (claimed a change without a tool); time to first token; tokens/second; turns per order.
- **Pass criteria (proposed):** matches the current hosted model's pass rate (27/27 on our set); zero invented prices; invalid tool calls < 2%; time to first token under ~500 ms on the target GPU.

**Alternative considered: Qwen3.5-9B (open weights)**
- Strong general and tool-calling ecosystem; slightly higher on AraGen v3 (55.7 vs 55.0). [5]
- Trade-off: much weaker on Arabic instruction following (58.3 vs 91.6) and dialect identification in the same comparison. For a rule-heavy Saudi agent, I'd start with Jais-3-7B and keep Qwen as the fallback if Jais's tool calls prove less reliable in our tests.
- I also considered **ALLaM-7B** (Saudi, Apache 2.0) but its 4,096-token context is tight for our prompt + tools + history. [7]

---

## 3. Text-to-speech (TTS)

### Choice: NAMAA-Saudi-TTS (NAMAA Community), MIT license

**Why it fits Arabic and this use case**
- Targets **natural Saudi dialect speech** for everyday conversation, not formal Arabic. [8]
- Built on the Chatterbox Multilingual architecture; small (0.5B), so it can run on modest GPUs. [8]
- MIT license: commercial use allowed.

**Evidence**
- No published evaluation numbers. [8] This is the weakest evidence of the three, so testing matters most here.
- Known limits from the model card: weak number normalisation, and missing diacritics can hurt pronunciation. [8] Our agent already converts numbers, prices and order IDs to words in code before TTS, which covers the first limit.

**Hardware and latency**
- 0.5B parameters; runs on GPU (CUDA), Apple MPS or CPU. Time to first audio and real-time factor: **not published; must be measured**.

**How I would test it**
- **Data:** 50 restaurant sentences covering menu items, prices, quantities, area names, order IDs, national address codes and English words, plus our agent's real replies from the evaluation logs.
- **Metrics:** pronunciation accuracy (each name/number correct? yes/no); intelligibility via round-trip CER (TTS → our STT → compare text); naturalness MOS (1–5) from 5+ Saudi listeners; time to first audio; real-time factor.
- **Pass criteria (proposed):** ≥ 95% of prices, quantities and IDs pronounced correctly; MOS ≥ 4 from Saudi listeners; time to first audio under ~300 ms with streaming.

**Alternative considered: Habibi (unified-dialect Arabic TTS, 2026)**
- Covers 12+ dialects; authors report it is competitive with ElevenLabs Eleven v3 on intelligibility, speaker similarity and naturalness, and release checkpoints and code. [9]
- Trade-off: broader dialect coverage and published evaluation, but I couldn't confirm Saudi/Gulf coverage or the weights' license. NAMAA is narrower but Saudi-focused and clearly MIT.
- Excluded: Saudi fine-tunes of XTTS-v2, because they're CC BY-NC (non-commercial only). [10]

---

## Summary

| Layer | Choice | License | Key numbers I care about | Biggest risk |
|---|---|---|---|---|
| STT | Jais-ASR | Apache 2.0 | WER/CER, key-info accuracy, code-switch WER, latency | Phone-quality (8 kHz) Saudi audio not in benchmarks |
| LLM | Jais-3-7B | Apache 2.0 | Task success, tool-call accuracy, TTFT, tokens/s, context | Very new; tool-calling reliability unproven in our tests |
| TTS | NAMAA-Saudi-TTS | MIT | Pronunciation of names/digits, MOS, TTFA, RTF | No published evaluation |

## Sources
[1] IFM, "Introducing Jais-ASR" — https://ifm.ai/blog/jais-asr/
[2] Hugging Face model card, IFM/Jais-ASR-FP8 — https://huggingface.co/IFM/Jais-ASR-FP8
[3] "How Far Can the Gemma 4 Speech Encoder Go…" (Saudi/Gulf ASR datasets: SADA, SaudiTalk) — https://arxiv.org/pdf/2610.28673
[4] Cohere, "Meet Cohere Transcribe Arabic" — https://huggingface.co/blog/CohereLabs/cohere-transcribe-arabic-07-2026-release
[5] "Jais 3 Explained" (models, license, tool calling, benchmarks, hardware) — https://miraflow.ai/blog/jais-3-explained-open-arabic-llm-375b-moe-benchmarks-2026
[6] "Arabic Prompts with English Tools: A Benchmark" — https://arxiv.org/abs/2601.05101
[7] "Best Open-Weight LLMs for Private and Offline AI in 2026" (ALLaM context) — https://www.webify.ai/news/best-open-weight-llms-for-private-offline-ai
[8] NAMAA-Saudi-TTS model card — https://huggingface.co/NAMAA-Space/NAMAA-Saudi-TTS
[9] Habibi (arXiv 2601.13802) — https://arxiv.org/abs/2601.13802
[10] Saudi XTTS-v2 model card — https://huggingface.co/Rabe3/saudi-xtts-v2
