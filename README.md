# AEGIS LAW: AI-Powered Legal Information & Assistance System

[![Platform](https://img.shields.io/badge/Platform-Python%20%7C%20FastAPI%20%7C%20ChromaDB-blue.svg)](https://github.com)
[![AI Engine](https://img.shields.io/badge/AI-Hybrid%20RRF%20RAG-gold.svg)](https://github.com)
[![Jurisdiction](https://img.shields.io/badge/Jurisdiction-Republic%20of%20India%20%7C%20Karnataka-success.svg)](https://github.com)
[![Version](https://img.shields.io/badge/Version-2.4.0-pink.svg)](https://github.com)

**AEGIS LAW** is a full-stack, multilingual AI-powered legal awareness and advocate consultation web application focused on Indian statutory law and Central Karnataka legal access (Chitradurga, Challakere, Davanagere, Honnali, and Shivamogga).

It enforces a **strict zero-hallucination standard**: every legal answer is grounded in retrieved statutory/regulatory passages from ChromaDB (`all-MiniLM-L6-v2` + Unicode BM25 RRF hybrid retrieval). Out-of-domain queries return an explicit insufficient-information notice without fabricating sections or penalties.

---

## Key Modules & Capabilities

### 1. Authentication, Security & Privacy
- PBKDF2 HMAC SHA-256 password hashing (100,000 iterations), HTTP security headers (`CSP`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`), sliding-window rate limiting, and JWT bearer auth.
- Cross-user privacy isolation for conversations, messages, saved bookmarks, notifications, and appointments.
- DPDP-aligned Indian PII redactor (`backend/pii_redactor.py`) masking Aadhaar, PAN, phone, email, and IFSC before optional external LLM calls.
- Role-based access control (`user`, `advocate`, `admin`) plus self-registration option for pending-verification advocates (`is_verified=0` until Admin/Bar Council check).

### 2. Grounded Legal Knowledge Base & Hybrid RAG (`9` Sources, `45` Chunks)
- **Constitution of India (Part III & Art. 226)** (`legislative.gov.in`)
- **Bharatiya Nyaya Sanhita (BNS), 2023** (`indiacode.nic.in`)
- **Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023** (`indiacode.nic.in`)
- **Information Technology Act, 2000 (Amended 2008)** (`indiacode.nic.in`)
- **RBI Circular DBR.No.Leg.BC.78/09.07.005/2017-18 & RB-IOS (2021) + 1930 / `cybercrime.gov.in`** (`rbi.org.in`, `cms.rbi.org.in`)
- **Karnataka Rent Act, 1999, Transfer of Property Act, 1882 & Specific Relief Act, 1963** (`indiacode.nic.in`)
- **Transfer of Property Act, 1882 & RERA Act, 2016** (`indiacode.nic.in`)
- **Consumer Protection Act, 2019** (`indiacode.nic.in`, `edaakhil.nic.in`)
- **Labour Wages, Payment of Gratuity Act (1972) & POSH Act (2013)** (`labour.gov.in`)

### 3. Multilingual AI Legal Chat & Dedicated Voice Assistant
- **English (`en`), Hindi (`hi`), and Kannada (`kn`)** UI localization, cross-lingual retrieval expansion, and grounded 9-part structured legal responses (preserving exact statutory Act titles & section numbers).
- Clarifying questions generated when critical case facts (e.g., notice period/agreement/State or OTP/reporting timeline) are omitted.
- Interactive Web Speech API STT/TTS with live browser & microphone diagnostics (`Check Voice & Mic Capabilities`).

### 4. Real Karnataka Advocate Directory, Chambers & Consultations
- Publicly documented, source-linked advocate records for **Chitradurga, Challakere, Davanagere, Honnali, and Shivamogga**, with non-destructive flagging of legacy synthetic entries and honest `"Information Not Available"` display for unconfirmed fields.
- Four verification statuses (`Publicly Listed`, `Enrolment Details Checked`, `Directly Confirmed`, `Verification Pending`), KSBC roll lookup (`https://ksbc.org.in/`), and Advocate Self-Management Portal (`/api/advocate/me/profile`).
- Consent-gated Chamber Allocations (`Pending Consent` → `Allocated`/`Rejected`), real Appointment Slot publishing, and full booking lifecycle (`Requested` → `Confirmed` → `Completed`/`Rejected`/`Cancelled`) with duplicate/past-date prevention and notifications.
- Validated CSV/JSON import (zero auto-verification) and multi-sheet `.xlsx` / CSV exports.

---

## Optional Google Gemini API Setup
1. Copy `.env.example` to `.env` and optionally set `GEMINI_API_KEY=your_key_here`, **or** enter a session key inside **Dashboard → Settings** (`Validate & Save`).
2. Secret keys remain server-side or in your browser session storage and are never exposed in frontend code.
3. If `GEMINI_API_KEY` is omitted, AEGIS LAW automatically uses its built-in deterministic **Verified RAG Synthesis Engine** (`aegis-verified-rag-engine`).

---

## Setup, Launch & Automated Testing

### Prerequisites
- Python 3.12 (`pip install -r requirements.txt`)
- Google Chrome or Microsoft Edge (recommended for Web Speech API)

### Start Server
Double-click `start.bat` on Windows or run:
```bash
python run_server.py
```
Access the web application at: `http://127.0.0.1:8000/`

- **Demo Admin Account:** `admin@aegislaw.in` / `Aegis@Admin2026`

### Run Automated & Retrieval Tests
```bash
python -m unittest test_app.py -v
python eval_rag.py
```

---

## Legal Disclaimer
> **AEGIS LAW** provides preliminary legal information and awareness for educational purposes. It does not provide professional legal advice and is not a substitute for a qualified lawyer. Always verify legal information using official sources before making legal decisions.
