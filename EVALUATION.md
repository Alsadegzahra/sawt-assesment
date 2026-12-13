# Evaluation: open-source model choices

The working demo uses hosted APIs (OpenAI LLM; OpenAI / ElevenLabs STT and TTS). This document picks the open-source or open-weight model I'd choose for each layer if Sawt wanted to self-host (data in the Kingdom, cost control), and explains how I'd test each one before trusting it.

Important caveat: most numbers below are **reported by the model developers**. Several models are only weeks or months old, so independent results are limited. That's why every choice comes with a test plan on our own restaurant data. Claims I could not check against a source are marked **unverified**.

---

## 1. Speech-to-text (STT)

### Choice: Jais-ASR (IFM, MBZUAI's Institute of Foundation Models), `IFM/Jais-ASR`, released Oct 2026, Apache 2.0

**Why it fits Arabic and this use case**
- Built for spoken Arabic: Modern Standard Arabic and dialects from 19 countries, with built-in language identification. [1]
- Supports **code-switching** (Arabic + English in one sentence), which our callers do ("أبي large meal بدون صوص"). [1]
- Apache 2.0: allowed for commercial use. [2]

**Evidence**
- Lowest average error on the Open Universal Arabic ASR Leaderboard (macro-average over six test sets): 22.85% WER, 8.37% CER, ahead of the open models it was compared with and of Speechmatics Melia 1 (23.51% WER) and ElevenLabs Scribe v2 (24.54% WER). The Speechmatics and ElevenLabs figures were measured by IFM. [2]
- **Lowest on average, not on every test set.** On SADA (Saudi dialect broadcast speech), the test set closest to our callers, the best system in the card's table is **Audar-ASR-V1-Turbo: 28.92% WER / 13.40% CER, vs 30.85% / 14.33% for Jais-ASR**. [2] (The card's table has flattened headers; the column-to-model mapping is read by position, but the average row matches the headline figures, which supports it.) Audar's own card gives the same 28.92% on SADA. [13]
- **Why Audar is not my alternative:** its weights are downloadable, but under the AudarAI Community License v1.0, which its authors call "not an unrestricted open-source license". Commercial use is allowed only for small companies (under 50 staff, under USD 2M annual revenue, under USD 250K revenue from products using the model), and hosted or API use needs a separate enterprise licence. [13] If Sawt could get that licence, I'd add it to the benchmark for its Saudi strength.
- On code-switched recordings: 35.4% WER vs 37.1% for ElevenLabs and 45.9–48.8% for other open models. [1]
- Developer-reported. The leaderboard covers read, broadcast and conversational dialect speech, but not restaurant phone calls.

**Hardware and latency**
- ~11.4 GB weights in bf16; about 12 GB of GPU memory. Quantised versions (FP8, 4-bit AWQ) exist with a small accuracy cost (22.91% and 24.02% WER). [2]
- Supports vLLM serving. [1] Real-time/streaming latency: **not published; must be measured**.

**How I would test it**
- **Data:** (a) SADA, about 667 hours of Saudi TV speech from 57 shows, mostly Saudi dialects [3]; (b) Saudi ASWAT: spontaneous Saudi conversations recorded by fieldworkers on participants' own devices, covering Najdi, Eastern, Hijazi, Northern and Southern varieties (target size 2,500 hours) [12]. **Unverified**: how much is collected so far, whether it is public, under what licence, and whether it has a test split; I could read only the abstract; (c) our own set: 100+ short Saudi restaurant-call clips recorded at phone quality (8 kHz), with menu items, quantities, areas, digits, national address codes and code-switching.
- **Metrics:** WER and CER after the same normalisation our agent uses (diacritics, أ/ا, ة/ه, digits); **key-information accuracy** (dish, quantity, size, area, code correct?) which matters more than WER for ordering; latency per utterance and real-time factor.
- **Edge cases:** Najdi vs Hijazi vs Gulf speakers; Arabic vs Western digits; English words (large, meal, sauce); noisy background; very short answers ("إيه", "لا").
- **Pass criteria (proposed):** key-information accuracy ≥ 95% on our set; no worse than our current hosted STT on the same clips; latency under ~1 s per short utterance on the target GPU.

**Alternative considered: Cohere Transcribe Arabic (Apache 2.0, 2B, July 2026)**
- Lowest average WER of any open model on the same Open Universal Arabic ASR Leaderboard when it was published (25.87% WER, leaderboard snapshot of 23 June 2026), with dialect and Arabic-English support. [4]
- Trade-off: smaller (2B), so cheaper and likely faster to serve. Jais-ASR reports lower error in every comparison: 3.0 points lower average WER on the shared leaderboard (22.85 vs 25.87) [2], 9.5 points lower on IFM's own internal Arabic Speech Benchmark (33.3 vs 42.8), and 10.5 points lower on code-switched recordings (35.4 vs 45.9). [1] The large gaps come from IFM's own benchmark, and the leaderboard gap is small, so I'd benchmark both on our clips.

