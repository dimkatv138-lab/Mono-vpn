# MONO AI

MONO AI is a cross-platform Flutter starter for Android, Windows and Web.

## Included in this first scaffold
- Responsive dark MONO interface
- Chat screen with Free (Ollama) and API (OpenAI-compatible) provider selection
- File picker and upload UI
- Image/video generation entry points (backend integration is intentionally marked as not configured until provider credentials are supplied)
- FastAPI backend scaffold
- GitHub Actions workflow to build Web, Android APK and Windows ZIP

## Important
This is the first runnable scaffold, not a finished hosted AI service. Chat requires either a reachable Ollama server or an OpenAI-compatible API key. Image/video generation require a compatible provider and credentials. Never put API keys in Flutter source or commit them to GitHub; configure them as server environment variables.

## Run the app
```bash
cd mono-ai
flutter pub get
flutter run -d chrome
```

## Backend
```bash
cd mono-ai/backend
python -m venv .venv
pip install -r requirements.txt
# Set OLLAMA_BASE_URL / OLLAMA_MODEL or OPENAI_API_KEY / OPENAI_MODEL
uvicorn main:app --host 0.0.0.0 --port 8000
```

Build with:
```bash
flutter build web --dart-define=API_BASE_URL=https://YOUR_API_HOST
flutter build apk --release --dart-define=API_BASE_URL=https://YOUR_API_HOST
flutter build windows --release --dart-define=API_BASE_URL=https://YOUR_API_HOST
```
