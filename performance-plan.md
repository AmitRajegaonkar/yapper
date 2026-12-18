# Yapper 1.0 — performance improvement plan

## Goal

Make everyday dictation feel immediate on a Windows laptop using the existing local Moonshine and Cleanup 1 models. Preserve transcription accuracy, quiet speech, Hinglish, dictionary corrections, snippets, writing tone, automatic lists and the transcript fallback. The highest priorities are time from release to insertion and avoiding unnecessary LLM work.

This document is an implementation brief for the next agent. The 1.0 installer is the baseline. Implement the phases in order, measure each phase independently, and keep changes only if they improve the relevant measure without compromising correctness.

## How the current pipeline works

```mermaid
flowchart LR
    A[Hotkey] --> B[Recorder]
    B --> C[Moonshine stream worker]
    C --> D[Decode audio segment]
    D --> E[Optional Cleanup 1]
    E --> F[Accumulate text]
    B --> G[Release and audio tail]
    G --> H[Wait for stream worker]
    F --> H
    H --> I[Lists, spelling and paste]
    I --> J[History or popup]
```

- `yapper/recorder.py` keeps the microphone open and retains about 600 ms of audio before the trigger. It captures 100 ms blocks and supports native microphone sample rates before converting to 16 kHz mono. The callback queues blocks while recording.
- `yapper/moonshine.py`, `MoonshineStream`, runs short offline model sessions during recording because the native streaming implementation previously became slower as its history grew. It considers a quiet boundary after 4.5 seconds and forces a cut around 7 seconds. It runs recognition and optional cleanup serially for each segment. A final tail below 700 ms can require decoding the preceding segment again.
- `yapper/controller.py` waits the configured postroll (default 400 ms), stops recording, and waits for the remaining work before applying list formatting, spelling, and insertion. Non-streaming Whisper currently decodes the accumulated clip after release.
- `yapper/cleanup.py` starts a local llama-server with four CPU threads and a 2048-token context. Every call to `Cleanup.apply` sends a request with up to 256 generated tokens and a 30-second HTTP timeout. When cleanup is enabled, the Moonshine worker currently calls it on each nonempty segment. The server is already prewarmed by the controller.
- `yapper/bridge.py` sends status and timing to Electron. `electron/settings.js` shows a last-dictation time, but the current timer ends around the dispatch of the paste signal, before actual delivery completes. Non-streaming recognition and cleanup lack breakdowns.
- `run.py` uses dependency hashes to skip unnecessary installs in an existing virtual environment. The installer currently creates a new version directory, including a fresh environment, on every install. The model cache and history can survive upgrades.

## Phase 0 — establish a baseline

Files: `yapper/controller.py`, `yapper/moonshine.py`, `yapper/cleanup.py`, `yapper/bridge.py`, `electron/settings.js`.

1. Add timing using `time.perf_counter()` (monotonic). Record trigger release, final audio block, end of capture, queue wait, ASR start/end, cleanup start/end, formatting end, and actual paste/fallback completion. Associate each measurement with its own session so concurrent dictations cannot mix measurements. Keep existing timing fields for compatibility and add fields for new measurements.
2. Record model, reported device, cleanup mode, audio seconds, segment count, cleanup requests/skips, and whether fallback was used. Keep metrics free of raw speech and text. Use development logs and the existing timing event rather than introducing a new database.
3. Measure cold startup separately from warm startup. For dictation latency, warm both engines before taking measurements, and exclude model download and installation time. Report median and p95 release-to-delivery latency, ASR real-time factor (inference seconds / audio seconds), and cleanup request count. Track CPU, GPU and memory for the Python bridge, llama-server and Electron process group.
4. Create a repeatable local evaluation corpus with reference text. Include short commands, 5–10 second sentences, 30 and 90 second dictations, continuous speech, pauses, quiet speech, Hinglish, names, C++, GGUF, numbers, negation, self-corrections, lists, and exact snippet phrases. Use consented audio or synthetic audio stored outside git. Evaluate the same clips and release points for every variant. Run at least 10 warm repeats of representative short and long cases on the user's AMD system using CPU and GPU preferred, with cleanup off and on. Record actual backend, capture rates, and model version.
5. Save a small benchmark report with baseline observations, rather than assuming any latency improvements from the code alone. Existing tests under `tests/` cover audio sensitivity and list formatting and should pass before and after the changes.

## Phase 1 — adaptive cleanup (first implementation priority)

Files: `yapper/cleanup.py`, `yapper/controller.py`, `yapper/moonshine.py`, `yapper/config.py`, `yapper/bridge.py`, `electron/settings.html`, `electron/settings.js`.

**Problem:** Clean transcripts still go through the LLM. Slow cleanup also blocks the recognition worker from doing its next segment.

