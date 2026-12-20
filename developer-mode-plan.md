# Developer mode

1. Add an opt-in developer profile with an editable terminology pack. Use canonical spellings and explicit, unambiguous spoken aliases. Keep personal dictionary corrections available for user-confirmed mistakes.
2. Normalize technical quantities using a reusable number parser and unit definitions. Preserve values, signs and decimals. Leave ambiguous prose unchanged.
3. Let users select a workspace folder. Build a bounded, cached filename index from that folder, skipping dependency, build and hidden directories. Resolve spoken file references only when an existing file matches uniquely. Insert a relative `@path` as text. Keep unresolved references intact.
4. Run the same formatting after both streaming and offline recognition. Compare recognized technical expressions before and after cleanup; if cleanup loses one, preserve the original formatted transcript. Never modify the required S1-mini prompt.
5. Expose the toggle, pack and workspace in Settings. Save them with existing configuration and backups. Verify unrelated dictation, arbitrary numeric values, ambiguous files, and model-disabled operation. Measure latency before adding automatic app detection or more inference.

The first version uses explicit developer mode and a selected project. File references are inserted as text, and the selected folder defines the relative paths. Technical recognition mistakes with ambiguous acoustic evidence require a confirmed dictionary correction. The index refreshes on demand at 15-second intervals and supports up to 20,000 files. A larger project can be scoped to a smaller folder.

Implementation status: the formatter, configurable term pack, workspace selection, filename matching, cleanup preservation, and settings integration are implemented. Automatic app detection, native attachments, and inference benchmarking are follow-up work. The formatter is covered by focused unit tests, including ambiguity and cleanup regressions.
