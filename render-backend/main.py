import os
from pathlib import Path
import secrets
import base64
import hashlib
import hmac
import json
import time
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, model_validator
from masters import master_router
from agent import call_gemini, extract_response
from mcp_module.routes import make_router, router as mcp_router
from mcp_module.mcp_server import streamable_http_app

load_dotenv(Path(__file__).with_name('.env'))


app = FastAPI(title="School AI PDF Demo API", version="1.0.0")

allowed_origins = [item.strip() for item in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if item.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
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


app.include_router(master_router(require_demo_auth))
app.include_router(mcp_router)
app.include_router(make_router(require_demo_auth))
app.mount("/mcp", streamable_http_app())

agent_contexts: dict[str, list[dict[str, Any]]] = {}

class AgentRequest(BaseModel):
    message: str | None = Field(default=None, max_length=4000)
    conversation_id: str | None = Field(default=None, max_length=120)
    tool_result: dict[str, Any] | None = None

    @model_validator(mode='after')
    def validate_mode(self):
        if self.tool_result is None and not (self.message and self.message.strip()):
            raise ValueError('message is required for a new agent request.')
        if self.tool_result is not None:
            name = self.tool_result.get('name')
            if not isinstance(name, str) or not name:
                raise ValueError('tool_result.name is required for a continuation.')
        return self

def authorized_screens() -> list[dict[str, Any]]:
    routes = {r.strip() for r in os.getenv('MASTER_ALLOWED_ROUTES', '').split(',') if r.strip()}
    return [{'name': route.strip('/').title(), 'route': route} for route in routes]

@app.post('/api/agent/chat')
async def agent_chat(request: AgentRequest, user_id: str = Depends(require_demo_auth)) -> dict[str, Any]:
    if not os.getenv('GEMINI_API_KEY'):
        raise HTTPException(503, 'Gemini agent is not configured.')
    conversation_id = request.conversation_id or f'{user_id}:default'
    key = f'{user_id}:{conversation_id}'
    contents = agent_contexts.setdefault(key, [])
    if request.tool_result:
        tool = request.tool_result
        response = {key: value for key, value in tool.items() if key != 'name'}
        function_response = {'name': tool['name'], 'response': response}
        if isinstance(tool.get('id'), str):
            function_response['id'] = tool['id']
        contents.append({'role': 'user', 'parts': [{'functionResponse': function_response}]})
    else:
        contents.append({'role': 'user', 'parts': [{'text': request.message.strip()}]})
    payload = await call_gemini(os.environ['GEMINI_API_KEY'], os.getenv('GEMINI_MODEL', 'gemini-2.0-flash'), contents[-20:], authorized_screens())
    extracted = extract_response(payload)
    contents.append({'role': 'model', 'parts': payload.get('candidates', [{}])[0].get('content', {}).get('parts', [])})
    return {'conversation_id': conversation_id, **extracted}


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
