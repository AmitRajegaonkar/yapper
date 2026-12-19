# Yapper desktop design

Use the dark Metric Flow dashboard in the supplied reference as the visual baseline. The warm orange to blue gradient is the desktop behind the window. The app itself sits on a near-black canvas. Keep the interface quiet enough for reading long passages of dictated text.

## Palette

| Role | Color | Use |
| --- | --- | --- |
| Canvas | #0B0B0B | Space between panels |
| Surface | #1C1C1C | Navigation, search, cards, dialogs |
| Raised | #282828 | Selected rows, controls |
| Divider | #323232 | History rows and chart grid |
| Primary | #F6F6F6 | Headings, values and transcripts |
| Secondary | #AAAAAA | Timestamps, units and hints |
| Coral | #FF6045 | Brand, active navigation, primary data series |
| Violet | #A09BFF | Secondary metrics, engine badge and keyboard focus |
| Warning | #FF907E | Errors and destructive actions |

The activity scale uses #303030 for zero, followed by #F9B9A9, #EA8E77, #CC5842 and #79281E for increasing word counts. Month labels sit above the calendar. Hover or keyboard focus shows a compact dark tooltip with the exact date and word count. The word count thresholds remain fixed.

## Layout and type

- Load `assets/main_font.otf` (Akira Expanded Super Bold) for the Yapper brand and large numeric metrics. Load `assets/Bethany_Elingston.otf` (Bethany Elingston) for page titles, section headings, card headings, and setup wizard headings. Keep Segoe UI with a system sans-serif fallback for controls, labels, timestamps, and dictated text so long passages remain easy to read. Body copy is 14px with 1.5 line height; transcripts use 1.65. Use tabular numerals for metrics when supported by the font.
- Use a shared 22px top and bottom inset (14px at compact sizes) for the sidebar and main content, 16px card gaps, 20px panel corners and 9px control corners. Keep the sidebar between 175 and 222px. Anchor Settings and engine status at the bottom. Scroll the page content below the fixed header.
- Show dictation search and the date filter only on Home; keep the profile action in the header. Use four equal metric cards on desktop. At 1000px and below use two columns and stack charts. Keep long text wrapping inside its row.
- Home prioritizes chronological reading. Group transcripts by local date, with time on the left and copy and delete actions on the right. Show first-use guidance for an empty library.
- Insights pairs the activity grid with a daily word trend. Use real counts only. Show a dash when speed is unknown.
- Insights shows four main metrics with the longest streak included in the current streak caption, both activity charts, and one compact impact panel with up to three facts. Use the 52 WPM desktop typing study baseline and state the calculation assumptions.
- Settings groups General, System and Data & privacy in a tab strip. Keep vocabulary and writing style accessible directly in navigation.
- Settings and Writing style use equally sized columns with 16px gaps; cards in the same row share a height. General places language across both columns and pairs the remaining controls; System pairs app settings with speech engine. Dictionary and Snippets use full-width lists. Collapse paired grids to one column at 1000px and below. Native selects share the dark surface, border, chevron, and focus treatment.
- Primary save and preview actions use coral with dark text. Destructive actions keep the warning color. Keep explanatory copy under the control it describes and limit introductory copy to a readable line length.
- Snippets uses a clipboard icon, a dismissible dark gradient example card, a searchable personal list, JSON import, and a spacious text editor with Markdown shortcuts and a character count.
- Dictionary uses the same toolbar and list pattern, with a warm gradient example card and a dialog for vocabulary or explicit spelling corrections. Spelling rules are stored separately from snippets.

## Components and behavior

The first-run setup wizard uses the same near-black canvas, #1C1C1C cards, coral primary actions, violet microphone meter and focus ring, 20px panel corners, and heading typography as the dashboard. Keep its split layout: a quiet brand and step column on the left, one focused task card on the right. The right column may scroll for shortcut choices at compact window heights. The wizard uses the app icon and never introduces a separate light theme.

Follow the [shadcn component gallery](https://www.shadcn.io/ui) for sidebar, card, button, select, switch, dialog and input patterns. The Electron implementation uses local HTML, CSS and JavaScript. See electron/dashboard.css for tokens and electron/settings.html for structure.

Use 18px outline icons with rounded strokes. Every icon button needs an accessible name and visible keyboard focus. Keep destructive confirmations explicit. Use short temporary confirmations for copying. The floating dictation bar remains independent of the dashboard and must never take typing focus.

The two optional display font binaries are intentionally absent from the public repository. The CSS falls back to Segoe UI when the licensed files are not present in `assets/`.

## Experience priorities

1. **Dictation comes first.** Opening the dashboard starts on History. The floating bar stays available but never steals focus from the text field where the user is typing. A shortcut must respond immediately; do not delay it for decorative motion.
2. **Show the result and its state.** A saved transcript is readable in History and available from the OSD menu after restart. If insertion fails, show the complete text and a copy action. A model switch explains that the local engine is reloading and when it is ready again.
3. **Keep users in control.** Language is the everyday model choice: English uses Moonshine; Hinglish uses Whisper Tiny. Put advanced file and compute choices in System settings. Name the active microphone and model wherever the user chooses them.
4. **Use honest data.** History and Insights come only from saved dictations. Empty and unknown values have explicit states; never replace them with sample metrics.

## Interaction details

- Give every visible control a clear hover, pressed, disabled, and keyboard focus state. Icon-only actions need an accessible name. History copy and delete actions remain visible without hover so keyboard and low-vision users can discover them.
- Use a 2 px violet focus ring with a 2 px offset. Keep body text and transcript contrast high against the dark surface; secondary labels must remain legible without hover.
- Keep controls at least 34 px high. Group related settings inside a card, use a short explanation directly under choices that restart the engine, and show save or error feedback next to the action that caused it.
- For pointer press feedback, use a subtle scale around 0.98 for occasional actions. Animate only transform, opacity, and color. Keep hover feedback around 120 ms and small popovers under 200 ms. Respect reduced-motion settings. Never animate the frequent keyboard dictation shortcut or make its result wait for a transition.
- On dashboard window open, fade the app shell in over 180 ms using `cubic-bezier(.23, 1, .32, 1)`. Pointer navigation fades the new page over 180 ms without delaying interaction. Entering Insights reveals calendar columns in chronological order (240 ms per column, 30 ms between starts) and the chart from left to right over 690 ms. Metric numbers show their final values immediately. Under reduced motion and keyboard navigation, show the final display immediately.
- Anchor a submenu beside its parent row. Closing by Escape, outside click, or changing focus must restore the previous state. A dragged OSD shows the available bottom, left, and right destinations before release.
- Show dates and times in the user's local time. Truncate previews only in compact surfaces; preserve the full transcript in History, copy, and the fallback text card.

## Release checks

- Check the dashboard at its 1180 × 810 default size and 820 × 590 minimum size. The compact layout should keep the first History item in view below the summary cards. Long transcripts, empty history, long device names, and large numbers must stay readable without horizontal overflow.
- Navigate every visible action with a keyboard. Focus must be visible, confirmation dialogs must identify the destructive action, and the date filter must have a spoken label.
- Test the OSD on bottom, left, and right edges. Its menus must fit on screen, show the selected device and language, and keep the last saved transcript available after restart.
l
