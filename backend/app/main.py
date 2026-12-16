import base64
import hashlib
import hmac
import json
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from .db import CLIPS_DIR, UPLOAD_DIR, get_conn, init_db, is_postgres
from .services.asr import transcribe_with_deepgram
from .services.audio import probe_duration_sec, slice_audio_clip
from .services.extractor import (
    ask_meeting_with_proof,
    compare_meetings_for_contradictions,
    detect_reversals,
    extract_and_verify,
    infer_speaker_names,
    verify_ad_hoc_claim,
)

app = FastAPI(title="Proof-or-Silence V2 API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

JOBS: dict[str, dict] = {}


class SpeakerRenameBody(BaseModel):
    speaker_id: int
    speaker_name: str


class ReviewDecisionBody(BaseModel):
    action: str


class AskMeetingBody(BaseModel):
    question: str


class VerifyClaimBody(BaseModel):
    claim: str


class FromBlobBody(BaseModel):
    blob_url: str
    filename: str
    title: str = "Product Sync Meeting"
    meeting_date: str = "2026-12-16"


def _set_job(job_id: str, stage: str, progress: int, meeting_id: Optional[int] = None, error: str = "") -> None:
    JOBS[job_id] = {
        "job_id": job_id,
        "stage": stage,
        "progress": progress,
        "meeting_id": meeting_id,
        "error": error,
    }


def _fmt_ts(sec: float) -> str:
    t = max(0, int(sec))
    return f"{t // 60:02d}:{t % 60:02d}"


def _process_meeting_job(job_id: str, audio_source: Path | str, title: str, meeting_date: str, orig_filename: str) -> None:
    try:
        _set_job(job_id, "Probing audio file...", 10)
        is_remote = isinstance(audio_source, str) and (audio_source.startswith("http://") or audio_source.startswith("https://"))
        probed_duration = 0.0 if is_remote else probe_duration_sec(Path(audio_source))

        _set_job(job_id, "Transcribing & diarizing Hinglish audio (Deepgram Nova-3)...", 28)
        asr_result = transcribe_with_deepgram(audio_source)
        utterances = asr_result["utterances"]
        duration_sec = probed_duration or asr_result["duration_sec"]

        if not utterances:
            raise RuntimeError("No speech utterances detected in this audio file.")

        _set_job(job_id, "Auto-inferring speaker names from introductions...", 45)
        inferred_names = infer_speaker_names(utterances)
        for u in utterances:
            if u["speaker_id"] in inferred_names:
                u["speaker_name"] = inferred_names[u["speaker_id"]]

        _set_job(job_id, "Saving grounded transcript to SQLite...", 56)
        with get_conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO meetings (title, meeting_date, audio_filename, audio_path, duration_sec, status)
                VALUES (?, ?, ?, ?, ?, 'processing')
                """,
                (title, meeting_date, orig_filename, str(audio_source), duration_sec),
            )
            meeting_id = cur.lastrowid

            for u in utterances:
                ucur = conn.execute(
                    """
                    INSERT INTO utterances (
                        meeting_id, seq, utterance_key, speaker_id, speaker_name,
                        start_sec, end_sec, text, confidence
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        meeting_id,
                        u["seq"],
                        u["utterance_key"],
                        u["speaker_id"],
                        u["speaker_name"],
                        u["start_sec"],
                        u["end_sec"],
                        u["text"],
                        u["confidence"],
                    ),
                )
                u["id"] = ucur.lastrowid

        _set_job(job_id, "Extracting items, consolidating mentions & running Proof Gate...", 74, meeting_id=meeting_id)
        items = extract_and_verify(utterances, meeting_date)

        with get_conn() as conn:
            for item in items:
                conn.execute(
                    """
                    INSERT INTO extracted_items (
                        meeting_id, item_type, summary, owner, raw_deadline, resolved_date,
                        utterance_id, utterance_key, start_sec, end_sec, exact_quote, mentions_json,
                        asr_confidence, match_score, confidence_score, status, block_reason
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        meeting_id,
                        item["item_type"],
                        item["summary"],
                        item["owner"],
                        item["raw_deadline"],
                        item["resolved_date"],
                        item["utterance_id"],
                        item["utterance_key"],
                        item["start_sec"],
                        item["end_sec"],
                        item["exact_quote"],
                        json.dumps(item.get("mentions", []), ensure_ascii=False),
                        item["asr_confidence"],
                        item["match_score"],
                        item["confidence_score"],
                        item["status"],
                        item["block_reason"],
                    ),
                )

            _set_job(job_id, "Detecting chronological decision reversals...", 90, meeting_id=meeting_id)
            decision_rows = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM extracted_items
                    WHERE meeting_id = ? AND item_type = 'decision' AND status = 'verified'
                    ORDER BY start_sec ASC, id ASC
                    """,
                    (meeting_id,),
                ).fetchall()
            ]

        reversals = detect_reversals(decision_rows)

        with get_conn() as conn:
            supersedes_map: dict[int, list[int]] = {}
            for rev in reversals:
                sup_id = rev["superseded_id"]
                fin_id = rev["final_id"]
                conn.execute(
                    """
                    UPDATE extracted_items
                    SET status = 'superseded', superseded_by_id = ?, reversal_reason = ?
                    WHERE id = ?
                    """,
                    (fin_id, rev["reason"], sup_id),
                )
                supersedes_map.setdefault(fin_id, []).append(sup_id)

            for fin_id, sup_ids in supersedes_map.items():
                conn.execute(
                    "UPDATE extracted_items SET supersedes_ids_json = ? WHERE id = ?",
                    (json.dumps(sorted(set(sup_ids))), fin_id),
                )

            conn.execute("UPDATE meetings SET status = 'ready' WHERE id = ?", (meeting_id,))

        _set_job(job_id, "Complete", 100, meeting_id=meeting_id)
    except Exception as exc:
        _set_job(job_id, "Failed", 100, error=str(exc))


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "version": "2.0.0",
        "blob_upload": bool(os.getenv("BLOB_READ_WRITE_TOKEN", "").strip()),
        "storage": "postgres" if is_postgres() else "sqlite",
    }


