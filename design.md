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

## Components and behavior

Follow the [shadcn component gallery](https://www.shadcn.io/ui) for sidebar, card, button, select, switch, dialog and input patterns. The Electron implementation uses local HTML, CSS and JavaScript. See electron/dashboard.css for tokens and electron/settings.html for structure.

Use 18px outline icons with rounded strokes. Every icon button needs an accessible name and visible keyboard focus. Keep destructive confirmations explicit. Use short temporary confirmations for copying. The floating dictation bar remains independent of the dashboard and must never take typing focus.

The two optional display font binaries are intentionally absent from the public repository. The CSS falls back to Segoe UI when the licensed files are not present in `assets/`.