1. Preserve the existing cleanup enabled switch. Add a backward-compatible cleanup policy with `always` and `adaptive` values. Existing users with cleanup enabled should retain `always` until they choose adaptive, or until the evaluation demonstrates comparable quality and a migration is explicitly chosen. Disabled cleanup must continue to skip the LLM completely. Do not redesign the settings screen; add a small choice next to the existing cleanup setting.
2. Centralize the policy in `cleanup.py`. Classify each final transcript or context-aware batch using inexpensive text features. Skip the LLM only for high-confidence clean inputs in Auto tone: ordinary complete sentences, intact punctuation, no repair cue, hesitation or suspicious repetition. Route uncertain cases, corrections such as “Tuesday, sorry, Wednesday”, natural enumerations, repeated phrases, ambiguous punctuation, names requiring contextual repair, and unsupported language patterns through the model. Non-Auto writing styles should use the model until equivalence has been demonstrated. Avoid using topic-specific phrases or lists of product names as criteria.
3. Apply dictionary and snippet behavior consistently on both paths. Run deterministic formatting at the appropriate existing stage, ideally once after assembly, so skipping cleanup cannot skip list formatting, spelling or tone. Keep snippet expansions out of LLM rewriting. Do not strip fillers naively from literal text such as “the word um” or remove deliberate repeated words.
4. Use the same policy from both Moonshine streaming and the completed-clip Whisper path. Keep cleanup preview explicitly invoking the selected tone. Ensure session-local configuration is stable for an in-flight dictation. Track whether cleanup was performed or intentionally skipped per segment to prevent a duplicate cleanup pass at finalization.
5. Size output token limits conservatively using a measured tokenizer or generous word-based upper bound. Keep enough room for long sentences and expanded punctuation. If the server returns a truncated response, empty output, unexpected shape, or times out, fall back to the source text; record the reason in metrics. Never silently drop the tail of a transcript. Maintain the existing local server protocol unless its installed binary is verified to support a different one.
6. Benchmark adaptive versus always. An initial target is at least 50% fewer model calls on the clean-sentence subset and at least 20% lower median release-to-delivery time with adaptive cleanup. For repair-heavy clips, retain meaningful corrections and no additional missing words, numbers or names. Evaluate manual examples in addition to word error rate.

## Phase 2 — keep recognition ahead of real time

Files: `yapper/moonshine.py`, `yapper/controller.py`, `yapper/recorder.py`.

**Problem:** The single stream worker performs recognition and cleanup sequentially. Incoming audio queues while it waits for cleanup. The current segmentation can leave several seconds of undecoded audio at release.

1. Separate audio buffering/segmentation, recognition, and optional cleanup into bounded stages. Keep a single recognition worker per model and reuse the existing inference lock. Use one cleanup worker with a FIFO of numbered segments, allowing recognition to continue while the local LLM processes prior text. Assemble results in segment order. Limit queued work or coalesce it sensibly under sustained overload; retain the original audio for recovery. Never block the microphone callback or discard captured speech.
2. Keep a small rolling audio buffer and cached per-frame energy rather than repeatedly concatenating and scanning the whole pending array each 100 ms. Calculate energy on 20–30 ms frames and use a rolling noise-floor estimate. Start by evaluating minimum segment lengths around 2–3 seconds, preferred boundaries after 200–350 ms of relative silence, and a hard limit around 5–7 seconds. Treat these as experimental parameters, not mandatory defaults. Keep an absolute maximum below the model's accepted length.
3. Capture and preserve a short boundary context. Only cut at a verified boundary or use the quietest available region under continuous speech. If overlapping audio is introduced, deduplicate only at segment boundaries with reliable token matching; avoid dropping deliberate repeated words. Compare cross-boundary words, punctuation, and self-corrections to baseline.
4. Track segments using identifiers and raw text. Keep results provisional until all boundary and final-tail decisions are made. Replace the existing final-tail re-decode with a measured policy: decode a meaningful tail alone, or merge it with only the necessary prior context and invalidate that segment and its cleanup result. Avoid reprocessing multiple completed segments. A correction spanning two segments must still be available to cleanup with context, including the referenced previous text.
5. On stop: flush the resampler and final audio exactly once, enqueue the final segment, await ordered results, apply final formatting once, and deliver. On cancellation or model/microphone switch, invalidate stale work, wake waiters, and release resources. Retain complete-clip fallback on genuine worker errors. Test consecutive dictations, postroll re-press, errors, and cancellation.
6. Benchmark with model sessions created per segment versus a reused session if the installed runtime explicitly supports independent resets. Keep the existing chunked technique if session reuse retains stale decoder state or degrades quality. Do not switch back to unbounded native streaming simply because it is called streaming.
7. Initial target on the reference system: median warm release-to-delivery <= 750 ms for clean 5–10 second English dictations with adaptive cleanup and p95 <= 1.5 s; long dictations should not grow linearly in release latency when ASR can keep up. If hardware cannot support those numbers, report achieved values and identify the remaining bottleneck. No missing boundary words or truncation.

