import os
from pathlib import Path
import httpx
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="MONO AI API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str
    provider: str = "free"
    mode: str = "Чат"

@app.get("/health")
async def health():
    return {"ok": True, "service": "MONO AI API"}

@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(400, "Сообщение пустое")
    if req.provider == "free":
        base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
        model = os.getenv("OLLAMA_MODEL", "llama3.2")
        payload = {"model": model, "messages": [{"role": "user", "content": req.message}], "stream": False}
        url = f"{base}/api/chat"
        async with httpx.AsyncClient(timeout=120) as client:
            try:
                response = await client.post(url, json=payload)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise HTTPException(503, f"Бесплатная модель Ollama недоступна: {exc}")
        return {"reply": response.json().get("message", {}).get("content", "")}

    if req.provider == "api":
        key = os.getenv("OPENAI_API_KEY")
        if not key:
            raise HTTPException(503, "OPENAI_API_KEY не настроен на сервере")
        base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        async with httpx.AsyncClient(timeout=120) as client:
            try:
                response = await client.post(
                    f"{base}/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    json={"model": model, "messages": [{"role": "user", "content": req.message}]},
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise HTTPException(502, f"Ошибка API-модели: {exc}")
        return {"reply": response.json()["choices"][0]["message"]["content"]}

    raise HTTPException(400, "Неизвестный провайдер")

@app.post("/api/files")
async def upload_file(file: UploadFile = File(...)):
    # First scaffold stores only a temporary copy; production storage and document extraction
    # must be configured before using this endpoint with private documents.
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(413, "Максимальный размер файла — 20 МБ")
    safe_name = Path(file.filename or "upload.bin").name
    return {"name": safe_name, "bytes": len(content), "message": "Файл принят. Извлечение содержимого подключается отдельно."}

@app.post("/api/generate-image")
async def generate_image():
    raise HTTPException(501, "Провайдер генерации изображений ещё не настроен")

@app.post("/api/generate-video")
async def generate_video():
    raise HTTPException(501, "Провайдер генерации видео ещё не настроен")
