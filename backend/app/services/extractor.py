import json
import os
import re
import time
from typing import Any
from rapidfuzz import fuzz
from google import genai
from google.genai import types
from groq import Groq
from .dates import resolve_relative_date


def _clean_json_text(raw: str) -> str:
    """Strip markdown fences if present and extract valid JSON object text."""
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    text = text.strip()
    if not text.startswith("{"):
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            text = m.group(0)
    return text.strip()


def call_llm_json(prompt: str, system_instruction: str) -> dict[str, Any]:
    """Call Gemini 2.5 Flash for structured JSON, falling back to Groq on rate/API errors."""
    gem_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    last_err = None
    if gem_key:
        for attempt in range(3):
            try:
                client = genai.Client(api_key=gem_key)
                resp = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=0.0,
                        response_mime_type="application/json",
                    ),
                )
                return json.loads(_clean_json_text(resp.text))
            except Exception as exc:
                last_err = exc
                time.sleep(2.0 * (attempt + 1))

    if groq_key:
        gclient = Groq(api_key=groq_key)
        sys_json = system_instruction + "\nRespond with ONLY a single valid JSON object. No markdown, no explanation."
        for gmodel in ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b"):
            try:
                resp = gclient.chat.completions.create(
                    model=gmodel,
                    messages=[
                        {"role": "system", "content": sys_json},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.0,
                    max_tokens=4500,
                )
                return json.loads(_clean_json_text(resp.choices[0].message.content))
            except Exception as exc:
                last_err = exc
                time.sleep(4.0 if "429" in str(exc) or "rate" in str(exc).lower() else 1.5)

    raise RuntimeError(f"All LLM backends failed: {last_err}")


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def infer_speaker_names(utterances: list[dict]) -> dict[int, str]:
    """
    V2 Upgrade: Infer real speaker names from explicit self-introductions in the transcript
    (e.g. 'Main Riya bol rahi hoon', 'Main Arjun hoon'). Only maps speakers when confident.
    """
    if not utterances:
        return {}

    sample_turns = utterances[:35]
    speaker_ids = sorted({int(u["speaker_id"]) for u in utterances})
    transcript_snippet = "\n".join(
        f"[speaker_id={u['speaker_id']} | {u['utterance_key']}]: {u['text']}"
        for u in sample_turns
    )

    system_prompt = (
        "Identify real names for speaker_ids ONLY when a speaker explicitly introduces themselves "
        "(e.g., 'Main Riya bol rahi hoon', 'मैं रिया बोल रही हूं', 'I am Arjun', 'Main Kabir hoon'). "
        "Always write names in standard English Latin script (e.g. 'Riya', 'Arjun', NOT Devanagari). "
        "If multiple distinct people introduce themselves under the SAME speaker_id (merged diarization), "
        "omit that speaker_id. Never guess from being addressed."
    )
    user_prompt = (
        f"Speaker IDs present: {speaker_ids}\n"
        'Return JSON: {"names": {"0": "Riya", "1": "Arjun"}} (omit any speaker_id you are not sure about).\n\n'
        f"OPENING TURNS:\n{transcript_snippet}"
    )

    try:
        res = call_llm_json(user_prompt, system_prompt)
        mapping = {}
        for k, v in (res.get("names") or {}).items():
            sid = int(k)
            clean_name = re.sub(r"[^A-Za-z0-9 _.-]", "", str(v)).strip()
            if clean_name and len(clean_name) <= 24 and not clean_name.lower().startswith("speaker"):
                mapping[sid] = clean_name
        return mapping
    except Exception:
        return {}


def extract_and_verify(utterances: list[dict], meeting_date: str) -> list[dict]:
    """
    Extract decisions, action items, and open questions across overlapping transcript windows,
    run the deterministic rapidfuzz Proof Gate, resolve relative dates, and consolidate
    repeated mentions across long 30+ min meetings.
    """
    if not utterances:
        return []

    utt_by_key = {u["utterance_key"]: u for u in utterances}
    utt_by_seq = {u["seq"]: u for u in utterances}

    system_prompt = (
        "You are Proof-or-Silence, a zero-hallucination Hinglish/Hindi/English meeting analyzer. "
        "You ONLY extract items explicitly stated in the provided utterances. "
        "CRITICAL RULES:\n"
        "1. Every item MUST cite exact 'utterance_key' (e.g. U0004) and 'exact_quote'.\n"
        "2. 'exact_quote' MUST be copied VERBATIM from that utterance in the exact script used "
        "(keep Devanagari or Roman Hinglish characters untouched—NEVER translate inside exact_quote).\n"
        "3. Separate item_type into:\n"
        "   - 'decision': a concrete agreement, approval, cancellation, or change of plan.\n"
        "   - 'action_item': a task assigned to an owner (with optional raw_deadline phrase).\n"
        "   - 'open_question': an unresolved question, blocker, or tentative proposal without agreement.\n"
        "4. Extract raw_deadline verbatim if mentioned in EITHER an action_item OR a decision "
        "(e.g. 'kal', 'कल', 'Friday', 'next Friday', 'end of month'), else ''.\n"
        "5. Write 'summary' and 'owner' in clean Romanized English (e.g. 'Arjun', 'Kabir', 'Riya'), "
        "while keeping 'exact_quote' strictly verbatim.\n"
        "6. If nothing concrete is present, return empty arrays. Never invent items."
    )

    window_size = 45
    overlap = 8
    step = max(1, window_size - overlap)
    raw_candidates: list[dict] = []

    for start_idx in range(0, len(utterances), step):
        chunk = utterances[start_idx : start_idx + window_size]
        transcript_block = "\n".join(
            f"[{u['utterance_key']} | {u['start_sec']:.2f}s-{u['end_sec']:.2f}s | {u['speaker_name']}]: {u['text']}"
            for u in chunk
        )
        user_prompt = (
            f"Meeting Date: {meeting_date}\n\n"
            "Return JSON with exactly this shape:\n"
            "{\n"
            '  "items": [\n'
            "    {\n"
            '      "item_type": "decision" | "action_item" | "open_question",\n'
            '      "summary": "Clear concise English summary",\n'
            '      "owner": "Person/speaker name if applicable else empty string",\n'
            '      "raw_deadline": "Exact deadline phrase from speech if any else empty string",\n'
            '      "utterance_key": "U0001",\n'
            '      "exact_quote": "Verbatim substring from that utterance"\n'
            "    }\n"
            "  ]\n"
            "}\n\n"
            f"TRANSCRIPT WINDOW:\n{transcript_block}"
        )
        parsed = call_llm_json(user_prompt, system_prompt)
        for item in parsed.get("items", []):
            raw_candidates.append(item)
        if start_idx + window_size >= len(utterances):
            break

    verified_list: list[dict] = []
    blocked_list: list[dict] = []
    seen_window: list[dict] = []

    for cand in raw_candidates:
        item_type = (cand.get("item_type") or "").strip().lower()
        if item_type not in {"decision", "action_item", "open_question"}:
            continue

        summary = (cand.get("summary") or "").strip()
        if not summary:
            continue

        u_key = (cand.get("utterance_key") or "").strip()
        quote = (cand.get("exact_quote") or "").strip()
        owner = (cand.get("owner") or "").strip()
        raw_deadline = (cand.get("raw_deadline") or "").strip()

        utt = utt_by_key.get(u_key)
        if not utt or not quote:
            blocked_list.append(
                {
                    "item_type": item_type,
                    "summary": summary,
                    "owner": owner,
                    "raw_deadline": raw_deadline,
                    "resolved_date": resolve_relative_date(raw_deadline, meeting_date) if raw_deadline else "",
                    "utterance_id": None,
                    "utterance_key": u_key,
                    "start_sec": 0.0,
                    "end_sec": 0.0,
                    "exact_quote": quote,
                    "mentions": [],
                    "asr_confidence": 0.0,
                    "match_score": 0.0,
                    "confidence_score": 0,
                    "status": "blocked",
                    "block_reason": "Missing valid utterance ID or verbatim quote",
                }
            )
            continue

        candidates_text = [utt["text"]]
        seq = utt["seq"]
        if (seq - 1) in utt_by_seq:
            candidates_text.append(f"{utt_by_seq[seq - 1]['text']} {utt['text']}")
        if (seq + 1) in utt_by_seq:
            candidates_text.append(f"{utt['text']} {utt_by_seq[seq + 1]['text']}")

        norm_quote = _norm(quote)
        best_match = max(fuzz.partial_ratio(norm_quote, _norm(t)) for t in candidates_text)
        asr_conf = float(utt.get("confidence", 0.85))
        composite_conf = int(round((0.40 * asr_conf + 0.60 * (best_match / 100.0)) * 100))

        # Exact overlap-window deduplication
        is_overlap_dup = False
        for prev in seen_window:
            if (
                prev["item_type"] == item_type
                and (prev["utterance_key"] == u_key or abs(prev["start_sec"] - utt["start_sec"]) <= 6.0)
                and fuzz.ratio(_norm(prev["summary"]), _norm(summary)) >= 82
            ):
                is_overlap_dup = True
                break
        if is_overlap_dup:
            continue

        resolved_date = resolve_relative_date(raw_deadline, meeting_date) if raw_deadline else ""
        if not owner and item_type in {"action_item", "open_question"}:
            owner = utt.get("speaker_name", "")

        status = "verified"
        block_reason = ""
        if best_match < 82.0:
            status = "blocked"
            block_reason = f"Proof Gate failed: quote match {best_match:.0f}% (< 82%)"
        elif composite_conf < 70:
            status = "blocked"
            block_reason = f"Low confidence ({composite_conf}%) routed to human review"

        mention_obj = {
            "utterance_key": u_key,
            "start_sec": utt["start_sec"],
            "end_sec": utt["end_sec"],
            "exact_quote": quote,
            "speaker_name": utt.get("speaker_name", ""),
        }

        record = {
            "item_type": item_type,
            "summary": summary,
            "owner": owner,
            "raw_deadline": raw_deadline,
            "resolved_date": resolved_date,
            "utterance_id": utt.get("id"),
            "utterance_key": u_key,
            "start_sec": utt["start_sec"],
            "end_sec": utt["end_sec"],
            "exact_quote": quote,
            "mentions": [mention_obj],
            "asr_confidence": round(asr_conf, 3),
            "match_score": round(best_match, 1),
            "confidence_score": composite_conf,
            "status": status,
            "block_reason": block_reason,
        }
        seen_window.append(record)
        if status == "verified":
            verified_list.append(record)
        else:
            blocked_list.append(record)

    # V2 Semantic Consolidation: merge repeated mentions across 40+ min calls while preserving all timestamps
    consolidated = _consolidate_repeated_items(verified_list)
    return consolidated + blocked_list


def _consolidate_repeated_items(items: list[dict]) -> list[dict]:
    """Merge semantically repeated items across long meetings while keeping every mention timestamp."""
    merged: list[dict] = []
    for item in items:
        matched_parent = None
        for parent in merged:
            if parent["item_type"] != item["item_type"]:
                continue
            if parent["resolved_date"] != item["resolved_date"]:
                continue
            sim_threshold = 84 if item["item_type"] == "decision" else 74
            if fuzz.token_set_ratio(_norm(parent["summary"]), _norm(item["summary"])) >= sim_threshold:
                matched_parent = parent
                break

        if matched_parent:
            existing_keys = {m["utterance_key"] for m in matched_parent["mentions"]}
            for m in item["mentions"]:
                if m["utterance_key"] not in existing_keys:
                    matched_parent["mentions"].append(m)
                    existing_keys.add(m["utterance_key"])
            if not matched_parent["owner"] and item["owner"]:
                matched_parent["owner"] = item["owner"]
        else:
            merged.append(item)

    return merged


def detect_reversals(decision_rows: list[dict]) -> list[dict]:
    """Detect when a later decision overrides/cancels an earlier decision and link chains."""
    if len(decision_rows) < 2:
        return []

    ordered = sorted(decision_rows, key=lambda d: (d["start_sec"], d["id"]))
    decisions_payload = [
        {
            "id": d["id"],
            "start_sec": d["start_sec"],
            "summary": d["summary"],
            "exact_quote": d["exact_quote"],
        }
        for d in ordered
    ]

    system_prompt = (
        "You detect decision reversals in a chronological meeting timeline. "
        "A reversal ONLY occurs when a LATER decision (strictly higher start_sec) explicitly cancels, "
        "changes, or overrides an EARLIER decision on the SAME topic (e.g. Wednesday launch cancelled and shifted to Friday). "
        "Do NOT link unrelated topics."
    )
    user_prompt = (
        "Analyze these chronological decisions and return JSON:\n"
        '{"reversals": [{"superseded_id": 1, "final_id": 2, "reason": "short explanation"}]}\n\n'
        f"DECISIONS:\n{json.dumps(decisions_payload, ensure_ascii=False, indent=2)}"
    )

    result = call_llm_json(user_prompt, system_prompt)
    by_id = {d["id"]: d for d in ordered}

    direct_edges: dict[int, tuple[int, str]] = {}
    for rev in result.get("reversals", []):
        sup_id = rev.get("superseded_id")
        fin_id = rev.get("final_id")
        reason = (rev.get("reason") or "Overridden by later decision").strip()
        if sup_id in by_id and fin_id in by_id and sup_id != fin_id:
            if by_id[sup_id]["start_sec"] < by_id[fin_id]["start_sec"]:
                direct_edges[sup_id] = (fin_id, reason)

    updates = []
    for sup_id, (target_id, reason) in direct_edges.items():
        cur = target_id
        visited = {sup_id}
        final_reason = reason
        while cur in direct_edges and cur not in visited:
            visited.add(cur)
            next_id, next_reason = direct_edges[cur]
            cur = next_id
            final_reason = next_reason
        updates.append({"superseded_id": sup_id, "final_id": cur, "reason": final_reason})

    return updates


def compare_meetings_for_contradictions(m1_items: list[dict], m2_items: list[dict]) -> list[dict]:
    """Compare verified decisions & action items from two meetings to detect contradictions."""
    if not m1_items or not m2_items:
        return []

    def slim(rows: list[dict]) -> list[dict]:
        return [
            {
                "id": r["id"],
                "item_type": r["item_type"],
                "summary": r["summary"],
                "owner": r["owner"],
                "resolved_date": r["resolved_date"],
                "utterance_key": r["utterance_key"],
                "start_sec": r["start_sec"],
                "exact_quote": r["exact_quote"],
            }
            for r in rows
            if r["status"] in {"verified", "approved"} and r["item_type"] in {"decision", "action_item"}
        ]

    s1 = slim(m1_items)
    s2 = slim(m2_items)
    if not s1 or not s2:
        return []

    system_prompt = (
        "Compare Meeting 1 and Meeting 2 verified decisions and action items. "
        "Flag ONLY genuine contradictions (e.g. task owner changed, deadline changed, or decision reversed). "
        "Ignore unrelated items."
    )
    user_prompt = (
        "Return JSON:\n"
        '{"contradictions": [{"topic": "...", "summary": "...", "m1_item_id": 1, "m2_item_id": 5}]}\n\n'
        f"MEETING 1 ITEMS:\n{json.dumps(s1, ensure_ascii=False)}\n\n"
        f"MEETING 2 ITEMS:\n{json.dumps(s2, ensure_ascii=False)}"
    )

    res = call_llm_json(user_prompt, system_prompt)
    m1_by_id = {r["id"]: r for r in s1}
    m2_by_id = {r["id"]: r for r in s2}

    flags = []
    for c in res.get("contradictions", []):
        r1 = m1_by_id.get(c.get("m1_item_id"))
        r2 = m2_by_id.get(c.get("m2_item_id"))
        if r1 and r2:
            flags.append(
                {
                    "topic": (c.get("topic") or "Cross-meeting change").strip(),
                    "summary": (c.get("summary") or "").strip(),
                    "m1_evidence": r1,
                    "m2_evidence": r2,
                }
            )
    return flags


def ask_meeting_with_proof(question: str, utterances: list[dict], meeting_date: str) -> dict:
    """
    V2 Upgrade: Grounded Meeting Q&A ("Ask the Meeting").
    Retrieves matching transcript segments, asks LLM to cite verbatim utterances,
    and runs the rapidfuzz Proof Gate. If ungrounded or not discussed, refuses cleanly.
    """
    q = (question or "").strip()
    if not q or not utterances:
        return {
            "grounded": False,
            "answer": "Not discussed in this meeting (no transcript evidence found).",
            "citations": [],
        }

    utt_by_key = {u["utterance_key"]: u for u in utterances}
    q_stopwords = {
        "what", "when", "where", "why", "who", "how", "which", "did", "do", "does",
        "we", "they", "the", "a", "an", "is", "are", "was", "were", "for", "to",
        "in", "of", "on", "and", "or", "with", "about", "that", "this", "it",
    }
    q_keywords = [w for w in re.findall(r"[a-zA-Z0-9]+", q.lower()) if w not in q_stopwords and len(w) > 1]
    scored = []
    norm_q = _norm(" ".join(q_keywords) if q_keywords else q)
    for u in utterances:
        nu = _norm(u["text"])
        kw_hits = sum(25 for kw in q_keywords if kw in nu)
        score = kw_hits + max(fuzz.token_set_ratio(norm_q, nu), fuzz.partial_ratio(norm_q, nu))
        scored.append((score, u))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    # Collect top 18 highest-relevance turns + neighbors, then sort chronologically
    picked_seqs = set()
    for _, u in scored[:18]:
        for delta in (-1, 0, 1):
            picked_seqs.add(u["seq"] + delta)

    context_turns = [u for u in utterances if u["seq"] in picked_seqs]
    transcript_block = "\n".join(
        f"[{u['utterance_key']} | {u['start_sec']:.2f}s | {u['speaker_name']}]: {u['text']}"
        for u in context_turns
    )

    system_prompt = (
        "You are Proof-or-Silence Q&A. Answer the user's question ONLY using facts explicitly spoken in the transcript. "
        "If the question asks about something NOT clearly discussed in the transcript, you MUST set discussed=false "
        "and NEVER guess or extrapolate. Copy exact_quote verbatim in the transcript's original script."
    )
    user_prompt = (
        f"Meeting Date: {meeting_date}\n"
        f"Question: {q}\n\n"
        "Return JSON:\n"
        '{"discussed": true | false, "answer": "concise answer", '
        '"citations": [{"utterance_key": "U0001", "exact_quote": "verbatim quote"}]}\n\n'
        f"RELEVANT TRANSCRIPT TURNS:\n{transcript_block}"
    )

    res = call_llm_json(user_prompt, system_prompt)
    if not res.get("discussed"):
        return {
            "grounded": False,
            "answer": "Not discussed in this meeting — Proof-or-Silence found no audio evidence for that question.",
            "citations": [],
        }

    verified_citations = []
    for cit in res.get("citations", []):
        ukey = (cit.get("utterance_key") or "").strip()
        quote = (cit.get("exact_quote") or "").strip()
        utt = utt_by_key.get(ukey)
        if not utt or not quote:
            continue
        match = fuzz.partial_ratio(_norm(quote), _norm(utt["text"]))
        if match >= 80.0:
            verified_citations.append(
                {
                    "utterance_key": ukey,
                    "start_sec": utt["start_sec"],
                    "end_sec": utt["end_sec"],
                    "speaker_name": utt["speaker_name"],
                    "exact_quote": quote,
                    "match_score": round(match, 1),
                }
            )

    if not verified_citations:
        return {
            "grounded": False,
            "answer": "Blocked by Proof Gate — the model could not link this answer to a verifiable transcript quote.",
            "citations": [],
        }

    return {
        "grounded": True,
        "answer": (res.get("answer") or "").strip(),
        "citations": verified_citations,
    }


def verify_ad_hoc_claim(claim_text: str, utterances: list[dict]) -> dict:
    """
    V2 Upgrade: Live deterministic Proof Gate tester.
    Checks any arbitrary claim or quote against all transcript utterances via rapidfuzz.
    """
    claim = (claim_text or "").strip()
    if not claim or not utterances:
        return {"passed": False, "match_score": 0.0, "threshold": 82, "matched_utterance": None, "reason": "Empty claim or transcript"}

    norm_claim = _norm(claim)
    best_score = 0.0
    best_utt = None

    for u in utterances:
        nu = _norm(u["text"])
        score = max(fuzz.partial_ratio(norm_claim, nu), fuzz.token_set_ratio(norm_claim, nu))
        if score > best_score:
            best_score = score
            best_utt = u

    passed = best_score >= 82.0
    return {
        "passed": passed,
        "match_score": round(best_score, 1),
        "threshold": 82,
        "matched_utterance": best_utt if best_score >= 45.0 else None,
        "reason": (
            f"Verified ({best_score:.1f}% >= 82% threshold)"
            if passed
            else f"Blocked by Proof Gate ({best_score:.1f}% < 82% required — no matching evidence)"
        ),
    }
