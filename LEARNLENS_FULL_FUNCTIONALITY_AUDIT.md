# LearnLens AI Frame and Application Functionality Audit

## Status

The blank authenticated-media preview path is fixed and verified with real
FFmpeg-extracted JPEGs rendered in React. The frame extraction and frontend
browser suites pass. This audit does not certify every AI workflow or the full
backend suite; outstanding verification is listed below.

## Findings and Changes

### Authenticated media previews

`getFrameImageUrl()` and `getVideoStreamUrl()` previously returned an empty
string while starting a background media-token request. Filling the token cache
did not trigger a React render, so an image or video mounted without a URL could
stay blank. Gallery image errors were also hidden without replacing the loading
placeholder.

Media URL helpers now resolve asynchronously. A React hook updates the source
when the scoped token is ready; simultaneous frame requests share one token
request, and the cache is scoped to the current access token and video. Gallery,
notes, and video-player consumers use this flow. Loading, authorization, and
image failures now have visible UI feedback.

### Frame extraction

- Frame counts are validated against the probed video duration; incomplete
  successful FFmpeg exits are no longer accepted within a tolerance.
- FFprobe is preferred for video-stream duration, with the existing FFmpeg
  banner parser retained as a fallback. An unknown duration cannot be treated
  as proof of complete extraction.
- Extracted JPEGs are fully decoded before being accepted.

### Local transcription compatibility

The installed Faster-Whisper version called PyAV with the unsupported
`metadata_errors` argument. The application already supplies 16 kHz, mono,
16-bit PCM WAV files, so transcription now reads those samples and passes a
normalized float32 array to Faster-Whisper instead of asking the library to
reopen the WAV through PyAV.

## Real-Media Verification

Using an isolated SQLite database and isolated upload/frame directories:

- The local app loaded a 60-second MP4 and rendered both extracted frames in the
  frame gallery at desktop and mobile widths.
- Both rendered images decoded at 640×360. The scoped media-token endpoint
  returned HTTP 200; an image request returned HTTP 200, `image/jpeg`, and
  12,091 bytes.
- The video element reached `readyState=4` and reported a 60-second duration.
- One media-token request served both gallery frame images.
- Mobile navigation was exercised at 390×844; document and body horizontal
  overflow measured 0 pixels.

The upload E2E test now waits for extracted frames, selects the frame gallery,
and verifies that a loaded frame image was returned as `image/jpeg`.

## Page Audit

| Page / area | Status | Evidence and limits |
|---|---|---|
| Sign in / registration | PASS | E2E covers validation, registration, reload, logout, and protected access. |
| Dashboard | PASS | Authenticated page smoke test and real video selection. |
| Video Library | PASS | Loaded the isolated user's video and opened its detail. |
| Upload Video | PASS | E2E uploaded a real MP4 and verified frame preview retrieval. |
| AI Assistant | PASS — page only | Page and empty state render; no external AI answer was requested. |
| YouTube Video | PASS — page only | Page renders; YouTube ingestion was not exercised. |
| Study Notes | PASS — page only | Page renders; AI note generation and exports were not exercised. |
| Quiz Generator | PASS | E2E verifies insufficient-evidence feedback and recovery with a mocked successful response. |
| Conversation History | PASS | Empty state renders; stored conversation playback was not exercised. |
| Settings | PASS | Profile page renders with the test account. |
| Mobile navigation | PASS | Home, Library, AI, Notes, and Profile navigation rendered without horizontal overflow. |
| Frame gallery / video player | PASS | Real authenticated image and video responses rendered and decoded. |

## Validation Results

| Command / check | Result |
|---|---|
| `python -m pytest -q test_frame_extraction.py tests/test_transcription_audio.py` | 12 passed; 4 subtests passed |
| `python -m pytest -q test_video_processor_frames.py test_frame_image_paths.py` | 5 passed |
| `npm run build` | Passed |
| Full `npm run test:e2e -- --reporter=line` suite | 7 passed |
| Session-expiry E2E repeated three times | 3 passed |
| Isolated backend startup and worker lifespan | Passed |
| Real browser frame/image and video checks | Passed; details above |

The full backend suite was not rerun. The earlier
[backend architecture report](./BACKEND_ARCHITECTURE_REFACTOR_REPORT.md)
records eight AI/RAG failures after the prior frame-extraction failure; the
frame failure is covered by the passing focused tests here, but the AI/RAG
failures remain unverified in this audit.

## Unresolved / Not Certified

- During E2E upload processing, the generated test clip produced frames but no
  transcript segments. The worker logged that required video resources were
  incomplete, so full job completion for a speech-bearing lecture was not
  established by this fixture.
- YouTube ingestion, live AI generation, note generation, exports, and
  conversation playback were not exercised against external providers.
- The eight AI/RAG failures previously recorded in the architecture report
  were not rerun or addressed here.

All server-side verification used temporary SQLite/media paths. The existing
sample MP4 was read-only input for upload tests; the application's persistent
database and media files were not written or modified.
