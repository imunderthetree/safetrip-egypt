# SafeTrip Egypt — AI Anti-Scam Price Guide & Travel Companion

**Powered by Huawei Cloud**

SafeTrip Egypt helps tourists in Egypt check fair prices in EGP before paying, discover verified sellers and places, ask an AI bargaining & landmark-story companion, and access Tourism Police (`126`) emergency info.

## Features
- **Price Check:** Dynamic categories & items (`Taxi`, `Bazaar items`, `Tours`, `Restaurants`, `Freelance guides`), custom items, IQR-based fair price ranges, **"What to say"** Egyptian Arabic bargaining phrases, **"Why this price?"** confidence & anonymized sample summaries, and swipeable common-scam tips.
- **Places & Sellers:** Verified places directory with category filter, rating sort, trust labels (`Trusted`, `Mixed`, `Avoid`), and in-session scam reporting.
- **AI Agent & Photo Companion:** Conversational price assistant (`callAgent` / ModelArts Studio MaaS tool-calling) plus **Landmark Photo Story & Audio Companion** (upload a photo of a touristic spot like Al-Muizz Street or Pyramids of Giza for a fast story + audio playback).
- **Bilingual (EN / AR + RTL) & Offline Mode:** Full English/Arabic RTL switch and a low-internet offline mode.
- **SOS Emergency:** Compact floating `126` Tourism Police button on every screen.

## Repository Structure
- `index.html` — Self-contained mobile-first web prototype (zero external dependencies)
- `backend/db/schema.sql` — Huawei Cloud RDS (PostgreSQL) schema & indexes
- `backend/app/extractor.py` — ModelArts Studio (MaaS) Arabic dialect + English LLM extraction
- `backend/app/pricing.py` — IQR outlier removal & scam-risk classification
- `backend/app/main.py` — FastAPI service with DCS Redis TTL caching (`/price-check`, `/seller-rating`, `/places`, `/agent`, `/agent/photo-story`, `/emergency`)
- `backend/app/agent.py` — MaaS tool-calling agent & vision companion
- `backend/Dockerfile` & `buildspec.yml` — Containerization & CodeArts CI/CD pipeline
- `infra/provision.sh` — Huawei Cloud `hcloud` provisioning script (OBS, RDS, DCS Redis, APIG)
- `backend/tests/test_safetrip.py` & `backend/eval/evaluate_extraction.py` — `pytest` unit tests & labeled CSV accuracy evaluator

## Quick Start
### 1. Frontend Prototype
Open `index.html` directly in any browser (or visit the live deployment).

### 2. Backend & Tests
```bash
cd backend
pip install -r requirements.txt
pytest -q
```
Set `DATABASE_URL`, `REDIS_URL`, `MAAS_ENDPOINT`, `MAAS_API_KEY`, and `MAAS_MODEL` (or point `MAAS_ENDPOINT` to local Ollama) and run:
```bash
uvicorn app.main:app --reload
```
