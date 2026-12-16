"""
Migrate existing local SQLite meetings & MP3s into Neon Postgres + Vercel Blob.
Usage:
  1. Set DATABASE_URL (Neon) and BLOB_READ_WRITE_TOKEN (Vercel Blob) in backend/.env or environment.
  2. Run: .venv\\Scripts\\python.exe migrate_local_to_cloud.py
"""
import json
import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
from vercel.blob.sync import put_blob

load_dotenv(Path(__file__).resolve().parent / ".env")

from app.db import BASE_DIR, get_postgres_url, init_db  # noqa: E402


def main() -> None:
    pg_url = get_postgres_url()
    blob_token = os.getenv("BLOB_READ_WRITE_TOKEN", "").strip()
    if not pg_url:
        raise RuntimeError("Missing DATABASE_URL / POSTGRES_URL for Postgres target.")
    if not blob_token:
        raise RuntimeError("Missing BLOB_READ_WRITE_TOKEN for Vercel Blob target.")

    sqlite_path = BASE_DIR / "proof_or_silence_v2.db"
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Local SQLite DB not found: {sqlite_path}")

    init_db()

    import psycopg
    from psycopg.rows import dict_row

    sconn = sqlite3.connect(sqlite_path)
    sconn.row_factory = sqlite3.Row

    with psycopg.connect(pg_url, row_factory=dict_row) as pconn:
        with pconn.cursor() as cur:
            existing_titles = {
                (r["title"], r["meeting_date"])
                for r in cur.execute("SELECT title, meeting_date FROM meetings").fetchall()
            }

            meeting_id_map: dict[int, int] = {}
            meetings = sconn.execute("SELECT * FROM meetings WHERE status = 'ready' ORDER BY id ASC").fetchall()

            for m in meetings:
                old_mid = m["id"]
                if (m["title"], m["meeting_date"]) in existing_titles:
                    row = cur.execute(
                        "SELECT id FROM meetings WHERE title = %s AND meeting_date = %s LIMIT 1",
                        (m["title"], m["meeting_date"]),
                    ).fetchone()
                    if row:
                        meeting_id_map[old_mid] = row["id"]
                    print(f"[SKIP exists] {m['title']}")
                    continue

                # Upload MP3 to Vercel Blob if local file exists
                audio_url = m["audio_path"]
                local_audio = Path(m["audio_path"])
                if not (str(audio_url).startswith("http")) and local_audio.exists():
                    print(f"Uploading {m['audio_filename']} to Vercel Blob...")
                    res = put_blob(
                        f"meetings/{m['audio_filename']}",
                        local_audio.read_bytes(),
                        access="public",
                        add_random_suffix=True,
                        content_type="audio/mpeg",
                    )
                    audio_url = res.url

                new_mid = cur.execute(
                    """
                    INSERT INTO meetings (title, meeting_date, audio_filename, audio_path, duration_sec, status)
                    VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
                    """,
                    (m["title"], m["meeting_date"], m["audio_filename"], str(audio_url), m["duration_sec"], m["status"]),
                ).fetchone()["id"]
                meeting_id_map[old_mid] = new_mid

                # Utterances
                utt_id_map: dict[int, int] = {}
                utts = sconn.execute("SELECT * FROM utterances WHERE meeting_id = ? ORDER BY seq ASC", (old_mid,)).fetchall()
                for u in utts:
                    new_uid = cur.execute(
                        """
                        INSERT INTO utterances (
                            meeting_id, seq, utterance_key, speaker_id, speaker_name,
                            start_sec, end_sec, text, confidence
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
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
                    ).fetchone()["id"]
                    utt_id_map[u["id"]] = new_uid

                # Extracted items
                item_id_map: dict[int, int] = {}
                items = sconn.execute("SELECT * FROM extracted_items WHERE meeting_id = ? ORDER BY id ASC", (old_mid,)).fetchall()
                for it in items:
                    new_uid = utt_id_map.get(it["utterance_id"]) if it["utterance_id"] else None
                    new_iid = cur.execute(
                        """
                        INSERT INTO extracted_items (
                            meeting_id, item_type, summary, owner, raw_deadline, resolved_date,
                            utterance_id, utterance_key, start_sec, end_sec, exact_quote, mentions_json,
                            asr_confidence, match_score, confidence_score, status,
                            superseded_by_id, supersedes_ids_json, reversal_reason, block_reason
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, '[]', %s, %s)
                        RETURNING id
                        """,
                        (
                            new_mid,
                            it["item_type"],
                            it["summary"],
                            it["owner"],
                            it["raw_deadline"],
                            it["resolved_date"],
                            new_uid,
                            it["utterance_key"],
                            it["start_sec"],
                            it["end_sec"],
                            it["exact_quote"],
                            it["mentions_json"],
                            it["asr_confidence"],
                            it["match_score"],
                            it["confidence_score"],
                            it["status"],
                            it["reversal_reason"],
                            it["block_reason"],
                        ),
                    ).fetchone()["id"]
                    item_id_map[it["id"]] = new_iid

                # Remap reversal pointers
                for it in items:
                    new_iid = item_id_map[it["id"]]
                    new_sup_by = item_id_map.get(it["superseded_by_id"]) if it["superseded_by_id"] else None
                    old_sup_list = json.loads(it["supersedes_ids_json"] or "[]")
                    new_sup_list = [item_id_map[x] for x in old_sup_list if x in item_id_map]
                    if new_sup_by or new_sup_list:
                        cur.execute(
                            "UPDATE extracted_items SET superseded_by_id = %s, supersedes_ids_json = %s WHERE id = %s",
                            (new_sup_by, json.dumps(new_sup_list), new_iid),
                        )

                # Q&A history
                qas = sconn.execute("SELECT * FROM qa_history WHERE meeting_id = ? ORDER BY id ASC", (old_mid,)).fetchall()
                for q in qas:
                    cur.execute(
                        """
                        INSERT INTO qa_history (meeting_id, question, answer, grounded, citations_json)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (new_mid, q["question"], q["answer"], q["grounded"], q["citations_json"]),
                    )

                print(f"[MIGRATED] ID {old_mid} -> {new_mid}: {m['title']}")

            # Cross-meeting flags
            flags = sconn.execute("SELECT * FROM cross_meeting_flags ORDER BY id ASC").fetchall()
            for fl in flags:
                nm1 = meeting_id_map.get(fl["meeting_id"])
                nm2 = meeting_id_map.get(fl["previous_meeting_id"])
                if nm1 and nm2:
                    exists = cur.execute(
                        "SELECT id FROM cross_meeting_flags WHERE meeting_id = %s AND previous_meeting_id = %s AND topic = %s",
                        (nm1, nm2, fl["topic"]),
                    ).fetchone()
                    if not exists:
                        cur.execute(
                            """
                            INSERT INTO cross_meeting_flags (
                                meeting_id, previous_meeting_id, topic, summary,
                                meeting1_evidence_json, meeting2_evidence_json
                            ) VALUES (%s, %s, %s, %s, %s, %s)
                            """,
                            (nm1, nm2, fl["topic"], fl["summary"], fl["meeting1_evidence_json"], fl["meeting2_evidence_json"]),
                        )

        pconn.commit()
    print("Cloud migration complete!")


if __name__ == "__main__":
    main()
