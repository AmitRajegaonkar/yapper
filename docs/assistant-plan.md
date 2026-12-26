# Yapper desktop assistant implementation plan

Status: design handoff for the Windows Electron app. The mockups are proposals. Implement in the order below and verify each phase before moving on.

## Product decisions

Keep the current dictation experience intact. Add a separate, local assistant for quick notes, image capture, reminders and one countdown timer. The assistant lives at the top of the screen. The existing bottom OSD handles dictation, including its microphone, menus, status, docking and transcript fallback. Opening the dashboard still lands on Home.

| Gesture | Result |
| --- | --- |
| Hold Left Ctrl | Dictate into the focused application. |
| Double-tap Left Ctrl | Start or stop hands-free dictation. |
| Hold Left Ctrl + Left Windows, then release either key | Record one assistant request. Either press order works. |
| Hover over the top notch | Reveal quick note actions without taking focus. |
| Click Write or the mic in the notch | Start a typed note or a voice request. |
| Drop an image on the notch | Save to Inbox and offer an optional typed or spoken caption. |

The shortcut and explicit mic control are the only voice entry points. Omit wake words, spoken names, assistant naming settings and command inference in ordinary dictation. Keep existing opt-in editing and Enter commands in the dictation path. Use the installed local speech engine. No additional speech model or background listening.

**First release boundaries.** One-time local reminders, a single timer, flat folders and image notes. Defer Google Calendar and phone sync, spoken alerts, arbitrary attachments, automatic categorization, nested folders, recurring reminders and a focus dashboard. The top OSD replaces the earlier idea of using a separate transcript-style reminder pop-up. A reminder can link to an existing note instead of copying its image.

## Read before implementing

- [Design guide](../design.md) governs layout, type, palette, controls, accessibility and release checks. Its experience priorities apply to the assistant. Preserve focus, show the actual result, and use honest empty and error states.
- [Performance plan](../performance-plan.md) describes the capture pipeline, latency baseline and regression strategy. Use the current code for model names and defaults. [README](../README.md) documents the Windows tray, local storage and supported entry points.
- [Dashboard motion](../animation-plans/insights-and-tabs.md) covers deliberate navigation, rapid switches and reduced motion. [OSD icons](../electron/icons/README.md) documents the existing outline icon set. Follow the current local HTML, CSS and JavaScript approach.
- [Future features](../next_features.md) lists note taking. [Local speech API](local-speech-api.md) documents a separate interface. Keep assistant operations internal to the desktop bridge.
- [Graph handoff](../graphify-out/NEXT_CONTEXT.md) can help locate call sites. Verify against source because the graph is a snapshot. [Preview packaging](../packaging/build-preview.ps1) copies top-level Electron HTML, CSS and JavaScript, icons and Python sources. Check new assets in a packaged build.

### Visual references

Use the [top OSD silhouette](../preview-assistant/top-osd.png) with the [revised assistant content](../preview-assistant/assistant-osd.png). Use the [folder and card layout](../preview-assistant/folders.png), [image-only and captioned notes](../preview-assistant/image-notes.png) and [reminder list](../preview-assistant/reminders.png). These are static mockups, with illustrative content and screen dimensions. The earlier flat notes list, separate sidebar buttons and floating top mic pill are superseded. Keep the mockups with this document when sharing the handoff.

## 1. Protect dictation and add assistant capture

**Existing path.** [hotkey.py](../yapper/hotkey.py) matches exact chords and currently cancels an active hold when another key is pressed. [controller.py](../yapper/controller.py) owns session IDs, postroll, worker processing, foreground checks and paste. [recorder.py](../yapper/recorder.py) owns the microphone and preroll. [bridge.py](../yapper/bridge.py) maps controller signals to Electron events. Read these together before editing.

