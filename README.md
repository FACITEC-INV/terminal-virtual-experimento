# Virtual water quality terminal

## Matching original readings with the remote export

Save the virtual terminal data exported from the remote server as
`remote_virtual_data.csv` in the experiment directory, then run:

```powershell
python pair_measurements.py results/<experiment-directory>
```

Matching uses the device UUID and exact timestamp. Remote timestamps without a
time zone are interpreted using the `simulation_start` offset in the experiment's
`config_snapshot.json`. Rows are not matched by position or measurement values.
Original UUID identifiers and remote numeric identifiers are preserved separately.
The script checks all six parameters using decimal arithmetic and compares
`lote_id` against SQLite in read-only mode. Duplicate keys are reported as ambiguous.
A new `pairing_*` directory contains the details, summary, unmatched original and
remote readings, and ambiguous keys. Input files and M3 are not modified.

## Conductivity and TDS: stable scenario

The conductivity center is 350 microS/cm, with simulated bounds of 330-370.
TDS is derived using a factor of 0.5: a center of 175 ppm and bounds of 165-185 ppm.
These narrow bounds are a scenario choice, not regulatory values or a universal
drinking water range. The generator gently returns toward the center, so it does
not necessarily cover the full configured range. The TDS/conductivity relationship
is a configurable approximation, not an independent measurement. Other parameters
and historical data are preserved.

References consulted: the EPA describes typical conductivity in US drinking water
as 50 to 1500 microS/cm in its distribution system indicators report:
https://www.epa.gov/sites/default/files/2021-05/documents/issuepaper_tcr_indicators_posted.pdf
The WHO generally describes good taste acceptability below approximately
600 mg/L TDS; this alone does not establish drinking water safety:
https://cdn.who.int/media/docs/default-source/wash-documents/water-safety-and-quality/dwq-guidelines-4/gdwq_4ed_with_third-addenda_acceptability-aspects.pdf

## Operating modes: simulated clock and sequential execution

Set `simulation_start` in `config.json` to choose the first reading's date and time,
for example `"simulation_start": "2026-12-23T06:00:00-03:00"`.
`"2026-12-23T06:00:00"` is also accepted and interpreted in the computer's local
time zone. With `null` or an empty string, the actual startup time is used.
Both date and time are required; a date alone is insufficient. This option only
affects simulated mode: it does not schedule or delay process startup. Subsequent
readings advance every 7 seconds from that timestamp over the configured 12
simulated hours. The summary separates `simulation_start` from the experiment's
actual `start` time.

The configuration uses `time_mode: "simulated"`. Reading timestamps are calculated
by adding 0, 7, 14, 21... seconds to the initial time. There are no real acquisition
waits: a batch is sent whenever the configured synchronization interval elapses,
its response is awaited, and generation continues until the next transmission.
The published configuration uses `sync_seconds: 120`; earlier examples used 300.
Acquisition does not run concurrently with requests. When two events coincide,
acquisition happens first, followed by transmission. Retries preserve `loteId`
and batch contents. In this mode, `duration_seconds` means **simulated** seconds;
`null` continues until Ctrl+C and can quickly produce many readings and requests.
HTTP events and timing remain real so requests can be measured; only acquisition
timestamps and event scheduling are simulated. The summary reports the mode, real
duration, and simulated duration. The observed acquisition interval describes
generated timestamps, not physical sampling periodicity. Acquisition-to-confirmation
time is not calculated by mixing simulated timestamps with real times. Reading
timestamps may be in the future relative to the server.

To restore the original threaded execution with real waits, set `time_mode: "real"`.
The real-time interval descriptions below apply to that mode. Historical checks
in `VALIDATION.md` also refer to real mode.

M1 and M2 are implemented independently in Python 3.10+, with no external
dependencies. All values are **synthetic**, not physical measurements or regulatory
limits. No contamination events, lost acknowledgments, or induced failures are
part of the experiment.

M1 generates values using a bounded random walk with gentle mean reversion and a
configurable seed. TDS = conductivity * 0.5, and dissolved oxygen has an approximate
inverse relationship with temperature. Ranges and centers are in `config.json`.
Temperature and oxygen do not represent a calibrated thermodynamic model.
The in-memory `readline()` interface emits the UTF-8 labels used by
`sensor_service.py`. M2 normalizes these lines and immediately persists readings
in SQLite; in real mode, transmission runs in a separate thread.

## Installation and configuration

From the repository root, in PowerShell:

```powershell
Copy-Item .env.example .env
# Set DEVICE_TOKEN in .env and check base_url in config.json before running.
python main.py
```

Provide a JWT for this device; do not reuse the physical terminal's token.
The default UUID is `c78c4bba-cb64-41c8-bd93-de7c30e03a70`.
The server address and endpoints were adapted from the physical terminal's
`config.json`. Check that the configured address points to your intended server.
`url_consulta` is retained for reference; the terminal does not download remote
configuration, to avoid changing its experimental intervals.
Git ignores `.env`. Do not publish credentials or copy them into results.
JWT renewal uses `/sync/refresh-token` and saves the new token in that file;
the batch is retried during the next cycle.

