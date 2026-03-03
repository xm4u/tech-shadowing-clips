# Shadowing Clips

Local-first listening and shadowing practice for software developers. Import a local video or a YouTube URL, transcribe it with `faster-whisper`, practice clips that cover the full transcript, loop them at different speeds, save notes, and optionally enrich them through LM Studio.

Video, audio, and transcripts stay on your machine. The app does not use paid cloud AI APIs. YouTube imports use the local `yt-dlp` executable and therefore require internet access only to download the requested source.

## Requirements

- Python 3.10+
- Node.js 20.9+
- pnpm 10+
- FFmpeg and FFprobe on `PATH`
- yt-dlp on `PATH`
- LM Studio with `google/gemma-4-e4b` loaded and its local server enabled at `http://localhost:1234/v1`

macOS installation for the local media tools:

```bash
brew install ffmpeg yt-dlp
```

Ubuntu/Debian:

```bash
sudo apt update
sudo apt install ffmpeg yt-dlp
```

## Install

The backend uses `pip`, chosen for the simplest local setup.

```bash
cp .env.example .env

cd apps/api
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

In a second terminal:

```bash
cd apps/web
cp .env.example .env.local
pnpm install
```

## Run

Backend, from `apps/api` with the virtual environment active:

```bash
uvicorn app.main:app --reload --port 8000
```

Frontend, from `apps/web`:

```bash
pnpm dev
```

Open [http://localhost:3000](http://localhost:3000). API documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs). Check local dependencies at [http://localhost:8000/health](http://localhost:8000/health).

## Workflow

1. Upload `.mp4`, `.mov`, `.mkv`, or `.webm`, or paste a YouTube URL.
2. Select **Process**. FFmpeg writes a mono 16 kHz WAV to `storage/audio`.
3. `faster-whisper` transcribes English speech into timestamped segments.
4. The backend groups Whisper timestamps into chronological candidate clips. It targets 12 seconds, keeps clips between 8 and 16 seconds when possible, and prefers sentence-ending punctuation without dropping transcribed speech.
5. Open **All clips** to access every candidate. Use **Analyze all clips** to start a resumable background job. Each LM Studio batch is saved immediately and the UI updates its analyzed/recommended progress while the remaining clips continue.
6. **Recommended clips** contains the duration-based top ranking. **Shadowing clips** and **Vocabulary clips** are independent score-based collections, so one clip can appear in both; **Interview clips** uses the primary AI category.
7. Open a clip to practice, run a focused analysis, or generate a quiz.

The first Whisper run downloads the configured model. `WHISPER_MODEL=base` is the default; `small` is more accurate but slower. CPU defaults to `WHISPER_COMPUTE_TYPE=int8`. For a compatible NVIDIA setup, use `WHISPER_DEVICE=cuda` and an appropriate compute type such as `float16`.

In LM Studio, load the model configured by `LMSTUDIO_MODEL` and start the local OpenAI-compatible server. The default identifier is `google/gemma-4-e4b`. Gemma is optional: Whisper processing and candidate generation work without it. If LM Studio is stopped, all existing clips, filters, playback, and notes remain usable.

## Implemented

- Multipart upload with extension, size, filename, and path safety checks
- YouTube metadata/download flow through argument-list `subprocess` calls
- SQLite tables for videos, clips, notes, analyses, and quizzes
- FFmpeg extraction, full faster-whisper timestamps, transcript JSON, and full-coverage candidate clips
- Local video serving and the complete Home/detail practice UI
- LM Studio structured batch scoring/classification, focused clip analysis, and 12-question quiz generation
- CORS configuration, health capability checks, typed API client, unit tests, lint, and production build

## Troubleshooting

- **FFmpeg not found:** install it and confirm `ffmpeg -version` and `ffprobe -version` work in the same shell that starts FastAPI.
- **yt-dlp not found:** install it and confirm `yt-dlp --version`. Update it if YouTube extraction starts failing.
- **YouTube video unavailable:** verify the URL, regional/login restrictions, permissions, and yt-dlp version. Private or protected videos are not supported by the MVP.
- **LM Studio not running or wrong model loaded:** candidate generation still works. Start the local server, load the exact `LMSTUDIO_MODEL` identifier, and check `curl http://localhost:1234/v1/models` before using AI analysis or quiz actions.
- **Whisper is too slow:** use `WHISPER_MODEL=tiny` or `base`, retain CPU `int8`, or configure a supported GPU.
- **CORS error:** add the exact frontend origin to `FRONTEND_ORIGINS`, restart FastAPI, and verify `NEXT_PUBLIC_API_URL`.
- **Large upload rejected:** adjust `MAX_UPLOAD_MB` in `.env`; available disk space remains your responsibility.

## Rights and platform terms

You are responsible for using videos only when you have the necessary rights or permissions and for complying with copyright law and each video platform's terms of use. The YouTube importer is intended for lawful personal practice with content you are permitted to download.

## Version 2 candidates

- Background processing with progress updates and cancellation
- Physical clip export and subtitle export
- Automatic answer checking, pronunciation recording, and waveform comparison
- Clip search, favorites filters, keyboard shortcuts, and spaced-repetition queues
- Hardware-aware Whisper settings and model management in the UI
- Database migrations and broader integration tests with local media fixtures
