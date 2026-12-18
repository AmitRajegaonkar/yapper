# Dashboard tab and Insights motion

Status: implemented. Baseline commit: `0372e5a`; implementation is in the working tree.

## Goal

Give Yapper's application tabs a short fade and animate the Insights activity grid, graph, and numeric totals when the user deliberately opens Insights. Preserve actual saved values and keep controls responsive. The floating OSD is outside this plan.

## Current implementation

- `electron/dashboard.js`: `navigate(page)` sets `hidden` on Home, Insights and preferences, changes the heading and active navigation, then scrolls to the top. Search calls `navigate('home')` on every input.
- `insights()` rebuilds metrics, the 112 activity cells and an SVG chart during `refresh()`, including after library updates and range selection. Replaying animation every refresh would be distracting and could reset an animation mid-flight.
- `electron/dashboard.css` uses a 180 ms shell entrance and `cubic-bezier(.23,1,.32,1)`; `design.md` currently asks for immediate page navigation. Update that guidance when implementing this explicitly requested change.

## Proposed sequence

1. In `navigate`, track the active page and the input method. On a real pointer-initiated page change, reveal the new section immediately and fade its opacity from 0.85 to 1 over 180 ms using `cubic-bezier(.23,1,.32,1)`. Animate one container, not each card. Do not animate the initial load, repeated navigation to the same page, search-driven navigation, or keyboard-initiated navigation. Do not disable clicks or wait for a fade to finish before changing page. Rapid switches cancel the previous entrance.
2. On a deliberate pointer entry to Insights after data is available, run one coordinated animation. Reveal the activity grid as a whole with opacity 0.4 to 1 over 200 ms; keep every cell's final color and tooltip intact. Reveal the chart line and filled area over 200 ms with opacity, retaining the final points and axes throughout. Start these together; do not animate each of the 112 cells.
3. Count numeric Insight metrics from zero to their current values over 200 ms with `cubic-bezier(.23,1,.32,1)` using one requestAnimationFrame loop and `Intl.NumberFormat`. Keep a numeric target separate from the displayed string; preserve units, streak pluralization, and the dash for unknown speed. Screen readers must get the final value once, without announcing every intermediate number. Stop at the exact final value.
4. Separate data rendering from entry animation. If data arrives after Insights is selected, show the latest final data and run the entry once. Range changes, history refreshes, the midnight refresh, and returning from another app must not restart the entrance. On rapid tab switches or data replacement, cancel any active frame and restore final values before re-rendering; do not show stale counts. Trigger the sequence again only on a later deliberate entry to Insights.
5. Under `prefers-reduced-motion: reduce`, show final numbers, grid and chart immediately; use at most an 80 ms opacity-only page fade. Detect a preference change during playback and finish at the final state. Preserve keyboard focus and navigation.
6. Update `design.md` to describe the interaction and replace its immediate-page-navigation rule. Avoid new dependencies; prefer opacity and transform for static reveals. Numeric interpolation requires JavaScript, so limit work to the visible metrics and cancel the loop on exit.

## Verification for implementation

- Open every tab with mouse and keyboard; confirm the chosen transition is fast, focus remains usable, and repeated clicks do not leave content hidden.
- Open Insights before and after the history query completes; verify count targets match saved totals, streak units and unknown speed remain correct, and grid tooltips and chart period work.
- During an entrance, switch tabs, change chart range, delete a dictation, and change reduced-motion preference; verify the final display is current and no orphan animation continues.
- Check empty history, large values and a long transcript at 1180×810 and 820×590. Check screen reader announcements and inspect animation performance on the user's Windows device while speech inference is active.

The requested counter animation changes displayed numbers briefly; the final saved values remain the source of truth. Measure the feel on the actual machine before tuning the duration.