---

## 2. Large language model (LLM)

### Choice: Jais-3-7B (IFM / Inception42), released 15 Oct 2026, Apache 2.0

Main source: the official model card [5]. The release date is from [11]; the card itself doesn't give one.

**Why it fits Arabic and this use case**
- Arabic-centric model with **tool calling**, which our agent depends on: the card includes a tool-calling example and serving flags for automatic tool choice. [5]
- 512K context: plenty for our prompt, state block, tool definitions and history. [5]
- 7B-class (Hugging Face lists it as 9B parameters), small enough to serve cheaply with low latency, which matters for a phone call.

**Evidence (from the developer's model card, vs similar-size models)** [5]

| Benchmark | Jais-3-7B | ALLaM 7B | Qwen3.5-9B |
|---|---|---|---|
| Arabic MMLU | 85.2 | 71.2 | 80.9 |
| Dialect ID (QADI) | 69.0 | 42.8 | 35.7 |
| Arabic IFBench (instruction following) | 91.6 | 18.9 | 58.3 |
| AraGen v3 | 55.0 | 44.9 | 55.7 |

- Instruction following matters most for us: the agent must obey hard rules (never invent prices, read back before confirming).
- **Caveats on this table:**
  - The card doesn't say who ran the ALLaM and Qwen numbers, so I treat all three columns as developer-reported.
  - **Arabic IFBench is IFM's own benchmark and is not public yet** (the card says it "will be released by IFM soon"). The 91.6 vs 18.9 gap, my main reason for this choice, can't be checked independently yet.
  - **All results use high reasoning effort.** A phone agent needs low latency, so we would likely run with less reasoning; scores at lower effort are unknown.
- General finding: tool-calling accuracy drops by an average of 5–10% when users interact in Arabic, whether the tool descriptions are in Arabic or English, so this must be tested in Arabic, not assumed. [6] (The abstract doesn't say whether this is percentage points or relative percent.)

**Hardware and latency**
- The card's reference setup is BF16 on a single H100 (80 GB), tensor parallel 1. [5]
- ~18 GB weights in bf16 (the BF16 GGUF file is 18.01 GB, consistent with 9B parameters); 4-bit quantised versions from ~5.6 GB (Q4_K_M GGUF). [11] **Unverified against the official card**, which gives no file sizes.
- Time to first token and tokens/second: **not published for our setup; must be measured**.

**How I would test it**
- **Data:** our existing evaluation set (9 scenarios: delivery→pickup, location change, change after total, early info + corrections, complaint + human mid-order, info-only, out of zone, closed branch, cancel), run 5× each, plus Saudi short-answer and code-switching cases.
- **Metrics:** scenario pass rate; tool-call accuracy (right tool, valid arguments, no hallucinated item IDs); invalid-output rate; guard events (claimed a change without a tool); time to first token; tokens/second; turns per order.
- **Pass criteria (proposed):** no worse than gpt-6.2-sol on a fresh baseline run with the same checks (same scenarios and the same `--repeat` count, run right before); zero invented prices; invalid tool calls < 2%; time to first token under ~500 ms on the target GPU.

**Alternative considered: Qwen3.5-9B (open weights)**
- Strong general and tool-calling ecosystem; slightly higher on AraGen v3 (55.7 vs 55.0). [5]
- Trade-off: much weaker on Arabic instruction following (58.3 vs 91.6) and dialect identification in the same comparison. For a rule-heavy Saudi agent, I'd start with Jais-3-7B and keep Qwen as the fallback if Jais's tool calls prove less reliable in our tests.
- I also considered **ALLaM-7B** (Saudi: built by NCAI at SDAIA) but excluded it for two reasons: its 4,096-token context is tight for our prompt + tools + history, and its model card claims no tool-calling support, which our agent depends on. [7] Its card metadata says Apache 2.0, but the card text only says "see the LICENSE file" (**unverified**).

---

## 3. Text-to-speech (TTS)

### Choice: NAMAA-Saudi-TTS (NAMAA Community), MIT license

**Why it fits Arabic and this use case**
- Targets **natural Saudi dialect speech** for everyday conversation, not formal Arabic. [8]
- Built on the Chatterbox Multilingual architecture; small (Hugging Face lists 0.5B parameters), so it can run on modest GPUs. [8]
- MIT license: commercial use allowed. [8]

**Evidence**
- No published evaluation numbers. [8] This is the weakest evidence of the three, so testing matters most here.
- Known limits from the model card: missing diacritics (tashkeel) may hurt pronunciation, and number normalisation "will be improved in future releases". [8] Our agent already converts numbers, prices and order IDs to words in code before TTS, which covers the number limit.

**Hardware and latency**
- Runs on GPU (CUDA), Apple MPS or CPU. [8] Time to first audio and real-time factor: **not published; must be measured**.

**How I would test it**
- **Data:** 50 restaurant sentences covering menu items, prices, quantities, area names, order IDs, national address codes and English words, plus our agent's real replies from the evaluation logs.
- **Metrics:** pronunciation accuracy (each name/number correct? yes/no); intelligibility via round-trip CER (TTS → our STT → compare text); naturalness MOS (1–5) from 5+ Saudi listeners; time to first audio; real-time factor.
- **Pass criteria (proposed):** ≥ 95% of prices, quantities and IDs pronounced correctly; MOS ≥ 4 from Saudi listeners; time to first audio under ~300 ms with streaming.

**Alternative considered: Habibi (unified-dialect Arabic TTS, 2026)**
- Covers 12+ regional dialects, including Saudi: its SAU subset covers Najdi, Hijazi and Gulf Arabic. [9]
- The authors report it is highly competitive with ElevenLabs Eleven v3 (alpha) on intelligibility, speaker similarity and naturalness; the per-dialect tables are mixed. They say all checkpoints and code are released (**unverified**: I didn't check the release). [9]
- Trade-off: broader dialect coverage and published evaluation, but no license is stated for the weights (**unverified**; the CC BY 4.0 on arXiv covers the paper only). NAMAA is narrower but Saudi-focused and clearly MIT.
- Excluded: a Saudi fine-tune of XTTS-v2, because it is CC BY-NC 4.0 (non-commercial only). [10]

---

## Summary

| Layer | Choice | License | Key numbers I care about | Biggest risk |
|---|---|---|---|---|
| STT | Jais-ASR | Apache 2.0 | WER/CER, key-info accuracy, code-switch WER, latency | Phone-quality (8 kHz) Saudi audio not in benchmarks; not the best on SADA |
| LLM | Jais-3-7B | Apache 2.0 | Task success, tool-call accuracy, TTFT, tokens/s, context | Very new; key benchmark not public; tool-calling reliability unproven in our tests |
| TTS | NAMAA-Saudi-TTS | MIT | Pronunciation of names/digits, MOS, TTFA, RTF | No published evaluation |

## Sources
[1] IFM, "Introducing Jais-ASR" — https://ifm.ai/blog/jais-asr/
[2] Hugging Face model cards, IFM/Jais-ASR and IFM/Jais-ASR-FP8 — https://huggingface.co/IFM/Jais-ASR and https://huggingface.co/IFM/Jais-ASR-FP8
[3] "SADA: Saudi Audio Dataset for Arabic", IEEE ICASSP (SDAIA and the Saudi Broadcasting Authority). **Unverified**: listed as an ICASSP paper, but I didn't find or read the full text; the size and source figures come from the dataset's own listing.
[4] Cohere, "Meet Cohere Transcribe Arabic" — https://huggingface.co/blog/CohereLabs/cohere-transcribe-arabic-07-2026-release
[5] Hugging Face model card, inception42/Jais-3-7B — https://huggingface.co/inception42/Jais-3-7B (links the paper "Jais 3: Introducing Arabic-centric Agentic AI", https://arxiv.org/abs/2611.10224, not read)
[6] "Arabic Prompts with English Tools: A Benchmark" — https://arxiv.org/abs/2601.05101
[7] Hugging Face model card, ALLaM-7B-Instruct-preview — https://huggingface.co/humain-ai/ALLaM-7B-Instruct-preview; paper "ALLaM: Large Language Models for Arabic and English", ICLR 2025 — https://openreview.net/forum?id=MscdsFVZrN
[8] NAMAA-Saudi-TTS model card — https://huggingface.co/NAMAA-Space/NAMAA-Saudi-TTS
[9] "Habibi: Laying the Open-Source Foundation of Unified-Dialectal Arabic Speech Synthesis" (arXiv 2601.13802) — https://arxiv.org/abs/2601.13802
[10] Saudi XTTS-v2 model card — https://huggingface.co/Rabe3/saudi-xtts-v2
[11] "Jais 3 Explained" (third-party blog; used only for the release date and GGUF file sizes) — https://miraflow.ai/blog/jais-3-explained-open-arabic-llm-375b-moe-benchmarks-2026
[12] Alharbi et al., "Saudi ASWAT: A Large-Scale Corpus of Spontaneous Saudi Arabic Speech", LREC 2026 — https://aclanthology.org/2026.lrec-1.124/
[13] Hugging Face model card, audarai/Audar-ASR-V1-Turbo — https://huggingface.co/audarai/Audar-ASR-V1-Turbo; licence — https://www.audarai.com/license/audarai-community-license-v1.0/
