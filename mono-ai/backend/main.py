import base64
import csv
import io
import os
import asyncio
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="MONO AI API", version="0.3.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "*").split(","),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_EXTRACTED_CHARS = 100_000


class ChatRequest(BaseModel):
    message: str
    provider: str = "free"
    mode: str = "Чат"


class PromptRequest(BaseModel):
    prompt: str


def openai_config():
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise HTTPException(503, "На сервере не задан OPENAI_API_KEY")
    return key, os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")


def extract_text(filename: str, content: bytes) -> tuple[str, str]:
    suffix = Path(filename).suffix.lower()
    if suffix in {".txt", ".md", ".csv", ".json", ".xml", ".html", ".py", ".js", ".ts", ".dart", ".log"}:
        return content.decode("utf-8-sig", errors="replace")[:MAX_EXTRACTED_CHARS], "text"
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(content))
            return "\n\n".join(page.extract_text() or "" for page in reader.pages)[:MAX_EXTRACTED_CHARS], "pdf"
        except ImportError:
            raise HTTPException(503, "Для чтения PDF установите pypdf")
        except Exception as exc:
            raise HTTPException(422, f"Не удалось прочитать PDF: {exc}")
    if suffix == ".docx":
        try:
            from docx import Document
            document = Document(io.BytesIO(content))
            parts = [p.text for p in document.paragraphs if p.text.strip()]
            for table in document.tables:
                for row in table.rows:
                    parts.append(" | ".join(cell.text for cell in row.cells))
            return "\n".join(parts)[:MAX_EXTRACTED_CHARS], "docx"
        except ImportError:
            raise HTTPException(503, "Для чтения DOCX установите python-docx")
        except Exception as exc:
            raise HTTPException(422, f"Не удалось прочитать DOCX: {exc}")
    if suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        return "", "image"
    raise HTTPException(415, "Формат не поддерживается. Используй TXT, MD, CSV, JSON, PDF, DOCX, PNG, JPG или WEBP.")


@app.get("/health")
async def health():
    return {"ok": True, "service": "MONO AI API", "version": "0.3.0"}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(400, "Сообщение пустое")
    if req.provider == "free":
        base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
        model = os.getenv("OLLAMA_MODEL", "llama3.2")
        async with httpx.AsyncClient(timeout=120) as client:
            try:
                response = await client.post(
                    f"{base}/api/chat",
                    json={"model": model, "messages": [{"role": "user", "content": req.message}], "stream": False},
                )
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise HTTPException(503, f"Бесплатная модель Ollama недоступна: {exc}")
        return {"reply": response.json().get("message", {}).get("content", "")}
    if req.provider == "api":
        key, base = openai_config()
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
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, "Максимальный размер файла — 20 МБ")
    name = Path(file.filename or "upload.bin").name
    extracted, kind = extract_text(name, content)
    return {
        "name": name, "bytes": len(content), "type": kind,
        "extracted_text": extracted,
        "message": "Текст извлечён." if extracted else "Изображение принято." if kind == "image" else "Файл принят.",
    }


@app.post("/api/analyze-image")
async def analyze_image(file: UploadFile = File(...), prompt: str = "Опиши изображение подробно."):
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, "Максимальный размер файла — 20 МБ")
    suffix = Path(file.filename or "").suffix.lower()
    mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(suffix)
    if not mime:
        raise HTTPException(415, "Поддерживаются PNG, JPG и WEBP")
    key, base = openai_config()
    model = os.getenv("VISION_MODEL", os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    encoded = base64.b64encode(content).decode("ascii")
    async with httpx.AsyncClient(timeout=180) as client:
        try:
            response = await client.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "messages": [{"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{encoded}"}},
                ]}]},
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Ошибка анализа изображения: {exc}")
    return {"reply": response.json()["choices"][0]["message"]["content"]}


@app.post("/api/generate-image")
async def generate_image(req: PromptRequest):
    if not req.prompt.strip():
        raise HTTPException(400, "Описание изображения пустое")
    key, base = openai_config()
    model = os.getenv("IMAGE_MODEL", "gpt-image-1")
    async with httpx.AsyncClient(timeout=240) as client:
        try:
            response = await client.post(
                f"{base}/images/generations",
                headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "prompt": req.prompt, "size": os.getenv("IMAGE_SIZE", "1024x1024")},
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            detail = getattr(getattr(exc, "response", None), "text", str(exc))
            raise HTTPException(502, f"Ошибка генерации изображения: {detail[:500]}")
    item = response.json().get("data", [{}])[0]
    if item.get("url"):
        return {"message": "Изображение создано", "image_url": item["url"]}
    if item.get("b64_json"):
        return {"message": "Изображение создано", "image_data_url": "data:image/png;base64," + item["b64_json"]}
    raise HTTPException(502, "Провайдер не вернул изображение")


@app.post("/api/generate-video")
async def generate_video(req: PromptRequest):
    if not req.prompt.strip():
        raise HTTPException(400, "Описание видео пустое")
    token = os.getenv("REPLICATE_API_TOKEN")
    model = os.getenv("REPLICATE_VIDEO_MODEL", "")
    if not token or not model or "/" not in model:
        raise HTTPException(503, "Для видео настрой на сервере REPLICATE_API_TOKEN и REPLICATE_VIDEO_MODEL (owner/model)")
    owner, name = model.split("/", 1)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            response = await client.post(
                f"https://api.replicate.com/v1/models/{owner}/{name}/predictions",
                headers=headers,
                json={"input": {"prompt": req.prompt}},
            )
            response.raise_for_status()
            prediction = response.json()
            get_url = prediction.get("urls", {}).get("get")
            if not get_url:
                raise HTTPException(502, "Провайдер не вернул адрес задачи")
            for _ in range(60):
                if prediction.get("status") in {"succeeded", "failed", "canceled"}:
                    break
                await asyncio.sleep(2)
                poll = await client.get(get_url, headers=headers)
                poll.raise_for_status()
                prediction = poll.json()
        except httpx.HTTPError as exc:
            raise HTTPException(502, f"Ошибка провайдера видео: {exc}")
    status = prediction.get("status")
    if status != "succeeded":
        if status in {"starting", "processing"}:
            return {"message": "Генерация продолжается. Попробуй запросить результат позже.", "status": status, "prediction_id": prediction.get("id")}
        raise HTTPException(502, f"Генерация видео завершилась со статусом: {status}")
    output = prediction.get("output")
    video_url = output[0] if isinstance(output, list) and output else output if isinstance(output, str) else None
    if not video_url:
        raise HTTPException(502, "Провайдер не вернул ссылку на видео")
    return {"message": "Видео создано", "video_url": video_url}
