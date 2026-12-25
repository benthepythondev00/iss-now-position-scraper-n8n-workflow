# Launch week: Track the ISS overhead with Apify, Slack and Google Sheets (n8n Community Templates / github)

Date: 2026-12-25

## Day 1

- Engine job publishes `benthepythondev00/iss-now-position-scraper-n8n-workflow`, pushes the verified bundle, creates the `v1.0.0` release for the GitHub Action, reads back the raw README, workflow JSON, `action.yml`, runner, validator, snapshot, examples and `llms.txt`, and records the verified live URL through the job `record_route` callback with `channel: n8n_community_templates`.
- Engine job adds repository topics for `n8n`, `n8n-workflow`, `iss`, `iss-tracker`, `international-space-station`, `apify`, `slack`, `google-sheets`, `github-actions` and `workflow-automation`.
- n8n Creator Hub submission is staged only and not made: the public creator API on 25 December 2026 returned `workflowsCount: 0` and `verified: false` for `benthepythondev`, the brief lists a verified creator profile as a prerequisite, the n8n docs say new creators submit one template at a time through the Creator portal, and Ben recorded on 2026-10-06 that n8n library submissions are skipped. The workflow JSON follows the documented sticky note, secrets and naming rules and passes `valid_n8n()` plus `validate_n8n_template()` so it can be imported or submitted when that decision changes.

## Day 2-3

- Engine job reads GitHub repository traffic (views, clones), stars, forks and release downloads for `iss-now-position-scraper-n8n-workflow`.
- Draft for Ben only: one short factual reply in an n8n community or ISS tracking thread where someone asks how to log ISS positions or alert on overhead passes, disclosing authorship and linking the repository. No unsolicited posts, no fake reviews and no n8n template submission.
- Engine job watches Apify Actor runs for `iss-now-position-scraper` and refreshes the real-run example and README run date after later successful runs.

## Day 4-7

- Engine job compares the Apify Actor run count for `iss-now-position-scraper` with the day 1 baseline (129 total runs, 2 total users, 1 monthly user, 29 successful public runs in the last 30 days and 0 failures on 25 December 2026) to check for referral runs.
- Engine job refreshes `data/actor.json` if Apify pricing or metadata drifts.
- Engine job answers any GitHub issue about setup or import problems and fixes the workflow JSON, runner or CSV output if a real import error is reported.

## Measure

- GitHub repository views: at least 40 by day 7
- GitHub clones and release downloads: at least 8 by day 7
- New Apify runs for `iss-now-position-scraper`: at least 1 attributable to the repository by day 7
- Workflow import or CLI failures reported: 0 unresolved by day 7
- n8n template views: not measured until the Creator Hub submission is allowed and approved
