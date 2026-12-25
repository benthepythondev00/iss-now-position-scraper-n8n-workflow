# ISS Position Monitor with n8n, Slack and Google Sheets

This repository contains an importable **n8n workflow** and a matching **GitHub Action** that run the [ISS Now Position Scraper](https://apify.com/benthepythondev/iss-now-position-scraper) Apify Actor on a schedule, turn each live position snapshot into a flat row with observer distance, compass bearing, overhead status, pass transition and ground speed, log every new snapshot to Google Sheets and send a Slack alert when the International Space Station is inside your overhead radius. It is built for space enthusiasts, educators, makers, planetarium teams and automation builders who want a scheduled ISS position log or an overhead alert without an N2YO, OpenWeatherMap, map or LLM API key.

The workflow needs one Apify API token and n8n workflow static data. It needs no database, no extra API key and no community node installation. The Actor reads the public Open Notify ISS position feed, and this repository wraps that already-listed Actor without adding new scraping code. The default schedule runs every 10 minutes, converts the Actor's string coordinates into numbers, skips duplicate timestamps and stale readings, and writes one row per new snapshot.

## What is in this repository

- `workflows/iss-now-position-monitor.json`: importable n8n workflow with one yellow overview sticky note, four neutral section notes, a Set node for every monitor setting, one HTTP Request to the Actor run-sync endpoint with Header Auth, a Code node that validates the snapshot and computes distance, bearing, compass direction, overhead transition, ground speed, heading and alert cooldown, an IF node, a Slack webhook node and a Google Sheets append node.
- `action.yml` and `scripts/run_iss_position.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, keep state in a JSON file, write a JSON array, a CSV export and a plain-text digest, and post the overhead alert to an optional Slack webhook.
- `scripts/validate_n8n_template.py`: `valid_n8n()` and `validate_n8n_template()` checks for workflow structure, sticky notes, layout, Set node settings and token-free credentials.
- `examples/real-run.json`: the real row returned by the live Actor run `35SdoIf3kJffccymX` on 25 December 2026 for the input `{"maxResults": 1}`.
- `examples/input-real-run.json`: the input used for that live run.
- `data/actor.json`: snapshot of the public Apify Store metadata and active pricing events, checked by `scripts/generate_snapshot.py --check`.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the mock Apify and Slack endpoints, the committed real run, the validator and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create a free Apify account and copy an API token from [Apify Console integrations](https://console.apify.com/account/integrations). One default workflow run costs about $0.00305 on the Free plan, so a free account is enough to test it.
2. In n8n, create an **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never paste a token into the workflow JSON.
3. Create a new n8n workflow, choose **Import from File** and select `workflows/iss-now-position-monitor.json`.
4. Open **Set monitor settings** and edit `observerLatitude`, `observerLongitude`, `overheadRadiusKm`, `alertCooldownMinutes`, `maxSnapshotAgeSeconds` and `slackWebhookUrl`. The defaults use London coordinates (51.5074, -0.1278), a 1000 km overhead radius, a 30 minute alert cooldown, a 900 second freshness limit and a placeholder Slack webhook.
5. Select your Header Auth credential on **Get live ISS position**.
6. Replace the Slack webhook URL in **Set monitor settings** and the Google Sheet ID on **Append to ISS position log**, or disable either destination node if you only need one.
7. Click **Execute workflow** once to confirm the row, then activate **Every 10 minutes**.

If the Actor returns no valid row, or the snapshot is older than `maxSnapshotAgeSeconds`, or its timestamp matches the previous run, the Code node returns no items and both the Slack and Google Sheets nodes are skipped.

## Monitor settings

| Setting | Default | What it does |
|---|---|---|
| `observerLatitude` | `51.5074` | Observer latitude in decimal degrees from -90 to 90. Used to compute distance and bearing to the ISS. |
| `observerLongitude` | `-0.1278` | Observer longitude in decimal degrees from -180 to 180. Used to compute distance and bearing to the ISS. |
| `overheadRadiusKm` | `1000` | Great-circle distance in kilometers under which the ISS counts as overhead, from 1 to 20000. |
| `alertCooldownMinutes` | `30` | Minimum minutes between Slack alerts while the ISS stays inside the overhead radius, from 1 to 1440. |
| `maxSnapshotAgeSeconds` | `900` | Readings whose source timestamp is older than this many seconds are skipped, from 30 to 86400. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack alert**. |

The Actor input schema accepts only `maxResults`. The workflow sends `{"maxResults": 1}`. A larger value does not produce more rows because the Open Notify feed returns one current position per request. The default keeps each run to one start event and one saved result event.

## Output fields

Each new snapshot becomes one flat row for Google Sheets, JSON, CSV and the digest. The example values come from the live run `35SdoIf3kJffccymX` on 25 December 2026 with the default London observer.

| Field | Example from the live run |
|---|---|
| `timestamp` | `1798216377` |
| `observed_at` | `2026-12-25T16:32:57Z` |
| `latitude` | `14.3227` |
| `longitude` | `98.6206` |
| `message` | `success` |
| `source` | `Open Notify ISS` |
| `scraped_at` | `2026-12-25T16:32:57.821275+00:00` |
| `observer_latitude` | `51.5074` |
| `observer_longitude` | `-0.1278` |
| `distance_km` | `9357.2` |
| `bearing_deg` | `74.3` |
| `bearing_compass` | `E` |
| `overhead` | `false` |
| `overhead_transition` | `outside` |
| `alert_due` | `false` |
| `position_age_seconds` | `4` |
| `speed_kmh` | `null` on the first snapshot, then rounded km/h since the previous snapshot |
| `heading_deg` | `null` on the first snapshot, then rounded initial bearing from the previous position |
| `tracked_positions` | `1` |
| `alert_message` | empty string unless `alert_due` is true |

The Actor returns `latitude` and `longitude` as strings such as `"14.3227"`. The Code node and runner convert them to numbers, keep the timestamp as integer Unix seconds, and format `observed_at` as UTC ISO 8601.

## How proximity and alerts work

The Code node stores its state in n8n workflow static data under `issPositionsSeen`: the last accepted timestamp, the last position and overhead flag, the last alert time and the count of tracked positions. The GitHub Action stores the same shape in a JSON state file.

- **Distance** is the haversine great-circle distance in kilometers between the observer coordinates and the ISS position, rounded to one decimal.
- **Bearing** is the initial compass bearing in degrees from the observer to the ISS, rounded to one decimal, plus an 8-point compass label (`N`, `NE`, `E`, `SE`, `S`, `SW`, `W`, `NW`).
- **Overhead** is true when the distance is less than or equal to `overheadRadiusKm`. This is a ground distance check, not an elevation angle or a visibility prediction.
- **Pass transition** is `entered` when the current snapshot is overhead and the previous snapshot was not, `inside` when both are overhead, `left` when the previous snapshot was overhead and the current one is not, and `outside` otherwise.
- **Alert cooldown** allows one Slack alert per `alertCooldownMinutes`. While the station stays inside the radius, later runs log rows without repeating the alert until the cooldown has passed.
- **Ground speed and heading** are computed only when a previous snapshot exists and the timestamp difference is between 1 and 3600 seconds. The reported speed is the distance traveled along the great circle divided by elapsed hours.
- **Duplicate and stale protection** skips a snapshot whose timestamp equals the last accepted timestamp and skips readings older than `maxSnapshotAgeSeconds`. Invalid coordinates are ignored.

If the source returns an empty array, the `no_results` marker, an HTTP error or an Actor error object, the Code node returns no items and the downstream nodes do not run.

## GitHub Action

The same repository ships a composite GitHub Action for scheduled or CI runs without n8n:

```yaml
name: ISS position monitor

on:
  schedule:
    - cron: "*/10 * * * *"
  workflow_dispatch:

jobs:
  iss:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: benthepythondev00/iss-now-position-scraper-n8n-workflow@v1.0.0
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          observer_latitude: "51.5074"
          observer_longitude: "-0.1278"
          overhead_radius_km: "1000"
          alert_cooldown_minutes: "30"
          max_snapshot_age_seconds: "900"
          max_results: "1"
          state_file: iss-position-state.json
          output_path: iss-position.json
          csv_output: iss-position.csv
          digest_output: iss-position-digest.txt
          slack_webhook_url: ${{ secrets.SLACK_WEBHOOK_URL }}
```

The Action writes the JSON array to `output_path`, an optional CSV to `csv_output`, an optional digest to `digest_output`, and exposes `count`, `alert_due`, `overhead`, `distance_km`, `digest` and `output_path` as outputs. Commit the state file or cache it between workflow runs so later runs report ground speed and respect the alert cooldown. Leave `slack_webhook_url` empty to skip Slack. GitHub Actions cron runs on a best-effort schedule and can be delayed at busy times.

Run the same runner locally with Python 3.9 or newer:

```bash
APIFY_TOKEN=your_token python3 scripts/run_iss_position.py \
  --observer-latitude 51.5074 \
  --observer-longitude -0.1278 \
  --overhead-radius-km 1000 \
  --alert-cooldown-minutes 30 \
  --max-snapshot-age-seconds 900 \
  --state-file iss-position-state.json \
  --output iss-position.json \
  --csv-output iss-position.csv \
  --digest-output iss-position-digest.txt
```

Add `--dry-run` to print the Actor input and settings without making a request. Add `--probe` to send the `X-IE-Probe: 1` header during live QA checks. Add `--slack-webhook-url` to post the alert when `alert_due` is true.

## Cost

The workflow and runner code are MIT licensed and free. Apify bills the Actor separately under pay-per-event pricing. On 25 December 2026 the [ISS Now Position Scraper page](https://apify.com/benthepythondev/iss-now-position-scraper) listed the Actor from $2.40 per 1,000 results. The active pricing events on that date were $0.00005 per run start and $0.003 per saved result on the Free plan, with lower per-result tiers on Bronze ($0.0027), Silver ($0.00255) and Gold ($0.0024), and lower start tiers on Bronze ($0.000045), Silver ($0.0000425) and Gold ($0.00004).

Each scheduled run sends `{"maxResults": 1}` and normally saves one row, so the default run costs about $0.00305 on the Free plan or $0.00244 on Gold. Every 10 minutes is 144 runs a day, or 4,320 runs per 30 days: about $13.18 per 30 days on the Free plan and about $10.54 on Gold if left on around the clock. Every 30 minutes costs about $4.39 per 30 days on the Free plan, and every 5 minutes costs about $26.35 per 30 days. The live run `35SdoIf3kJffccymX` on 25 December 2026 completed in about 14 seconds. Check the [Actor page](https://apify.com/benthepythondev/iss-now-position-scraper) for current rates before leaving a schedule on.

## Data source and terms

The Actor calls the public Open Notify ISS current location endpoint (`http://api.open-notify.org/iss-now.json`, served over HTTP). The [Open Notify API documentation on Read the Docs](https://open-notify-api.readthedocs.io/en/latest/iss_location.html) and the [Open Notify ISS current location documentation](http://open-notify.org/Open-Notify-API/ISS-Location-Now/) describe the response and ask clients to poll about once every 5 seconds: "A single client should try and keep polling to about once every 5 seconds." The Open Notify site footer states: "This site is licensed under a Creative Commons Attribution 3.0 Unported License." The [Open-Notify-API source code repository](https://github.com/open-notify/Open-Notify-API) carries a GPL-3.0 license; this repository does not copy or redistribute that source code, it calls the listed Apify Actor. Rows keep the `source` field `Open Notify ISS` so attribution travels with the data. Open Notify is an independent open-source project and is not affiliated with or endorsed by NASA or this repository; ISS position data comes from NORAD and NASA tracking sources.

The workflow does not call Open Notify directly. It calls the listed Apify Actor, which handles retries and normalization. The workflow adds no new scraping code. Keep schedules modest, check the current Open Notify terms and the [Actor page](https://apify.com/benthepythondev/iss-now-position-scraper) before increasing volume, and do not present this project as an official NASA, NORAD or Open Notify service.

Position accuracy is limited by the upstream feed. The Open Notify documentation notes that uncertainty in the ISS position model is usually larger than one second and that the position is calculated once per second. The Actor returns only the current latitude, longitude, Unix timestamp and source fields. This workflow does not provide altitude, velocity, footprint, visibility, solar position, rise and peak pass times, cloud cover or elevation above the horizon. The `speed_kmh` and `heading_deg` values are computed between two accepted snapshots and are only as accurate as the interval and the source positions. n8n workflow static data is stored per execution instance and is not shared across queue-mode workers, so run this workflow on a single main instance or use the GitHub Action state file when queue mode runs multiple workers.

## Compared with other ISS options

| Option | What it offers on 25 December 2026 | How this repository differs |
|---|---|---|
| [zerobreak/iss-location-tracker](https://apify.com/zerobreak/iss-location-tracker) | 2 total users, 1 monthly user; from $2.99 per 1,000 results ($0.00599 per result on Free); no ratings; 14 of 18 public runs succeeded in 30 days with 4 timed out; returns latitude, longitude, altitude, velocity, visibility, footprint, solar position and timestamp. | Ships an importable n8n workflow and GitHub Action with observer distance and bearing, overhead transition, alert cooldown, duplicate and stale protection, Slack alerts and Google Sheets rows. zerobreak returns altitude, velocity, visibility and solar fields that this Actor does not return. |
| [naimurhasanrwd/wheretheiss-satellite-scraper](https://apify.com/naimurhasanrwd/wheretheiss-satellite-scraper) | 2 total users, 1 monthly user; from $0.20 per 1,000 results returned ($0.0002 per result, $0.00005 start); no ratings; 28 of 28 public runs succeeded in 30 days; calls the Where the ISS at? API and returns altitude, velocity, footprint, visibility and solar position. | Adds n8n and GitHub Action delivery, observer proximity, alert cooldown, Google Sheets log and Slack alert around our Actor. naimurhasanrwd costs less per row and returns altitude, velocity, footprint and visibility fields. |
| [arjs1000/satellite-passes-overhead](https://apify.com/arjs1000/satellite-passes-overhead) | 2 total users, 1 monthly user; $0.0015 per location query and $0.005 per wide scan plus a start event; no ratings; 29 of 29 public runs succeeded in 30 days; returns rise, peak and set pass times, compass directions, naked-eye visibility and cloud cover for ISS, Tiangong, Hubble and other tracked objects. | Focuses on live position snapshots with distance, bearing, overhead transition and a Sheets plus Slack workflow. arjs1000 leads on future pass predictions, multi-satellite objects and cloud cover, which this Actor does not provide. |
| [parseforge/iss-current-location-scraper](https://apify.com/parseforge/iss-current-location-scraper) | 2 total users, 1 monthly user; from $10.00 per 1,000 result items ($0.01333 per result on Free); no ratings; 29 of 29 public runs succeeded in 30 days; returns altitude, velocity, footprint, unit conversion and timed snapshot sequences. | Provides tested n8n and GitHub Action monitoring with overhead alerts, cooldown and Google Sheets at a lower per-row price. parseforge offers altitude, velocity, footprint, unit selection and multi-snapshot runs that this Actor does not expose. |
| [n8n template 1069](https://n8n.io/workflows/1069-send-location-updates-of-the-iss-to-a-topic-in-mqtt/) | Free template by harshil1712, created 4 May 2021, 2,623 views, 5 nodes; schedules every minute, calls wheretheiss.at directly and publishes to MQTT. | Our workflow wraps a listed Apify Actor with one token, computes observer distance, bearing, overhead transition, cooldown and ground speed, and sends Slack plus Google Sheets rows. Template 1069 needs no token and targets MQTT rather than Slack or Sheets. |
| [n8n template 11470](https://n8n.io/workflows/11470-real-time-iss-overhead-alert-with-weather-check-and-multi-channel-notifications/) | Free template by kaori, created 4 December 2025, 182 views, 55 nodes; uses Open Notify and N2YO with API keys plus OpenWeatherMap and an LLM node to alert through Discord, Telegram, Gmail and Slack and log to Google Sheets. | Our workflow has 8 nodes, needs only one Apify token and no N2YO, weather or LLM keys, and adds duplicate timestamp and stale reading protection plus alert cooldown. Template 11470 adds weather conditions, crew trivia and pass predictions. |
| [n8n template 9320](https://n8n.io/workflows/9320-get-real-time-international-space-station-visibility-alerts-with-n2yo-and-telegram/) | Free template by iamvaar, created 6 October 2025, 82 views, 6 nodes; uses an N2YO API key and Telegram alerts for visibility windows. | Our workflow needs no N2YO key, uses Header Auth with an Apify token, logs positions to Google Sheets and computes live distance and bearing. Template 9320 targets N2YO visibility alerts through Telegram. |

## FAQ

### What does the workflow return?

One flat row per new ISS position snapshot with the Unix timestamp, UTC observed time, latitude, longitude, source message, scrape time, observer coordinates, distance in kilometers, bearing in degrees, 8-point compass direction, overhead flag, pass transition, alert flag, reading age, ground speed and heading since the previous snapshot, tracked position count and alert message.

### Does it need an Open Notify or N2YO API key?

No. The only external credential is an Apify API token in an n8n Header Auth credential. The Actor reads the public Open Notify feed. No login, cookie, database, LLM key, weather key or map key is required.

### How much does a run cost?

Apify pay-per-event pricing applies: a start event plus one per-result event for each saved row. On 25 December 2026 the Free plan rate was $0.00005 per run start and $0.003 per saved result, and the Store page listed the Actor from $2.40 per 1,000 results. With the default `maxResults` of 1, one run costs about $0.00305 on the Free plan. See the [Actor page](https://apify.com/benthepythondev/iss-now-position-scraper) for current prices and plan discounts.

### How often should the schedule run?

Every 10 minutes is the default because it catches many overhead windows at about $13.18 per 30 days on the Free plan. Use every 5 minutes for tighter pass coverage at about $26.35 per 30 days, or every 30 minutes for a cheaper position log at about $4.39 per 30 days. The ISS orbits Earth about every 90 minutes, and a short overhead window can fall between scheduled runs.

### What counts as overhead?

The ISS is overhead when the great-circle distance from your observer coordinates to the station's ground position is less than or equal to `overheadRadiusKm`. This is a ground distance rule, not an elevation angle above the horizon and not a naked-eye visibility prediction.

### Why did a run produce no row?

The Code node returns no items when the Actor response is empty, contains the `no_results` marker, carries an HTTP or Actor error, has no valid timestamp or coordinates, repeats the previous timestamp, or is older than `maxSnapshotAgeSeconds`. This prevents duplicate Google Sheets rows and alerts from stale readings.

### Why does the Slack alert not fire on every overhead run?

The workflow alerts at most once per `alertCooldownMinutes` while the ISS stays inside the radius. The first run that enters the radius sends an alert and stores the time in `issPositionsSeen.last_alert_at`. Later runs log rows and report `inside` until the cooldown passes or the station leaves the radius.

### Can I run it from GitHub Actions without n8n?

Yes. Use `benthepythondev00/iss-now-position-scraper-n8n-workflow@v1.0.0` with an Apify token, observer coordinates, radius, cooldown, state file, output paths and an optional Slack webhook URL. The Action writes a JSON array, an optional CSV and a plain-text digest and exposes counts and distance as outputs.

### Why use the HTTP Request node instead of the Apify n8n node?

The built-in HTTP Request node calls the synchronous `run-sync-get-dataset-items` endpoint and needs no community node install. The community Apify n8n node has public reports of run status polling failures, error output routing bugs, duplicate output items and runs that continue after an n8n abort ([n8n issue 46896](https://github.com/n8n-io/n8n/issues/46896), [n8n issue 28095](https://github.com/n8n-io/n8n/issues/28095), [n8n issue 26571](https://github.com/n8n-io/n8n/issues/26571), [n8n issue 25236](https://github.com/n8n-io/n8n/issues/25236)).

### Why is the source position sometimes a few minutes off?

Open Notify notes that uncertainty in its ISS position model is usually larger than one second and that the position is calculated once per second. Open Notify issue 43 reports observations several minutes early when compared with another tracker, and the Open Notify project has open maintenance and HTTPS requests ([issue 43](https://github.com/open-notify/Open-Notify-API/issues/43), [issue 40](https://github.com/open-notify/Open-Notify-API/issues/40), [issue 39](https://github.com/open-notify/Open-Notify-API/issues/39)). Use this workflow for position logging and rough overhead alerts, and check an official or pass-prediction source when timing matters.

### Does it work with multiple observers or satellites?

One workflow run uses one observer point. Duplicate the workflow or create a second action step for another observer. The Actor tracks the International Space Station only and does not return Tiangong, Hubble or other satellites.

### Is this an official NASA, NORAD or Open Notify project?

No. NASA, NORAD and Open Notify are not affiliated with this repository. Open Notify is an independent open-source project and its site is licensed under Creative Commons Attribution 3.0 Unported. This repository is an independent Apify Actor integration.

## Verification

```bash
python3 scripts/validate_n8n_template.py
python3 -m unittest discover -s tests -v
node tests/workflow_code_harness.mjs
python3 scripts/generate_snapshot.py --check
```

The test suite validates the workflow structure, sticky note rules, setting defaults, input mapping, neverError response handling, Code node distance, bearing, speed, overhead transition, cooldown, duplicate and stale protection, mock Apify and Slack requests, empty and error paths, the committed real run, the live Actor snapshot, docs and prohibited-link checks. The workflow JSON was checked with the structural validator and both Code node paths run in a Node 22 harness. A live n8n import was not available on the build host, so test the import in your own n8n instance before reuse.

## Attribution

Built on the **ISS Now Position Scraper** Actor by benthepythondev on Apify: [https://apify.com/benthepythondev/iss-now-position-scraper](https://apify.com/benthepythondev/iss-now-position-scraper). Use the Actor page for the live input schema, output schema and pricing. ISS position data comes from Open Notify, which is licensed under Creative Commons Attribution 3.0 Unported and derives its data from public NORAD and NASA tracking sources. This repository is an independent automation package and is not affiliated with or endorsed by NASA, NORAD or Open Notify.
