"""
AEGIS LAW - Main Application Entrypoint
FastAPI web server serving modern responsive UI, REST API endpoints,
and the AI RAG legal intelligence engine.
"""

import os
import datetime
from pathlib import Path
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Depends, Header, Request, UploadFile, File, Form, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, field_validator

from config import (
    APP_NAME, APP_TAGLINE, APP_VERSION, DEBUG, HOST, PORT,
    FRONTEND_DIR, UPLOADS_DIR, SUPPORTED_LANGUAGES, LEGAL_DISCLAIMER,
    ALLOWED_ORIGINS, MAX_UPLOAD_BYTES, MAX_AUDIO_UPLOAD_BYTES, GEMINI_API_KEY
)
from backend.auth_service import AuthService, init_db
from backend.profile_service import ProfileService
from backend.chat_service import ChatService
from backend.rag_pipeline import RAGPipeline
from backend.retriever import LegalRetriever
from backend.vector_store import VectorStore
from backend.ingestion_service import IngestionService
from backend.document_analyzer import DocumentAnalyzer
from backend.legal_catalog import search_public_laws
from backend.lawyer_service import (
    LawyerService,
    LAWYER_SPECIALIZATIONS,
    SUPPORTED_CITIES,
    VERIFICATION_STATUSES,
    init_lawyer_table,
)
from backend.export_utils import build_xlsx_workbook, build_csv_bytes
from backend.case_analyzer import CaseAnalyzer
from backend.speech_service import SpeechService
from utils.helpers import (
    UI_TRANSLATIONS,
    normalize_language_code,
    sanitize_filename,
    is_safe_http_url,
    auth_rate_limiter,
)

# Initialize FastAPI App
app = FastAPI(
    title=APP_NAME,
    description=APP_TAGLINE,
    version=APP_VERSION
)

# Security Headers Middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=(self)"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
        "font-src 'self' https://cdnjs.cloudflare.com https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path.startswith("/static/") or request.url.path in {"/", "/login", "/register", "/dashboard", "/chat", "/profile", "/settings", "/lawyers", "/directory", "/consultations"}:
        response.headers["Cache-Control"] = "no-cache"
    return response

# CORS Middleware (restricted to configured local/app origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Mount Static Assets
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

# Ensure DB & Seed Documents on Startup
@app.on_event("startup")
def on_startup():
    init_db()
    init_lawyer_table()
    # Check if vector collection is initialized, and sync any newly added statutory acts
    stats = VectorStore.get_stats()
    if stats.get("total_chunks", 0) == 0:
        print("[AEGIS LAW] Ingesting initial verified legal documents into ChromaDB...")
        IngestionService.index_seed_documents()
        print("[AEGIS LAW] Initial ingestion complete.")
    else:
        synced = IngestionService.sync_seed_documents()
        if synced:
            print(f"[AEGIS LAW] Synced {len(synced)} new statutory documents into ChromaDB.")

# --- Dependency: Auth Bearer Token ---
def get_current_user(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in."
        )
    token = authorization.split(" ")[1]
    user = AuthService.get_current_user_from_token(token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid credentials."
        )
    return user

# --- Pydantic Request Models ---
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    phone: Optional[str] = ""
    preferred_language: Optional[str] = "en"
    account_type: Optional[str] = "user"
    advocate_specialization: Optional[str] = None
    advocate_city: Optional[str] = None
    bar_council_id: Optional[str] = None
    languages: Optional[str] = None
    consultation_mode: Optional[str] = "In-person"
    consultation_fees: Optional[str] = ""
    chamber_address: Optional[str] = ""

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class UpdateProfileRequest(BaseModel):
    full_name: str
    phone: Optional[str] = ""
    preferred_language: Optional[str] = "en"
    authority_designation: Optional[str] = None

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str

class AskQuestionRequest(BaseModel):
    question: str
    conversation_id: Optional[str] = None
    language: Optional[str] = "en"
    api_key: Optional[str] = None

class CreateConversationRequest(BaseModel):
    title: Optional[str] = "New Legal Consultation"

class SaveAnswerRequest(BaseModel):
    conversation_id: Optional[str] = None
    question: str
    answer: str
    sources: Optional[List[dict]] = []

