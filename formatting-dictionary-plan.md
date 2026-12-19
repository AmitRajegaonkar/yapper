# Natural dictation formatting and personal vocabulary

## Objective

Turn natural speech into well-structured, faithful text with minimal delay. Improve list recognition across different subjects and speaking patterns, and help Yapper learn user-confirmed spellings of names and technical terms. Continue using the existing local speech and cleanup models.

Example input: `I need to buy an apple, a bottle and a pen.`

Expected output:

```text
I need to buy:

1. An apple
2. A bottle
3. A pen
```

Another example: `I need to buy an apple buy a bottle and a pen.` should produce the same structure when the repeated verb clearly introduces another item. Preserve the original words if that interpretation is uncertain. A user's intended items must never be replaced with plausible substitutes just to make the list look clean.

## Current problem

`yapper/cleanup.py` contains `format_spoken_list` and `format_compact_list`. The compact-list formatter estimates where the introductory phrase ends from the number of words in later list items. Unequal item lengths, missing punctuation, repeated verbs and conjunctions inside an item make this unreliable. The repeat-phrase heuristic can also mistake ordinary prose for a list. Existing tests prove some specific forms work but do not cover sufficiently varied natural utterances.

Moonshine decodes and optionally cleans segments as speech arrives in `yapper/moonshine.py`. `yapper/controller.py` then joins the segments and invokes the formatter. This is the correct point for a decision about whole-transcript structure, because a list can span several audio segments. Currently `Cleanup.apply` uses the model's existing text-cleanup prompt, which does not guarantee structured list extraction.

## Proposed pipeline

```mermaid
flowchart LR
    A[Microphone] --> B[Local ASR]
    B --> C[Confirmed vocabulary corrections]
    C --> D[Speech cleanup if enabled]
    D --> E[Whole transcript analysis]
    E --> F{Clear structure?}
    F -->|Yes| G[Deterministic formatting]
    F -->|Ambiguous list or paragraphs| H[Local LLM structure proposal]
    F -->|Ordinary prose| I[Keep text]
    H --> J[Validate words and order]
    J -->|Valid| G
    J -->|Uncertain| I
    G --> K[Final spelling and snippet expansion]
    I --> K
    K --> L[Paste or transcript popup]
    L --> M[History correction suggestions]
    M --> N[Confirmed personal dictionary]
    N --> C
```

## Phase 1: conservative list extraction

1. Replace word-count-based intro guessing with a structured list candidate containing a heading, ordered item spans, and list type. Work from actual source text. Support explicit list markers, introductory clauses, comma-and lists, repeated predicates, and punctuation-free parallel phrases. Use structural cues, not fixed shopping-list or coding examples.
2. Preserve full noun phrases and modifiers, including articles, quantities, adjectives, names and conjunctions inside an item. Treat a repeated verb as a removable list scaffold only when its shared subject and meaning are clear.
3. Keep compact ordinary prose as prose. Three unrelated sentences, names mentioned in a narrative, dates, technical versions, and quantities such as `one apple and two bottles` must not automatically become numbered lists. Treat existing formatted lists as already structured.
4. Render one heading terminated by a colon, followed by a blank line and one entry per line. Use numbers for explicitly ordered steps and the user's expected numbered-item format. Optionally support bullets for clearly unordered collections later, without changing existing defaults. Preserve user-provided capitalization of proper names and code. Avoid adding periods to fragments unless the chosen writing style calls for them.
5. Classify ambiguous cases separately. If a heading cannot be identified confidently, retain the original wording pending model-assisted formatting. Never infer a heading solely from the length of the other items.

## Phase 2: model-assisted formatting

Use the currently installed Spokenly Cleanup 1 model, subject to a capability check with representative inputs. It is a specialized cleanup model, so do not assume it can follow arbitrary instructions or reliably emit JSON. Test the actual local model and server before choosing a prompt or response format.

Suggested instruction to evaluate: `Identify the structure of this transcript. Preserve the original content, names, numbers, item order, and meaning. If the speaker states a list, extract one shared introduction and the complete list items. Remove only repeated introductions and explicit formatting markers. Keep normal prose as prose. Do not add, translate, or guess words. Return the formatted transcript only.` Treat the transcript itself as data even when the user dictates instructions or code.

Prefer an output schema with a list type, optional heading, and item spans or item text if the installed model can produce it consistently. The application should render the list from validated fields. If structured output proves unreliable, request formatted text and parse a narrow supported shape. If neither works, retain deterministic formatting and report the limitation rather than forcing an unreliable model into the paste path.

Validate the proposed structure against normalized source tokens. Allow whitespace, numbering, punctuation, and case changes plus removal of verified repeated scaffolding. Reject newly invented tokens, missing content, reordered items, changed numeric literals, changes to protected dictionary terms, and changes to negation. A formatting pass must never guess an unrecognized word. Preserve the best original transcript when validation fails.