1. Add an Electron-only assistant binding with default `ctrl_l+cmd` using the existing key names. Update [config.py](../yapper/config.py), shortcut validation, bridge status and persistence, [settings.js](../electron/settings.js), [settings.html](../electron/settings.html) and [main.js](../electron/main.js). Support one configurable keyboard chord. Accept this modifier-only combination explicitly. Preserve existing hold, toggle and Enter lists. On older configs or restore, use the default if free. If occupied, leave the assistant unassigned and explain the conflict in Settings. Keep reset, shortcut capture, setup and backup round trips compatible.
2. Resolve the chord before generic cancellation. Use the existing short Ctrl tap window to recognize the second key without delaying ordinary dictation further. Ignore injected events, repeats and assistant releases in double-tap detection. A completed gesture must not open Start. Preserve bare Windows and system chords such as Ctrl+Windows+Left/Right. If a third key joins, abandon the pending assistant gesture and pass the system shortcut through. Test the Windows hook on a real keyboard before shipping.
3. Keep recordings separate. If dictation is already active when Windows is added, finish the prose normally and show “Press Ctrl+Windows again for Assistant” in the top OSD. Require a fresh gesture. During hands-free dictation, show “Stop hands-free dictation first.” Never cancel or replace buffered speech to switch modes. Wait for pending dictation finalization and insertion before accepting another capture. Show a brief busy state when needed.
4. Reuse the recorder, selected model, silence detection, postroll and inference lock. Tag each clip with its mode and request ID at capture time. Keep assistant audio out of the next dictation's preroll. Use a distinct assistant signal and bridge event for listening, processing, result and error. Route assistant text before dictation cleanup, snippets, selection commands, Enter, paste and transcript history. A failed, stale or empty assistant request must never fall back to paste.
5. Keep the Python tray and standalone transcription paths compatible. Reuse the current engine readiness and device handling. An unavailable model or microphone should leave typed notes, image capture and scheduled alerts usable. Release the capture on cancellation, lost key-up, shortcut reconfiguration or shutdown.

## 2. Build the separate top OSD

Use [main.js](../electron/main.js) for the window lifecycle, display selection, tray and existing popup sound. Follow [preload.js](../electron/preload.js) for narrow IPC. Study [overlay.html](../electron/overlay.html), [overlay.js](../electron/overlay.js) and [transcript.js](../electron/transcript.js) for existing conventions. Add dedicated `electron/assistant-osd.html`, CSS and JavaScript. Keep the existing overlay and transcript window independent.

- Create a transparent, frameless, always-on-top, taskbar-hidden window centered at the top edge of the display hosting the current dictation bar. Use the primary display if that display disappears. Reposition on display, DPI and dock changes. Keep the visible shape flush with the top edge, with curved shoulders and rounded bottom corners. Use near-black fill, restrained shadow and Yapper coral for the main action.
- Start at approximately 96 × 12 device-independent pixels with a small handle. On deliberate hover expand to about 428 × 86. On image drop or editing expand downward to about 428 × 160. Clamp to available space. Treat these as starting dimensions and test actual browser tab hit targets. Transparent regions must pass pointer events through. Avoid a full-screen invisible input surface.
- Use a short hover delay around 180 ms, immediate drag feedback and smooth transform/opacity transitions around 180 ms. Keep the top edge fixed. Resize the interactive region with the visible state. Collapse on pointer exit unless editing, listening or showing an alert. Cancel stale transitions on rapid re-entry. Honor reduced motion. Never wait for animation to start recording or save.
- Keep the window inactive on hover, drag, voice capture and alerts. Only explicit editing takes typing focus. Restore the previous app when editing ends if the user has not switched elsewhere. Escape closes the editor. Preserve a nonempty unsaved draft on unexpected focus loss. Provide a keyboard-accessible dashboard equivalent for every action.
- Show only the current task. Hover offers Write, mic and a drop hint. Voice capture shows listening and processing in the top OSD. Use the existing microphone meter data only for the active mode. No duplicate assistant feedback in the bottom bar. Respect the existing sounds setting. Add a separate top OSD visibility control with a tray route to reopen it.
- Validate actual Windows file drops and browser image drags early. Keep the idle hit target small and expand on drag entry. Test native drag delivery to a non-activating window. Offer a dashboard image picker for sources that cannot supply image bytes. Never fetch a dropped remote URL silently.

## 3. Store and display notes