@app.post("/api/blob/upload-token")
async def generate_blob_upload_token(request: Request):
    token = os.getenv("BLOB_READ_WRITE_TOKEN", "").strip()
    if not token:
        raise HTTPException(status_code=400, detail="BLOB_READ_WRITE_TOKEN is not configured")
    body = await request.json()
    ev_type = body.get("type")
    if ev_type != "blob.generate-client-token":
        return {"ok": True}
    payload_in = body.get("payload") or {}
    pathname = str(payload_in.get("pathname") or f"meetings/{uuid.uuid4().hex}.mp3")
    parts = token.split("_")
    store_id = parts[3] if len(parts) > 3 else ""
    if not store_id:
        raise HTTPException(status_code=500, detail="Invalid BLOB_READ_WRITE_TOKEN format")

    token_opts = {
        "pathname": pathname,
        "addRandomSuffix": True,
        "allowedContentTypes": [
            "audio/mpeg",
            "audio/mp3",
            "audio/wav",
            "audio/x-wav",
            "audio/mp4",
            "audio/ogg",
            "audio/webm",
            "application/octet-stream",
        ],
        "maximumSizeInBytes": 150 * 1024 * 1024,
        "validUntil": int((time.time() + 3600) * 1000),
    }
    payload_b64 = base64.b64encode(json.dumps(token_opts, separators=(",", ":")).encode()).decode()
    sig = hmac.new(token.encode(), payload_b64.encode(), hashlib.sha256).hexdigest()
    client_token = f"vercel_blob_client_{store_id}_{base64.b64encode(f'{sig}.{payload_b64}'.encode()).decode()}"
    return {"type": ev_type, "clientToken": client_token}


