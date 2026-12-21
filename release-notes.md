# Yapper 2.0

Yapper 2.0 adds developer-focused dictation tools and a local transcription API, with updates to transcription handling and app settings.

## New features

- **Local speech API:** Other desktop apps can send recordings to Yapper's existing speech engine at `127.0.0.1:8765`. The optional API uses a generated bearer key and supports WAV, FLAC, and MP3 recordings.
- **Developer Mode:** Format technical terms, measurements, and project file references in dictation. Choose a project folder and edit the terminology pack.
- **Spoken commands:** Optionally say “Press Enter,” “Send it,” or “Do it” after dictation to trigger Enter. Voice commands can also format or edit selected text.
- **Silero voice activity detection:** Added local voice activity detection to help identify speech and silence.

## Improvements

- Safer list cleanup checks that reduce missing, reordered, or invented list content.
- New settings for spoken commands and local API access.
- Updated setup flow, interface, and documentation.

## Notes

- The local speech API is disabled by default. Enable it in Settings and use the generated API key to connect another app.
- The API listens on localhost and does not paste API transcripts into the active application or add them to dictation history.