class AddLawyerRequest(BaseModel):
    full_name: str
    specialization: str
    secondary_specializations: Optional[str] = ""
    experience_years: Optional[int] = None
    city: str
    district: Optional[str] = ""
    state: Optional[str] = "Karnataka"
    qualifications: Optional[str] = ""
    bar_council_id: Optional[str] = ""
    bar_association_role: Optional[str] = ""
    courts_practised: Optional[str] = ""
    consultation_mode: Optional[str] = "Offline"
    consultation_fees: Optional[str] = ""
    languages: Optional[str] = ""
    is_verified: Optional[int] = 0
    verification_status: Optional[str] = "Publicly Listed"
    email: Optional[str] = ""
    phone: Optional[str] = ""
    booking_url: Optional[str] = ""
    chamber_address: Optional[str] = ""
    bio: Optional[str] = ""
    consent_status: Optional[str] = "Pending"
    source_name: Optional[str] = ""
    source_url: Optional[str] = ""

    @field_validator("experience_years")
    @classmethod
    def validate_experience(cls, v: Optional[int]) -> Optional[int]:
        if v is None:
            return None
        if v < 0 or v > 80:
            raise ValueError("Experience years must be between 0 and 80.")
        return v

    @field_validator("consultation_mode")
    @classmethod
    def validate_mode(cls, v: Optional[str]) -> str:
        val = (v or "Offline").strip()
        if val not in {"In-person", "Phone", "Video", "Online", "Offline", "Both", "Unconfirmed"}:
            raise ValueError("Invalid consultation mode.")
        return val

    @field_validator("verification_status")
    @classmethod
    def validate_vstatus(cls, v: Optional[str]) -> str:
        val = (v or "Publicly Listed").strip()
        if val not in VERIFICATION_STATUSES:
            raise ValueError("Invalid verification status.")
        return val

    @field_validator("booking_url", "source_url")
    @classmethod
    def validate_urls(cls, v: Optional[str]) -> str:
        url = (v or "").strip()
        if url and not is_safe_http_url(url):
            raise ValueError("URL must start with http:// or https://.")
        return url

class VerificationUpdateRequest(BaseModel):
    verification_status: str
    evidence_note: str
    bar_council_id: Optional[str] = None
    clear_flag: Optional[bool] = True

class FlagLawyerRequest(BaseModel):
    flag_reason: str

class CorrectionCreateRequest(BaseModel):
    proposed_changes: dict
    consent_to_publish: Optional[bool] = False

class CorrectionReviewRequest(BaseModel):
    decision: str
    reviewer_notes: Optional[str] = ""

class ChamberCreateRequest(BaseModel):
    chamber_name: str
    chamber_address: str
    district: str
    town: str
    office_location: Optional[str] = ""
    working_days: Optional[str] = "Mon-Sat"
    consultation_hours: Optional[str] = ""
    chamber_capacity: Optional[int] = 1

class ChamberAllocationCreateRequest(BaseModel):
    lawyer_id: int
    notes: Optional[str] = ""

class ChamberAllocationRespondRequest(BaseModel):
    decision: str
    notes: Optional[str] = ""

class ConsultationSlotCreateRequest(BaseModel):
    lawyer_id: int
    chamber_id: Optional[int] = None
    slot_date: str
    start_time: str
    end_time: str
    consultation_mode: str
    confirmed_fee: Optional[str] = ""

class AppointmentCreateRequest(BaseModel):
    lawyer_id: int
    slot_id: Optional[int] = None
    chamber_id: Optional[int] = None
    legal_category: Optional[str] = ""
    case_summary: str
    preferred_location: Optional[str] = ""
    consultation_mode: str
    requested_date: Optional[str] = ""
    requested_time: Optional[str] = ""
    user_notes: Optional[str] = ""

class AppointmentRespondRequest(BaseModel):
    decision: str
    advocate_notes: Optional[str] = ""

class ImportLawyersJsonRequest(BaseModel):
    records: List[dict]

class LinkAdvocateAccountRequest(BaseModel):
    user_id: int
    advocate_id: Optional[int] = None
    role: Optional[str] = "advocate"

class AdvocateSelfUpdateRequest(BaseModel):
    consultation_mode: Optional[str] = None
    consultation_fees: Optional[str] = None
    languages: Optional[str] = None
    chamber_address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    qualifications: Optional[str] = None
    experience_years: Optional[int] = None
    bio: Optional[str] = None
    confirm_consent: Optional[bool] = True

class CaseAnalysisRequest(BaseModel):
    query: str
    city: Optional[str] = None
    language: Optional[str] = "en"

@app.get("/favicon.ico")
def route_favicon():
    return FileResponse(FRONTEND_DIR / "favicon.svg", media_type="image/svg+xml")

# --- HTML Page Routes ---
@app.get("/")
def route_root():
    return FileResponse(FRONTEND_DIR / "login.html")

@app.get("/login")
def route_login():
    return FileResponse(FRONTEND_DIR / "login.html")

@app.get("/register")
def route_register():
    return FileResponse(FRONTEND_DIR / "register.html")

@app.get("/dashboard")
def route_dashboard():
    return FileResponse(FRONTEND_DIR / "dashboard.html")

@app.get("/chat")
def route_chat():
    return FileResponse(FRONTEND_DIR / "chat.html")

@app.get("/profile")
def route_profile():
    return FileResponse(FRONTEND_DIR / "profile.html")

@app.get("/settings")
def route_settings():
    return FileResponse(FRONTEND_DIR / "settings.html")

@app.get("/lawyers")
def route_lawyers():
    return FileResponse(FRONTEND_DIR / "dashboard.html")

@app.get("/directory")
def route_directory():
    return FileResponse(FRONTEND_DIR / "lawyers.html")

@app.get("/consultations")
def route_consultations():
    return FileResponse(FRONTEND_DIR / "consultations.html")

def _enforce_auth_rate_limit(request: Request, action: str):
    client_ip = request.client.host if request.client else "unknown"
    if not auth_rate_limiter.is_allowed(f"{action}:{client_ip}"):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please wait a minute before trying again."
        )