@app.post("/api/admin/seed-meeting")
async def admin_seed_meeting(request: Request):
    expected = os.getenv("ADMIN_SEED_KEY", "").strip()
    provided = (request.headers.get("x-admin-seed-key") or "").strip()
    if not expected or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=403, detail="Forbidden")

    data = await request.json()
    m = data["meeting"]
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id FROM meetings WHERE title = ? AND meeting_date = ? AND audio_filename = ? LIMIT 1",
            (m["title"], m["meeting_date"], m["audio_filename"]),
        ).fetchone()
        if existing:
            return {"ok": True, "skipped": True, "meeting_id": existing["id"]}

        mcur = conn.execute(
            """
            INSERT INTO meetings (title, meeting_date, audio_filename, audio_path, duration_sec, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (m["title"], m["meeting_date"], m["audio_filename"], m["audio_path"], m["duration_sec"], m.get("status", "ready")),
        )
        new_mid = mcur.lastrowid

        utt_id_map: dict[int, int] = {}
        for u in data.get("utterances", []):
            ucur = conn.execute(
                """
                INSERT INTO utterances (
                    meeting_id, seq, utterance_key, speaker_id, speaker_name,
                    start_sec, end_sec, text, confidence
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_mid,
                    u["seq"],
                    u["utterance_key"],
                    u["speaker_id"],
                    u["speaker_name"],
                    u["start_sec"],
                    u["end_sec"],
                    u["text"],
                    u["confidence"],
                ),
            )
            utt_id_map[int(u["id"])] = ucur.lastrowid

        item_id_map: dict[int, int] = {}
        items = data.get("extracted_items", [])
        for it in items:
            new_uid = utt_id_map.get(int(it["utterance_id"])) if it.get("utterance_id") else None
            icur = conn.execute(
                """
                INSERT INTO extracted_items (
                    meeting_id, item_type, summary, owner, raw_deadline, resolved_date,
                    utterance_id, utterance_key, start_sec, end_sec, exact_quote, mentions_json,
                    asr_confidence, match_score, confidence_score, status,
                    superseded_by_id, supersedes_ids_json, reversal_reason, block_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, '[]', ?, ?)
                """,
                (
                    new_mid,
                    it["item_type"],
                    it["summary"],
                    it.get("owner", ""),
                    it.get("raw_deadline", ""),
                    it.get("resolved_date", ""),
                    new_uid,
                    it.get("utterance_key", ""),
                    it.get("start_sec", 0.0),
                    it.get("end_sec", 0.0),
                    it.get("exact_quote", ""),
                    it.get("mentions_json", "[]"),
                    it.get("asr_confidence", 0.0),
                    it.get("match_score", 0.0),
                    it.get("confidence_score", 0),
                    it.get("status", "verified"),
                    it.get("reversal_reason", ""),
                    it.get("block_reason", ""),
                ),
            )
            item_id_map[int(it["id"])] = icur.lastrowid

        for it in items:
            new_iid = item_id_map[int(it["id"])]
            new_sup_by = item_id_map.get(int(it["superseded_by_id"])) if it.get("superseded_by_id") else None
            old_sup = json.loads(it.get("supersedes_ids_json") or "[]")
            new_sup = [item_id_map[int(x)] for x in old_sup if int(x) in item_id_map]
            if new_sup_by or new_sup:
                conn.execute(
                    "UPDATE extracted_items SET superseded_by_id = ?, supersedes_ids_json = ? WHERE id = ?",
                    (new_sup_by, json.dumps(new_sup), new_iid),
                )

        for q in data.get("qa_history", []):
            conn.execute(
                """
                INSERT INTO qa_history (meeting_id, question, answer, grounded, citations_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (new_mid, q["question"], q["answer"], q["grounded"], q.get("citations_json", "[]")),
            )

    return {"ok": True, "skipped": False, "meeting_id": new_mid}


@app.post("/api/admin/seed-cross-flags")
async def admin_seed_cross_flags(request: Request):
    expected = os.getenv("ADMIN_SEED_KEY", "").strip()
    provided = (request.headers.get("x-admin-seed-key") or "").strip()
    if not expected or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=403, detail="Forbidden")

    data = await request.json()
    inserted = 0
    with get_conn() as conn:
        for fl in data.get("flags", []):
            exists = conn.execute(
                "SELECT id FROM cross_meeting_flags WHERE meeting_id = ? AND previous_meeting_id = ? AND topic = ? LIMIT 1",
                (fl["meeting_id"], fl["previous_meeting_id"], fl["topic"]),
            ).fetchone()
            if not exists:
                conn.execute(
                    """
                    INSERT INTO cross_meeting_flags (
                        meeting_id, previous_meeting_id, topic, summary,
                        meeting1_evidence_json, meeting2_evidence_json
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fl["meeting_id"],
                        fl["previous_meeting_id"],
                        fl["topic"],
                        fl["summary"],
                        fl["meeting1_evidence_json"],
                        fl["meeting2_evidence_json"],
                    ),
                )
                inserted += 1
    return {"ok": True, "inserted": inserted}


