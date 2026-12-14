"""Comprehensive test suite for JourneyGuard AI preprocessing, ML, reasoning, recovery, workflows, and Flask API."""

from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import create_app
from backend.preprocessor import FeedbackThemeClassifier, anonymize_identifier, clean_events, redact_pii_text


class TestPreprocessing(unittest.TestCase):
    def test_anonymize_deterministic_and_non_raw(self):
        a1 = anonymize_identifier("CUST-1001")
        a2 = anonymize_identifier("CUST-1001")
        b = anonymize_identifier("CUST-1002")
        self.assertEqual(a1, a2)
        self.assertNotEqual(a1, b)
        self.assertTrue(a1.startswith("ANON-"))
        self.assertNotIn("1001", a1)

    def test_redact_pii_text(self):
        raw = "Reach me at alice.smith@example.com or +1-555-234-5678 regarding order."
        cleaned, count = redact_pii_text(raw)
        self.assertEqual(count, 2)
        self.assertNotIn("alice.smith@example.com", cleaned)
        self.assertNotIn("555-234-5678", cleaned)
        self.assertIn("[REDACTED_EMAIL]", cleaned)
        self.assertIn("[REDACTED_PHONE]", cleaned)

    def test_clean_events_dedup_noise_and_sort(self):
        raw_events = [
            {
                "event_id": "E2",
                "raw_customer_id": "CUST-1",
                "customer_email": "x@y.com",
                "timestamp": "2026-01-01T10:00:02+00:00",
                "event_type": "spec_tab_click",
                "page": "/p/1",
                "device": "desktop",
            },
            {
                "event_id": "E1",
                "raw_customer_id": "CUST-1",
                "customer_email": "x@y.com",
                "timestamp": "2026-01-01T10:00:00+00:00",
                "event_type": "spec_tab_click",
                "page": "/p/1",
                "device": "desktop",
            },
            {
                "event_id": "BOT",
                "raw_customer_id": "CUST-1",
                "timestamp": "2026-01-01T10:00:01+00:00",
                "event_type": "heartbeat_ping",
                "page": "/_health",
                "device": "bot_crawler",
            },
        ]
        cleaned, stats = clean_events(raw_events)
        self.assertEqual(stats["noise_events_removed"], 1)
        self.assertEqual(stats["duplicates_removed"], 1)
        self.assertEqual(len(cleaned), 1)
        self.assertNotIn("customer_email", cleaned[0])
        self.assertNotIn("raw_customer_id", cleaned[0])
        self.assertTrue(cleaned[0]["anon_customer_id"].startswith("ANON-"))

    def test_nlp_theme_classifier(self):
        clf = FeedbackThemeClassifier()
        res_pay = clf.classify("Payment failed 3 times with GATEWAY_TIMEOUT on credit card", rating=1)
        self.assertEqual(res_pay["theme"], "Payment & Gateway")
        self.assertLess(res_pay["sentiment_score"], 0.0)

        res_ship = clf.classify("Shipping surcharge at checkout and unclear delivery ETA", rating=2)
        self.assertEqual(res_ship["theme"], "Shipping & Delivery")


class TestEndToEndAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(num_journeys=90, seed=7)
        cls.client = cls.app.test_client()

    def test_health_and_overview(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["status"], "ok")
        self.assertTrue(body["ml_trained"])
        self.assertGreater(body["sessions_loaded"], 80)

        ov = self.client.get("/api/overview").get_json()
        self.assertIn("kpis", ov)
        self.assertIn("funnel_stages", ov)
        self.assertIn("team_breakdown", ov)
        self.assertIn("ml_metrics", ov)
        self.assertGreaterEqual(ov["ml_metrics"]["friction_accuracy"], 0.85)
        self.assertGreaterEqual(ov["ml_metrics"]["friction_macro_f1"], 0.80)

    def test_simulate_and_trigger_workflow(self):
        sim = self.client.post(
            "/api/simulate",
            data=json.dumps({"scenario": "Payment Failure", "auto_trigger": False}),
            content_type="application/json",
        )
        self.assertEqual(sim.status_code, 201)
        data = sim.get_json()
        sess = data["analyzed_session"]
        self.assertEqual(sess["prediction"]["predicted_friction"], "Payment Failure")
        self.assertEqual(sess["prediction"]["owning_team"], "Payments")
        self.assertGreaterEqual(sess["prediction"]["risk_score"], 60)
        self.assertIn("observed_signals", sess["reasoning"])
        self.assertIn("email_body", sess["assisted_responses"])

        # Manual trigger
        trig = self.client.post(f"/api/sessions/{sess['session_id']}/trigger", json={})
        self.assertEqual(trig.status_code, 200)
        trig_data = trig.get_json()
        self.assertEqual(trig_data["trigger_record"]["status"], "DISPATCHED")
        self.assertEqual(trig_data["trigger_record"]["session_id"], sess["session_id"])

    def test_custom_ingest_redacts_pii_and_detects_delivery_friction(self):
        payload = {
            "raw_customer_id": "CUST-TEST-99",
            "product_id": "SKU-103",
            "events": [
                {"event_type": "product_view", "page": "/product/SKU-103"},
                {"event_type": "add_to_cart", "page": "/cart"},
                {"event_type": "shipping_estimator_check", "page": "/cart#shipping"},
                {"event_type": "shipping_policy_view", "page": "/help/shipping"},
                {"event_type": "checkout_start", "page": "/checkout"},
                {"event_type": "checkout_abandoned", "page": "/checkout/shipping"},
            ],
            "feedback_text": "Unexpected $24.99 shipping fee and slow ETA. Contact me at buyer@domain.com",
            "rating": 2,
        }
        res = self.client.post("/api/ingest", json=payload)
        self.assertEqual(res.status_code, 201)
        sess = res.get_json()["analyzed_session"]
        self.assertEqual(sess["prediction"]["predicted_friction"], "Delivery Uncertainty")
        self.assertIn("[REDACTED_EMAIL]", sess["feedback"][0]["text"])
        self.assertNotIn("buyer@domain.com", sess["feedback"][0]["text"])

    def test_workflow_rule_toggle(self):
        res = self.client.patch("/api/workflows/rules/WF-01", json={"enabled": False, "min_risk_score": 75})
        self.assertEqual(res.status_code, 200)
        rule = res.get_json()["rule"]
        self.assertFalse(rule["enabled"])
        self.assertEqual(rule["min_risk_score"], 75)

        # Restore
        self.client.patch("/api/workflows/rules/WF-01", json={"enabled": True, "min_risk_score": 65})

    def test_all_six_scenarios_classified_and_explained(self):
        scenarios = [
            ("Unclear Product Info", "Product"),
            ("Delivery Uncertainty", "Operations"),
            ("Payment Failure", "Payments"),
            ("Poor Recommendations", "Marketing"),
            ("Post-Purchase Concern", "Customer Service"),
            ("Healthy Journey", "None"),
        ]
        for scenario, expected_team in scenarios:
            with self.subTest(scenario=scenario):
                res = self.client.post("/api/simulate", json={"scenario": scenario, "auto_trigger": False})
                self.assertEqual(res.status_code, 201)
                sess = res.get_json()["analyzed_session"]
                self.assertEqual(sess["prediction"]["predicted_friction"], scenario)
                self.assertEqual(sess["prediction"]["owning_team"], expected_team)
                self.assertGreaterEqual(len(sess["reasoning"]["observed_signals"]), 1)
                self.assertGreaterEqual(len(sess["reasoning"]["recommended_interventions"]), 1)
                self.assertIn("internal_team_alert", sess["assisted_responses"])

    def test_frontend_served(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Relay", res.data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
