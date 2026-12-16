# Proof-or-Silence V2

> **A meeting brain that cannot lie.** Zero-hallucination, citation-grounded Hinglish & English audio intelligence for teams—built with deterministic proof gating, semantic consolidation, and verified Q&A.

---

## What's New in V2

| Upgrade | What It Does | Why It's Needed |
| --- | --- | --- |
| **Ask the Meeting (Grounded Q&A)** | Natural-language English/Hinglish Q&A that verifies every factual claim against transcript utterances (`rapidfuzz >= 80%`) and explicitly says *"Not enough proof in this meeting"* when unmentioned. | Eliminates LLM fabrication during executive/jury Q&A while remaining conversational. |
| **Semantic Consolidation** | Merges repeated action items and decisions across 40+ minute calls while preserving every corroborating timestamp (`mentions_json`). | Long meetings naturally repeat commitments; prevents noisy duplicate cards. |
| **Automatic Speaker Name Inference** | Automatically resolves generic diarized labels (`Speaker 0`, `Speaker 1`) to real names (`Riya`, `Arjun`, `Kabir`) from explicit self-introductions in the transcript. | Eliminates manual relabeling before sharing notes. |
| **Live Proof Gate Stress-Tester** | Interactive tester inside the **Proof Gate** tab (`POST /api/meetings/{id}/verify-claim`) to test real vs. fake/hallucinated claims against SQLite utterances. | Proves the deterministic anti-hallucination gate works live on arbitrary inputs. |
| **Export Verified Minutes & Owner Digest** | One-click Markdown export (`GET /api/meetings/{id}/export`) with timestamped quotes + per-owner grouped task clipboard digest. | Makes verified action items immediately shareable in Slack, Notion, or docs. |
| **Hinglish Evening / Same-Day Date Fix** | Properly resolves `"शाम तक"`, `"shaam tak"`, `"aaj"`, `"tonight"`, `"subah"` to the meeting date while keeping `"कल शाम तक"` at `+1 day`. | Fixes Hindi/Hinglish same-day deadlines that previously failed relative-date parsing. |

---

## Architecture

```mermaid
flowchart LR
    A["Audio Upload (MP3 / WAV)"] --> B["ffmpeg Normalize + Chunk (15 min / 60s overlap)"]
    B --> C["Deepgram Nova-3 (language=multi, diarize=true)"]
    C --> D["Auto Speaker Name Inference"]
    C --> E["LLM Extractor (Gemini 2.5 Flash / Groq Fallback)"]
    E --> F["Deterministic Proof Gate (rapidfuzz >= 80%)"]
    F --> G["Semantic Consolidation + Reversal Detection + Date Anchor"]
    G --> H["SQLite (utterances, extracted_items, cross_meeting_flags, qa_history)"]
    H --> I["React UI (:5174) — Decisions, Actions, Ask Meeting, Proof Gate, Export"]
```

---

## Running V2 Locally (Isolated Ports)

V2 runs on dedicated ports (**Backend `:8001`**, **Frontend `:5174`**) so it can run side-by-side with V1 (`:8000` / `:5173`).

### 1. Backend (`http://127.0.0.1:8001`)
```powershell
cd C:\Users\srira\OneDrive\Desktop\h4h_v2\backend
.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8001 --reload
```

### 2. Frontend (`http://localhost:5174`)
```powershell
cd C:\Users\srira\OneDrive\Desktop\h4h_v2\frontend
npm run dev -- --port 5174
```

### 3. Unit Tests
```powershell
cd C:\Users\srira\OneDrive\Desktop\h4h_v2\backend
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## Honest Limitations
- Same-speaker self-introduction inference relies on explicit spoken introductions in the transcript; overlapping speakers without introductions still remain `Speaker N` (manually editable via the Transcript drawer).
- Free-tier Deepgram & LLM API rate limits apply during heavy concurrent long-audio uploads.
