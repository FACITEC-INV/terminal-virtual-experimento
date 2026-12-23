# Validation performed on December 23, 2026

This document records historical validation. References to files not included in
the published results describe evidence from the original working environment.
The checks below were not rerun when translating or publishing this repository.

## Correction and subsequent live-server check

The authenticated handshake returned HTTP 200, success:true. The readings POST
previously returned HTTP 500 with DateTimeParseException: M3 uses LocalDateTime
and does not accept the +00:00 suffix. JSON timestamps were adapted to the local
format without a time zone used by the physical terminal, while preserving the
original timestamps in SQLite/CSV.

The contents and attempts of rejected batch
0f0a98bc-1775-463a-8334-69b303523b79 were retained as evidence. Following the
explicit parsing rejection, its readings were reassigned to a new batch with a
compatible format. Batch 251e5d36-91f8-41d2-9376-f1bed7a9bcb4 transmitted 43
synthetic experiment readings to the live server: HTTP 200, success:true, with
local records marked as acknowledged.
Evidence: results/verification_datetime_20261223T152503_704995Z/virtual_sync.csv.
Five automated tests passed at that stage. PostgreSQL and M4 visualization were
not checked directly. Credential limitations described below refer to the initial
validation, before this live-server check.

Environment: Windows, Python 3.13. Only files under terminal_virtual/ were added;
`git diff` for previously existing files was empty at the end of that check.

## Initial validation

Historical command: `python -m unittest discover -s terminal_virtual/tests -v`:
3 tests passed.

- 2000 reproducible samples, valid ranges, bounded changes, and derived TDS.
- Immutable batch after further acquisition and SQLite reopening; persistent
  attempt counter; separate next batch after acknowledgment.
- Actual HTTP over loopback, Bearer authentication and JSON structure, rejection
  of success:false, acknowledgment of success:true, retry with identical contents,
  exclusion of sensitive response content, and exclusion of retries from normal
  latency statistics.

The first run detected unclosed SQLite connections. The context manager was fixed
and the repeated run completed successfully. `compileall` also passed.

Actual offline execution (historical command from the parent directory):

```powershell
python terminal_virtual/main.py --config terminal_virtual/validation_config.json --offline
```

Separate configuration, 7-second acquisition interval, 300-second synchronization
interval (disabled by offline mode), and a requested duration of 15 seconds:

- Observed duration: 15.005806799978018 seconds.
- Observed mean interval: 7.003835558891296 seconds.
- Generated and stored: 3; synchronized: 0; pending: 3.
- HTTP attempts: 0; service errors: none.
- Directory: results/offline_validation/20261223T150352_495818Z_4370041a/.
- Separate database: data/offline_validation.db.

This check verifies acquisition and process shutdown, not an extensibility
experiment. M3 latencies and onboarding times were not measured.
PostgreSQL, M4, actual JWT renewal, concurrency with the physical terminal, and
complete 300-second cycles against the central server were not verified.
At this initial stage, the available physical terminal address was a placeholder
and the virtual device's JWT had not been provided. Those checks required completing
the configuration and following the README procedure. No M3/M4 changes or access
occurred during this initial validation.
