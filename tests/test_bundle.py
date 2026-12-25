#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "iss-now-position-monitor.json"
ACTOR_URL = "https://apify.com/benthepythondev/iss-now-position-scraper"
RUNNER_PATH = ROOT / "scripts" / "run_iss_position.py"
VALIDATOR_PATH = ROOT / "scripts" / "validate_n8n_template.py"
SNAPSHOT_PATH = ROOT / "data" / "actor.json"
REAL_RUN_PATH = ROOT / "examples" / "real-run.json"
EXAMPLE_INPUT_PATH = ROOT / "examples" / "input-real-run.json"
PROHIBITED = (
    "github.io",
    "stripe.com",
    "gumroad.com",
    "rapidapi.com",
    "api.market",
    "mcpize",
    "paypal.com",
    "lemonsqueezy",
    "apify_api_",
    "listingrail",
    "railwatch",
    "heldandtold",
    "whop",
)
AI_TELLS = (
    "delve",
    "tapestry",
    "it's worth noting",
    "moreover",
    "in today's fast",
    "game-changer",
    "seamless",
    "elevate",
    "unlock the",
    "leverage the",
)
PUBLIC_TEXT = (
    ROOT / "README.md",
    ROOT / "llms.txt",
    ROOT / "docs" / "listing-research.md",
    ROOT / "docs" / "launch-plan.md",
)


