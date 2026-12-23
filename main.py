"""Standalone synthetic terminal. Never imports physical services."""
import argparse
import json
import math
import signal
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4
from urllib.parse import urlsplit

from m1.measurement_generator import MeasurementGenerator
from m1.virtual_serial import VirtualSerial
from m2.acquisition_service import acquire, periodic
from m2.persistence_service import Persistence
from m2.synchronization_service import Synchronization
from m2.simulated_scheduler import run_simulated
from utils.experimental_logger import ExperimentalLogger, now
from utils.experimental_summary import summarize

ROOT = Path(__file__).resolve().parent


def simulated_origin(value, fallback):
    if value is None or value == '':
        return fallback
    if not isinstance(value, str) or len(value) < 16 or value[10] not in ('T', ' '):
        raise ValueError('simulation_start must include date and time: YYYY-MM-DDTHH:MM:SS')
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        stamp = stamp.astimezone()  # input without offset uses the computer's local zone
    return stamp.isoformat()


def confined(value):
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT) or path == ROOT:
        raise ValueError('Data and results paths must remain inside terminal_virtual')
    return path


def load_config(path):
    c = json.loads(path.read_text(encoding='utf-8'))
    if c.get('time_mode', 'real') not in ('real', 'simulated'):
        raise ValueError('time_mode must be real or simulated')
    simulated_origin(c.get('simulation_start'), 'validation')
    UUID(c['dispositivo_id'])
    for key in ('acquisition_seconds', 'sync_seconds', 'timeout_seconds'):
        if not isinstance(c[key], (int, float)) or not math.isfinite(c[key]) or c[key] <= 0:
            raise ValueError('Invalid interval: ' + key)
    duration = c['duration_seconds']
    if duration is not None and (not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0):
        raise ValueError('duration_seconds must be positive or null')
    if type(c['batch_limit']) is not int or not 1 <= c['batch_limit'] <= 1000:
        raise ValueError('batch_limit must be 1..1000')
    s = c['simulation']
    for key in ('ph', 'con', 'od', 'tur', 'tem'):
        center, low, high = s[key]
        if not all(math.isfinite(v) for v in (center, low, high)) or not low <= center <= high or low == high:
            raise ValueError('Invalid simulation range: ' + key)
        if key != 'tem' and low < 0 or key == 'ph' and high > 14:
            raise ValueError('Impossible simulation range: ' + key)
    if not 0 <= s['noise_fraction'] <= .02 or not 0 <= s['tds_factor'] <= 1 or not 0 <= s['oxygen_temperature_slope'] <= 1:
        raise ValueError('Invalid simulation factors')
    if type(s['precision']) is not int or not 0 <= s['precision'] <= 6:
        raise ValueError('Invalid precision')
    for key in ('url_envio', 'refresh_endpoint'):
        if not c[key].startswith('/') or '?' in c[key] or '#' in c[key]:
            raise ValueError('Invalid endpoint')
    confined(c['database'])
    confined(c['results'])
    return c


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / 'config.json')
    parser.add_argument('--offline', action='store_true', help='Acquisition only; no HTTP, not an integration experiment')
    args = parser.parse_args()
    c = load_config(args.config)
    token = ''
    env_path = ROOT / '.env'
    if env_path.exists():
        for line in env_path.read_text(encoding='utf-8-sig').splitlines():
            if line.startswith('DEVICE_TOKEN='):
                token = line.split('=', 1)[1].strip().strip('"').strip("'")
    if not args.offline:
        url = urlsplit(c['base_url'])
        if not token or not url.hostname or url.scheme not in ('http', 'https') or 'x.x.x.x' in c['base_url'] or url.username or url.password or url.query or url.fragment:
            parser.error('Configure real base_url and DEVICE_TOKEN in terminal_virtual/.env')
    database = confined(c['database'])
    database.parent.mkdir(parents=True, exist_ok=True)
    # OS-released lock prevents overlapping processes using this database, including after crashes.
    lockfile = database.with_suffix('.lock').open('a+b')
    try:
        lockfile.seek(0)
        if __import__('os').name == 'nt':
            import msvcrt
            lockfile.write(b'0')
            lockfile.flush()
            lockfile.seek(0)
            msvcrt.locking(lockfile.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lockfile, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        parser.error('Another virtual terminal is using this database')
    db = Persistence(database)
    if any(r['device'] != c['dispositivo_id'] for r in db.rows()):
        parser.error('Database belongs to a different device; choose a separate database')
    run = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ_') + uuid4().hex[:8]
    directory = confined(c['results']) / run
    directory.mkdir(parents=True, exist_ok=False)
    logger = ExperimentalLogger(directory)
    (directory / 'config_snapshot.json').write_text(json.dumps(c, indent=2), encoding='utf-8')
    serial = VirtualSerial(MeasurementGenerator(c['simulation'], c['seed']))
    sync = Synchronization(c, db, logger, token, env_path)
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    generated = 0
    errors = []
    start, clock = now(), time.perf_counter()
    simulation_start = simulated_origin(c.get('simulation_start'), start)
    def acquisition(timestamp=None):
        nonlocal generated
        timestamp = timestamp if timestamp is not None else now()
        values = acquire(serial)
        generated += 1
        logger.event('acquisition', timestamp_acquired=timestamp)
        identifier = db.insert(run, c['dispositivo_id'], timestamp, values)
        logger.measurement(identifier, c['dispositivo_id'], timestamp, values)
        logger.event('stored', id=identifier)
    def worker(interval, callback, immediate=False):
        try:
            periodic(stop, interval, callback, immediate)
        except Exception as error:
            errors.append(type(error).__name__)
            logger.event('service_error', error=type(error).__name__)
            stop.set()
    simulated = c.get('time_mode', 'real') == 'simulated'
    mode = ('simulated' if simulated else 'normal') + ('_offline' if args.offline else '')
    threads = [] if simulated else [threading.Thread(target=worker, args=(c['acquisition_seconds'], acquisition, True))]
    if not args.offline and not simulated:
        threads.append(threading.Thread(target=worker, args=(c['sync_seconds'], sync.once)))
    logger.event('initialized', mode=mode, device=c['dispositivo_id'])
    print('Synthetic terminal; results:', directory)
    virtual_elapsed = None
    try:
        for thread in threads:
            thread.start()
        logger.event('services_started')
        if simulated:
            virtual_elapsed = run_simulated(stop, simulation_start, c['acquisition_seconds'], c['sync_seconds'],
                                            c['duration_seconds'], acquisition, None if args.offline else sync.once)
        else:
            stop.wait(c['duration_seconds'])
    except Exception as error:
        errors.append(type(error).__name__)
        logger.event('service_error', error=type(error).__name__)
    finally:
        stop.set()
        for thread in threads:
            if thread.ident:
                thread.join()
        # No unscheduled final send: preserve real 300-second synchronization cycles.
        end = now()
        summary = summarize(c, db, logger, run, start, end, time.perf_counter()-clock,
                            generated, mode)
        summary['simulated_duration_seconds'] = virtual_elapsed
        summary['simulation_start'] = simulation_start if simulated else None
        summary['service_errors'] = errors
        logger.event('finished', pending=summary['database_pending'])
        (directory / 'virtual_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print('Stored:', summary['stored'], 'Pending in SQLite:', summary['database_pending'])
        lockfile.close()
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