@app.post("/api/meetings/from-blob")
def process_meeting_from_blob(body: FromBlobBody):
    blob_url = body.blob_url.strip()
    if not blob_url.startswith("https://"):
        raise HTTPException(status_code=400, detail="Invalid Vercel Blob URL")
    job_id = uuid.uuid4().hex
    _set_job(job_id, "Processing uploaded cloud audio...", 15)
    _process_meeting_job(
        job_id,
        blob_url,
        body.title.strip() or "Product Sync Meeting",
        body.meeting_date.strip(),
        body.filename or Path(blob_url).name,
    )
    job = JOBS.get(job_id, {})
    if job.get("error"):
        raise HTTPException(status_code=500, detail=job["error"])
    return job


@app.post("/api/meetings/upload")
def upload_meeting(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form("Product Sync Meeting"),
    meeting_date: str = Form("2026-12-16"),
):
    ext = Path(file.filename or "audio.mp3").suffix.lower() or ".mp3"
    if ext not in {".mp3", ".wav", ".m4a", ".ogg", ".webm"}:
        raise HTTPException(status_code=400, detail="Unsupported audio format. Upload MP3, WAV, M4A, OGG, or WEBM.")

    blob_token = os.getenv("BLOB_READ_WRITE_TOKEN", "").strip()
    saved_name = f"{uuid.uuid4().hex}{ext}"

    if blob_token:
        from vercel.blob.sync import put_blob

        raw_bytes = file.file.read()
        uploaded = put_blob(
            f"meetings/{saved_name}",
            raw_bytes,
            access="public",
            add_random_suffix=True,
            content_type=file.content_type or "audio/mpeg",
        )
        audio_target: Path | str = uploaded.url
    else:
        saved_path = UPLOAD_DIR / saved_name
        with open(saved_path, "wb") as out:
            shutil.copyfileobj(file.file, out)
        audio_target = saved_path

    job_id = uuid.uuid4().hex
    _set_job(job_id, "Queued upload...", 5)

    # On Vercel serverless, execute inline so BackgroundTasks are never frozen prematurely
    if os.getenv("VERCEL") or blob_token:
        _process_meeting_job(
            job_id,
            audio_target,
            title.strip() or "Product Sync Meeting",
            meeting_date.strip(),
            file.filename or saved_name,
        )
        job = JOBS.get(job_id, {})
        if job.get("error"):
            raise HTTPException(status_code=500, detail=job["error"])
        return job

    background_tasks.add_task(
        _process_meeting_job,
        job_id,
        audio_target,
        title.strip() or "Product Sync Meeting",
        meeting_date.strip(),
        file.filename or saved_name,
    )
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def get_job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.get("/api/meetings")
def list_meetings():
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT m.*,
                (SELECT COUNT(*) FROM extracted_items e WHERE e.meeting_id = m.id AND e.status IN ('verified','approved')) AS verified_count,
                (SELECT COUNT(*) FROM extracted_items e WHERE e.meeting_id = m.id AND e.status = 'blocked') AS blocked_count
            FROM meetings m
            ORDER BY m.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@app.get("/api/meetings/{meeting_id}")
