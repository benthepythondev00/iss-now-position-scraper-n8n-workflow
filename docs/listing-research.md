# Listing research: Track the ISS overhead with Apify, Slack and Google Sheets (n8n Community Templates / github)

Date: 2026-12-25
Store: n8n Community Templates (staged Creator Hub template) and github (public workflow repository)

## Search terms

- `iss`: rank before: #11 of 100 on the Apify Store API (2026-12-25, `benthepythondev/iss-now-position-scraper`); n8n template search: not found of 88 workflows
- `iss now`: rank before: #26 of 100 on the Apify Store API (2026-12-25); n8n template search: not found of 10 workflows
- `iss position`: rank before: not found of 100 on the Apify Store API (2026-12-25); n8n template search: not found of 6 workflows
- `iss tracker`: rank before: not found of 100 on the Apify Store API (2026-12-25); n8n template search: not found of 10 workflows
- `iss overhead`: rank before: n8n template search: not found of 1 workflow (template 11470); Apify Store search `space station iss`: not found of 100
- `iss n8n workflow`: rank before: not found of 38 repositories (GitHub search 2026-12-25); target repository `benthepythondev00/iss-now-position-scraper-n8n-workflow` was free (HTTP 404)

## Rivals

- [zerobreak/iss-location-tracker](https://apify.com/zerobreak/iss-location-tracker): "ISS Location Tracker is a Python tool to extract live latitude, longitude, timestamps, and orbital telemetry data from the Open Notify API."; from $2.99 per 1,000 results ($0.00599 per result on Free); 2 total users, 1 monthly user, no ratings, 4 of 18 public runs timed out in 30 days; leads with latitude, longitude, altitude, velocity, visibility, footprint, solar position and timestamp.
- [naimurhasanrwd/wheretheiss-satellite-scraper](https://apify.com/naimurhasanrwd/wheretheiss-satellite-scraper): "Pull the live position, altitude and velocity of the ISS and other tracked satellites via the public Where the ISS at? API. No login, no proxy, no browser."; from $0.20 per 1,000 results returned ($0.0002 per result, $0.00005 start); 2 total users, 1 monthly user, no ratings, 28 of 28 public runs succeeded in 30 days; leads with altitude, velocity, footprint, visibility and solar coordinates.
- [arjs1000/satellite-passes-overhead](https://apify.com/arjs1000/satellite-passes-overhead): "When will the ISS, Tiangong, Hubble or any tracked satellite pass over a place, and will the sky be clear enough to see it? Rise, peak and set times, compass directions, naked-eye visibility and a cloud forecast."; $0.0015 per location query and $0.005 per wide scan plus a start event; 2 total users, 1 monthly user, no ratings, 29 of 29 public runs succeeded in 30 days; leads with future pass predictions for up to 200 objects and cloud cover.
- [parseforge/iss-current-location-scraper](https://apify.com/parseforge/iss-current-location-scraper): "Collects live position snapshots for the International Space Station and returns each one as a flat row with coordinates, altitude, velocity, footprint, and a UTC timestamp."; from $10.00 per 1,000 result items ($0.01333 per result on Free); 2 total users, 1 monthly user, no ratings, 29 of 29 public runs succeeded in 30 days; leads with unit conversion, altitude, velocity, footprint and timed multi-snapshot sequences.
- [n8n template 1069](https://n8n.io/workflows/1069-send-location-updates-of-the-iss-to-a-topic-in-mqtt/): "Send location updates of the ISS to a topic in MQTT"; free template by harshil1712, created 4 May 2021, 2,623 views, 5 nodes; leads with a one-minute schedule, a direct wheretheiss.at request and an MQTT publish.
- [n8n template 11470](https://n8n.io/workflows/11470-real-time-iss-overhead-alert-with-weather-check-and-multi-channel-notifications/): "Real-time ISS overhead alert with weather check and multi-channel notifications"; free template by kaori, created 4 December 2025, 182 views, 55 nodes; leads with N2YO pass predictions and Open Notify positions plus OpenWeatherMap, an LLM trivia step, Discord, Telegram, Gmail, Slack, Google Calendar and Google Sheets on credentials for N2YO, OpenWeatherMap and OpenAI.

## Applied

- Title: workflow `Track the ISS overhead with Apify, Slack and Google Sheets`; repository README `ISS Position Monitor with n8n, Slack and Google Sheets`
- Repository: `benthepythondev00/iss-now-position-scraper-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/iss-now-position-scraper-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the ISS Now Position Scraper Apify Actor on a schedule, compute observer distance, compass bearing, overhead status, pass transition and ground speed, log every new snapshot to Google Sheets and send a Slack alert when the ISS is inside your overhead radius.
- Description: leads with the concrete output fields (`timestamp`, `observed_at`, `latitude`, `longitude`, `message`, `source`, `scraped_at`, `observer_latitude`, `observer_longitude`, `distance_km`, `bearing_deg`, `bearing_compass`, `overhead`, `overhead_transition`, `alert_due`, `position_age_seconds`, `speed_kmh`, `heading_deg`, `tracked_positions`, `alert_message`), both delivery paths (n8n and GitHub Action), the 8-node workflow, duplicate timestamp and stale snapshot protection, alert cooldown, dated Apify cost math and an FAQ. It states plainly what the Actor does not return (altitude, velocity, footprint, visibility, pass predictions, cloud cover).
- Why: the four ISS Actors return position rows but ship no n8n workflow or GitHub Action; the top n8n ISS templates call wheretheiss.at directly for MQTT, BigQuery, SQS or similar destinations, and the one nearby-satellite alert template needs N2YO, OpenWeatherMap and OpenAI credentials across 55 nodes. This package gives the listed Apify Actor a focused 8-node workflow with one Apify token, tested distance and bearing math, overhead transition and cooldown logic, Google Sheets logging, Slack alerts and a self-contained GitHub Action. n8n Creator Hub submission is staged only because the creator profile has `workflowsCount: 0` and `verified: false` on 2026-12-25, the brief lists a verified creator profile as a prerequisite, and Ben recorded on 2026-10-06 that n8n library submissions are skipped.

## Feature baseline

- Live ISS position row with latitude, longitude and timestamp: baseline (7 of 7 rival pages: the four Actors return position rows and all three n8n templates read position feeds); ours: yes, tested by `test_committed_real_run_and_snapshot`, `test_runner_parse_snapshot` and `test_code_node_harness`
- Scheduled polling: baseline (7 of 7: the three n8n templates use a Schedule Trigger and the Actors can be scheduled with Apify Schedules or called by a scheduler); ours: yes, `Every 10 minutes` Schedule Trigger and a GitHub Actions cron example, tested by `test_workflow_shape`
- Flat dataset rows for automation: baseline (4 of 4 Actors return dataset rows); ours: yes, tested by `test_runner_parse_snapshot` and the committed live row
- A single credential, with no source API key: baseline (4 of 4 Actors need no source key and templates 1069, 1049 and 880 use keyless wheretheiss.at; templates 11470 and 9320 require N2YO API keys and 11470 also OpenWeatherMap and OpenAI); ours: yes, one Apify token in Header Auth, tested by `test_http_node_maps_inputs_to_actor` and the live run
- Source attribution: baseline (4 of 4 Actors carry a source field; template 1069 uses wheretheiss.at); ours: yes, `source` is `Open Notify ISS` in the live row and stays in every output row
- Altitude, velocity and footprint fields: baseline (3 of 4 Actor rivals: zerobreak, naimurhasanrwd and parseforge); ours: missing, the Open Notify position row has no altitude, velocity, footprint or visibility
- Future pass predictions with rise, peak, set times and cloud cover: baseline (2 of 7 rivals: arjs1000 and template 11470; template 9320 adds N2YO visibility windows); ours: missing, the workflow monitors live positions rather than future pass windows
- Observer distance and compass bearing: baseline (1 of 7 rivals, template 11470, computes distance and direction; the four Actors and the other two templates return raw coordinates or pass directions); ours: yes, tested by `test_code_node_harness` and `test_runner_evaluate_snapshot`
- Google Sheets position log: baseline (1 of 7 rivals, template 11470 logs observations to Google Sheets; the four Actors export dataset formats); ours: yes, configured in the workflow JSON and checked by `test_http_node_maps_inputs_to_actor`
- Slack notifications: baseline (1 of 7 rivals, template 11470 sends Slack among other channels; template 1069 uses MQTT, 1049 BigQuery and 9320 Telegram); ours: yes, configured in the workflow JSON and tested against a mock webhook by `test_cli_against_mock_apify_and_slack` and `test_workflow_shape`
- Overhead pass transition and alert cooldown in workflow state: differentiator (0 of 7 rival pages document `entered`, `inside`, `left` and `outside` states or a cooldown between repeated alerts); ours: yes, tested by `test_code_node_harness` and `test_runner_evaluate_snapshot`
- Duplicate timestamp and stale snapshot protection: differentiator (0 of 7 rival pages document skipping a repeated source timestamp or readings older than a freshness limit); ours: yes, tested by `test_code_node_harness` and `test_runner_evaluate_snapshot`
- Ground speed and heading between consecutive snapshots: differentiator (0 of 7 rival pages document computing speed and heading from two consecutive live snapshots; Actors return instantaneous fields or pass predictions); ours: yes, tested by `test_code_node_harness` and `test_runner_evaluate_snapshot`
- GitHub Action with state file, JSON, CSV, digest and optional Slack: differentiator (0 of 7 rivals ship a GitHub Action); ours: yes, tested by `test_cli_against_mock_apify_and_slack` and `test_docs_and_metadata`

## AI search (GEO/AEO)

- "Is there an n8n workflow for the ISS Now Position Scraper Apify Actor?": answered by the README title, intro, `## Quick start in n8n` and the workflow JSON in `workflows/iss-now-position-monitor.json`.
- "How do I get a Slack alert when the ISS is overhead in n8n?": answered by the README `## Quick start in n8n`, `## How proximity and alerts work` and FAQ "Why does the Slack alert not fire on every overhead run?".
- "Does the ISS Now Position Scraper need an Open Notify or N2YO API key?": answered by the README `## Data source and terms` and FAQ "Does it need an Open Notify or N2YO API key?".
- "How much does the ISS Now Position Scraper cost per run on a 10-minute schedule?": answered by the README `## Cost` with the dated $2.40 per 1,000 results Store price, $0.00005 start and $0.003 per saved result, $0.00305 per run and $13.18 per 30 days.
- "What fields does the ISS Now Position Scraper return for the ISS position?": answered by the README `## Output fields` table with the live row `35SdoIf3kJffccymX` from 25 December 2026.
- "Can I log ISS positions to Google Sheets and alert Slack without n8n?": answered by the README `## GitHub Action` section, `action.yml` and FAQ "Can I run it from GitHub Actions without n8n?".

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
