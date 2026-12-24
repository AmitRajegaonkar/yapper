<p align="center">
  <img src="assets/yapper_logo_transparent.png" alt="Yapper logo" width="160" />
</p>

<h1 align="center">Yapper</h1>

<p align="center"><strong>Speak naturally. Write anywhere.</strong></p>

<p align="center">
  Local voice dictation for Windows, built for English and Hinglish.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue?style=for-the-badge" alt="MIT License" /></a>
  <img src="https://img.shields.io/badge/platform-Windows-0078D4?style=for-the-badge" alt="Windows" />
  <img src="https://img.shields.io/badge/speech%20recognition-local-5B6CFF?style=for-the-badge" alt="Local speech recognition" />
</p>

<p align="center">
  <a href="#quick-start-desktop-app">Get started</a> ?
  <a href="#features">Features</a> ?
  <a href="#speech-models">Speech models</a> ?
  <a href="#troubleshooting">Troubleshooting</a> ?
  <a href="https://github.com/AmitRajegaonkar/yapper/issues">Report an issue</a>
</p>

---

Yapper turns your voice into text in the app you're already using. Hold a shortcut, speak,
and release it to insert your words. Prefer hands-free dictation? Double-tap the shortcut
to start and stop recording.

Speech recognition and optional text cleanup run on your computer. Audio is not uploaded.
An internet connection is needed for initial setup and model downloads; subsequent dictation
runs locally.

> [!NOTE]
> This repository is a source checkout. A Windows installer is not available yet.

## Features

- **Dictate where you work** ? Insert text into your active app with a configurable shortcut,
  or use hands-free mode. If insertion is not safe, copy the transcript from the fallback card.
- **English and Hinglish** ? Choose a local speech model for English or Roman-script Hinglish.
- **A floating dictation pill** ? See a live waveform while recording and dock the pill where
  it suits you.
- **Make it yours** ? Choose your microphone, shortcuts, compute device, recognition
  vocabulary, and personal dictionary.
- **Optional local cleanup** ? Improve punctuation, remove fillers, and handle spoken
  corrections with an on-device cleanup model.
- **History and insights** ? Search and manage previous dictations, and see activity, word
  counts, streaks, and dictation speed.

## Quick start: desktop app