def get_meeting_detail(meeting_id: int):
    with get_conn() as conn:
        meeting = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
        if not meeting:
            raise HTTPException(status_code=404, detail="Meeting not found")

        utterances = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM utterances WHERE meeting_id = ? ORDER BY seq ASC",
                (meeting_id,),
            ).fetchall()
        ]
        all_items = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM extracted_items WHERE meeting_id = ? ORDER BY start_sec ASC, id ASC",
                (meeting_id,),
            ).fetchall()
        ]
        cross_flags = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM cross_meeting_flags WHERE meeting_id = ? ORDER BY id ASC",
                (meeting_id,),
            ).fetchall()
        ]
        qa_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM qa_history WHERE meeting_id = ? ORDER BY id DESC",
                (meeting_id,),
            ).fetchall()
        ]

    items_by_id = {i["id"]: i for i in all_items}
    for item in all_items:
        sup_ids = json.loads(item.get("supersedes_ids_json") or "[]")
        item["superseded_decisions"] = [items_by_id[sid] for sid in sup_ids if sid in items_by_id]
        item["mentions"] = json.loads(item.get("mentions_json") or "[]")

    for f in cross_flags:
        f["meeting1_evidence"] = json.loads(f["meeting1_evidence_json"])
        f["meeting2_evidence"] = json.loads(f["meeting2_evidence_json"])

    for q in qa_rows:
        q["grounded"] = bool(q["grounded"])
        q["citations"] = json.loads(q["citations_json"] or "[]")

    speakers = {}
    for u in utterances:
        speakers[u["speaker_id"]] = u["speaker_name"]

    return {
        "meeting": dict(meeting),
        "speakers": [{"speaker_id": k, "speaker_name": v} for k, v in sorted(speakers.items())],
        "utterances": utterances,
        "decisions": [i for i in all_items if i["item_type"] == "decision" and i["status"] in {"verified", "approved"}],
        "action_items": [i for i in all_items if i["item_type"] == "action_item" and i["status"] in {"verified", "approved"}],
        "open_questions": [i for i in all_items if i["item_type"] == "open_question" and i["status"] in {"verified", "approved"}],
        "superseded_decisions": [i for i in all_items if i["status"] == "superseded"],
        "blocked_items": [i for i in all_items if i["status"] == "blocked"],
        "cross_meeting_flags": cross_flags,
        "qa_history": qa_rows,
    }


@app.post("/api/meetings/{meeting_id}/ask")
def ask_meeting(meeting_id: int, body: AskMeetingBody):
    with get_conn() as conn:
        meeting = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
        if not meeting:
            raise HTTPException(status_code=404, detail="Meeting not found")
        utterances = [
            dict(r)
            for r in conn.execute("SELECT * FROM utterances WHERE meeting_id = ? ORDER BY seq ASC", (meeting_id,)).fetchall()
        ]

    result = ask_meeting_with_proof(body.question, utterances, meeting["meeting_date"])
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO qa_history (meeting_id, question, answer, grounded, citations_json)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                meeting_id,
                body.question.strip(),
                result["answer"],
                1 if result["grounded"] else 0,
                json.dumps(result["citations"], ensure_ascii=False),
            ),
        )
        qa_id = cur.lastrowid

    return {
        "id": qa_id,
        "question": body.question.strip(),
        "answer": result["answer"],
        "grounded": result["grounded"],
        "citations": result["citations"],
    }


@app.post("/api/meetings/{meeting_id}/verify-claim")
def verify_claim_live(meeting_id: int, body: VerifyClaimBody):
    with get_conn() as conn:
        utterances = [
            dict(r)
            for r in conn.execute("SELECT * FROM utterances WHERE meeting_id = ? ORDER BY seq ASC", (meeting_id,)).fetchall()
        ]
    if not utterances:
        raise HTTPException(status_code=404, detail="Meeting transcript not found")
    return verify_ad_hoc_claim(body.claim, utterances)