# --- Authentication API ---
@app.post("/api/auth/register")
def api_register(req: RegisterRequest, request: Request):
    _enforce_auth_rate_limit(request, "register")
    try:
        data = AuthService.register_user(
            email=req.email,
            password=req.password,
            full_name=req.full_name,
            phone=req.phone or "",
            preferred_language=req.preferred_language or "en",
            account_type=req.account_type or "user",
            advocate_specialization=req.advocate_specialization,
            advocate_city=req.advocate_city,
            bar_council_id=req.bar_council_id,
            languages=req.languages,
            consultation_mode=req.consultation_mode or "In-person",
            consultation_fees=req.consultation_fees or "",
            chamber_address=req.chamber_address or "",
        )
        return {"success": True, "data": data}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/auth/login")
def api_login(req: LoginRequest, request: Request):
    _enforce_auth_rate_limit(request, "login")
    try:
        data = AuthService.authenticate_user(email=req.email, password=req.password)
        return {"success": True, "data": data}
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))

@app.get("/api/auth/me")
def api_me(user: dict = Depends(get_current_user)):
    return {"success": True, "user": user}

@app.post("/api/auth/forgot-password")
def api_forgot_password(req: ForgotPasswordRequest, request: Request):
    _enforce_auth_rate_limit(request, "forgot")
    return {
        "success": True,
        "message": "If an account exists for that email address, password recovery instructions have been queued."
    }

# --- Profile & Notifications API ---
@app.get("/api/profile")
def api_get_profile(user: dict = Depends(get_current_user)):
    profile = ProfileService.get_profile(user["id"])
    return {"success": True, "profile": profile}

