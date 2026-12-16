import os
from pathlib import Path
from typing import Union
import httpx

CONTENT_TYPES = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".webm": "audio/webm",
}


def transcribe_with_deepgram(audio_source: Union[Path, str]) -> dict:
    """Transcribe & diarize a local audio Path or remote HTTPS audio URL using Deepgram Nova-3."""
    api_key = os.getenv("DEEPGRAM_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("DEEPGRAM_API_KEY is missing in environment variables")

    params = {
        "model": "nova-3",
        "language": "multi",
        "diarize": "true",
        "utterances": "true",
        "punctuate": "true",
        "smart_format": "true",
        "utt_split": "0.9",
    }

    source_str = str(audio_source)
    if source_str.startswith("http://") or source_str.startswith("https://"):
        resp = httpx.post(
            "https://api.deepgram.com/v1/listen",
            params=params,
            headers={
                "Authorization": f"Token {api_key}",
                "Content-Type": "application/json",
            },
            json={"url": source_str},
            timeout=300.0,
        )
    else:
        audio_path = Path(audio_source)
        ext = audio_path.suffix.lower()
        content_type = CONTENT_TYPES.get(ext, "audio/mpeg")
        with open(audio_path, "rb") as f:
            audio_bytes = f.read()
        resp = httpx.post(
            "https://api.deepgram.com/v1/listen",
            params=params,
            headers={
                "Authorization": f"Token {api_key}",
                "Content-Type": content_type,
            },
            content=audio_bytes,
            timeout=300.0,
        )

    if resp.status_code != 200:
        raise RuntimeError(f"Deepgram API error {resp.status_code}: {resp.text[:400]}")

    payload = resp.json()
    results = payload.get("results", {})
    raw_utterances = results.get("utterances") or []

    if not raw_utterances:
        channels = results.get("channels", [])
        if channels:
            alt = (channels[0].get("alternatives") or [{}])[0]
            words = alt.get("words", [])
            raw_utterances = _group_words_into_utterances(words)

    utterances = []
    for idx, u in enumerate(raw_utterances, start=1):
        text = (u.get("transcript") or "").strip()
        if not text:
            continue
        speaker_id = int(u.get("speaker", 0) or 0)
        conf = float(u.get("confidence", 0.88) or 0.88)
        utterances.append(
            {
                "seq": idx,
                "utterance_key": f"U{idx:04d}",
                "speaker_id": speaker_id,
                "speaker_name": f"Speaker {speaker_id}",
                "start_sec": round(float(u.get("start", 0.0)), 2),
                "end_sec": round(float(u.get("end", 0.0)), 2),
                "text": text,
                "confidence": round(conf, 3),
            }
        )

    duration = float(payload.get("metadata", {}).get("duration", 0.0) or 0.0)
    return {"duration_sec": round(duration, 2), "utterances": utterances}


def _group_words_into_utterances(words: list[dict]) -> list[dict]:
    """Group word-level results by speaker turn when utterances array is absent."""
    if not words:
        return []
    grouped = []
    cur_spk = int(words[0].get("speaker", 0) or 0)
    cur_words = []
    cur_start = float(words[0].get("start", 0.0))
    cur_end = float(words[0].get("end", 0.0))
    confs = []

    for w in words:
        spk = int(w.get("speaker", 0) or 0)
        token = w.get("punctuated_word") or w.get("word") or ""
        if spk != cur_spk and cur_words:
            grouped.append(
                {
                    "speaker": cur_spk,
                    "start": cur_start,
                    "end": cur_end,
                    "transcript": " ".join(cur_words),
                    "confidence": sum(confs) / max(1, len(confs)),
                }
            )
            cur_spk = spk
            cur_words = [token]
            cur_start = float(w.get("start", 0.0))
            cur_end = float(w.get("end", 0.0))
            confs = [float(w.get("confidence", 0.85))]
        else:
            cur_words.append(token)
            cur_end = float(w.get("end", cur_end))
            confs.append(float(w.get("confidence", 0.85)))

    if cur_words:
        grouped.append(
            {
                "speaker": cur_spk,
                "start": cur_start,
                "end": cur_end,
                "transcript": " ".join(cur_words),
                "confidence": sum(confs) / max(1, len(confs)),
            }
        )
    return grouped
