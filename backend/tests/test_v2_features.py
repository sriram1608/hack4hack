import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.dates import resolve_relative_date
from app.services.extractor import (
    ask_meeting_with_proof,
    detect_reversals,
    extract_and_verify,
    verify_ad_hoc_claim,
)


class TestProofOrSilenceV2(unittest.TestCase):
    def test_v2_dates_including_evening_hinglish(self):
        anchor = "2026-12-14"  # Monday
        self.assertEqual(resolve_relative_date("कल", anchor), "2026-12-15")
        self.assertEqual(resolve_relative_date("कल शाम तक", anchor), "2026-12-15")
        self.assertEqual(resolve_relative_date("शाम तक", anchor), "2026-12-14")
        self.assertEqual(resolve_relative_date("shaam tak", anchor), "2026-12-14")
        self.assertEqual(resolve_relative_date("परसों", anchor), "2026-12-16")
        self.assertEqual(resolve_relative_date("Friday", anchor), "2026-12-18")
        self.assertEqual(resolve_relative_date("next Friday", anchor), "2026-12-25")
        self.assertEqual(resolve_relative_date("end of month", anchor), "2026-12-31")

    def test_semantic_consolidation_and_proof_gate(self):
        utterances = [
            {
                "id": 1,
                "seq": 1,
                "utterance_key": "U0001",
                "speaker_id": 1,
                "speaker_name": "Arjun",
                "start_sec": 300.0,
                "end_sec": 306.0,
                "text": "Optimize bundle size on checkout screen for low network.",
                "confidence": 0.94,
            },
            {
                "id": 2,
                "seq": 2,
                "utterance_key": "U0002",
                "speaker_id": 1,
                "speaker_name": "Arjun",
                "start_sec": 900.0,
                "end_sec": 906.0,
                "text": "Bundle size checkout screen pe optimize karna hai.",
                "confidence": 0.92,
            },
        ]
        mock_llm = {
            "items": [
                {
                    "item_type": "action_item",
                    "summary": "Optimize bundle size on checkout screen",
                    "owner": "Arjun",
                    "raw_deadline": "",
                    "utterance_key": "U0001",
                    "exact_quote": "Optimize bundle size on checkout screen for low network.",
                },
                {
                    "item_type": "action_item",
                    "summary": "Optimize checkout screen bundle size",
                    "owner": "Arjun",
                    "raw_deadline": "",
                    "utterance_key": "U0002",
                    "exact_quote": "Bundle size checkout screen pe optimize karna hai.",
                },
                {
                    "item_type": "decision",
                    "summary": "Hallucinated AWS budget increase",
                    "owner": "",
                    "raw_deadline": "",
                    "utterance_key": "U0001",
                    "exact_quote": "Approve 50 lakh AWS budget immediately.",
                },
            ]
        }
        with patch("app.services.extractor.call_llm_json", return_value=mock_llm):
            results = extract_and_verify(utterances, "2026-12-14")

        verified = [r for r in results if r["status"] == "verified"]
        blocked = [r for r in results if r["status"] == "blocked"]

        # Two repeated mentions consolidated into 1 item with 2 timestamps!
        self.assertEqual(len(verified), 1)
        self.assertEqual(len(verified[0]["mentions"]), 2)
        self.assertEqual(len(blocked), 1)

    def test_grounded_qa_answers_with_proof_and_refuses_unmentioned(self):
        utterances = [
            {
                "id": 1,
                "seq": 1,
                "utterance_key": "U0001",
                "speaker_id": 0,
                "speaker_name": "Riya",
                "start_sec": 1672.0,
                "end_sec": 1678.0,
                "text": "Wednesday ko payment partner ka scheduled downtime hai, isliye Friday launch karte hain.",
                "confidence": 0.95,
            }
        ]
        with patch(
            "app.services.extractor.call_llm_json",
            return_value={
                "discussed": True,
                "answer": "Wednesday was cancelled due to payment partner scheduled downtime, shifting launch to Friday.",
                "citations": [
                    {
                        "utterance_key": "U0001",
                        "exact_quote": "Wednesday ko payment partner ka scheduled downtime hai",
                    }
                ],
            },
        ):
            ok_res = ask_meeting_with_proof("Why was Wednesday cancelled?", utterances, "2026-12-14")
        self.assertTrue(ok_res["grounded"])
        self.assertEqual(len(ok_res["citations"]), 1)

        with patch(
            "app.services.extractor.call_llm_json",
            return_value={"discussed": False, "answer": "", "citations": []},
        ):
            refused = ask_meeting_with_proof("What is our AWS budget?", utterances, "2026-12-14")
        self.assertFalse(refused["grounded"])
        self.assertEqual(len(refused["citations"]), 0)

    def test_live_ad_hoc_claim_verifier(self):
        utterances = [
            {
                "id": 1,
                "seq": 1,
                "utterance_key": "U0001",
                "speaker_id": 0,
                "speaker_name": "Riya",
                "start_sec": 10.0,
                "end_sec": 14.0,
                "text": "Riya will lead the Q4 launch and final sign off.",
                "confidence": 0.95,
            }
        ]
        real_check = verify_ad_hoc_claim("Riya will lead the Q4 launch", utterances)
        fake_check = verify_ad_hoc_claim("Approve 50 lakh marketing budget right now", utterances)
        self.assertTrue(real_check["passed"])
        self.assertFalse(fake_check["passed"])

    def test_reversal_chain(self):
        decisions = [
            {"id": 1, "start_sec": 30.0, "summary": "Launch Wednesday", "exact_quote": "Wednesday"},
            {"id": 2, "start_sec": 900.0, "summary": "Launch Friday", "exact_quote": "Friday"},
        ]
        with patch(
            "app.services.extractor.call_llm_json",
            return_value={"reversals": [{"superseded_id": 1, "final_id": 2, "reason": "Gateway downtime"}]},
        ):
            updates = detect_reversals(decisions)
        self.assertEqual(len(updates), 1)
        self.assertEqual(updates[0]["final_id"], 2)

    def test_export_verified_minutes_txt(self):
        from fastapi.testclient import TestClient
        from app.main import app

        sample_detail = {
            "meeting": {"id": 1, "title": "Q4 Launch Sync", "meeting_date": "2026-12-14", "duration_sec": 95.0},
            "speakers": [{"speaker_name": "Riya"}, {"speaker_name": "Arjun"}],
            "decisions": [
                {
                    "summary": "Shift launch to Friday",
                    "resolved_date": "2026-12-18",
                    "start_sec": 65.0,
                    "exact_quote": "Shift launch to Friday",
                    "superseded_decisions": [{"summary": "Launch Wednesday", "start_sec": 12.0}],
                }
            ],
            "action_items": [
                {
                    "owner": "Arjun",
                    "summary": "Run load test",
                    "resolved_date": "2026-12-17",
                    "start_sec": 80.0,
                    "mentions": [{"start_sec": 80.0}],
                    "exact_quote": "Arjun will run load test",
                }
            ],
            "open_questions": [],
        }
        client = TestClient(app)
        with patch("app.main.get_meeting_detail", return_value=sample_detail):
            resp = client.get("/api/meetings/1/export")

        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/plain", resp.headers.get("content-type", ""))
        self.assertIn('.txt"', resp.headers.get("content-disposition", ""))
        self.assertNotIn(".md", resp.headers.get("content-disposition", ""))
        self.assertIn("FINAL DECISIONS", resp.text)
        self.assertNotIn("**", resp.text)


if __name__ == "__main__":
    unittest.main()