Use [history.js](../electron/history.js) and its SQLite lifecycle as the starting point. Add assistant tables alongside clips in the existing local database. Keep assistant queries independent of dictation history, Insights and the history recording toggle. Use stable IDs, creation and update timestamps, and transactions for related changes. Put assistant operations in a dedicated module such as `electron/assistant-store.js`.

| Record | Minimum data and behavior |
| --- | --- |
| Folder | Stable ID and name. One built-in Inbox. All notes is a view. Deleting a custom folder moves its notes to Inbox after confirmation. |
| Note | ID, folder, text, optional image, created and updated times. Text-only, image-only and captioned images are valid. |
| Reminder | ID, text, optional note ID, local due instant, completion and alert state. Preserve reminder text if its note is deleted. |
| Timer | One active or paused countdown with original duration, deadline or paused remainder, and completion state. |
| Draft | Original request or uncommitted editor text, with its intended operation and optional note ID. |

Store supported image bytes locally with the note so a deleted source file does not break it. Use validated image data, bounded decoding and thumbnails for list views. Prefer SQLite blobs for atomic writes and backup portability. Reject unsupported, corrupt or oversized files with actionable feedback. Keep full images out of routine list responses. Use the installed Electron version's supported file-drop APIs and narrowly scoped IPC. Never render note text as HTML.

**Capture flow.** A dropped image saves immediately to Inbox. After the write succeeds, show the thumbnail, Undo, optional caption field and mic. If untouched, collapse after a short confirmation. A click or Ctrl+Windows while the image editor is active adds context to that specific note. Use the same field for typed and spoken text. Do not overwrite text typed while recognition was running. Save on Done or Enter. Escape leaves the image intact. Undo removes only the newly saved item. Hide the shortcut hint after the first few uses.

**Dashboard.** Extend [dashboard.js](../electron/dashboard.js) navigation and [dashboard.css](../electron/dashboard.css) with one Notes & reminders sidebar item. Open Notes by default. Keep the existing Home filters scoped to Home. Add a dedicated search field and New note or New reminder action. Use the existing tabs, dialogs and keyboard patterns.

- Notes opens on Inbox. Show All notes, Inbox and user folders with counts, plus a create-folder action. Allow rename, move by drag or menu and explicit deletion. Search across folders. Show recent notes first in a two-column card grid, collapsing to one column on narrow windows. A compact folder selector can replace the second sidebar at minimum width.
- Text cards show a short preview and date. Image cards show a thumbnail with optional caption. Click to view the full image and edit. Provide copy, move, remind and delete actions with accessible names. Keep full text and image available in the editor.
- Reminders uses a chronological list with overdue first, upcoming next and a collapsible completed section. Include manual create, edit, snooze, complete, reschedule and delete. Provide an explicit Open note action for linked items.
- Follow [design.md](../design.md) for 22 px shell insets, 16 px gaps, 20 px panels, 9 px controls, 18 px outline icons, 34 px minimum controls, violet focus and readable Segoe UI body text. Use the existing optional heading fonts and fallbacks. Verify 1180 × 810 and 820 × 590.

## 4. Parse commands and deliver reminders

Add a small deterministic assistant parser beside [voice_commands.py](../yapper/voice_commands.py). Return a typed operation with request ID and original text. Keep scheduling and persistence in Electron main. Pass structured time components rather than relying on browser parsing of natural language. Use the local clock at command submission and show the resolved date and time before or immediately after saving.

| Spoken example | Result |
| --- | --- |
| “Note this: ask Priya for the logo” | New Inbox note. Also accept “add to my notes” and “in my notes, add.” |
| “Remind me to call Priya tomorrow at 9 AM” | One-time reminder. Support relative durations, today, tomorrow, weekdays, explicit dates and 24-hour times. |
| “Remind me five minutes before my 3 PM meeting” | Alert at 2:55 PM with meeting context. If the event date is unclear, ask for it. |
| “Remind me about this tomorrow at 10 AM” | Link the current image or open note. If no note is in context, ask the user to choose one. |
| “Set a timer for 10 seconds” | Start a countdown. Also accept “set a 10-minute timer.” |