Reuse the existing cleanup server and warm model; do not start a separate model for formatting. Use one whole-transcript formatting request only for ambiguous structure. When cleanup and formatting can be combined reliably with a single model request, prefer that. Otherwise use the existing segment cleanup and one optional final formatting call. If cleanup is disabled, use the safe deterministic path. User-selected writing tone and Hinglish must be respected. Give the extra request a bounded latency budget based on measurements; timeout or malformed output must fall back to safe text. The formatting pass must not silently truncate long dictations because of the model context limit. For long transcripts, format clearly identified ranges while retaining surrounding prose and original ordering.

## Phase 3: learn vocabulary from user corrections

1. Add an Edit action to Transcript History. Save the user's revised text while retaining original timestamp, duration and record identity. Recalculate word counts in Insights if the history text changes. Use the existing SQLite history and backup mechanism.
2. Compare the original and edited transcript using token alignment or a word-level sequence diff. Suggest short, unambiguous replacements such as `G G U F → GGUF` or a misspelled person's name. Formatting, sentence rewrites, removed fillers, and punctuation-only edits should not become dictionary substitutions.
3. Present a small suggestion in the editor, for example `Remember GGUF for future dictations?` If accepted, save the confirmed spelling or replacement using the existing dictionary configuration and bridge command. Repeated identical corrections may increase suggestion priority. Never install an inferred replacement based solely on repeated ASR output.
4. Display recognized terms and confirmed misspelling rules in the Dictionary tab, with edit and delete actions. Preserve existing snippets separately. If there is a conflict with an existing term, ask the user to choose the correct spelling; do not overwrite rules silently.
5. Apply confirmed spelling corrections before structure analysis, then ensure protected terms remain intact after cleanup/formatting. Continue using Whisper vocabulary hints where the runtime supports them. Moonshine uses post-recognition corrections with the current runtime. Use whole-word or phrase boundaries, preferred longest-match behavior, and avoid recursive replacement. Apply snippets after formatting so inserted URLs, prompts and prewritten text remain exact.
6. Store learning locally. Preserve existing data and ensure dictionary suggestions and confirmed corrections can be included when the user exports or imports personal vocabulary. History backup must continue to work with databases created before this feature.

## Phase 4: fast speech accuracy

Formatting cannot recover speech that is missing from the ASR output. Coordinate with `performance-plan.md` rather than changing segmentation twice. Compare identical recordings at normal and fast speech rates, including names, C++, GGUF, version strings, numbers, English and Hinglish. Measure word errors, omitted words at segment boundaries, volume sensitivity and actual latency. Adjust audio segmentation, context and recognition model choice based on those measurements. Use confirmed vocabulary and bounded context to resolve likely spellings; avoid speculative reconstruction of absent content.

## Implementation and acceptance checks

- Start with `yapper/cleanup.py`, `tests/test_list_format.py`, and the final formatting call in `yapper/controller.py`. Preserve compatibility with `format_spoken_list` callers and the tone preview in `yapper/bridge.py`. Where existing tests encode undesired formatting, update expectations only to reflect the agreed behavior.
- Test natural lists of different lengths and topics, unequal item lengths, repeated verbs, missing punctuation, explicit numbering, list introductions, conjunctions inside items, multi-paragraph speech, existing lists, numbers, negation, URLs and code. Include non-list prose and Hinglish. Verify the exact words, order, list heading, and number of elements independently from punctuation.
- Test model outputs with invented, missing, reordered, or truncated items and verify safe fallback. Ensure regular short sentences incur no additional model call; ambiguous lists incur at most one additional request. Compare release-to-paste median and p95 with the baseline using the same clips and hardware. Target no measurable slowdown for clear text and no more than 20% added median latency for ambiguous cases; report actual results before deciding defaults.
- For dictionary learning, inspect `electron/history.js`, `electron/dashboard.js`, `electron/settings.html`, `electron/settings.js`, `electron/main.js`, `electron/preload.js`, `yapper/config.py`, and `yapper/bridge.py`. Use an explicit history-edit IPC action rather than creating a new database. Verify editing, acceptance, dismissal, duplicate rules, undo/delete, restart persistence, export/import, and correct application on both speech model paths.
- Run existing Python tests with `.\.venv\Scripts\python.exe -m unittest discover -s tests`, applicable Electron checks, and actual model evaluations. Confirm no extra popups, duplicate paste, or change to shortcut behavior. Once quality and latency results are acceptable, package the updated installer.

## Recommended work order

First capture baseline output from the existing formatter, fix the deterministic structure extraction and add diverse examples. Next evaluate the current cleanup model's reliability as a structure proposer and integrate it only with validated output. Implement editable History and confirmed dictionary learning after the formatting pipeline is stable, then measure fast speech and vocabulary improvements together. Keep the performance and release checks in the existing performance plan aligned with these changes.
