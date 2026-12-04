import csv
import io
import os
from pathlib import Path

import httpx
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

app = FastAPI(title="MONO AI API", version="0.2.0")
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


def extract_text(filename: str, content: bytes) -> tuple[str, str]:
    """Extract text from common document formats without writing uploads to disk."""
    suffix = Path(filename).suffix.lower()
    if suffix in {".txt", ".md", ".csv", ".json", ".xml", ".html", ".py", ".js", ".ts", ".dart", ".log"}:
        text = content.decode("utf-8-sig", errors="replace")
        return text[:MAX_EXTRACTED_CHARS], "text"

    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(content))
            pages = [(page.extract_text() or "") for page in reader.pages]
            return "\n\n".join(pages)[:MAX_EXTRACTED_CHARS], "pdf"
        except ImportError:
            raise HTTPException(503, "Для чтения PDF установите зависимость pypdf")
        except Exception as exc:
            raise HTTPException(422, f"Не удалось прочитать PDF: {exc}")

    if suffix == ".docx":
        try:
            from docx import Document
            document = Document(io.BytesIO(content))
            paragraphs = [p.text for p in document.paragraphs if p.text.strip()]
            for table in document.tables:
                for row in table.rows:
                    paragraphs.append(" | ".join(cell.text for cell in row.cells))
            return "\n".join(paragraphs)[:MAX_EXTRACTED_CHARS], "docx"
        except ImportError:
            raise HTTPException(503, "Для чтения DOCX установите зависимость python-docx")
        except Exception as exc:
            raise HTTPException(422, f"Не удалось прочитать DOCX: {exc}")

    if suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        return "", "image"
    raise HTTPException(415, "Формат пока не поддерживается. Поддерживаются TXT, MD, CSV, JSON, PDF и DOCX.")


@app.get("/health")
async def health():
    return {"ok": True, "service": "MONO AI API", "version": "0.2.0"}


@app.post("/api/chat")
async def chat(req: ChatRequest):
    if not req.message.strip():
        raise HTTPException(400, "Сообщение пустое")
    if req.provider == "free":
        base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
        model = os.getenv("OLLAMA_MODEL", "llama3.2")
        payload = {"model": model, "messages": [{"role": "user", "content": req.message}], "stream": False}
        async with httpx.AsyncClient(timeout=120) as client:
            try:
                response = await client.post(f"{base}/api/chat", json=payload)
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
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(413, "Максимальный размер файла — 20 МБ")
    safe_name = Path(file.filename or "upload.bin").name
    extracted, file_type = extract_text(safe_name, content)
    return {
        "name": safe_name,
        "bytes": len(content),
        "type": file_type,
        "extracted_text": extracted,
        "truncated": len(extracted) >= MAX_EXTRACTED_CHARS,
        "message": (
            "Текст извлечён. Его можно отправить в чат для анализа."
            if extracted else
            "Изображение принято, но распознавание содержимого пока не подключено."
        ),
    }


@app.post("/api/generate-image")
async def generate_image():
    raise HTTPException(501, "Провайдер генерации изображений ещё не настроен")


@app.post("/api/generate-video")
async def generate_video():
    raise HTTPException(501, "Провайдер генерации видео ещё не настроен")