@app.get("/api/meetings/{meeting_id}/export")
def export_verified_markdown(meeting_id: int):
    detail = get_meeting_detail(meeting_id)
    m = detail["meeting"]
    lines = [
        f"# {m['title']} — Verified Minutes (Proof-or-Silence)",
        f"- **Meeting Date Anchor:** `{m['meeting_date']}`",
        f"- **Duration:** `{_fmt_ts(m['duration_sec'])}`",
        f"- **Speakers:** {', '.join(s['speaker_name'] for s in detail['speakers'])}",
        "",
        "## Final Decisions",
    ]
    if not detail["decisions"]:
        lines.append("- None verified.")
    for d in detail["decisions"]:
        dt = f" (`{d['resolved_date']}`)" if d["resolved_date"] else ""
        lines.append(f"- **{d['summary']}**{dt} — `[{_fmt_ts(d['start_sec'])}]` *\"{d['exact_quote']}\"*")
        for sup in d.get("superseded_decisions", []):
            lines.append(f"  - *Overrides earlier decision at `[{_fmt_ts(sup['start_sec'])}]`: ~~{sup['summary']}~~*")

    lines.append("\n## Action Items")
    if not detail["action_items"]:
        lines.append("- None verified.")
    for a in detail["action_items"]:
        dt = f" | Due: `{a['resolved_date']}`" if a["resolved_date"] else ""
        mentions = ", ".join(f"`{_fmt_ts(x['start_sec'])}`" for x in a.get("mentions", [])) or f"`{_fmt_ts(a['start_sec'])}`"
        lines.append(f"- **{a['owner'] or 'Unassigned'}**: {a['summary']}{dt} — {mentions} *\"{a['exact_quote']}\"*")

    lines.append("\n## Open Questions")
    if not detail["open_questions"]:
        lines.append("- None.")
    for q in detail["open_questions"]:
        lines.append(f"- {q['summary']} — `[{_fmt_ts(q['start_sec'])}]` *\"{q['exact_quote']}\"*")

    md = "\n".join(lines) + "\n"
    safe_title = "".join(c if c.isalnum() or c in "-_" else "_" for c in m["title"]).strip("_") or "meeting"
    return PlainTextResponse(
        content=md,
        headers={"Content-Disposition": f'attachment; filename="{safe_title}_verified_minutes.md"'},
    )


@app.get("/api/meetings/{meeting_id}/audio")
def stream_meeting_audio(meeting_id: int):
    with get_conn() as conn:
        meeting = conn.execute("SELECT audio_path, audio_filename FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
        if not meeting:
            raise HTTPException(status_code=404, detail="Meeting not found")
    ap = str(meeting["audio_path"])
    if ap.startswith("http://") or ap.startswith("https://"):
        return RedirectResponse(url=ap, status_code=307)
    path = Path(ap)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio file missing on disk")
    return FileResponse(path, filename=meeting["audio_filename"])


@app.patch("/api/meetings/{meeting_id}/speakers")
def rename_speaker(meeting_id: int, body: SpeakerRenameBody):
    new_name = body.speaker_name.strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="Speaker name cannot be empty")
    with get_conn() as conn:
        old_row = conn.execute(
            "SELECT speaker_name FROM utterances WHERE meeting_id = ? AND speaker_id = ? LIMIT 1",
            (meeting_id, body.speaker_id),
        ).fetchone()
        old_name = old_row["speaker_name"] if old_row else f"Speaker {body.speaker_id}"
        conn.execute(
            "UPDATE utterances SET speaker_name = ? WHERE meeting_id = ? AND speaker_id = ?",
            (new_name, meeting_id, body.speaker_id),
        )
        conn.execute(
            "UPDATE extracted_items SET owner = ? WHERE meeting_id = ? AND owner = ?",
            (new_name, meeting_id, old_name),
        )
    return {"ok": True, "speaker_id": body.speaker_id, "speaker_name": new_name}


