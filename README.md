<div align="center">

# Yapper

**Offline voice dictation for Windows, powered by local speech models.**
Hold a key, talk, and your words are typed into any app.

Maintained by **Amit Rajegaonkar**.

[![license](https://img.shields.io/badge/license-MIT-2f2927.svg)](LICENSE)
![python](https://img.shields.io/badge/python-3.9--3.13-e87553.svg)
![offline](https://img.shields.io/badge/100%25-offline-3b9a73.svg)
![version](https://img.shields.io/badge/version-2.0-6b5b95.svg)

</div>

---

A local dictation app for people who **mix English and Hindi** and want
their voice as **Roman text** (`kal meeting hai na?`) to paste into ChatGPT, Claude, an editor, a chat box,
anywhere. No account, no subscription, no cloud: audio never leaves your machine.

## Optional display fonts

The Akira Expanded and Bethany Elingston font files are not redistributed with this public repository. If you have permission to use them, place `main_font.otf` and `Bethany_Elingston.otf` in `assets/`. The desktop UI falls back to Segoe UI when they are absent.

## Speech models

- **Two Hinglish speech models.** A **base** model and a retrained **tiny**
  model, both fine-tuned on ~304 hours of Indian speech (v1: tiny only).
- **Moonshine Streaming Medium Q8 is the English default.** During dictation, Yapper decodes
  short speech segments in the background on either GPU or CPU. This avoids the growing backlog
  measured with one long native stream on this AMD system. Whisper Tiny English Q8 GGUF remains available with
  `--model whisper-gguf`. The base and tiny models remain available for Hinglish.
- **Whisper precision is configurable.** The Hinglish int8 models are 41 / 76 MB; `--fp32`
  selects larger full-precision weights for those models.

## Install and run

1. Install **Python 3.9 - 3.13** from [python.org](https://www.python.org/downloads/)
   (Windows: tick *"Add python.exe to PATH"*).
2. From the project directory, run:

```bash
python run.py
```

That's it. The **first run** sets everything up by itself (a few minutes):
creates a private `.venv` and installs the dependencies. The default English model is
Moonshine Streaming Medium Q8 (about 296 MB), downloaded once from Hugging Face. Choose
`--model whisper-gguf` for the local `models/whisper-tiny.en-Q8_0.gguf` file, or `--model base`
for Roman Hindi and Hinglish.
If you have an NVIDIA GPU, it first checks for CUDA libraries already on your computer (CUDA Toolkit 12 +
cuDNN 9) and uses them; only if they are missing does it download the CUDA runtime (~1 GB, one time).
Later runs start in seconds.

**Use it:** put the cursor in any text field, **hold Left Ctrl, speak, release**. A small mascot in the
corner shows when it's listening and thinking; Yapper lives in the system tray (right-click -> Quit).
Right-click the tray icon and open **Microphone** to choose an input or return to the system default.
The choice is saved for the next launch.

### Electron desktop interface (Windows preview)

On the first Electron launch, the setup wizard requests microphone access, displays a live microphone
test, lets you press a shortcut to assign it, and asks whether you prefer English or Hinglish.
English selects Moonshine Streaming Medium Q8. Hinglish selects Whisper Tiny Hinglish V2
int8 model. Left Ctrl is the suggested default shortcut. You can change the language later in
**Settings → General → Preferred language**. Changing language reloads the speech engine.

The Electron interface adds an always-visible, movable dictation indicator and a Settings window.
It is an empty rounded square when idle and expands into a compact waveform pill while listening
or processing, without taking keyboard focus. The shortcut starts dictation only when its selected
key is pressed without other keys or modifiers such as Windows, Alt, or Shift. If a second key is
pressed while recording, Yapper cancels that recording instead of transcribing a keyboard shortcut.
The existing Python engine still handles the microphone, hotkey, Moonshine, and optional local cleanup.
Run one interface at a time so they do not compete for the microphone and shortcut.

First run `python run.py` once to create `.venv`, then in PowerShell:

```powershell
cd electron
& "C:\Program Files\nodejs\npm.cmd" install
& "C:\Program Files\nodejs\npm.cmd" start
```

After setup, Yapper starts in the system tray with the floating dictation pill visible. Left-click
the tray icon to open Home. Closing Home keeps dictation running in the tray. The tray and app
window use `assets/yapper-custom-icon.ico`. Search by phrase or choose a day to filter, copy or
delete saved dictations.
The Electron app saves text, timestamp, word count and audio duration in `dictations.sqlite`
under its Electron user data folder. This database is local and unencrypted. Audio is not stored.
Under **Settings → Data & privacy**, pause saving or delete history. Deleting entries also
removes their contribution to Insights. Existing sessions from before this update cannot be imported.

Insights counts consecutive local calendar days, including a streak ending yesterday until today
ends. Speed divides total saved words by total recorded minutes, including pauses and recording tails.
See [design.md](design.md) for the desktop palette, typography and component conventions.

Right-click the tray icon to open Settings, show or hide the bar, reset its position, or quit.
Drag the pill to dock it at bottom center, left center, or right center. It snaps to the closest
dock when released and remembers that dock across launches. During a drag, three white docking
targets appear over a dimmed desktop. The idle pill is smaller than the recording waveform pill.
Settings lets you choose the microphone and shortcut, enable cleanup,
switch between GPU-preferred and CPU-only inference, set the cleanup writing tone, and edit the
recognition vocabulary and personal dictionary. The actual inference backend is shown in Settings.
Changing the compute device restarts the speech engine. The tone preview shows what the local
cleanup model will produce from sample text; tone affects formatting more than wording.
The **Audio after release** setting trades a little final-word protection for a shorter fixed delay.
The microphone list shows one entry per physical input, without repeating Windows audio protocols.
In **Settings → System → Advanced model options**, choose Moonshine, a locally supplied Whisper Tiny English GGUF,
or the Hinglish Whisper Tiny/Base models. You can also choose a compatible local Moonshine or Whisper
speech-model `.gguf` file, or a local Whisper CTranslate2 folder with `model.bin` and `config.json`.
Select the matching model family before browsing. A local Whisper Tiny GGUF file such as
`models/whisper-tiny.en-Q8_0.gguf` can be selected here. Standard `.pt`, `.safetensors`, `.onnx`,
and GGUF language models are not speech models supported by this app. Changing models restarts
the engine and keeps the chosen path in Yapper's settings.
When text cannot be inserted, a compact transcript card appears with a Copy button and the full
dictation is placed on the clipboard. If focus moved away from the window that was active when
dictation started, Yapper skips automatic paste and keeps the card open so the text is not lost.
Successful dictation inserts quietly and restores the previous clipboard contents. The latest full
dictation is still available from **Copy Last Transcript** in the tray menu.
To compare CPU and GPU, dictate the same sentence with cleanup off first; Settings shows the
backend actually selected and the last dictation's processing time. Then enable cleanup to
measure the full two-model pipeline. Cleanup 1 always runs on the CPU.
The bar remembers its position and visibility between launches. This is a development launch;
the self-contained Windows installer and bundled Python runtime are not yet built.

## Improve dictation

For recurring mistakes, right-click the tray icon and choose **Personal dictionary**.
Enter one correction per line, with the exact phrase Yapper usually types on the left.
For names and technical terms, use **Recognition vocabulary** in the tray menu. Add up to
20 terms, one per line. The Whisper GGUF model sees these terms while recognizing speech.
The personal dictionary applies after recognition and works with both GGUF models.
When using Whisper GGUF, short dictionary replacements also become recognition vocabulary
automatically, so a correction such as `g g u f = GGUF` helps both stages.

For optional filler removal, punctuation and spoken self-corrections, use **Clean up dictation**
in the tray menu. This downloads Spokenly Cleanup 1 (639 MB) once and runs it locally with
llama.cpp. The model stays loaded while enabled. On Windows, Yapper downloads the prebuilt
CPU runtime automatically. Turn the option off to stop using cleanup. You can also compare
file transcription with `--cleanup` and `--no-cleanup`, for example:

```bash
python run.py --model whisper-gguf --cpu --no-cleanup --transcribe clip.wav
python run.py --model whisper-gguf --cpu --cleanup --transcribe clip.wav
```

```text
wisper flow = Wispr Flow
git hub = GitHub
open ai = OpenAI
```

Corrections apply locally to every transcript, including file transcription. They ignore case,
match whole words, and prefer the longest matching phrase. Use specific phrases to avoid
changing unrelated sentences. Remove a line to stop applying that correction.

Pressing the hotkey again during the short recording tail continues the same clip.
If you start another clip while Yapper is transcribing, both results paste in order.
Keep the intended text field focused until dictation finishes.

> Use the python.org Python, not Anaconda. If you start `run.py` from Anaconda, it finds a python.org
> Python on its own and uses that instead.

## Options

```bash
python run.py                  # Moonshine Streaming Medium Q8; GPU streaming when available
python run.py --model whisper-gguf  # local Whisper Tiny English Q8 GGUF
python run.py --model base     # Roman Hindi and Hinglish
python run.py --model tiny     # fastest Hinglish model; downloads once
python run.py --fp32           # full-precision weights (bigger one-time download)
python run.py --cpu            # never use the GPU
python run.py --transcribe meeting.wav notes.mp3   # transcribe files, no GUI
```

| Model | Size (int8 / fp32) | Word error rate* | Speed, 5 s of speech** (CPU / GPU) | Get it |
|---|---|---|---|---|
| **base** (Hinglish) | 76 MB / 290 MB | **20.0%** | ~0.9 s / ~0.4 s | downloaded on first use |
| **tiny** | 41 MB / 151 MB | 24.5% | ~0.5 s / ~0.2 s | downloaded on first use |

\* average over 14 test sets, see [Benchmarks](#benchmarks). \*\* Ryzen 5 5600H laptop / GTX 1650, int8.

**int8 or fp32?** int8 is the default because it is 4x smaller and fast on any CPU, and it costs almost
nothing in accuracy. Measured in the app on 2,560 held-out clips (word error rate):

| | int8 (CPU) | int8 (GPU) | fp32 (GPU) |
|---|---|---|---|
| base | 25.3% | 25.1% | 24.9% |
| tiny | 30.2% | 29.6% | 29.5% |

Downloaded models live in `~/.yapper/models/`. If a download fails (no internet), Yapper keeps working
with a previously downloaded tiny model.

## Settings

Optional. Create or edit `~/.yapper/config.json` (command-line flags override it for one run):

```json
{
  "model": "moonshine",
  "precision": "int8",
  "device": "auto",
  "hotkey": "ctrl_l",
  "input_device": null,
  "silence_peak": 0.02,
  "auto_paste": true,
  "mascot": true,
  "size": "small"
}
```

- **model** `moonshine` (default, streaming English) | `whisper-gguf` (English) | `base` (Hinglish) | `tiny` (Hinglish).
  **precision** `int8` | `fp32` applies to the Whisper models only. **device** `auto` | `cuda` | `cpu`.
- **hotkey** `ctrl_l` (default), `ctrl_r`, `alt_r`, `f9`, `f8`, `pause`, ... Use Settings to change it.
- **input_device** `null` follows the system default; choose a specific device from the tray menu to save it here.
- **silence_peak** clips quieter than this count as "no speech"; raise it if background noise gets typed.
- **mascot** `false` for tray-only (also a tray toggle). **size** `small` | `medium` | `large`.

## Troubleshooting

- **"needs Python 3.9-3.13"** - install it from python.org and run `python run.py` again.
- **GPU not used** - the startup line says `on cuda` or `on cpu`. GPU mode needs an NVIDIA driver that
  supports CUDA 12 or newer; Yapper falls back to the CPU otherwise. After updating the driver, delete
  `.venv/.installed` so the GPU setup runs again. Use `--cpu` to skip the GPU entirely.
- **Background noise gets typed** - raise `silence_peak` in the settings.
- **Microphone failed** - check the console for the input device and formats that failed. Make sure
  the microphone is connected, selected as the system input device, and allowed for desktop apps.
- **Start over** - delete the `.venv` folder (reinstalls dependencies) and/or `~/.yapper` (settings and
  downloaded models).
- **macOS / Linux** - should work; you may need to allow microphone and accessibility (keyboard) access.
  Tested on Windows 11.

## How it works

```
hold key -> mic -> Whisper (fine-tuned, CTranslate2) -> romanized text -> pasted into the focused field
```

The speech models are OpenAI Whisper (tiny / base) fine-tuned to write Hindi and Hinglish directly in
Roman script, running on [faster-whisper](https://github.com/SYSTRAN/faster-whisper) /
CTranslate2 (no PyTorch). A short pre-roll keeps your first syllable; near-silent clips are ignored.

## Technology and license

Yapper is maintained by Amit Rajegaonkar. It uses [OpenAI Whisper](https://github.com/openai/whisper),
[faster-whisper](https://github.com/SYSTRAN/faster-whisper), CTranslate2, Moonshine, and local GGUF
models. Source code is distributed under the [MIT license](LICENSE). Model files retain their own
licenses and download locations.
