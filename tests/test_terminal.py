import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from main import load_config, simulated_origin
from m1.measurement_generator import MeasurementGenerator
from m1.virtual_serial import VirtualSerial
from m2.acquisition_service import acquire
from m2.persistence_service import Persistence, server_timestamp
from m2.synchronization_service import Synchronization
from m2.simulated_scheduler import run_simulated
from utils.experimental_logger import ExperimentalLogger
from utils.experimental_summary import summarize


class TerminalTests(unittest.TestCase):
    def test_configurable_simulation_start(self):
        from datetime import datetime
        self.assertEqual(simulated_origin(None, 'fallback'), 'fallback')
        self.assertEqual(simulated_origin('', 'fallback'), 'fallback')
        specified = '2026-12-23T06:00:00-03:00'
        self.assertEqual(simulated_origin(specified, 'fallback'), specified)
        local = datetime.fromisoformat(simulated_origin('2026-12-23T06:00:00', 'fallback'))
        self.assertEqual(local.hour, 6)
        self.assertIsNotNone(local.tzinfo)
        for invalid in ('2026-12-23', 'incorrecto', '2026-13-23T06:00:00', 42):
            with self.assertRaises(ValueError):
                simulated_origin(invalid, 'fallback')

    def test_server_local_datetime_and_rejected_batch_archive(self):
        from datetime import datetime
        self.assertIsNone(datetime.fromisoformat(server_timestamp('2026-12-23T15:00:00+00:00')).tzinfo)
        self.assertEqual(server_timestamp('2026-12-23T12:00:00'), '2026-12-23T12:00:00')
        self.insert()
        batch, _ = self.db.batch(self.config['dispositivo_id'], 1000)
        self.db.reject_date_format(batch['id'])
        replacement, _ = self.db.batch(self.config['dispositivo_id'], 1000)
        self.assertNotEqual(batch['id'], replacement['id'])
        with self.db.connect() as db:
            original = db.execute('SELECT * FROM batches WHERE id=?', (batch['id'],)).fetchone()
            self.assertEqual(original['payload'], batch['payload'])
            self.assertEqual(original['sent'], 0)
            self.assertEqual(original['rejection'], 'LocalDateTime_parse_rejected')

    def test_simulated_clock_and_sequential_batches(self):
        from datetime import datetime
        events = []
        readings = []
        batches = []
        origin = '2026-12-23T10:00:00+00:00'
        def acquisition(timestamp):
            readings.append(timestamp)
            events.append('acquire')
        def sync():
            batches.append(len(readings))
            events.append('sync')
        elapsed = run_simulated(threading.Event(), origin, 7, 300, 600, acquisition, sync)
        self.assertEqual(elapsed, 600)
        self.assertEqual(len(readings), 86)
        self.assertEqual(batches, [43, 86])
        self.assertEqual(events[-1], 'sync')
        self.assertEqual(readings[0], origin)
        for a, b in zip(readings, readings[1:]):
            self.assertEqual((datetime.fromisoformat(b)-datetime.fromisoformat(a)).total_seconds(), 7)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.config = load_config(ROOT / 'config.json')
        self.db = Persistence(self.path / 'test.db')
        self.logger = ExperimentalLogger(self.path)

    def values(self):
        return acquire(VirtualSerial(MeasurementGenerator(self.config['simulation'], 42)))

    def insert(self, timestamp='2026-12-23T10:00:00+00:00'):
        return self.db.insert('run', self.config['dispositivo_id'], timestamp, self.values())

    def test_reproducibility_bounds_smoothness_and_tds(self):
        s = self.config['simulation']
        a, b = MeasurementGenerator(s, 42), MeasurementGenerator(s, 42)
        previous = None
        for _ in range(2000):
            values = a.sample()
            self.assertEqual(values, b.sample())
            for key in ('ph', 'con', 'od', 'tur', 'tem'):
                self.assertTrue(s[key][1] <= values[key] <= s[key][2])
                if previous:
                    self.assertLessEqual(abs(values[key]-previous[key]), .08*(s[key][2]-s[key][1])+.02)
            self.assertEqual(values['tsd'], round(values['con']*.5, 2))
            previous = values

    def test_immutable_batch_survives_restart(self):
        self.insert()
        first, created = self.db.batch(self.config['dispositivo_id'], 1000)
        self.assertTrue(created)
        self.db.attempt(first['id'])
        self.insert('2026-12-23T10:00:07+00:00')
        recovered, created = Persistence(self.path / 'test.db').batch(self.config['dispositivo_id'], 1000)
        self.assertFalse(created)
        self.assertEqual(first['payload'], recovered['payload'])
        self.assertEqual(recovered['attempts'], 1)
        self.db.confirm(first['id'], '2026-12-23T10:05:00+00:00')
        next_batch, _ = self.db.batch(self.config['dispositivo_id'], 1000)
        self.assertNotEqual(first['id'], next_batch['id'])
        self.assertEqual(len(json.loads(next_batch['payload'])['lecturas']), 1)

    def test_real_local_http_confirmation_and_rejection(self):
        captured = []
        class Handler(BaseHTTPRequestHandler):
            success = False
            def do_POST(self):
                payload = self.rfile.read(int(self.headers['Content-Length']))
                captured.append((self.headers['Authorization'], json.loads(payload)))
                self.send_response(201)
                self.end_headers()
                self.wfile.write(json.dumps({'success': self.success, 'token': 'secret-not-loggable'}).encode())
            def log_message(self, *args):
                pass
        server = HTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            self.config['base_url'] = f'http://127.0.0.1:{server.server_port}'
            sync = Synchronization(self.config, self.db, self.logger, 'test-credential', self.path / '.env')
            self.insert()
            sync.once()
            self.assertEqual(self.db.rows()[0]['sent'], 0)
            self.insert('2026-12-23T10:00:07+00:00')
            Handler.success = True
            sync.once()
            self.assertEqual(captured[0], captured[1])
            self.assertEqual(captured[0][0], 'Bearer test-credential')
            self.assertEqual(set(captured[0][1]), {'dispositivoId', 'loteId', 'lecturas'})
            self.assertEqual(set(captured[0][1]['lecturas'][0]), {'fecha', 'ph', 'con', 'od', 'tur', 'tsd', 'tem'})
            self.assertEqual(sum(r['sent'] for r in self.db.rows()), 1)
            summary = summarize(self.config, self.db, self.logger, 'run', '', '', 1, 2, 'test')
            self.assertEqual(summary['normal_http_latency_ms']['count'], 0)
            self.assertEqual(summary['retries'], 1)
            log = (self.path / 'virtual_sync.csv').read_text()
            self.assertNotIn('secret-not-loggable', log)
            self.assertNotIn('test-credential', log)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


if __name__ == '__main__':
    unittest.main()