@app.put("/api/profile")
def api_update_profile(req: UpdateProfileRequest, user: dict = Depends(get_current_user)):
    try:
        updated = ProfileService.update_profile(
            user_id=user["id"],
            full_name=req.full_name,
            phone=req.phone or "",
            preferred_language=req.preferred_language or "en",
            authority_designation=req.authority_designation,
            allow_authority_update=(user.get("role") == "admin"),
        )
        return {"success": True, "profile": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/profile/change-password")
def api_change_password(req: ChangePasswordRequest, user: dict = Depends(get_current_user)):
    try:
        ProfileService.change_password(user["id"], req.current_password, req.new_password)
        return {"success": True, "message": "Password changed successfully."}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/notifications")
def api_get_notifications(user: dict = Depends(get_current_user)):
    notifications = ProfileService.get_notifications(user["id"])
    return {"success": True, "notifications": notifications}

@app.post("/api/notifications/mark-read")
def api_mark_notifications_read(notification_id: Optional[int] = None, user: dict = Depends(get_current_user)):
    ProfileService.mark_notifications_read(user["id"], notification_id)
    return {"success": True}

# --- AI Legal Chat & RAG API ---
@app.post("/api/chat/ask")
def api_ask_question(req: AskQuestionRequest, user: dict = Depends(get_current_user)):
    query = req.question.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    if len(query) > 4000:
        raise HTTPException(status_code=400, detail="Question exceeds maximum length of 4000 characters.")

    lang = normalize_language_code(req.language)

    # Manage Conversation container
    conv_id = req.conversation_id
    if not conv_id:
        conv = ChatService.create_conversation(user["id"], title=query[:40])
        conv_id = conv["id"]

    # Record User Message (verifies conversation ownership)
    try:
        ChatService.add_message(
            conversation_id=conv_id,
            user_id=user["id"],
            sender="user",
            content=query,
            language=lang
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    # Execute RAG Pipeline
    rag_result = RAGPipeline.process_query(
        query=query,
        language=lang,
        user_api_key=req.api_key
    )

    # Record AI Response Message with statutory source citations & AI lawyer recommendation
    ChatService.add_message(
        conversation_id=conv_id,
        user_id=user["id"],
        sender="ai",
        content=rag_result["answer"],
        sources=rag_result["sources"],
        lawyer_recommendation=rag_result.get("lawyer_recommendation"),
        language=lang
    )

    return {
        "success": True,
        "conversation_id": conv_id,
        "answer": rag_result["answer"],
        "sources": rag_result["sources"],
        "follow_ups": rag_result["follow_ups"],
        "lawyer_recommendation": rag_result.get("lawyer_recommendation"),
        "step_by_step": rag_result.get("step_by_step", []),
        "next_actions": rag_result.get("next_actions", []),
        "safety_notice": rag_result.get("safety_notice", {}),
        "digital_portal": rag_result.get("digital_portal"),
        "privacy_guard": rag_result.get("privacy_guard", {}),
        "citation_verified": rag_result.get("citation_verified", True),
        "engine": rag_result["engine"],
        "language": lang
    }

@app.get("/api/chat/conversations")
def api_list_conversations(q: Optional[str] = None, user: dict = Depends(get_current_user)):
    conversations = ChatService.get_user_conversations(user["id"], search=q)
    return {"success": True, "conversations": conversations}

@app.post("/api/chat/conversations")
def api_create_conversation(req: CreateConversationRequest, user: dict = Depends(get_current_user)):
    conv = ChatService.create_conversation(user["id"], title=req.title or "New Legal Consultation")
    return {"success": True, "conversation": conv}

@app.get("/api/chat/conversations/{conv_id}/messages")
def api_get_conversation_messages(conv_id: str, user: dict = Depends(get_current_user)):
    try:
        messages = ChatService.get_conversation_messages(conv_id, user["id"])
        return {"success": True, "messages": messages}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@app.delete("/api/chat/conversations/{conv_id}")
def api_delete_conversation(conv_id: str, user: dict = Depends(get_current_user)):
    try:
        ChatService.delete_conversation(conv_id, user["id"])
        return {"success": True, "message": "Conversation deleted."}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@app.post("/api/chat/conversations/{conv_id}/clear")
def api_clear_conversation(conv_id: str, user: dict = Depends(get_current_user)):
    try:
        ChatService.clear_conversation(conv_id, user["id"])
        return {"success": True, "message": "Chat cleared."}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

# --- Saved Answers API ---
@app.post("/api/saved-answers")
def api_save_answer(req: SaveAnswerRequest, user: dict = Depends(get_current_user)):
    try:
        item = ChatService.save_legal_answer(
            user_id=user["id"],
            conversation_id=req.conversation_id,
            question=req.question,
            answer=req.answer,
            sources=req.sources
        )
        return {"success": True, "saved_answer": item}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/saved-answers")
def api_get_saved_answers(q: Optional[str] = None, user: dict = Depends(get_current_user)):
    answers = ChatService.get_saved_answers(user["id"], search=q)
    return {"success": True, "saved_answers": answers}

@app.delete("/api/saved-answers/{saved_id}")
def api_delete_saved_answer(saved_id: int, user: dict = Depends(get_current_user)):
    deleted = ChatService.delete_saved_answer(saved_id, user["id"])
    if not deleted:
        raise HTTPException(status_code=404, detail="Saved answer not found.")
    return {"success": True, "message": "Saved answer removed."}

# --- Legal Search API ---
@app.get("/api/search")
def api_legal_search(q: str, limit: int = 10, user: dict = Depends(get_current_user)):
    if not q or not q.strip():
        return {"success": True, "results": [], "query": q}
    results = LegalRetriever.retrieve(query=q, top_k=limit, min_score=0.15)
    return {"success": True, "query": q, "total": len(results), "results": results}

# --- Knowledge Base & Document Management API (Admin/Authorized) ---
@app.get("/api/documents")
def api_list_documents(user: dict = Depends(get_current_user)):
    docs = IngestionService.list_documents()
    stats = VectorStore.get_stats()
    return {"success": True, "documents": docs, "stats": stats}

@app.post("/api/documents/upload")
async def api_upload_document(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    jurisdiction: Optional[str] = Form("Republic of India"),
    user: dict = Depends(get_current_user)
):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator permissions required to upload legal documents.")

    try:
        safe_name = sanitize_filename(file.filename or "")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    ext = Path(safe_name).suffix.lower()
    if ext not in [".pdf", ".txt", ".md"]:
        raise HTTPException(status_code=400, detail="Only PDF, TXT, or MD legal documents are supported.")

    uploads_root = UPLOADS_DIR.resolve()
    save_path = (uploads_root / safe_name).resolve()
    if save_path.parent != uploads_root:
        raise HTTPException(status_code=400, detail="Invalid upload destination path.")

    # Enforce maximum upload size while writing
    total_written = 0
    try:
        with open(save_path, "wb") as buffer:
            while True:
                chunk = await file.read(1024 * 256)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > MAX_UPLOAD_BYTES:
                    raise ValueError("File exceeds the 10 MB maximum upload limit.")
                buffer.write(chunk)
    except ValueError as e:
        if save_path.exists():
            save_path.unlink()
        raise HTTPException(status_code=413, detail=str(e))

    try:
        res = IngestionService.index_file(save_path, title=title, jurisdiction=jurisdiction)
        return {"success": True, "indexed": res}
    except Exception:
        if save_path.exists():
            try:
                save_path.unlink()
            except Exception:
                pass
        raise HTTPException(status_code=500, detail="Failed to process and index the uploaded document.")

@app.delete("/api/documents/{filename}")
def api_delete_document(filename: str, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator permissions required to remove legal documents.")

    try:
        safe_name = sanitize_filename(filename)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    deleted = IngestionService.delete_document(safe_name)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"success": True, "message": f"Document '{safe_name}' and associated vector embeddings removed."}

# --- User Document Analysis API (PDF / TXT / OCR Image) ---
@app.post("/api/documents/analyze")
async def api_analyze_document(
    file: UploadFile = File(...),
    language: Optional[str] = Form("en"),
    api_key: Optional[str] = Form(None),
    user: dict = Depends(get_current_user)
):
    try:
        safe_name = sanitize_filename(file.filename or "")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    ext = Path(safe_name).suffix.lower()
    if ext not in [".pdf", ".txt", ".md", ".png", ".jpg", ".jpeg"]:
        raise HTTPException(status_code=400, detail="Supported formats for analysis: PDF, TXT, MD, PNG, JPG.")

    uploads_root = UPLOADS_DIR.resolve()
    temp_name = f"tmp_u{user['id']}_{os.urandom(4).hex()}_{safe_name}"
    temp_path = (uploads_root / temp_name).resolve()
    if temp_path.parent != uploads_root:
        raise HTTPException(status_code=400, detail="Invalid file path.")

    total_written = 0
    try:
        with open(temp_path, "wb") as buffer:
            while True:
                chunk = await file.read(1024 * 256)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > MAX_UPLOAD_BYTES:
                    raise ValueError("File exceeds the 10 MB maximum upload limit.")
                buffer.write(chunk)

        lang = normalize_language_code(language)
        analysis = DocumentAnalyzer.analyze_uploaded_document(temp_path, language=lang, user_api_key=api_key)
        analysis["filename"] = safe_name
        return {"success": True, "analysis": analysis}
    except ValueError as e:
        raise HTTPException(status_code=413, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Unable to analyze the uploaded document.")
    finally:
        # Remove temporary user document immediately after analysis for privacy
        if temp_path.exists():
            try:
                temp_path.unlink()
            except Exception:
                pass

# --- Public & Authenticated Verified Legal Information / Categories API ---
@app.get("/api/laws/public")
def api_public_laws(q: Optional[str] = None, category: Optional[str] = None):
    data = search_public_laws(query=q, category=category)
    return {"success": True, **data}

@app.get("/api/laws")
def api_get_laws(q: Optional[str] = None, category: Optional[str] = None, user: dict = Depends(get_current_user)):
    data = search_public_laws(query=q, category=category)
    return {"success": True, **data}

# --- AI-Powered Lawyer Finder, Chamber Management & Consultation System API ---
@app.get("/api/lawyers")
def api_get_lawyers(
    q: Optional[str] = None,
    specialization: Optional[str] = None,
    city: Optional[str] = None,
    district: Optional[str] = None,
    experience_min: Optional[int] = None,
    experience_max: Optional[int] = None,
    consultation_mode: Optional[str] = None,
    language: Optional[str] = None,
    verification_status: Optional[str] = None,
    verified_only: Optional[bool] = False,
    has_available_slots: Optional[bool] = False,
    published_fees_only: Optional[bool] = False,
    include_flagged: Optional[bool] = False,
    limit: Optional[int] = 50,
    offset: Optional[int] = 0,
    user: dict = Depends(get_current_user)
):
    allow_flagged = bool(include_flagged and user.get("role") == "admin")
    result = LawyerService.get_lawyers(
        query=q,
        specialization=specialization,
        city=city,
        district=district,
        experience_min=experience_min,
        experience_max=experience_max,
        consultation_mode=consultation_mode,
        language=language,
        verification_status=verification_status,
        verified_only=verified_only or False,
        has_available_slots=has_available_slots or False,
        published_fees_only=published_fees_only or False,
        include_flagged=allow_flagged,
        limit=limit or 50,
        offset=offset or 0
    )
    return {"success": True, **result}

@app.get("/api/lawyers/meta/categories")
def api_get_lawyer_categories():
    return {
        "success": True,
        "specializations": LAWYER_SPECIALIZATIONS,
        "cities": SUPPORTED_CITIES,
        "locations": LawyerService.get_locations(),
        "verification_statuses": VERIFICATION_STATUSES,
    }

@app.get("/api/lawyers/locations")
def api_get_lawyer_locations():
    return {"success": True, "locations": LawyerService.get_locations()}

@app.get("/api/lawyers/{lawyer_id}")
def api_get_lawyer_detail(lawyer_id: int, user: dict = Depends(get_current_user)):
    lawyer = LawyerService.get_lawyer_by_id(lawyer_id)
    if not lawyer:
        raise HTTPException(status_code=404, detail="Lawyer profile not found.")
    return {"success": True, "lawyer": lawyer}

@app.post("/api/lawyers/analyze-case")
def api_analyze_case_and_recommend(req: CaseAnalysisRequest, user: dict = Depends(get_current_user)):
    analysis = CaseAnalyzer.analyze_case(query=req.query, language=normalize_language_code(req.language))
    target_city = req.city if (req.city and req.city != "All") else analysis.get("preferred_location")

    matching_lawyers = []
    nearby_lawyers = []
    if analysis.get("has_recommendation"):
        spec = analysis.get("recommended_specialization")
        res = LawyerService.get_lawyers(
            specialization=spec,
            city=target_city,
            limit=6
        )
        matching_lawyers = res.get("lawyers", [])
        nearby_lawyers = res.get("nearby_lawyers", [])

        if not matching_lawyers and target_city:
            broad_town = LawyerService.get_lawyers(city=target_city, limit=6)
            matching_lawyers = broad_town.get("lawyers", [])
            if not nearby_lawyers:
                nearby_lawyers = LawyerService.get_lawyers(specialization=spec, limit=4).get("lawyers", [])

    return {
        "success": True,
        "analysis": analysis,
        "target_location": target_city,
        "matching_lawyers": matching_lawyers,
        "nearby_lawyers": nearby_lawyers,
    }

@app.post("/api/lawyers")
def api_add_lawyer(req: AddLawyerRequest, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only authorized administrators can add or verify lawyer profiles.")
    try:
        new_lawyer = LawyerService.add_lawyer(req.model_dump(), actor_user=user)
        return {"success": True, "lawyer": new_lawyer}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.put("/api/lawyers/{lawyer_id}")
def api_update_lawyer(lawyer_id: int, req: AddLawyerRequest, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only authorized administrators can update lawyer profiles.")
    updated = LawyerService.update_lawyer(lawyer_id, req.model_dump(), actor_user=user)
    if not updated:
        raise HTTPException(status_code=404, detail="Lawyer profile not found.")
    return {"success": True, "lawyer": updated}

@app.delete("/api/lawyers/{lawyer_id}")
def api_delete_lawyer(lawyer_id: int, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only authorized administrators can delete lawyer profiles.")
    deleted = LawyerService.delete_lawyer(lawyer_id, actor_user=user)
    if not deleted:
        raise HTTPException(status_code=404, detail="Lawyer profile not found.")
    return {"success": True, "message": "Lawyer profile removed from directory."}

@app.post("/api/lawyers/{lawyer_id}/verify")
def api_verify_lawyer(lawyer_id: int, req: VerificationUpdateRequest, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only authorized administrators can verify advocate records.")
    try:
        updated = LawyerService.update_verification_status(
            lawyer_id=lawyer_id,
            new_status=req.verification_status,
            evidence_note=req.evidence_note,
            reviewer_user=user,
            bar_council_id=req.bar_council_id,
            clear_flag=bool(req.clear_flag),
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Advocate record not found.")
        return {"success": True, "lawyer": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/lawyers/{lawyer_id}/flag")
def api_flag_lawyer(lawyer_id: int, req: FlagLawyerRequest, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only authorized administrators can flag advocate records.")
    updated = LawyerService.flag_lawyer_profile(lawyer_id, req.flag_reason, user)
    if not updated:
        raise HTTPException(status_code=404, detail="Advocate record not found.")
    return {"success": True, "lawyer": updated}

@app.post("/api/lawyers/{lawyer_id}/corrections")
def api_submit_correction_request(lawyer_id: int, req: CorrectionCreateRequest, user: dict = Depends(get_current_user)):
    try:
        item = LawyerService.submit_correction_request(
            lawyer_id=lawyer_id,
            proposed_changes=req.proposed_changes,
            consent_to_publish=bool(req.consent_to_publish),
            user=user,
        )
        return {"success": True, "correction_request": item}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/admin/corrections")
def api_list_corrections(status_filter: Optional[str] = "All", user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    return {"success": True, "requests": LawyerService.list_correction_requests(status_filter)}

@app.post("/api/admin/corrections/{request_id}/review")
def api_review_correction(request_id: int, req: CorrectionReviewRequest, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin privileges required.")
    try:
        updated = LawyerService.review_correction_request(request_id, req.decision, user, req.reviewer_notes or "")
        return {"success": True, "correction_request": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

# --- Chamber Management & Consent Allocation API ---
@app.get("/api/chambers")
def api_list_chambers(town: Optional[str] = None, district: Optional[str] = None, user: dict = Depends(get_current_user)):
    return {"success": True, "chambers": LawyerService.list_chambers(town=town, district=district)}

@app.post("/api/chambers")
def api_create_chamber(req: ChamberCreateRequest, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can register chambers.")
    chamber = LawyerService.create_chamber(req.model_dump(), user)
    return {"success": True, "chamber": chamber}

@app.post("/api/chambers/{chamber_id}/allocate")
def api_request_chamber_allocation(chamber_id: int, req: ChamberAllocationCreateRequest, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can submit chamber allocation requests.")
    try:
        alloc = LawyerService.request_chamber_allocation(chamber_id, req.lawyer_id, user, req.notes or "")
        return {"success": True, "allocation": alloc}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/chambers/allocations/{allocation_id}/respond")
def api_respond_chamber_allocation(allocation_id: int, req: ChamberAllocationRespondRequest, user: dict = Depends(get_current_user)):
    try:
        updated = LawyerService.respond_chamber_allocation(allocation_id, req.decision, user, req.notes or "")
        return {"success": True, "allocation": updated}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

# --- Consultation Slots & Appointment Booking API ---
@app.post("/api/consultations/slots")
def api_create_slot(req: ConsultationSlotCreateRequest, user: dict = Depends(get_current_user)):
    try:
        slot = LawyerService.create_consultation_slot(req.model_dump(), user)
        return {"success": True, "slot": slot}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.delete("/api/consultations/slots/{slot_id}")
def api_delete_slot(slot_id: int, user: dict = Depends(get_current_user)):
    try:
        LawyerService.delete_consultation_slot(slot_id, user)
        return {"success": True, "message": "Consultation slot removed."}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

# --- Advocate Self-Management Portal API ---
@app.get("/api/advocate/me/profile")
def api_advocate_portal_get(user: dict = Depends(get_current_user)):
    adv_id = user.get("advocate_id")
    if user.get("role") != "advocate" or not adv_id:
        raise HTTPException(status_code=403, detail="Advocate login account linked to an advocate profile is required.")
    try:
        data = LawyerService.get_advocate_portal_data(adv_id)
        return {"success": True, **data}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@app.put("/api/advocate/me/profile")
def api_advocate_portal_update(req: AdvocateSelfUpdateRequest, user: dict = Depends(get_current_user)):
    adv_id = user.get("advocate_id")
    if user.get("role") != "advocate" or not adv_id:
        raise HTTPException(status_code=403, detail="Advocate login account linked to an advocate profile is required.")
    try:
        updated = LawyerService.update_own_advocate_profile(adv_id, req.model_dump(exclude_none=True), user)
        return {"success": True, "lawyer": updated}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/consultations/appointments")
def api_list_appointments(status_filter: Optional[str] = "All", user: dict = Depends(get_current_user)):
    return {"success": True, "appointments": LawyerService.list_appointments(user, status_filter)}

@app.post("/api/consultations/appointments")
def api_request_appointment(req: AppointmentCreateRequest, user: dict = Depends(get_current_user)):
    try:
        appt = LawyerService.request_appointment(req.model_dump(), user)
        return {"success": True, "appointment": appt}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/consultations/appointments/{appointment_id}/respond")
def api_respond_appointment(appointment_id: int, req: AppointmentRespondRequest, user: dict = Depends(get_current_user)):
    try:
        updated = LawyerService.respond_appointment(appointment_id, req.decision, user, req.advocate_notes or "")
        return {"success": True, "appointment": updated}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

# --- Admin Dashboard Audit, CSV/JSON Import & Excel/CSV Reports API ---
@app.get("/api/admin/lawyers/audit")
def api_admin_audit_summary(user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return {"success": True, **LawyerService.get_admin_dashboard_summary()}

@app.get("/api/admin/users")
def api_admin_list_users(user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return {"success": True, "users": AuthService.list_users_for_admin()}

@app.post("/api/admin/users/link-advocate")
def api_admin_link_advocate(req: LinkAdvocateAccountRequest, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    try:
        ok = AuthService.link_user_to_advocate(req.user_id, req.advocate_id, req.role or "advocate")
        if not ok:
            raise HTTPException(status_code=404, detail="Target user not found.")
        return {"success": True, "message": "Account linked to advocate profile."}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/admin/lawyers/import-json")
def api_import_lawyers_json(req: ImportLawyersJsonRequest, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can import advocate datasets.")
    try:
        res = LawyerService.import_records(req.records, "json", user)
        return {"success": True, **res}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/admin/lawyers/import-csv")
async def api_import_lawyers_csv(file: UploadFile = File(...), user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Only administrators can import advocate datasets.")
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="CSV file exceeds maximum size.")
    try:
        records = LawyerService.parse_csv_bytes(content)
        res = LawyerService.import_records(records, "csv", user)
        return {"success": True, **res}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/api/admin/lawyers/export/xlsx")
def api_export_lawyers_xlsx(city: Optional[str] = None, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required for database reports.")
    audit = LawyerService.get_admin_dashboard_summary()
    directory = LawyerService.get_lawyers(city=city, include_flagged=True, limit=500)["lawyers"]
    chambers = LawyerService.list_chambers()
    appointments = LawyerService.list_appointments(user)

    sheets = [
        {
            "name": "Advocates_Directory",
            "headers": [
                "ID", "Full Name", "District", "Town", "Specialization",
                "Verification Status", "Flagged?", "Bar Council ID", "Experience (Yrs)",
                "Bar/Panel Role", "Phone", "Email", "Chamber Address",
                "Consultation Mode", "Fees", "Source Name", "Source URL", "Collected Date"
            ],
            "rows": [
                [
                    a["id"], a["full_name"], a.get("district", ""), a["city"], a["specialization"],
                    a.get("verification_status", ""), "Yes" if a.get("is_flagged") else "No",
                    a.get("bar_council_id") or "Not Available",
                    a["experience_years"] if a.get("experience_years") is not None else "Not Available",
                    a.get("bar_association_role", ""), a.get("phone") or "Not Available",
                    a.get("email") or "Not Available", a.get("chamber_address") or "Not Available",
                    a.get("consultation_mode", ""), a.get("consultation_fees") or "Not Available",
                    a.get("source_name", ""), a.get("source_url", ""), a.get("collected_date", "")
                ]
                for a in directory
            ],
        },
        {
            "name": "Location_Report",
            "headers": ["Location", "District", "Total Records", "Verified Count", "Flagged Count"],
            "rows": [
                [lc["location"], lc.get("district", ""), lc["total_count"], lc["verified_count"], lc["flagged_count"]]
                for lc in audit["location_counts"]
            ],
        },
        {
            "name": "Audit_&_Flags",
            "headers": ["ID", "Name", "City", "Status", "Flag Reason"],
            "rows": [
                [f["id"], f["full_name"], f["city"], f["verification_status"], f.get("flag_reason", "")]
                for f in audit["flagged_records"]
            ],
        },
        {
            "name": "Chambers",
            "headers": ["ID", "Chamber Name", "District", "Town", "Address", "Working Days", "Hours", "Capacity"],
            "rows": [
                [c["id"], c["chamber_name"], c["district"], c["town"], c["chamber_address"], c["working_days"], c["consultation_hours"], c["chamber_capacity"]]
                for c in chambers
            ],
        },
        {
            "name": "Appointments",
            "headers": ["ID", "Client", "Advocate", "Location", "Category", "Mode", "Date", "Time", "Status"],
            "rows": [
                [ap["id"], ap["client_name"], ap["advocate_name"], ap["preferred_location"], ap["legal_category"], ap["consultation_mode"], ap["requested_date"], ap["requested_time"], ap["appointment_status"]]
                for ap in appointments
            ],
        },
    ]
    xlsx_bytes = build_xlsx_workbook(sheets)
    filename = f"aegis_law_advocates_report_{datetime.date.today().isoformat()}.xlsx"
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

@app.get("/api/admin/lawyers/export/csv")
def api_export_lawyers_csv(city: Optional[str] = None, user: dict = Depends(get_current_user)):
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required for database reports.")
    directory = LawyerService.get_lawyers(city=city, include_flagged=True, limit=500)["lawyers"]
    headers = [
        "ID", "Full Name", "District", "Town", "Specialization", "Verification Status",
        "Flagged", "Bar Council ID", "Experience Years", "Phone", "Email",
        "Chamber Address", "Consultation Mode", "Source Name", "Source URL", "Collected Date"
    ]
    rows = [
        [
            a["id"], a["full_name"], a.get("district", ""), a["city"], a["specialization"],
            a.get("verification_status", ""), a.get("is_flagged", 0), a.get("bar_council_id", ""),
            a.get("experience_years", ""), a.get("phone", ""), a.get("email", ""),
            a.get("chamber_address", ""), a.get("consultation_mode", ""),
            a.get("source_name", ""), a.get("source_url", ""), a.get("collected_date", "")
        ]
        for a in directory
    ]
    csv_bytes = build_csv_bytes(headers, rows)
    filename = f"aegis_law_advocates_{(city or 'all').lower()}_{datetime.date.today().isoformat()}.csv"
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

# --- Voice Speech-to-Text Fallback API (Local Whisper) ---
@app.get("/api/voice/status")
def api_voice_status(user: dict = Depends(get_current_user)):
    return {"success": True, **SpeechService.get_status()}

@app.post("/api/voice/transcribe")
async def api_voice_transcribe(
    audio: UploadFile = File(...),
    language: Optional[str] = Form("en"),
    user: dict = Depends(get_current_user)
):
    chunks: List[bytes] = []
    total_bytes = 0
    while True:
        chunk = await audio.read(1024 * 256)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_AUDIO_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Recorded audio clip exceeds 15 MB limit.")
        chunks.append(chunk)

    audio_bytes = b"".join(chunks)
    safe_lang = normalize_language_code(language)
    safe_name = Path(audio.filename or "recording.wav").name
    try:
        result = SpeechService.transcribe_audio_bytes(audio_bytes, language=safe_lang, filename=safe_name)
        return {"success": True, **result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception:
        raise HTTPException(status_code=500, detail="Local speech transcription encountered an unexpected error.")

# --- Localization & System Info ---
@app.get("/api/config/i18n/{lang}")
def api_get_i18n(lang: str = "en"):
    canon = normalize_language_code(lang)
    trans = UI_TRANSLATIONS.get(canon, UI_TRANSLATIONS["en"])
    return {"success": True, "language": canon, "strings": trans}

class GeminiValidateRequest(BaseModel):
    api_key: Optional[str] = None

@app.post("/api/config/gemini-validate")
def api_validate_gemini(req: GeminiValidateRequest, user: dict = Depends(get_current_user)):
    candidate = (req.api_key or GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")).strip()
    if not candidate:
        return {
            "success": True,
            "configured": False,
            "valid_format": False,
            "active_engine": "aegis-verified-rag-engine",
            "message": "No Gemini API key configured. AEGIS LAW automatically uses the local deterministic Verified RAG Engine."
        }
    looks_valid = candidate.startswith("AIza") and len(candidate) >= 30
    return {
        "success": True,
        "configured": True,
        "valid_format": looks_valid,
        "active_engine": "gemini-2.5-flash" if looks_valid else "aegis-verified-rag-engine",
        "message": (
            "Gemini API key format looks valid (key is kept private and never logged)."
            if looks_valid else
            "Key does not match standard Google AI Studio 'AIza...' format; local RAG fallback will trigger if Gemini rejects calls."
        )
    }

@app.get("/api/config/status")
def api_get_status():
    stats = VectorStore.get_stats()
    server_gemini_set = bool((GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")).strip())
    return {
        "app_name": APP_NAME,
        "tagline": APP_TAGLINE,
        "version": APP_VERSION,
        "vector_chunks": stats.get("total_chunks", 0),
        "gemini_configured": server_gemini_set,
        "voice_fallback": SpeechService.get_status(),
        "active_default_engine": "gemini-2.5-flash" if server_gemini_set else "aegis-verified-rag-engine",
        "supported_languages": SUPPORTED_LANGUAGES,
        "disclaimer": LEGAL_DISCLAIMER
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host=HOST, port=PORT, reload=DEBUG)