You need Windows, [Python 3.9–3.13](https://www.python.org/downloads/), and Node.js with
npm. The first setup needs an internet connection to install dependencies and download a
speech model. Later dictation runs locally.

1. From the repository root, run `python run.py` once. It creates `.venv`, installs the
   Python dependencies, and downloads the default speech model. When Yapper is ready, quit
   it from the system tray before starting the desktop app.
2. Start the Electron interface:

   ```powershell
   cd electron
   npm.cmd install
   npm.cmd start
   ```

3. Complete the setup wizard: allow microphone access, check the input level, choose a
   shortcut, and select **English** or **Hinglish**.

Yapper then starts in the system tray with a small floating pill. **Hold Left Ctrl, speak,
and release it** to dictate. For hands-free dictation, **double-tap Left Ctrl to start, then
double-tap it again to stop**. Both shortcuts can be changed in Settings. Left-click the
tray icon to open Home; closing Home keeps dictation running.

> Run either the Python tray interface or the Electron interface at one time. Both use the
> same microphone and shortcut.

## What the desktop app does

- **Dictation:** The pill shows a live microphone waveform while recording. Drag it to the
  bottom, left, or right dock. It remembers its position and previews the target as you drag.
  Right-click the pill for quick access to Settings, microphones, history, and the last transcript.
- **History and insights:** Search, copy, or delete previous dictations. Insights show
  activity, streaks, word counts, and dictation speed.
- **Settings:** Change language, microphone, shortcut, compute device, cleanup, writing
  tone, vocabulary, and personal dictionary.
- **Paste fallback:** If Yapper cannot safely insert text, it puts the transcript on the
  clipboard and shows a card with a Copy button. The tray menu also has **Copy Last
  Transcript**.

The desktop app stores transcript text, timestamps, word counts, and recording duration in
`dictations.sqlite` under Electron's user data folder. **Audio is not saved.** The database
is local and unencrypted. Use **Settings → Data & privacy** to pause history or delete it.
Deleting a record also updates Insights.

## Speech models

| Choice | Language | How to get it |
| --- | --- | --- |
| Cohere Transcribe 2.0 Nano Q4_K_M | English; default | Uses the local GGUF or downloads on first selection (about 335 MB) |
| Whisper Tiny Hinglish V2 int8 | Roman-script Hinglish; setup wizard choice | Downloads once on first use (about 41 MB) |
| Whisper Base Hinglish int8 | Roman-script Hinglish; optional | Downloads once on first use (about 76 MB) |
| Whisper Tiny English Q8 GGUF | English; optional | Supply a compatible local speech-model `.gguf` file |

Change between English and Hinglish in **Settings → General → Preferred language**. The
speech engine restarts when you change language or model. **Settings → System → Advanced
model options** also accepts a compatible local Whisper speech-model `.gguf`
file, or a Whisper CTranslate2 folder containing `model.bin` and `config.json`. A GGUF
language model is not a speech model.

Choose **GPU preferred** or **CPU only** in System settings. Yapper shows the backend it
actually selected. CPU mode is useful for comparing performance. The optional cleanup model
always runs on CPU.

## Make transcripts cleaner

**Recognition vocabulary** helps supported Whisper models recognize names and technical
terms. Add one term per line in Settings, such as `C++` or `GGUF`.

**Personal dictionary** replaces recurring mistakes after recognition. Add one rule per
line:

```text
wisper flow = Wispr Flow
git hub = GitHub
open ai = OpenAI
```

**Clean up dictation** uses [S1-mini by Superwhisper](https://huggingface.co/superwhisper/s1-mini-GGUF)
in Q4_K_M format (about 484 MB) for English only. Development uses `models/s1-mini-q4_k_m.gguf`
when present; installed builds download it on first use. The model handles styling, automatic
lists, and email layout through its trained controls. The model stays loaded while cleanup is
enabled. Hinglish bypasses cleanup. See the model's license and notice in its repository.

For a shorter delay after releasing the shortcut, change **Audio after release**. A longer
tail reduces the chance of cutting off your last word.

## Python launcher and command line

You can use Yapper without Electron. From the repository root, run `python run.py` for the
Python tray interface. Hold Left Ctrl to dictate, or double-tap Left Ctrl to start and stop
hands-free dictation. Right-click the tray icon to change the microphone or quit.

| Command | Purpose |
| --- | --- |
| `python run.py` | Start with the default English Cohere Nano model |
| `python run.py --model tiny` | Use Whisper Tiny Hinglish |
| `python run.py --model base` | Use Whisper Base Hinglish |
| `python run.py --cpu` | Force CPU inference |
| `python run.py --fp32 --model base` | Use full-precision Whisper Base weights |
| `python run.py --cleanup` | Enable local text cleanup for this run |
| `python run.py --transcribe clip.wav` | Transcribe an audio file without opening the tray UI |

Use `python run.py --help` for all launcher options. The optional `--model whisper-gguf`
expects `models/whisper-tiny.en-Q8_0.gguf` to exist locally; that file is not included in
this repository.

Settings are saved in `~/.yapper/config.json`. Models downloaded on first use are cached in
`~/.yapper/models/`. Command-line flags override saved settings for that run.

## Troubleshooting

- **Microphone does not work:** Check Windows microphone permission for desktop apps, then
  select the intended input in Yapper Settings. The microphone list groups duplicate Windows
  audio protocols.
- **No GPU is used:** Check the backend shown in Settings. Cohere uses an available
  backend automatically; Whisper CTranslate2 GPU mode needs a supported NVIDIA CUDA setup.
  Use `--cpu` or **CPU only** when comparing results.
- **First run cannot download a model:** Check your connection, then retry. No model weights
  are bundled in this repository.
- **Text does not appear in the target app:** Keep the target text field focused while
  dictating. If focus changes, use the transcript card or **Copy Last Transcript** from the
  tray.
- **Cleanup feels slow:** Turn off **Clean up dictation** in Settings. Recognition works
  without it.

## Design, fonts, and license

See [design.md](design.md) for the desktop color palette and typography. The optional Akira
Expanded and Bethany Elingston font files are **not redistributed** in this public
repository. If you have permission to use them, place `main_font.otf` and
`Bethany_Elingston.otf` in `assets/`. The interface falls back to Segoe UI when they are
absent.

Yapper is maintained by **Amit Rajegaonkar**. The source code is provided under the [MIT
license](LICENSE). Speech models and fonts have separate licenses; review their terms before
redistributing them.