def load_script(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def box_overlap(left: tuple, right: tuple) -> bool:
    return left[1] < right[3] and right[1] < left[3] and left[2] < right[4] and right[2] < left[4]


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {
            node["name"]: node
            for node in cls.workflow["nodes"]
            if node["type"] != "n8n-nodes-base.stickyNote"
        }
        cls.runner = load_script("run_iss_position", RUNNER_PATH)
        cls.validator = load_script("validate_n8n_template", VALIDATOR_PATH)
        cls.sample_rows = json.loads(REAL_RUN_PATH.read_text(encoding="utf-8"))

    def test_required_files_open(self):
        for rel in (
            "README.md",
            "LICENSE",
            ".gitignore",
            ".github/workflows/ci.yml",
            "llms.txt",
            "action.yml",
            "workflows/iss-now-position-monitor.json",
            "examples/input-real-run.json",
            "examples/real-run.json",
            "data/actor.json",
            "scripts/generate_snapshot.py",
            "scripts/run_iss_position.py",
            "scripts/validate_n8n_template.py",
            "tests/workflow_code_harness.mjs",
            "docs/listing-research.md",
            "docs/launch-plan.md",
        ):
            path = ROOT / rel
            self.assertTrue(path.is_file(), rel)
            path.read_text(encoding="utf-8")

    def test_workflow_shape(self):
        self.assertEqual(
            self.workflow["name"],
            "Track the ISS overhead with Apify, Slack and Google Sheets",
        )
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        self.assertEqual(self.workflow["versionId"], "iss-now-position-monitor-v1")
        expected = {
            "Every 10 minutes",
            "Set monitor settings",
            "Get live ISS position",
            "Compute ISS proximity",
            "Alert due?",
            "Send Slack alert",
            "Append to ISS position log",
        }
        self.assertEqual(set(self.nodes), expected)
        self.assertEqual(
            self.workflow["connections"]["Every 10 minutes"]["main"][0][0]["node"],
            "Set monitor settings",
        )
        self.assertEqual(
            self.workflow["connections"]["Set monitor settings"]["main"][0][0]["node"],
            "Get live ISS position",
        )
        self.assertEqual(
            self.workflow["connections"]["Get live ISS position"]["main"][0][0]["node"],
            "Compute ISS proximity",
        )
        targets = [
            row["node"]
            for row in self.workflow["connections"]["Compute ISS proximity"]["main"][0]
        ]
        self.assertEqual(targets, ["Alert due?", "Append to ISS position log"])
        branches = self.workflow["connections"]["Alert due?"]["main"]
        self.assertEqual(branches[0], [{"node": "Send Slack alert", "type": "main", "index": 0}])
        self.assertEqual(branches[1], [])
        self.assertEqual(self.workflow["connections"]["Every 10 minutes"]["main"][0][0]["index"], 0)

    def test_valid_n8n_and_creator_hub_rules(self):
        self.assertTrue(self.validator.valid_n8n(self.workflow))
        self.assertEqual(self.validator.validate_n8n_template(self.workflow), [])
        stickies = [n for n in self.workflow["nodes"] if n["type"] == "n8n-nodes-base.stickyNote"]
        self.assertEqual(len(stickies), 5)
        overview = next(n for n in stickies if n["name"] == "Overview")
        self.assertEqual(overview["parameters"]["color"], 1)
        content = overview["parameters"]["content"]
        for heading in (
            "### Who it's for",
            "### How it works",
            "### Setup",
            "### Requirements",
            "### Customization",
        ):
            self.assertIn(heading, content)
        self.assertIn("https://console.apify.com/account/integrations", content)
        self.assertIn("Authorization", content)
        self.assertIn("Bearer YOUR_APIFY_TOKEN", content)
        import re
        words = len(re.sub(r"[#*`]", " ", content).split())
        self.assertTrue(100 <= words <= 300, words)
        sections = [n for n in stickies if n["name"] != "Overview"]
        self.assertEqual(len(sections), 4)
        for note in sections:
            self.assertEqual(note["parameters"]["color"], 7)
            self.assertTrue(note["name"].startswith("Section:"))
            self.assertTrue(note["parameters"]["content"].startswith("## "))
            note_words = re.sub(r"[#*`]", " ", note["parameters"]["content"]).split()
            self.assertLessEqual(len(note_words), 50, note["name"])
        boxes = []
        for note in stickies:
            params = note["parameters"]
            x, y = note["position"]
            boxes.append((note["name"], x, y, x + params["width"], y + params["height"]))
        for node in self.nodes.values():
            x, y = node["position"]
            boxes.append(("node:" + node["name"], x, y, x + 220, y + 80))
        for index, left in enumerate(boxes):
            for right in boxes[index + 1:]:
                self.assertFalse(box_overlap(left, right), f"{left[0]} overlaps {right[0]}")
        serialized = json.dumps(self.workflow)
        self.assertNotIn('"credentials"', serialized)
        self.assertNotIn("apify_api_", serialized)
        self.assertNotIn("Authorization", serialized.replace("Authorization` and value", ""))
        self.assertEqual(self.workflow["meta"], {"templateCredsSetupCompleted": False})

    def test_validator_rejects_bad_workflows(self):
        import copy

        bad = copy.deepcopy(self.workflow)
        bad["active"] = True
        self.assertTrue(self.validator.validate_n8n_template(bad))

        bad = copy.deepcopy(self.workflow)
        bad["name"] = "ISS monitor."
        self.assertTrue(self.validator.validate_n8n_template(bad))

        bad = copy.deepcopy(self.workflow)
        overview = next(n for n in bad["nodes"] if n["name"] == "Overview")
        overview["parameters"]["content"] = overview["parameters"]["content"].replace("### Setup", "### Install")
        self.assertTrue(any("### Setup" in problem for problem in self.validator.validate_n8n_template(bad)))

        bad = copy.deepcopy(self.workflow)
        http = next(n for n in bad["nodes"] if n["name"] == "Get live ISS position")
        http["parameters"]["authentication"] = "none"
        self.assertTrue(any("Header Auth" in problem for problem in self.validator.validate_n8n_template(bad)))

        bad = copy.deepcopy(self.workflow)
        bad["nodes"][0]["parameters"]["content"] += "\napify_api_" + "abc"
        self.assertTrue(any("hardcoded" in problem for problem in self.validator.validate_n8n_template(bad)))

        bad = copy.deepcopy(self.workflow)
        bad["nodes"].append({
            "id": "cred-node",
            "name": "Credential holder",
            "type": "n8n-nodes-base.set",
            "typeVersion": 3.4,
            "position": [1500, 0],
            "parameters": {"assignments": {"assignments": []}, "credentials": {"httpHeaderAuth": {"id": "1"}}},
        })
        self.assertTrue(any("credentials" in problem for problem in self.validator.validate_n8n_template(bad)))

        bad = copy.deepcopy(self.workflow)
        bad["nodes"][1]["position"] = [0, 0]
        self.assertTrue(any("overlaps" in problem for problem in self.validator.validate_n8n_template(bad)))
        self.assertFalse(self.validator.valid_n8n({"name": "x", "nodes": [], "connections": {}, "settings": {}}))

    def test_set_node_defaults(self):
        settings = {
            row["name"]: (row["value"], row["type"])
            for row in self.nodes["Set monitor settings"]["parameters"]["assignments"]["assignments"]
        }
        self.assertEqual(
            settings,
            {
                "observerLatitude": (51.5074, "number"),
                "observerLongitude": (-0.1278, "number"),
                "overheadRadiusKm": (1000, "number"),
                "alertCooldownMinutes": (30, "number"),
                "maxSnapshotAgeSeconds": (900, "number"),
                "slackWebhookUrl": ("https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK", "string"),
            },
        )
        schedule = self.nodes["Every 10 minutes"]["parameters"]["rule"]["interval"][0]
        self.assertEqual(schedule, {"field": "minutes", "minutesInterval": 10})

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Get live ISS position"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~iss-now-position-scraper/run-sync-get-dataset-items?timeout=120&format=json&clean=true",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        self.assertEqual(params["body"], '={"maxResults": 1}')
        self.assertTrue(params["options"]["response"]["response"]["neverError"])
        self.assertTrue(params["options"]["response"]["response"]["fullResponse"])
        self.assertEqual(params["options"]["response"]["response"]["responseFormat"], "json")
        slack = self.nodes["Send Slack alert"]["parameters"]
        self.assertEqual(slack["url"], "={{ $('Set monitor settings').first().json.slackWebhookUrl }}")
        self.assertIn("alert_message", slack["jsonBody"])
        self.assertNotIn("slackWebhookUrl", json.dumps(self.nodes["Compute ISS proximity"]["parameters"]["jsCode"]).replace("$('Set monitor settings').first().json", ""))
        sheets = self.nodes["Append to ISS position log"]["parameters"]
        self.assertEqual(sheets["operation"], "append")
        self.assertEqual(sheets["documentId"]["value"], "REPLACE_GOOGLE_SHEET_ID")
        self.assertEqual(sheets["sheetName"]["value"], "ISS Position Log")
        self.assertEqual(sheets["columns"]["mappingMode"], "autoMapInputData")
        alert_if = self.nodes["Alert due?"]["parameters"]["conditions"]["conditions"][0]
        self.assertEqual(alert_if["leftValue"], "={{ $json.alert_due }}")
        self.assertEqual(alert_if["operator"]["type"], "boolean")
        self.assertEqual(alert_if["operator"]["operation"], "true")

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("workflow code harness: all checks passed", proc.stdout)

    def test_runner_build_input_and_settings(self):
        self.assertEqual(self.runner.build_input(), {"maxResults": 1})
        self.assertEqual(self.runner.build_input(max_results=5), {"maxResults": 5})
        for bad in (0, 1001, "many", True, 2.5):
            with self.assertRaises(ValueError):
                self.runner.build_input(max_results=bad)

        settings = self.runner.build_settings(
            observer_latitude=40.7128,
            observer_longitude=-74.006,
            overhead_radius_km=500,
            alert_cooldown_minutes=15,
            max_snapshot_age_seconds=600,
        )
        self.assertEqual(
            settings,
            {
                "observer_latitude": 40.7128,
                "observer_longitude": -74.006,
                "overhead_radius_km": 500.0,
                "alert_cooldown_minutes": 15.0,
                "max_snapshot_age_seconds": 600.0,
            },
        )
        for bad in (
            {"observer_latitude": 91, "observer_longitude": 0},
            {"observer_latitude": 0, "observer_longitude": -181},
            {"observer_latitude": "north", "observer_longitude": 0},
            {"observer_latitude": None, "observer_longitude": 0},
            {"observer_latitude": 0, "observer_longitude": 0, "overhead_radius_km": 0},
            {"observer_latitude": 0, "observer_longitude": 0, "alert_cooldown_minutes": 0},
            {"observer_latitude": 0, "observer_longitude": 0, "max_snapshot_age_seconds": 10},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_settings(**bad)

    def test_runner_geodesic_and_compass(self):
        self.assertAlmostEqual(self.runner.haversine_km(0, 0, 0, 1), 111.195, places=2)
        self.assertAlmostEqual(self.runner.haversine_km(51.5074, -0.1278, 48.8566, 2.3522), 343.5, delta=1.0)
        self.assertAlmostEqual(self.runner.bearing_deg(0, 0, 0, 1), 90.0, places=3)
        self.assertAlmostEqual(self.runner.bearing_deg(0, 0, 1, 0), 0.0, places=3)
        self.assertAlmostEqual(self.runner.bearing_deg(0, 0, -1, 0), 180.0, places=3)
        self.assertEqual(self.runner.compass_point(0), "N")
        self.assertEqual(self.runner.compass_point(350), "N")
        self.assertEqual(self.runner.compass_point(90), "E")
        self.assertEqual(self.runner.compass_point(225), "SW")
        self.assertEqual(self.runner.compass_point(315), "NW")

    def test_runner_parse_snapshot(self):
        sample = self.sample_rows[0]
        row, error = self.runner.parse_snapshot([sample])
        self.assertEqual(error, "")
        self.assertEqual(row["timestamp"], 1798216377)
        self.assertEqual(row["latitude"], 14.3227)
        self.assertEqual(row["longitude"], 98.6206)
        self.assertEqual(row["message"], "success")
        self.assertEqual(row["source"], "Open Notify ISS")
        self.assertEqual(row["observed_at"], "2026-12-25T16:32:57Z")
        wrapped, _ = self.runner.parse_snapshot({"items": [sample]})
        self.assertEqual(wrapped["timestamp"], 1798216377)
        wrapped, _ = self.runner.parse_snapshot({"data": [sample]})
        self.assertEqual(wrapped["timestamp"], 1798216377)
        single, _ = self.runner.parse_snapshot(sample)
        self.assertEqual(single["timestamp"], 1798216377)
        empty, error = self.runner.parse_snapshot([])
        self.assertIsNone(empty)
        self.assertEqual(error, "")
        no_results, error = self.runner.parse_snapshot({"status": "no_results"})
        self.assertIsNone(no_results)
        self.assertEqual(error, "")
        failed, error = self.runner.parse_snapshot({"error": {"type": "run-failed", "message": "Actor run failed"}})
        self.assertIsNone(failed)
        self.assertIn("Actor run failed", error)
        bad, error = self.runner.parse_snapshot([
            {"timestamp": 1798216377, "latitude": "north", "longitude": "0"},
            {"timestamp": 1798216377, "latitude": "95", "longitude": "0"},
            {"timestamp": "", "latitude": "0", "longitude": "0"},
            {"status": "no_results"},
        ])
        self.assertIsNone(bad)
        self.assertEqual(error, "")
        newest, _ = self.runner.parse_snapshot([
            {**sample, "timestamp": 100},
            {**sample, "timestamp": 200},
        ])
        self.assertEqual(newest["timestamp"], 200)

    def test_runner_evaluate_snapshot(self):
        settings = self.runner.build_settings(observer_latitude=51.5074, observer_longitude=-0.1278)
        now_ms = (1798216377 + 4) * 1000
        near = {
            "timestamp": 1798216377,
            "observed_at": "2026-12-25T16:32:57Z",
            "latitude": 51.6,
            "longitude": -0.1,
            "message": "success",
            "source": "Open Notify ISS",
            "scraped_at": "2026-12-25T16:32:57.821275+00:00",
        }
        row, state = self.runner.evaluate_snapshot(near, settings, {}, now_ms=now_ms)
        self.assertEqual(row["overhead"], True)
        self.assertEqual(row["overhead_transition"], "entered")
        self.assertEqual(row["alert_due"], True)
        self.assertTrue(row["alert_message"].startswith("ISS overhead alert: "))
        self.assertEqual(row["tracked_positions"], 1)
        self.assertIsNone(row["speed_kmh"])
        self.assertEqual(state["last_timestamp"], 1798216377)
        self.assertTrue(state["last_position"]["overhead"])
        self.assertGreater(state["last_alert_at"], 0)

        duplicate, same_state = self.runner.evaluate_snapshot(near, settings, state, now_ms=now_ms)
        self.assertIsNone(duplicate)
        self.assertEqual(same_state, state)

        later = {**near, "timestamp": 1798216377 + 600, "observed_at": "2026-12-25T16:42:57Z", "longitude": 1.4}
        row, state = self.runner.evaluate_snapshot(later, settings, state, now_ms=now_ms + 600_000)
        self.assertEqual(row["overhead_transition"], "inside")
        self.assertFalse(row["alert_due"])
        self.assertEqual(row["alert_message"], "")
        self.assertTrue(500 < row["speed_kmh"] < 1500, row["speed_kmh"])
        self.assertTrue(85 <= row["heading_deg"] <= 95, row["heading_deg"])
        self.assertEqual(row["tracked_positions"], 2)

        far = {**near, "timestamp": 1798216377 + 1200, "observed_at": "2026-12-25T16:52:57Z", "latitude": -33.9, "longitude": 151.2}
        row, state = self.runner.evaluate_snapshot(far, settings, state, now_ms=now_ms + 1_200_000)
        self.assertFalse(row["overhead"])
        self.assertEqual(row["overhead_transition"], "left")
        self.assertFalse(row["alert_due"])
        self.assertGreater(row["distance_km"], 15000)

        state["last_alert_at"] = (now_ms + 1_800_000) - 31 * 60 * 1000
        reentered = {**near, "timestamp": 1798216377 + 1800, "observed_at": "2026-12-25T17:02:57Z"}
        row, state = self.runner.evaluate_snapshot(reentered, settings, state, now_ms=now_ms + 1_800_000)
        self.assertEqual(row["overhead_transition"], "entered")
        self.assertTrue(row["alert_due"])

        stale = {**near, "timestamp": 1798216377 - 3600, "observed_at": "2026-12-25T15:32:57Z"}
        row, untouched = self.runner.evaluate_snapshot(stale, settings, {}, now_ms=now_ms)
        self.assertIsNone(row)
        self.assertEqual(untouched, {})
        self.assertIsNone(self.runner.evaluate_snapshot(near, settings, {}, now_ms=now_ms + 3600_000)[0])

    def test_runner_format_digest(self):
        settings = self.runner.build_settings(observer_latitude=51.5074, observer_longitude=-0.1278)
        near = {
            "timestamp": 1798216377,
            "observed_at": "2026-12-25T16:32:57Z",
            "latitude": 51.6,
            "longitude": -0.1,
            "message": "success",
            "source": "Open Notify ISS",
            "scraped_at": "2026-12-25T16:32:57.821275+00:00",
        }
        row, _ = self.runner.evaluate_snapshot(near, settings, {}, now_ms=(1798216377 + 4) * 1000)
        digest = self.runner.format_digest(row)
        self.assertIn("ISS position 2026-12-25T16:32:57Z: 51.6, -0.1", digest)
        self.assertIn("bearing", digest)
        self.assertIn("ALERT: ISS overhead alert", digest)
        self.assertIn(f"Powered by {ACTOR_URL}", digest)

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--observer-latitude", "40.7128",
                "--observer-longitude", "-74.006",
                "--overhead-radius-km", "500",
                "--alert-cooldown-minutes", "15",
                "--max-snapshot-age-seconds", "600",
                "--max-results", "3",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["input"], {"maxResults": 3})
        self.assertEqual(
            data["settings"],
            {
                "observer_latitude": 40.7128,
                "observer_longitude": -74.006,
                "overhead_radius_km": 500.0,
                "alert_cooldown_minutes": 15.0,
                "max_snapshot_age_seconds": 600.0,
            },
        )

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_and_slack(self):
        captured = []
        slack_posts = []
        now_sec = int(time.time())

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length).decode("utf-8")
                if self.path == "/slack":
                    slack_posts.append({
                        "body": json.loads(raw),
                        "probe": self.headers.get("X-IE-Probe"),
                    })
                    payload = b"ok"
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                body = json.loads(raw)
                captured.append({
                    "path": self.path,
                    "auth": self.headers.get("Authorization"),
                    "probe": self.headers.get("X-IE-Probe"),
                    "body": body,
                })
                timestamp = now_sec - 5 + (len(captured) - 1) * 10
                rows = [{
                    "timestamp": timestamp,
                    "message": "success",
                    "latitude": "51.6",
                    "longitude": "-0.1",
                    "source": "Open Notify ISS",
                    "scraped_at": "2026-12-25T16:32:57.821275+00:00",
                }]
                payload = json.dumps(rows).encode("utf-8")
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "position.json"
                csv_path = pathlib.Path(tmp) / "position.csv"
                digest_path = pathlib.Path(tmp) / "digest.txt"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                state_path = pathlib.Path(tmp) / "state.json"
                env = {key: value for key, value in os.environ.items() if not key.startswith("ISS_") and key != "APIFY_TOKEN"}
                base_args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--slack-webhook-url", f"http://127.0.0.1:{server.server_port}/slack",
                    "--state-file", str(state_path),
                    "--output", str(out_path),
                    "--csv-output", str(csv_path),
                    "--digest-output", str(digest_path),
                    "--github-output", str(gh_path),
                    "--probe",
                ]
                proc = subprocess.run(base_args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(len(captured), 1)
                self.assertEqual(captured[0]["auth"], "Bearer test-token")
                self.assertEqual(captured[0]["probe"], "1")
                self.assertIn("timeout=120", captured[0]["path"])
                self.assertEqual(captured[0]["body"], {"maxResults": 1})
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 1)
                self.assertEqual(written[0]["overhead"], True)
                self.assertEqual(written[0]["overhead_transition"], "entered")
                self.assertTrue(written[0]["alert_due"])
                self.assertIn("ISS overhead alert", written[0]["alert_message"])
                self.assertEqual(len(slack_posts), 1)
                self.assertIn("ISS overhead alert", slack_posts[0]["body"]["text"])
                self.assertEqual(slack_posts[0]["probe"], "1")
                self.assertTrue(csv_path.read_text(encoding="utf-8").startswith("timestamp,observed_at,latitude"))
                self.assertIn("ALERT:", digest_path.read_text(encoding="utf-8"))
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=1", gh_text)
                self.assertIn("alert_due=true", gh_text)
                self.assertIn("overhead=true", gh_text)
                self.assertIn("ISS_POSITION_EOF", gh_text)
                state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(state["last_timestamp"], now_sec - 5)
                self.assertEqual(state["tracked_positions"], 1)

                # A second run with a fresh timestamp inside the cooldown logs but does not alert again.
                out_path2 = pathlib.Path(tmp) / "position-2.json"
                proc = subprocess.run(
                    base_args + ["--output", str(out_path2), "--csv-output", "", "--digest-output", ""],
                    cwd=ROOT, text=True, capture_output=True, timeout=60, env=env,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(len(captured), 2)
                written2 = json.loads(out_path2.read_text(encoding="utf-8"))
                self.assertEqual(len(written2), 1)
                self.assertEqual(written2[0]["overhead_transition"], "inside")
                self.assertFalse(written2[0]["alert_due"])
                self.assertEqual(len(slack_posts), 1)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_treats_empty_and_run_failed_responses_as_no_rows(self):
        class EmptyHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b"[]"
                self.send_response(201)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(EmptyHandler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "position.json"
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--token", "test-token",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--output", str(out_path),
                    ],
                    cwd=ROOT, text=True, capture_output=True, timeout=60,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                self.assertIn("no valid position snapshot", proc.stderr)
                self.assertIn("no new snapshot", proc.stdout)
        finally:
            server.shutdown()
            server.server_close()

        class RunFailedHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = json.dumps({
                    "error": {
                        "type": "run-failed",
                        "message": "Actor run did not succeed (run ID: x, status: FAILED).",
                    }
                }).encode("utf-8")
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(RunFailedHandler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "position.json"
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--token", "test-token",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--output", str(out_path),
                    ],
                    cwd=ROOT, text=True, capture_output=True, timeout=60,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                self.assertIn("no valid position snapshot", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            proc = subprocess.run(
                [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                ],
                cwd=ROOT, text=True, capture_output=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("HTTP 500", proc.stderr)
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        rows = json.loads(REAL_RUN_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 1)
        row = rows[0]
        required = {"timestamp", "message", "latitude", "longitude", "source", "scraped_at"}
        self.assertTrue(required.issubset(row), required - set(row))
        self.assertEqual(row["message"], "success")
        self.assertEqual(row["source"], "Open Notify ISS")
        self.assertEqual(row["timestamp"], 1798216377)
        self.assertEqual(row["latitude"], "14.3227")
        self.assertEqual(row["longitude"], "98.6206")
        self.assertEqual(row["scraped_at"], "2026-12-25T16:32:57.821275+00:00")
        example_input = json.loads(EXAMPLE_INPUT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(example_input, {"maxResults": 1})
        snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/iss-now-position-scraper")
        self.assertEqual(snapshot["actor_id"], "zZB8cbRkJ8HBia7MT")
        self.assertEqual(snapshot["name"], "iss-now-position-scraper")
        self.assertEqual(snapshot["title"], "ISS Now Position Scraper")
        events = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertEqual(events["apify-actor-start"], 5e-05)
        self.assertEqual(events["apify-default-dataset-item"], 0.003)
        self.assertIsNone(snapshot["upcoming_pricing"])
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        self.assertTrue(snapshot["stats"]["total_runs"] >= 127)

    def test_readme_answers_core_questions(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        for needle in (
            "## Quick start in n8n",
            "Authorization` and the value to `Bearer YOUR_APIFY_TOKEN`",
            "Import from File",
            "## Monitor settings",
            "## Output fields",
            "## How proximity and alerts work",
            "issPositionsSeen",
            "## GitHub Action",
            "## Cost",
            "$2.40 per 1,000 results",
            "$0.00005 per run start",
            "$0.003 per saved result",
            "$0.00305",
            "$13.18",
            "## Data source and terms",
            "## Compared with other ISS options",
            "## FAQ",
            "MIT",
            ACTOR_URL,
        ):
            self.assertIn(needle, text)
        self.assertGreaterEqual(len(text.split()), 900)
        self.assertNotIn("\u2014", text)
        self.assertNotIn("\u2013", text)

    def test_docs_and_metadata(self):
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for needle in (
            "# Listing research:",
            "## Search terms",
            "## Rivals",
            "## Applied",
            "## Feature baseline",
            "## AI search (GEO/AEO)",
            "## Rank after live",
        ):
            self.assertIn(needle, listing)
        plan = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for needle in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(needle, plan)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertTrue(llms.startswith("# ISS Position Monitor with n8n"))
        self.assertIn("## Key facts", llms)
        self.assertIn("workflows/iss-now-position-monitor.json", llms)
        self.assertIn(ACTOR_URL, llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        for needle in ("using: composite", "apify_token", "github.action_path", "state_file", "overhead_radius_km"):
            self.assertIn(needle, action)
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        for needle in ("unittest discover", "workflow_code_harness.mjs", "validate_n8n_template.py"):
            self.assertIn(needle, ci)

    def test_public_text_has_no_prohibited_links_or_ai_tells(self):
        for path in PUBLIC_TEXT:
            text = path.read_text(encoding="utf-8")
            lowered = text.lower()
            for bad in PROHIBITED:
                self.assertNotIn(bad, lowered, f"{bad!r} in {path.name}")
            for tell in AI_TELLS:
                self.assertNotIn(tell, lowered, f"{tell!r} in {path.name}")

    def test_repository_scan_for_prohibited_text_and_dashes(self):
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts or "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in PROHIBITED:
                self.assertNotIn(bad, text.lower(), f"{bad!r} in {path.relative_to(ROOT)}")
            if path.suffix != ".json" and path.name != "LICENSE":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
