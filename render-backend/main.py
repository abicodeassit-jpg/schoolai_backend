import os
import secrets
import base64
import hashlib
import hmac
import json
import time
from typing import Any

import httpx
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field


app = FastAPI(title="School AI PDF Demo API", version="1.0.0")

allowed_origins = [item.strip() for item in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(20 * 1024 * 1024)))
UPLOAD_WEBHOOK = os.getenv("N8N_PDF_UPLOAD_WEBHOOK", "").rstrip("/")
CHAT_WEBHOOK = os.getenv("N8N_PDF_CHAT_WEBHOOK", "").rstrip("/")
WEBHOOK_SECRET = os.getenv("N8N_WEBHOOK_SECRET", "")
DEMO_USERNAME = os.getenv("DEMO_USERNAME", "admin")
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "admin@123")
AUTH_SECRET = os.getenv("JWT_SECRET", "school-ai-demo-secret-change-me")
bearer_scheme = HTTPBearer(auto_error=False)


def require_demo_auth(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)) -> str:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required.", headers={"WWW-Authenticate": "Bearer"})
    try:
        encoded, signature = credentials.credentials.split(".", 1)
        expected = hmac.new(AUTH_SECRET.encode(), encoded.encode(), hashlib.sha256).hexdigest()
        if not secrets.compare_digest(signature, expected):
            raise ValueError
        payload = json.loads(base64.urlsafe_b64decode(encoded + "=="))
        if payload["exp"] < int(time.time()):
            raise ValueError
        return payload["sub"]
    except (ValueError, KeyError, json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=401, detail="Invalid or expired login session.", headers={"WWW-Authenticate": "Bearer"})


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


@app.post("/api/auth/login")
async def login(request: LoginRequest) -> dict[str, Any]:
    if not secrets.compare_digest(request.username, DEMO_USERNAME) or not secrets.compare_digest(request.password, DEMO_PASSWORD):
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    payload = {"sub": request.username, "role": "demo", "exp": int(time.time()) + 3600}
    encoded = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    signature = hmac.new(AUTH_SECRET.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return {"access_token": f"{encoded}.{signature}", "token_type": "bearer", "user": {"username": request.username, "role": "demo"}}


def webhook_headers() -> dict[str, str]:
    return {"x-api-key": WEBHOOK_SECRET} if WEBHOOK_SECRET else {}


def webhook_error(response: httpx.Response) -> HTTPException:
    detail = response.text[:500] or "n8n webhook request failed."
    return HTTPException(status_code=502, detail=detail)


class ChatRequest(BaseModel):
    document_id: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


@app.get("/health")
async def health() -> dict[str, Any]:
    return {"status": "ok", "service": "school-ai-pdf-demo", "n8nConfigured": bool(UPLOAD_WEBHOOK and CHAT_WEBHOOK)}


@app.post("/api/documents/upload")
async def upload_pdf(file: UploadFile = File(...), user_id: str = Depends(require_demo_auth)) -> dict[str, Any]:
    if not UPLOAD_WEBHOOK:
        raise HTTPException(status_code=503, detail="PDF upload webhook is not configured.")
    if file.content_type not in {"application/pdf", "application/octet-stream"} and not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Only PDF files are supported in the live demo.")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"PDF exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.")
    form = {"user_id": user_id, "filename": file.filename or "document.pdf"}
    files = {"file": (file.filename or "document.pdf", content, "application/pdf")}
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(UPLOAD_WEBHOOK, data=form, files=files, headers=webhook_headers())
    except httpx.HTTPError as error:
        raise HTTPException(status_code=502, detail=f"Unable to reach n8n upload workflow: {error}") from error
    if response.is_error:
        raise webhook_error(response)
    try:
        payload = response.json()
    except ValueError as error:
        raise HTTPException(status_code=502, detail="n8n upload workflow returned invalid JSON.") from error
    document_id = payload.get("document_id") or payload.get("documentId") or payload.get("id")
    if not document_id:
        raise HTTPException(status_code=502, detail="n8n upload response did not include a document ID.")
    return {"success": True, "document_id": str(document_id), "status": payload.get("status", "indexing"), "filename": file.filename, "n8n": payload}


@app.post("/api/ai/chat")
async def chat(request: ChatRequest, user_id: str = Depends(require_demo_auth)) -> dict[str, Any]:
    if not CHAT_WEBHOOK:
        raise HTTPException(status_code=503, detail="PDF chat webhook is not configured.")
    body = {"document_id": request.document_id, "documentId": request.document_id, "message": request.message, "conversation_id": request.conversation_id, "user_id": user_id}
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(CHAT_WEBHOOK, json=body, headers={**webhook_headers(), "Content-Type": "application/json"})
    except httpx.HTTPError as error:
        raise HTTPException(status_code=502, detail=f"Unable to reach n8n chat workflow: {error}") from error
    if response.is_error:
        raise webhook_error(response)
    try:
        payload = response.json()
    except ValueError as error:
        raise HTTPException(status_code=502, detail="n8n chat workflow returned invalid JSON.") from error
    answer = payload.get("answer") or payload.get("reply") or payload.get("response") or payload.get("text")
    if not answer:
        raise HTTPException(status_code=502, detail="n8n chat response did not include an answer.")
    return {"success": True, "answer": answer, "sources": payload.get("sources", []), "document_id": request.document_id, "raw": payload}
