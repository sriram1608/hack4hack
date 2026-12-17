# Proof-or-Silence V2

> **A meeting brain that cannot lie.** Zero-hallucination, citation-grounded Hinglish & English audio intelligence for teams—built with deterministic proof gating, semantic consolidation, and verified Q&A.

---

## What's New in V2

| Upgrade | What It Does | Why It's Needed |
| --- | --- | --- |
| **Ask the Meeting (Grounded Q&A)** | Natural-language English/Hinglish Q&A that verifies every factual claim against transcript utterances (`rapidfuzz >= 80%`) and explicitly says *"Not discussed in this meeting"* when unmentioned. | Eliminates LLM fabrication during executive/jury Q&A while remaining conversational. |
| **Semantic Consolidation** | Merges repeated action items and decisions across 40+ minute calls while preserving every corroborating timestamp (`mentions_json`). | Long meetings naturally repeat commitments; prevents noisy duplicate cards. |
| **Automatic Speaker Name Inference** | Automatically resolves generic diarized labels (`Speaker 0`, `Speaker 1`) to real names (`Riya`, `Arjun`, `Kabir`) from explicit self-introductions in the transcript. | Eliminates manual relabeling before sharing notes. |
| **Live Proof Gate Stress-Tester** | Interactive tester inside the **Proof Gate** tab (`POST /api/meetings/{id}/verify-claim`) to test real vs. fake/hallucinated claims against stored utterances. | Proves the deterministic anti-hallucination gate works live on arbitrary inputs. |
| **Export Verified Minutes & Owner Digest** | One-click plain-text `.txt` MoM export (`GET /api/meetings/{id}/export`) with timestamped quotes + per-owner grouped task clipboard digest. | Makes verified action items immediately shareable in Notepad, Slack, Notion, or docs. |
| **Hinglish Evening / Same-Day Date Fix** | Properly resolves `"शाम तक"`, `"shaam tak"`, `"aaj"`, `"tonight"`, `"subah"` to the meeting date while keeping `"कल शाम तक"` at `+1 day`. | Fixes Hindi/Hinglish same-day deadlines that previously failed relative-date parsing. |

---

## Architecture

```mermaid
flowchart LR
    A["Audio Upload (MP3 / WAV)"] --> B["Direct Cloud Upload (Vercel Blob) or Local Disk"]
    B --> C["Deepgram Nova-3 (language=multi, diarize=true)"]
    C --> D["Auto Speaker Name Inference"]
    C --> E["LLM Extractor (Gemini 2.5 Flash / Groq Fallback)"]
    E --> F["Deterministic Proof Gate (rapidfuzz >= 82%)"]
    F --> G["Semantic Consolidation + Reversal Detection + Date Anchor"]
    G --> H["Neon Postgres (Vercel) / SQLite (Local)"]
    H --> I["React UI — Decisions, Actions, Ask Meeting, Proof Gate, Export"]
```

---

## Deploying to Vercel (GitHub Import)

1. Go to **Vercel Dashboard -> Add New Project -> Import `sriram1608/hack4hack`**.
2. Leave **Root Directory** at `./` (root `vercel.json`, `api/index.py`, and `requirements.txt` wire the Vite frontend + FastAPI backend automatically).
3. In the project's **Storage** tab:
   - Create/Connect a **Vercel Blob** store (`public` access) -> automatically sets `BLOB_READ_WRITE_TOKEN` for large 30-min MP3 uploads & CDN audio playback.
   - Create/Connect **Neon Postgres** (via Vercel Marketplace) -> automatically sets `DATABASE_URL` / `POSTGRES_URL` for persistent storage.
4. In **Settings -> Environment Variables**, add:
   - `DEEPGRAM_API_KEY`
   - `GEMINI_API_KEY`
   - `GROQ_API_KEY`
5. Click **Deploy** (and optionally disable **Vercel Authentication / Deployment Protection** under *Settings -> Deployment Protection* so external judges can open the URL without logging into Vercel).
6. *(Optional)* To copy your pre-loaded local meetings & MP3s into Neon + Blob, copy `DATABASE_URL` & `BLOB_READ_WRITE_TOKEN` into `backend/.env` and run:
   ```powershell
   cd backend
   .venv\Scripts\python.exe migrate_local_to_cloud.py
   ```

---

## Running V2 Locally

### 1. Backend (`http://127.0.0.1:8001`)
```powershell
cd backend
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8001 --reload
```

### 2. Frontend (`http://localhost:5174`)
```powershell
cd frontend
npm run dev -- --port 5174
```

### 3. Unit Tests
```powershell
cd backend
.venv\Scripts\python.exe -m unittest discover -s tests -v
```