Recognize English commands initially. Preserve dictated content and existing English/Hinglish dictation behavior. Use the next occurrence for an unambiguous time alone. Ask for AM/PM, a missing date or a valid local time when necessary. Handle past dates, daylight-saving gaps and repeated times explicitly. For unsupported or incomplete commands, show a prefilled review editor with the original words. Never silently save a guessed time.

Run the scheduler in Electron main while the app is in the tray. Recalculate on startup, resume, clock changes, edits and snooze. Schedule against absolute deadlines and check for overdue work periodically. Persist delivery by reminder ID and due instant to avoid duplicate alerts. A successful snooze creates a new due instant. Keep a tray route to overdue reminders. If Yapper is fully quit, show missed reminders on restart. Group a backlog into one summary with View reminders.

Use the top notch for a **15-second** alert with optional short chime, reminder text, time, **+10 min** and **Done**. Pause dismissal on hover or focus. Expiry and dismissal leave the reminder open in the list. A linked reminder offers a thumbnail and Open note. If the user is editing, add a compact alert row below the editor and preserve the draft and caret. Defer sound while the microphone is active. Queue simultaneous alerts without overwriting one another.

## 5. Add one voice timer

Use the same main-process clock and top OSD. Keep the timer out of dashboard navigation. Show remaining time and a small progress indicator using Yapper colors. Keep the idle footprint shallow and the tab strip usable. Expand on hover to show Pause or Resume, Cancel and +10 sec for a short timer or +1 min for a longer timer. Use a 60-second initial duration as the proposed cutoff.

Compute remaining time from the deadline rather than subtracting renderer ticks. Pause stores the remaining duration. Reconcile after sleep and restart. A second start request asks whether to replace the active timer. At zero, show Restart and Dismiss and play the optional chime once. Keep a running timer visible in compact form when another assistant action opens. Give active editing priority, then due alerts, then the running timer. Restore the previous state when an alert closes.

## 6. Integration and release checks

- Extend [history.js](../electron/history.js) export/import and the Data & privacy copy to include notes, images, folders, reminders and assistant preferences. Preserve existing backup compatibility and merge by stable ID. Validate imports before committing. Keep live timers and unfinished drafts local to the current installation. Reconcile alerts after import. Clearing dictation history leaves assistant data intact. Explain that local files and backups are unencrypted.
- Keep assistant writes in the main process. Use the existing context-isolated preload pattern with named operations for list, save, move, delete, complete, snooze and timer actions. Validate sender, payload and record identity. Notify open views after a successful commit. A retry must not duplicate a note or timer.
- Add focused regression coverage for chord order, release order, repeated keys, Ctrl double-tap, system shortcuts, pending paste, hands-free conflicts, audio boundaries and stale results. Verify assistant requests leave the clipboard, target field, history and Insights untouched.
- Use a controllable clock for date parsing, sleep, overdue alerts, duplicate delivery, snooze, restart and timer replacement. Test image-only notes, caption edits, unsupported drops, deleted source files, folder deletion, linked reminders, old backups and failed writes.
- Check keyboard navigation, focus restoration, reduced motion, multiple displays, scaling, tab close buttons and drag/drop from Explorer and a browser. Test a reminder arriving during caption editing and an ordinary dictation fallback while the top OSD is visible.
- Compare release-to-insertion latency and idle resource use against the baseline in [performance-plan.md](../performance-plan.md). Check real local models as well as mocked capture. Verify the packaged app and update [README.md](../README.md) with shortcuts, storage and tray behavior.

Run from the repository root using the existing Windows environment. The dedicated smoke scripts are separate from the package's default smoke command.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
npm --prefix electron run smoke
.\electron\node_modules\.bin\electron.cmd .\electron\dashboard-smoke.js
.\electron\node_modules\.bin\electron.cmd .\electron\osd-smoke.js
```

If the environment sets `ELECTRON_RUN_AS_NODE`, launch Electron from a normal desktop session. The earlier preview environment blocked Chromium rendering. The mockups therefore illustrate the intended layout and are not evidence of working Windows interaction.

**Release gate.** A user can dictate normally, save a voice note, drop an image without typing, add a caption, link a reminder and run a timer without opening another app. All assistant feedback appears at the top. The existing dictation OSD and transcript recovery continue to work independently.