@app.patch("/api/items/{item_id}/review")
def review_blocked_item(item_id: int, body: ReviewDecisionBody):
    if body.action not in {"approve", "reject"}:
        raise HTTPException(status_code=400, detail="Action must be 'approve' or 'reject'")
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM extracted_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Item not found")
        if body.action == "approve":
            conn.execute("UPDATE extracted_items SET status = 'approved' WHERE id = ?", (item_id,))
        else:
            conn.execute("DELETE FROM extracted_items WHERE id = ?", (item_id,))
    return {"ok": True}


@app.get("/api/items/{item_id}/clip")
def get_item_evidence_clip(item_id: int):
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT e.start_sec, e.end_sec, m.audio_path
            FROM extracted_items e
            JOIN meetings m ON m.id = e.meeting_id
            WHERE e.id = ?
            """,
            (item_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Item not found")

    ap = str(row["audio_path"])
    if ap.startswith("http://") or ap.startswith("https://"):
        return RedirectResponse(url=ap, status_code=307)
    clip_path = CLIPS_DIR / f"clip_{item_id}.mp3"
    if not clip_path.exists():
        sliced = slice_audio_clip(Path(ap), clip_path, row["start_sec"], row["end_sec"])
        if not sliced:
            return FileResponse(Path(ap), media_type="audio/mpeg", filename=f"evidence_item_{item_id}.mp3")
    return FileResponse(clip_path, media_type="audio/mpeg", filename=f"evidence_item_{item_id}.mp3")


@app.post("/api/meetings/{meeting_id}/compare/{previous_meeting_id}")
def compare_two_meetings(meeting_id: int, previous_meeting_id: int):
    if meeting_id == previous_meeting_id:
        raise HTTPException(status_code=400, detail="Choose two different meetings to compare")

    with get_conn() as conn:
        m_cur = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
        m_prev = conn.execute("SELECT * FROM meetings WHERE id = ?", (previous_meeting_id,)).fetchone()
        if not m_cur or not m_prev:
            raise HTTPException(status_code=404, detail="Meeting not found")

        items_prev = [
            dict(r)
            for r in conn.execute("SELECT * FROM extracted_items WHERE meeting_id = ?", (previous_meeting_id,)).fetchall()
        ]
        items_cur = [
            dict(r)
            for r in conn.execute("SELECT * FROM extracted_items WHERE meeting_id = ?", (meeting_id,)).fetchall()
        ]

    flags = compare_meetings_for_contradictions(items_prev, items_cur)
    with get_conn() as conn:
        conn.execute(
            "DELETE FROM cross_meeting_flags WHERE meeting_id = ? AND previous_meeting_id = ?",
            (meeting_id, previous_meeting_id),
        )
        for f in flags:
            conn.execute(
                """
                INSERT INTO cross_meeting_flags (
                    meeting_id, previous_meeting_id, topic, summary,
                    meeting1_evidence_json, meeting2_evidence_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    meeting_id,
                    previous_meeting_id,
                    f["topic"],
                    f["summary"],
                    json.dumps(f["m1_evidence"]),
                    json.dumps(f["m2_evidence"]),
                ),
            )
    return {"ok": True, "contradictions_found": len(flags), "flags": flags}


@app.delete("/api/meetings/{meeting_id}")
def delete_meeting(meeting_id: int):
    with get_conn() as conn:
        row = conn.execute("SELECT audio_path FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Meeting not found")
        conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
    ap = str(row["audio_path"])
    if ap.startswith("http://") or ap.startswith("https://"):
        if os.getenv("BLOB_READ_WRITE_TOKEN"):
            try:
                from vercel.blob.sync import delete_blob

                delete_blob(ap)
            except Exception:
                pass
    else:
        audio_path = Path(ap)
        if audio_path.exists():
            audio_path.unlink(missing_ok=True)
    return {"ok": True}


FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if not os.getenv("VERCEL") and (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found")
    if not os.getenv("VERCEL"):
        index_file = FRONTEND_DIST / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
    return {"status": "Proof-or-Silence V2 API running"}
