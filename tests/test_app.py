"""Automated unit and integration tests for Urban Air Quality Assistant."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

import air_quality_engine as engine
from server import PUBLIC_DIR, create_server


class FakeHTTPResponse:
    """Minimal context-manager mock for urllib.request.urlopen."""

    def __init__(self, payload: dict) -> None:
        self._bytes = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> "FakeHTTPResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:  # noqa: ANN001
        return None


class KnowledgeBaseAndEngineTests(unittest.TestCase):
    """Verify dataset coverage, winter smog scenarios, validation, and offline/Gemini logic."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.kb = engine.load_knowledge_base()

    def test_every_profile_and_severity_has_all_three_categories(self) -> None:
        for profile in self.kb["profiles"]:
            for severity in self.kb["severities"]:
                plan = engine.build_fallback_plan(
                    {
                        "location": "Lahore",
                        "profile": profile["id"],
                        "severity": severity["id"],
                        "sensitiveGroup": True,
                    },
                    kb=self.kb,
                )
                for category in ("routines", "indoor", "sustainable"):
                    items = plan["sections"][category]
                    self.assertGreaterEqual(
                        len(items),
                        2,
                        f"Expected >=2 items for {profile['id']} / {severity['id']} / {category}",
                    )
                    for item in items:
                        self.assertTrue(item["title"].strip())
                        self.assertTrue(item["action"].strip())
                        self.assertTrue(item["whyThisHelps"].strip())

    def test_severe_winter_smog_scenarios_cover_winter_hazards(self) -> None:
        scenarios = self.kb.get("scenarioPresets", [])
        self.assertGreaterEqual(len(scenarios), 2)

        for scenario in scenarios:
            self.assertEqual(scenario["severity"], "severe")
            status, body = engine.generate_recommendations(
                {
                    "location": scenario["location"],
                    "profile": scenario["profile"],
                    "severity": scenario["severity"],
                    "sensitiveGroup": scenario["sensitiveGroup"],
                },
                kb=self.kb,
            )
            self.assertEqual(status, 200)
            plan = body["data"]
            self.assertIn("250–400+", plan["headline"])
            combined_text = json.dumps(plan).lower()
            self.assertIn("seal", combined_text)
            self.assertIn("burn", combined_text)
            self.assertIn("n95", combined_text)

    def test_custom_neighborhood_and_preset_matching(self) -> None:
        preset_plan = engine.build_fallback_plan(
            {
                "location": "Gulberg, Lahore",
                "profile": "family",
                "severity": "severe",
                "sensitiveGroup": True,
            },
            kb=self.kb,
        )
        self.assertIn("temperature inversions", preset_plan["locationContext"].lower())
        self.assertEqual(preset_plan["sections"]["routines"][0]["priority"], "high")

        custom_plan = engine.build_fallback_plan(
            {
                "location": "Reykjavik Valley",
                "profile": "wfh",
                "severity": "moderate",
                "sensitiveGroup": False,
            },
            kb=self.kb,
        )
        self.assertIn("Reykjavik Valley", custom_plan["locationContext"])

    def test_input_validation_and_sanitization_edge_cases(self) -> None:
        invalid_payloads = [
            "not-a-dict",
            {"location": "", "profile": "family", "severity": "poor", "sensitiveGroup": False},
            {"location": "   \t\n  ", "profile": "family", "severity": "poor", "sensitiveGroup": False},
            {"location": "---", "profile": "family", "severity": "poor", "sensitiveGroup": False},
            {"location": "Lahore <script>alert(1)</script>", "profile": "family", "severity": "poor", "sensitiveGroup": False},
            {"location": "A" * 121, "profile": "family", "severity": "poor", "sensitiveGroup": False},
            {"location": "Lahore", "profile": "unknown", "severity": "poor", "sensitiveGroup": False},
            {"location": "Lahore", "profile": "family", "severity": "extreme", "sensitiveGroup": False},
            {"location": "Lahore", "profile": "family", "severity": "poor", "sensitiveGroup": "yes"},
        ]
        for bad in invalid_payloads:
            req, err = engine.validate_request(bad, self.kb)
            self.assertIsNone(req, f"Expected rejection for {bad!r}")
            self.assertIsNotNone(err)

        # Collapses extra whitespace cleanly
        req, err = engine.validate_request(
            {"location": "  South   Delhi,  IN  ", "profile": "commuter", "severity": "severe", "sensitiveGroup": True},
            self.kb,
        )
        self.assertIsNone(err)
        self.assertEqual(req["location"], "South Delhi, IN")

    def test_env_loading_without_mutating_os_environ(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            env_file = Path(tmpdir) / ".env"
            env_file.write_text('GEMINI_API_KEY="test-secret-value"\nGEMINI_MODEL=gemini-2.5-flash\n', encoding="utf-8")
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("GEMINI_API_KEY", None)
                self.assertEqual(engine.get_config_value("GEMINI_API_KEY", env_path=env_file), "test-secret-value")
                self.assertNotIn("GEMINI_API_KEY", os.environ)

    def test_gemini_integration_and_graceful_fallbacks(self) -> None:
        gemini_json = {
            "headline": "Severe smog action for Delhi",
            "summary": "Stay indoors and run filtered air continuously.",
            "locationContext": "Calm winter air in Delhi traps PM2.5 near street level.",
            "ventilationWindow": "Keep windows sealed today.",
            "sections": {
                "routines": [
                    {
                        "title": "Stay indoors during morning inversion",
                        "action": "Keep school-age children inside until haze clears.",
                        "timingOrEffort": "Morning",
                        "whyThisHelps": "Avoids peak ground-level PM2.5 inhalation.",
                        "priority": "high",
                    }
                ],
                "indoor": [
                    {
                        "title": "Seal exterior door gaps",
                        "action": "Place damp towels under drafty doors.",
                        "timingOrEffort": "10 min",
                        "whyThisHelps": "Cuts outdoor particulate infiltration indoors.",
                        "priority": "high",
                    }
                ],
                "sustainable": [
                    {
                        "title": "Use electric kettle instead of gas",
                        "action": "Boil water electrically for tea.",
                        "timingOrEffort": "Daily",
                        "whyThisHelps": "Prevents indoor NO2 buildup while windows stay shut.",
                        "priority": "unexpected-value",
                    }
                ],
            },
        }
        # Test fenced JSON response from Gemini as well
        fenced_payload = {
            "candidates": [{"content": {"parts": [{"text": f"```json\n{json.dumps(gemini_json)}\n```"}]}}]
        }

        captured_headers: dict[str, str] = {}

        def fake_urlopen(req, timeout=10.0):  # noqa: ANN001, ARG001
            captured_headers.update(dict(req.header_items()))
            return FakeHTTPResponse(fenced_payload)

        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-key-for-test"}):
            with patch("urllib.request.urlopen", side_effect=fake_urlopen):
                status, body = engine.generate_recommendations(
                    {"location": "Delhi", "profile": "family", "severity": "severe", "sensitiveGroup": True},
                    kb=self.kb,
                )
        self.assertEqual(status, 200)
        self.assertEqual(body["mode"], "gemini")
        self.assertEqual(body["modeLabel"], "Live GenAI Mode")
        self.assertEqual(captured_headers.get("X-goog-api-key"), "fake-key-for-test")
        # Unexpected priority normalizes safely to "standard"
        self.assertEqual(body["data"]["sections"]["sustainable"][0]["priority"], "standard")

        # Fallback when network fails OR Gemini returns malformed/incomplete JSON
        bad_gemini_responses = [
            urllib.error.URLError("offline"),
            FakeHTTPResponse({"candidates": [{"content": {"parts": [{"text": "not json"}]}}]}),
            FakeHTTPResponse({"candidates": [{"content": {"parts": [{"text": json.dumps({"headline": "x"})}]}}]}),
        ]
        for failure in bad_gemini_responses:
            with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-key-for-test"}):
                with patch("urllib.request.urlopen", side_effect=[failure]):
                    status, body = engine.generate_recommendations(
                        {"location": "Delhi", "profile": "family", "severity": "severe", "sensitiveGroup": True},
                        kb=self.kb,
                    )
            self.assertEqual(status, 200)
            self.assertEqual(body["mode"], "fallback")
            self.assertEqual(body["modeLabel"], "Demo / Fallback Mode")
            self.assertNotIn("fake-key-for-test", json.dumps(body))
            self.assertIn("built-in offline engine", body["fallbackReason"].lower())


class ServerAndFrontendTests(unittest.TestCase):
    """Integration tests against the live HTTP server, security headers, and HTML accessibility."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = create_server(host="127.0.0.1", port=0, quiet=True)
        cls.port = cls.server.server_address[1]
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def test_health_and_metadata_endpoints_never_leak_secret(self) -> None:
        with patch.dict(os.environ, {"GEMINI_API_KEY": "super-secret-token"}):
            with urllib.request.urlopen(f"{self.base_url}/api/health") as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
                self.assertEqual(resp.headers.get("X-Frame-Options"), "DENY")
                text = resp.read().decode("utf-8")
                self.assertNotIn("super-secret-token", text)
                data = json.loads(text)
                self.assertTrue(data["genaiConfigured"])
                self.assertEqual(data["modeLabel"], "Live GenAI Mode")

        with urllib.request.urlopen(f"{self.base_url}/api/metadata") as resp:
            self.assertEqual(resp.status, 200)
            meta = json.loads(resp.read().decode("utf-8"))
            self.assertIn("scenarioPresets", meta)
            self.assertGreaterEqual(len(meta["scenarioPresets"]), 2)
            self.assertEqual(len(meta["profiles"]), 4)
            self.assertEqual(len(meta["severities"]), 4)

    def test_static_files_security_headers_and_accessibility_markup(self) -> None:
        with urllib.request.urlopen(f"{self.base_url}/") as resp:
            self.assertEqual(resp.status, 200)
            csp = resp.headers.get("Content-Security-Policy", "")
            self.assertIn("default-src 'self'", csp)
            self.assertIn("frame-ancestors 'none'", csp)
            html = resp.read().decode("utf-8")

        self.assertIn('<html lang="en">', html)
        self.assertIn('class="skip-link"', html)
        self.assertIn("<main ", html)
        self.assertIn("<header ", html)
        self.assertIn("<footer ", html)
        self.assertEqual(html.count("<h1>"), 1)
        self.assertIn('id="scenario-presets"', html)
        self.assertIn('role="status"', html)
        self.assertIn('aria-live="polite"', html)
        self.assertIn('aria-controls="sections-container"', html)
        self.assertIn('aria-describedby="location-hint location-error"', html)
        self.assertNotIn('style="width:', html)

        for asset in ("/styles.css", "/app.js", "/engine.js", "/data/recommendations.json"):
            with urllib.request.urlopen(f"{self.base_url}{asset}") as resp:
                self.assertEqual(resp.status, 200)

    def test_path_traversal_blocked(self) -> None:
        for bad_path in ("/../server.py", "/%2e%2e/server.py", "/../.env", "/%00"):
            req = urllib.request.Request(f"{self.base_url}{bad_path}")
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req)
            self.assertIn(ctx.exception.code, (400, 403, 404))

    def test_recommendations_endpoint_fallback_and_validation(self) -> None:
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            req = urllib.request.Request(
                f"{self.base_url}/api/recommendations",
                data=json.dumps(
                    {
                        "location": "Mexico City",
                        "profile": "commuter",
                        "severity": "poor",
                        "sensitiveGroup": False,
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                self.assertEqual(resp.status, 200)
                payload = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(payload["mode"], "fallback")
                self.assertEqual(payload["modeLabel"], "Demo / Fallback Mode")
                self.assertIn("routines", payload["data"]["sections"])
                self.assertIn("indoor", payload["data"]["sections"])
                self.assertIn("sustainable", payload["data"]["sections"])

        # Malformed / invalid POST bodies return 400
        for bad_body in (
            b'{"location": "", "profile": "invalid", "severity": "bad"}',
            b'{"location": "Lahore <script>", "profile": "family", "severity": "severe", "sensitiveGroup": true}',
            b"not json",
        ):
            bad_req = urllib.request.Request(
                f"{self.base_url}/api/recommendations",
                data=bad_body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(bad_req)
            self.assertEqual(ctx.exception.code, 400)

    def test_public_directory_exists_and_is_lightweight(self) -> None:
        total_bytes = sum(p.stat().st_size for p in PUBLIC_DIR.rglob("*") if p.is_file())
        self.assertLess(total_bytes, 1_000_000)


if __name__ == "__main__":
    unittest.main()