In real mode, `duration_seconds: null` runs until Ctrl+C or SIGTERM; a positive
number limits the real duration in seconds. Acquisition starts immediately and
then follows `acquisition_seconds` (7 seconds in the published configuration).
Transmission starts after `sync_seconds` and repeats at that interval. For the
historical 300-second synchronization interval, a normal batch contains 42/43
readings. Threads are independent and use monotonic deadlines; missed cycles are
not recovered by speeding up generation. Shutdown waits for the active HTTP
request and writes the summary. No extra transmission is made outside the schedule:
pending readings are automatically resumed at the next startup.

SQLite uses WAL and transactions. `data/virtual.db` preserves measurements and each
batch's immutable JSON, including attempt numbers across restarts. Pending batches
always take priority; new readings wait for the next batch. The batch limit is
1000, as in the physical service. Do not delete the database to resolve a network
failure. An operating system lock prevents two processes from using the same
database. The physical terminal uses separate files and is not imported.

## Contracts adapted from the original project

The implementation adapts mapping and normalization from `sensor_service.py`,
the six fields and transactions/batches from `db_service.py`, `payload_lote` and
acknowledgment handling from `sync_service.py`, and Bearer authentication/token
renewal from `auth_service.py`. These modules are not imported because they depend
on global state, physical terminal files, and failure simulation. The default
precision of two decimal places is configurable: the physical reader accepts
floating-point values, and this repository does not contain firmware to verify
its exact precision. The new components are contained within this project.

Requests use POST `/lecturas/add`, Content-Type application/json, and Bearer
authorization. JSON contains `dispositivoId`, `loteId`, and `lecturas`; each reading
contains `fecha`, `od`, `ph`, `con`, `tur`, `tsd`, and `tem`. These field names and
configuration keys are retained for compatibility with the server.
SQLite and CSV preserve acquisition timestamps with time zones. When constructing
JSON, timestamps are converted to the computer's local time and the offset is
omitted, matching the physical terminal: M3 expects `java.time.LocalDateTime`.
Configure the computer's time zone as `America/Asuncion`. Only HTTP 200/201 with a
JSON object containing `success: true` is accepted.
If M3 explicitly returns a LocalDateTime parsing error, the rejected batch is
archived without changing its JSON or marking it as sent. Its readings are released
for a new batch with the corrected format. Other failures preserve their batch.
The synthetic marker is not added to the server contract. If M3 stores a batch but
the response is lost, idempotency depends on its handling of `loteId`.

## Results and verification

Each run creates `results/<UTC-timestamp>_<id>/` containing
`virtual_measurements.csv`, `virtual_sync.csv`, `virtual_events.log`,
`virtual_summary.json`, and a configuration snapshot without a token. Copy this
directory to export the experiment. Local generated measurement CSVs include the
`synthetic` marker. HTTP responses are reduced to `success` to avoid logging
sensitive content. Errors contain only the exception class.

The summary counts readings from the current run; `database_pending` also includes
previous readings. Attempts and batches describe requests made during this run,
including recovered batches. The synchronization rate is synchronized/local readings.
HTTP latency uses `perf_counter` and excludes local processing; normal statistics
only include successful transmissions on the batch's first overall attempt.
Failures and retries appear in the CSV, separated by outcome and attempt number.
Standard deviation is population-based; p95 uses linear interpolation.
Acquisition-to-confirmation time is reported separately and includes the batch wait
when timestamps are comparable. Null values mean insufficient observations, not
zero latency.

For a local acquisition check without network access, configure a finite duration
and run `python main.py --offline`. This does not test integration, and pending
readings will be sent if the same database is later used in normal mode.
Use a separate database and results directory within this project for tests.
Run automated tests with `python -m unittest discover -s tests -v`.
The local HTTP test server never contacts M3 and does not provide experimental
evidence of extensibility. Its error cases are unit tests, not experiment failures.

To verify extensibility, run in normal mode for at least 10 minutes with M3 and the
physical terminal operating. Compare acknowledged batches with central records
filtered by UUID and timestamp. In M4, select that device and compare timestamps
and all six values against the CSV. Record configuration start and first
acknowledgment times to measure onboarding; do not infer that duration from
development time. Also record evidence of physical terminal activity during the
same period. No local M3/M4 changes are required, but compatibility and web
availability require this actual verification. The synthetic marker exists only
in local files: identify this device as experimental when analyzing central data.
Do not interpret these readings as measurements of real water.

Published results are described in [results/README.md](results/README.md).
`VALIDATION.md` records historical checks, including initial credential limitations
and a later successful server request. Those records do not represent a fresh
verification during repository publication.

Limitations: firmware is unavailable, the computer clock must be synchronized,
and an HTTP acknowledgment alone does not verify PostgreSQL storage or M4.
The `urllib` timeout limits socket operations; it does not guarantee a strict total
deadline when a server delivers bytes slowly. After a forced shutdown, SQLite
preserves data, but that run's CSV and summary may be incomplete.