## Phase 3 — reduce release padding without clipping speech

Files: `yapper/recorder.py`, `yapper/controller.py`, `yapper/config.py`.

1. Keep the existing fixed postroll choices as a fallback. Add an opt-in adaptive mode that terminates after sufficient verified silence following release, for example 150–250 ms, with the existing 400–600 ms as a cap. Base timing on actual sample counts and recent energy history, not UI meter values. Ensure a quiet speaker is never misclassified simply for having low amplitude; use both relative noise floor and the existing normalization/silence guards.
2. If speech continues through release, preserve the configured maximum tail. Preserve pre-roll, click-to-toggle, hold-to-talk, and the current re-press behavior. Stop/cancel timers must use session tokens and be race safe.
3. Evaluate 50+ short and low-volume utterances where users release before finishing; include trailing consonants, background noise and native 44.1/48 kHz devices. Advance only if final-word accuracy is no worse, while median postroll time falls by at least 100 ms for clearly silent endings.

## Phase 4 — compute usage, startup, and upgrade performance

Do after the latency changes have passed their quality checks.

- Compare CPU-only and actual GPU backend for identical inputs. Record inference speed, CPU utilization and GPU shared-memory usage. Prefer measured device performance on the user's integrated AMD GPU. Keep existing CPU fallback and user choice; do not assume GPU is always faster for short segments. Tune cleanup CPU threads (currently four) and ASR thread settings separately and together. Avoid oversubscribing the CPU when two stages run concurrently. No new model or runtime dependency is necessary for the first pass.
- Leave speech and cleanup models loaded for repeated dictations if enabled. Preserve first-launch setup, language-dependent model download and tutorial. Measure startup milestones and reduce unnecessary imports/download checks only where profiling shows a cost. Keep a ready state separate from optional cleanup warmup: a cleanup server failure must not prevent basic transcription.
- `run.py`, `electron/main.js`, `packaging/build-preview.ps1`, `packaging/PreviewInstaller.cs`: design a stable per-user runtime directory keyed by compatible Python version/architecture and dependency set. Do not copy a virtual environment from an old directory; Windows venvs may reference absolute interpreter paths. Reuse a compatible existing runtime on upgrade, verify imports and stamps, and prepare a replacement directory before switching if incompatible. Retain the old installation until the new one is ready. Preserve history SQLite, config, model cache, and previous preview data fallback. Rebuild installer only after verification.
- Electron: measure idle RAM/CPU before opening Home, with Home open, and after closing it. Confirm the meter timer runs only during capture (currently controlled by state in `bridge.py`). The waveform already stops requesting animation frames when stable. Profile expensive status broadcasts, menu rebuilds, history queries and hidden windows before changing them. Update only on meaningful state changes, preserve OSD hover/drag and animation behavior, and release resources on quit.

## Completion checklist and agent handoff

1. Work in small reviewable changes, in the order above. Establish measurements before changing defaults. Separate the initial adaptive-cleanup and streaming scheduling changes so their impact is clear.
2. Add focused regression coverage where the existing tests cannot exercise changed behavior: skip vs cleanup decisions, truncated/error fallback, async segment order, cancellation, tail boundaries, quiet speech, and installation upgrades. Use mocked engines for deterministic logic and the real local models for performance/quality validation. Use `.\.venv\Scripts\python.exe -m unittest discover -s tests` from the repo root (or the test framework required by existing tests), and the existing Electron smoke entry points when applicable. Check syntax and packaging as needed.
3. Preserve all existing functionality, especially focus-change fallback, clipboard, history and Insights, double-tap Left Ctrl, middle-click behavior, dictionary, snippets, list formatting, and setup tutorial.
4. Report baseline and final measurements by clip length, language, cleanup policy, and actual compute device. Include median/p95 latency, request count, CPU/RAM/GPU observations, word error rate where reference text exists, and manual semantic checks. Label unmeasured values as targets. Report unacceptable regressions before switching defaults.
5. Only enable new defaults when results establish a net benefit. Keep a compatible rollback path through existing settings or revert the isolated phase. Once accepted, build a new version of the Windows installer using the packaging script, verify the payload and test clean install plus upgrade with preserved history. The existing 1.0 build can remain available during development.

Suggested first coding task: instrument Phase 0, then implement the Phase 1 shared cleanup policy and its focused regression checks. Do not attempt all performance changes in one patch.
