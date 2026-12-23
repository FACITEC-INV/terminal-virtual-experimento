import math
import statistics
from datetime import datetime
from m2.persistence_service import KEYS


def describe(values):
    if not values:
        return {'count': 0, 'mean': None, 'median': None, 'stddev': None, 'min': None, 'max': None, 'p95': None}
    ordered = sorted(values)
    index = (len(ordered) - 1) * .95
    lower = math.floor(index)
    p95 = ordered[lower] + (ordered[math.ceil(index)] - ordered[lower]) * (index - lower)
    return dict(count=len(values), mean=statistics.mean(values), median=statistics.median(values),
                stddev=statistics.pstdev(values), min=min(values), max=max(values), p95=p95)


def summarize(config, db, logger, run, start, end, elapsed, generated, mode):
    rows = db.rows(run)
    attempts = logger.attempts
    success = [a for a in attempts if a['result'] == 'success']
    timestamps = [datetime.fromisoformat(r['timestamp']).timestamp() for r in rows]
    timestamps.sort()
    gaps = [b-a for a,b in zip(timestamps, timestamps[1:])]
    sent = sum(r['sent'] for r in rows)
    return dict(synthetic=True, mode=mode, run_id=run, device=config['dispositivo_id'], start=start, end=end,
        real_duration_seconds=elapsed, acquisition_seconds=config['acquisition_seconds'],
        observed_acquisition_mean_seconds=statistics.mean(gaps) if gaps else None,
        sync_seconds=config['sync_seconds'], generated=generated, stored=len(rows), synchronized=sent,
        pending=len(rows)-sent, database_pending=sum(not r['sent'] for r in db.rows()),
        unique_batches=len({a['batch'] for a in attempts}), total_attempts=len(attempts),
        successful_sends=len(success), failed_sends=len(attempts)-len(success),
        retries=sum(a['attempt'] > 1 for a in attempts), synchronization_rate=sent/len(rows) if rows else None,
        normal_http_latency_ms=describe([a['latency_ms'] for a in success if a['attempt'] == 1]),
        acquisition_to_confirmation_seconds=describe([] if mode.startswith('simulated') else [(datetime.fromisoformat(r['confirmed_at'])-datetime.fromisoformat(r['timestamp'])).total_seconds() for r in rows if r['confirmed_at']]),
        parameters={k: describe([r[k] for r in rows]) for k in KEYS},
        verification={'M3_storage': 'pending_independent_verification', 'M4_web': 'pending', 'physical_terminal_concurrency': 'pending'})
