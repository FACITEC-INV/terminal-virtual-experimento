import csv
import json
import threading
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat()


class ExperimentalLogger:
    def __init__(self, directory):
        self.directory = directory
        self.lock = threading.Lock()
        self.attempts = []
        self.measurements = []
        for name, fields in (
            ('virtual_measurements.csv', ['synthetic', 'id', 'device', 'timestamp', 'ph', 'con', 'od', 'tur', 'tsd', 'tem']),
            ('virtual_sync.csv', ['synthetic', 'attempt_timestamp', 'device', 'batch', 'attempt', 'count', 'first', 'last', 'http_start', 'http_response', 'latency_ms', 'http_status', 'response', 'result', 'local_update', 'error'])):
            with (directory / name).open('w', encoding='utf-8', newline='') as f:
                csv.writer(f).writerow(fields)

    def append(self, name, row):
        with self.lock, (self.directory / name).open('a', encoding='utf-8', newline='') as f:
            csv.writer(f).writerow(row)

    def event(self, kind, **fields):
        with self.lock, (self.directory / 'virtual_events.log').open('a', encoding='utf-8') as f:
            f.write(json.dumps({'timestamp': now(), 'synthetic': True, 'event': kind, **fields}) + '\n')

    def measurement(self, identifier, device, timestamp, values):
        self.measurements.append(timestamp)
        self.append('virtual_measurements.csv', [True, identifier, device, timestamp, *(values[k] for k in ('ph', 'con', 'od', 'tur', 'tsd', 'tem'))])

    def sync(self, record):
        self.attempts.append(record)
        self.append('virtual_sync.csv', [True, *record.values()])
