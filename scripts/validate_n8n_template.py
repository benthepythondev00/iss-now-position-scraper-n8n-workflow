#!/usr/bin/env python3
"""Structural and Creator Hub checks for the ISS position monitor n8n workflow."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DEFAULT_WORKFLOW = ROOT / "workflows" / "iss-now-position-monitor.json"
HARDCODED_TOKEN = "apify_" + "api_"
ACTION_VERBS = (
    "monitor", "watch", "track", "alert", "send", "create", "build", "sync",
    "collect", "scrape", "generate", "notify", "run", "import", "export",
)
OVERVIEW_HEADINGS = (
    "### Who it's for",
    "### How it works",
    "### Setup",
    "### Requirements",
    "### Customization",
)


def valid_n8n(workflow: object) -> bool:
    """Return True when the document has the required n8n workflow shape."""
    if not isinstance(workflow, dict):
        return False
    for key in ("name", "nodes", "connections", "settings"):
        if key not in workflow:
            return False
    if not isinstance(workflow["name"], str) or not workflow["name"].strip():
        return False
    if not isinstance(workflow["nodes"], list) or not workflow["nodes"]:
        return False
    if not isinstance(workflow["connections"], dict):
        return False
    if not isinstance(workflow["settings"], dict):
        return False
    names = []
    ids = []
    for node in workflow["nodes"]:
        if not isinstance(node, dict):
            return False
        for key in ("id", "name", "type", "typeVersion", "position", "parameters"):
            if key not in node:
                return False
        if not isinstance(node["name"], str) or not node["name"].strip():
            return False
        if not isinstance(node["type"], str) or not node["type"].startswith("n8n-nodes-base."):
            return False
        if not isinstance(node["parameters"], dict):
            return False
        position = node["position"]
        if not isinstance(position, list) or len(position) != 2 or not all(isinstance(value, (int, float)) for value in position):
            return False
        if not isinstance(node["id"], str) or not node["id"].strip():
            return False
        names.append(node["name"])
        ids.append(node["id"])
    if len(names) != len(set(names)) or len(ids) != len(set(ids)):
        return False
    node_names = set(names)
    for source, groups in workflow["connections"].items():
        if source not in node_names:
            return False
        if not isinstance(groups, dict) or "main" not in groups:
            return False
        for branch in groups["main"]:
            if not isinstance(branch, list):
                return False
            for target in branch:
                if not isinstance(target, dict) or target.get("node") not in node_names:
                    return False
                if target.get("type") != "main" or not isinstance(target.get("index"), int):
                    return False
    return True


def _box(position: list, width: float, height: float) -> tuple[float, float, float, float]:
    x, y = position
    return (x, y, x + width, y + height)


def _overlap(left: tuple[float, float, float, float], right: tuple[float, float, float, float]) -> bool:
    return left[0] < right[2] and right[0] < left[2] and left[1] < right[3] and right[1] < left[3]


def validate_n8n_template(workflow: object) -> list[str]:
    """Return Creator Hub template problems; an empty list means the workflow passes."""
    problems: list[str] = []
    if not valid_n8n(workflow):
        return ["workflow does not have the required n8n structure"]
    assert isinstance(workflow, dict)
    if workflow.get("active") is not False:
        problems.append("imported template must not start active")
    settings = workflow.get("settings") or {}
    if settings.get("executionOrder") != "v1":
        problems.append("settings.executionOrder must be v1")
    name = str(workflow.get("name") or "").strip()
    first_word = name.split()[0].lower() if name.split() else ""
    if first_word not in ACTION_VERBS:
        problems.append("workflow title must start with an action verb")
    if name.endswith("."):
        problems.append("workflow title must not end with a period")

    nodes = workflow["nodes"]
    stickies = [node for node in nodes if node["type"] == "n8n-nodes-base.stickyNote"]
    regular = [node for node in nodes if node["type"] != "n8n-nodes-base.stickyNote"]
    if len(stickies) < 2:
        problems.append("workflow needs an overview sticky note and section notes")
    overviews = [node for node in stickies if node["parameters"].get("color") == 1]
    if len(overviews) != 1:
        problems.append("workflow needs exactly one yellow overview sticky note")
    else:
        content = str(overviews[0]["parameters"].get("content") or "")
        for heading in OVERVIEW_HEADINGS:
            if heading not in content:
                problems.append(f"overview sticky note is missing heading {heading!r}")
        words = len(re.sub(r"[#*`]", " ", content).split())
        if not 100 <= words <= 300:
            problems.append(f"overview sticky note has {words} words, expected 100 to 300")
        if "YOUR_APIFY_TOKEN" not in content or "Authorization" not in content:
            problems.append("overview sticky note must explain the free Apify token setup without a secret")
        if HARDCODED_TOKEN in content:
            problems.append("overview sticky note contains a hardcoded Apify token")
    for note in stickies:
        if overviews and note is overviews[0]:
            continue
        if note["parameters"].get("color") != 7:
            problems.append(f"section note {note['name']!r} should use neutral color 7")
        if not str(note["name"]).startswith("Section:"):
            problems.append(f"section note {note['name']!r} should start with 'Section:'")
        content = str(note["parameters"].get("content") or "").strip()
        if not content.startswith("## "):
            problems.append(f"section note {note['name']!r} should start with a short '##' heading")
        words = len(re.sub(r"[#*`]", " ", content).split())
        if words > 50:
            problems.append(f"section note {note['name']!r} has {words} words, maximum is 50")
        if note["parameters"].get("width") and note["parameters"].get("height"):
            box = _box(note["position"], note["parameters"]["width"], note["parameters"]["height"])
            for other in stickies:
                if other is note:
                    continue
                other_box = _box(other["position"], other["parameters"].get("width", 0), other["parameters"].get("height", 0))
                if _overlap(box, other_box):
                    problems.append(f"sticky note {note['name']!r} overlaps {other['name']!r}")
            for other in regular:
                node_box = _box(other["position"], 220, 80)
                if _overlap(box, node_box):
                    problems.append(f"sticky note {note['name']!r} overlaps node {other['name']!r}")

    set_nodes = [node for node in regular if node["type"] == "n8n-nodes-base.set"]
    if not set_nodes:
        problems.append("workflow needs a Set node for user settings")
    elif not (set_nodes[0]["parameters"].get("assignments") or {}).get("assignments"):
        problems.append("Set node must group settings as assignments")

    serialized = json.dumps(workflow)
    if '"credentials"' in serialized:
        problems.append("workflow JSON must not embed credentials")
    if HARDCODED_TOKEN in serialized:
        problems.append("workflow JSON contains a hardcoded Apify token")
    for node in regular:
        if node["type"] == "n8n-nodes-base.httpRequest":
            params = node["parameters"]
            if "api.apify.com" in str(params.get("url") or ""):
                if params.get("authentication") != "genericCredentialType" or params.get("genericAuthType") != "httpHeaderAuth":
                    problems.append(f"HTTP node {node['name']!r} must use a Header Auth credential")
            if "Authorization" in str(params.get("body") or "") and "YOUR_APIFY_TOKEN" not in str(params.get("body") or ""):
                problems.append(f"HTTP node {node['name']!r} contains an Authorization header value")
    for node in regular:
        if node["type"] not in ("n8n-nodes-base.stickyNote",) and not str(node.get("name") or "").strip():
            problems.append("every node needs a purpose name")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the ISS position monitor n8n template JSON.")
    parser.add_argument("path", nargs="?", default=str(DEFAULT_WORKFLOW))
    args = parser.parse_args(argv)
    workflow = json.loads(pathlib.Path(args.path).read_text(encoding="utf-8"))
    if not valid_n8n(workflow):
        print("invalid n8n workflow structure", file=sys.stderr)
        return 1
    problems = validate_n8n_template(workflow)
    if problems:
        for problem in problems:
            print(f"problem: {problem}", file=sys.stderr)
        return 1
    print(f"ok: {workflow['name']} passes valid_n8n() and validate_n8n_template()")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
