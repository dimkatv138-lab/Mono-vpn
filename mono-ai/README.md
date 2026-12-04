# MONO AI

Cross-platform Flutter app (Android, Windows and Web) with a FastAPI backend.

## Features in this version
- Chat with Ollama (free/local provider) or an OpenAI-compatible chat API.
- Text extraction from TXT, MD, CSV, JSON, PDF and DOCX uploads.
- Image understanding through an OpenAI-compatible vision model.
- Image generation through the OpenAI Images API.
- Video generation through Replicate model predictions.
- Flutter interface renders generated image data and shows generated media links.
- GitHub Actions builds Web, Android APK and Windows ZIP artifacts.

## Backend setup

Python 3.11+ is recommended.

```bash
cd mono-ai/backend
python -m venv .venv
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

Configure environment variables on the backend host (never commit API keys or put them in Flutter):

| Variable | Purpose | Example/default |
|---|---|---|
| `OPENAI_API_KEY` | Server-side key for chat API, image understanding and image generation | Required for these features |
| `OPENAI_BASE_URL` | OpenAI-compatible API base URL | `https://api.openai.com/v1` |
| `OPENAI_MODEL` | Chat model | `gpt-4o-mini` |
| `VISION_MODEL` | Vision model override | Defaults to `OPENAI_MODEL` |
| `IMAGE_MODEL` | Image model | `gpt-image-1` |
| `IMAGE_SIZE` | Image dimensions | `1024x1024` |
| `REPLICATE_API_TOKEN` | Replicate server token for video | Required for video |
| `REPLICATE_VIDEO_MODEL` | Replicate model slug in `owner/model` form | Choose a text-to-video model available to your Replicate account |
| `OLLAMA_BASE_URL` | Reachable Ollama server | `http://127.0.0.1:11434` |
| `OLLAMA_MODEL` | Ollama model | `llama3.2` |
| `CORS_ORIGINS` | Comma-separated allowed origins | `*` |

### Provider notes
- Vision and image generation use the configured OpenAI-compatible API. The selected model/account must support image input or image generation respectively.
- Video uses Replicate's model predictions API. The selected model must accept an input field named `prompt`; different models may require additional inputs, so some model slugs may need a small adapter in `backend/main.py`.
- Video generation can take several minutes and may return a still-processing status if it has not finished within the request window.
- API usage may incur charges according to the provider's pricing. Configure spending limits with the provider.
- Uploaded documents are processed in memory; files are not permanently stored. Scanned PDFs and OCR are not supported yet.
- Image uploads are sent to the configured vision provider for analysis when `OPENAI_API_KEY` is configured.

## Flutter build

```bash
cd mono-ai
flutter pub get
flutter build web --dart-define=API_BASE_URL=https://YOUR_API_HOST
flutter build apk --release --dart-define=API_BASE_URL=https://YOUR_API_HOST
flutter build windows --release --dart-define=API_BASE_URL=https://YOUR_API_HOST
```

This repository contains the app and backend source. A hosted backend and valid provider credentials are still required for live AI features.
