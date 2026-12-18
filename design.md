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

The activity scale moves from #303030 through #633329, #A04231 and #D95139 to coral. Keep exact values available on hover. Use color alongside text or shape.

## Layout and type

- Load `assets/main_font.otf` (Akira Expanded Super Bold) for the Yapper brand and large numeric metrics. Load `assets/Bethany_Elingston.otf` (Bethany Elingston) for page titles, section headings, card headings, and setup wizard headings. Keep Segoe UI with a system sans-serif fallback for controls, labels, timestamps, and dictated text so long passages remain easy to read. Body copy is 14px with 1.5 line height; transcripts use 1.65. Use tabular numerals for metrics when supported by the font.
- Use a 22px inset, 16px card gaps, 20px panel corners and 9px control corners. Keep the sidebar between 175 and 222px. Anchor Settings and engine status at the bottom.
- Place search, date and profile in the header. Use four equal metric cards on desktop. At 1000px and below use two columns and stack charts. Keep long text wrapping inside its row.
- Home prioritizes chronological reading. Group transcripts by local date, with time on the left and copy and delete actions on the right. Show first-use guidance for an empty library.
- Insights pairs the activity grid with a daily word trend. Use real counts only. Show a dash when speed is unknown.
- Settings groups General, System and Data & privacy in a tab strip. Keep vocabulary and writing style accessible directly in navigation.
- Settings, Dictionary, and Writing style use the same 16px card grid as Insights. General places language across both columns and pairs the remaining controls; System keeps advanced model options collapsed and pairs app settings with speech engine. Dictionary uses two equal editor cards, and Writing style pairs cleanup with tone and preview. Collapse these grids to one column at 1000px and below.
- Primary save and preview actions use coral with dark text. Destructive actions keep the warning color. Keep explanatory copy under the control it describes and limit introductory copy to a readable line length.

## Components and behavior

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
- On dashboard window open, let the app shell settle in with a single 180 ms opacity and 6 px upward entrance using `cubic-bezier(.23, 1, .32, 1)`. Under reduced motion, use an 80 ms opacity-only fade. Keep internal page navigation immediate.
- Anchor a submenu beside its parent row. Closing by Escape, outside click, or changing focus must restore the previous state. A dragged OSD shows the available bottom, left, and right destinations before release.
- Show dates and times in the user's local time. Truncate previews only in compact surfaces; preserve the full transcript in History, copy, and the fallback text card.

## Release checks

- Check the dashboard at its 1180 × 810 default size and 820 × 590 minimum size. The compact layout should keep the first History item in view below the summary cards. Long transcripts, empty history, long device names, and large numbers must stay readable without horizontal overflow.
- Navigate every visible action with a keyboard. Focus must be visible, confirmation dialogs must identify the destructive action, and the date filter must have a spoken label.
- Test the OSD on bottom, left, and right edges. Its menus must fit on screen, show the selected device and language, and keep the last saved transcript available after restart.
l