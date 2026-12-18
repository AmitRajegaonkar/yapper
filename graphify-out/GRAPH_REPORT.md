# Graph Report - yapper  (2026-12-18)

## Corpus Check
- Corpus is ~16,909 words - fits in a single context window. You may not need a graph.

## Summary
- 399 nodes · 723 edges · 18 communities (15 shown, 3 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 57 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Electron Shell and History
- Speech Recognition Engine
- Python Configuration and Controls
- Launcher and Environment Setup
- Cleanup Model and Text Processing
- Python Tray Interface
- Desktop Design and Layout
- Electron Python Bridge
- Dashboard and Insights
- Settings Interactions
- Electron Package Metadata
- Microphone Capture
- Onboarding Wizard
- Hinglish Model Downloads
- Floating Pill Waveform
- Transcript Fallback Card
- Privacy Settings UI
- System Settings UI

## God Nodes (most connected - your core abstractions)
1. `main()` - 22 edges
2. `main()` - 19 edges
3. `Controller` - 18 edges
4. `Recorder` - 15 edges
5. `HotkeyListener` - 14 edges
6. `MascotWidget` - 13 edges
7. `_bootstrap()` - 12 edges
8. `correct_words()` - 12 edges
9. `Config` - 12 edges
10. `MoonshineASR` - 11 edges

## Surprising Connections (you probably didn't know these)
- `_device_setting()` --uses--> `Config`  [INFERRED]
  run.py → yapper/config.py
- `_model_setting()` --uses--> `Config`  [INFERRED]
  run.py → yapper/config.py
- `main()` --calls--> `main()`  [EXTRACTED]
  run.py → yapper/app.py
- `main()` --calls--> `main()`  [EXTRACTED]
  run.py → yapper/bridge.py
- `Desktop app` --conceptually_related_to--> `Dictation pill`  [INFERRED]
  README.md → electron/overlay.html

## Import Cycles
- None detected.

## Communities (18 total, 3 thin omitted)

### Community 0 - "Electron Shell and History"
Cohesion: 0.05
Nodes (44): {app,BrowserWindow,ipcMain}, dir, fs, path, { DatabaseSync }, { app, BrowserWindow, clipboard, dialog, ipcMain, Menu, nativeImage, screen, session, Tray }, appIcon, broadcast() (+36 more)

### Community 1 - "Speech Recognition Engine"
Cohesion: 0.08
Nodes (18): _add_cuda_dlls(), ASR, build(), correct_words(), cuda_available(), cuda_dirs(), gpu_works(), _lead_pad() (+10 more)

### Community 3 - "Launcher and Environment Setup"
Cohesion: 0.11
Nodes (22): _bootstrap(), _child_env(), _clean_env(), _device_setting(), _driver_cuda(), _find_pythons(), _gpu_works(), _in_venv() (+14 more)

### Community 4 - "Cleanup Model and Text Processing"
Cohesion: 0.09
Nodes (6): Cleanup, _download(), format_tone(), Controller, _run(), Recorder

### Community 5 - "Python Tray Interface"
Cohesion: 0.09
Nodes (11): _key_label(), main(), choose_microphone(), on_ready(), on_state(), populate_microphones(), add_choice(), toggle_mascot() (+3 more)

### Community 6 - "Desktop Design and Layout"
Cohesion: 0.08
Nodes (23): Dashboard layout, Floating bar dock targets, Dictation pill, Live waveform, Dictionary settings, General settings, Home and history page, Insights page (+15 more)

### Community 7 - "Electron Python Bridge"
Cohesion: 0.14
Nodes (13): Commands, emit(), main(), handle(), preview(), on_ready(), on_state(), read_commands() (+5 more)

### Community 8 - "Dashboard and Insights"
Cohesion: 0.20
Nodes (19): ago(), append(), days, displayName, icon(), insights(), iso(), metrics() (+11 more)

### Community 9 - "Settings Interactions"
Cohesion: 0.11
Nodes (16): chooseModel, cleanup, computeDevice, corrections, current, hotkey, language, mic (+8 more)

### Community 10 - "Electron Package Metadata"
Cohesion: 0.17
Nodes (11): author, description, devDependencies, electron@45.8.1, main, name, private, scripts (+3 more)

### Community 11 - "Microphone Capture"
Cohesion: 0.28
Nodes (3): _device_key(), _main_input_devices(), _microphone_label()

### Community 12 - "Onboarding Wizard"
Cohesion: 0.25
Nodes (6): descriptions, keyCodes, startMicrophone(), steps, stopMicrophone(), titles

### Community 13 - "Hinglish Model Downloads"
Cohesion: 0.52
Nodes (3): _complete(), local_path(), resolve()

### Community 14 - "Floating Pill Waveform"
Cohesion: 0.50
Nodes (4): bars, labels, quiet(), render()

### Community 15 - "Transcript Fallback Card"
Cohesion: 0.50
Nodes (3): copy, message, text

## Knowledge Gaps
- **12 isolated node(s):** `History and insights`, `Floating bar dock targets`, `Live waveform`, `General settings`, `System settings` (+7 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 150 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **3 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `main()` connect `Python Tray Interface` to `Speech Recognition Engine`, `Python Configuration and Controls`, `Launcher and Environment Setup`, `Cleanup Model and Text Processing`, `Electron Python Bridge`?**
  _High betweenness centrality (0.060) - this node is a cross-community bridge._
- **Are the 10 inferred relationships involving `main()` (e.g. with `edit_dictionary()` and `edit_vocabulary()`) actually correct?**
  _`main()` has 10 INFERRED edges - model-reasoned connections that need verification._
- **What connects `History and insights`, `Floating bar dock targets`, `Live waveform` to the rest of the system?**
  _12 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Electron Shell and History` be split into smaller, more focused modules?**
  _Cohesion score 0.052600818234950324 - nodes in this community are weakly interconnected._
- **Why does `Controller` connect `Cleanup Model and Text Processing` to `Python Configuration and Controls`, `Python Tray Interface`, `Electron Python Bridge`?**
  _High betweenness centrality (0.054) - this node is a cross-community bridge._
- **Are the 7 inferred relationships involving `main()` (e.g. with `handle()` and `on_ready()`) actually correct?**
  _`main()` has 7 INFERRED edges - model-reasoned connections that need verification._
- **Should `Speech Recognition Engine` be split into smaller, more focused modules?**
  _Cohesion score 0.07619738751814223 - nodes in this community are weakly interconnected._
## Extraction notes

Semantic agent token usage was not exposed by this runner; the zero token count in the generated report means unmetered, not free. The graph health diagnostic found 102 dangling endpoint edges, 1 self-loop, and 108 endpoint pairs collapsed by the default undirected graph. Structural queries may miss some relationships.
