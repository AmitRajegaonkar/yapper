# Yapper local speech API

Enable **Settings → System → Local speech API** in Yapper. Keep Yapper running in the background. The API uses the speech model selected in Yapper and the existing English cleanup model when requested.

The address is `http://127.0.0.1:8765`. Copy the generated API key from the setting. Send `Authorization: Bearer <key>` on every request. The server listens only on loopback and does not enable cross-origin browser access. A native application or its local backend can call it directly.

## Health

```powershell
$key = 'PASTE_YOUR_KEY'
curl.exe -H "Authorization: Bearer $key" http://127.0.0.1:8765/v1/health
```

When the model is available, the response is HTTP 200:

```json
{"status":"ready","model":"moonshine"}
```

While the engine is busy, health returns HTTP 409 with `status: "busy"`. If the model is loading or unavailable, health returns HTTP 503 with `status: "loading"` or `"unavailable"`.

## Transcribe a recording

Send the audio file as the entire HTTP request body. Cadence can send 16 kHz mono 16-bit PCM WAV directly. The local decoder also accepts formats supported by PyAV, including FLAC and MP3. It converts the recording to mono at the speech model's sample rate. The maximum input is 32 MiB and five minutes of decoded audio.

```powershell
curl.exe -H "Authorization: Bearer $key" -H "Content-Type: audio/wav" `
  --data-binary '@practice.wav' 'http://127.0.0.1:8765/v1/transcribe?cleanup=false'
```

Example response:

```json
{
  "raw_text": "Um, today I want to practice speaking.",
  "text": "Um, today I want to practice speaking.",
  "duration_s": 4.25,
  "model": "moonshine",
  "cleanup": false
}
```

Set `cleanup=true` to apply the enabled English cleanup model. `raw_text` remains the speech engine output; `text` is the result after cleanup. Speech recognition itself can omit fillers, so use the original recording for reliable acoustic measurements. API requests neither insert text nor create desktop dictation history.

The API processes one transcription at a time. Concurrent requests or requests made during desktop dictation receive HTTP 409. HTTP 503 means a model is loading or unavailable, HTTP 401 indicates a missing or invalid key, HTTP 400 indicates invalid audio, and HTTP 413 indicates a recording exceeding either size limit. A long API request can compete with desktop speech inference. This version accepts completed recordings.
