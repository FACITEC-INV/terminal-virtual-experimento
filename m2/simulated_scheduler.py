"""Sequential discrete-event scheduler without wall-clock waits."""
from datetime import datetime, timedelta


def run_simulated(stop, start, acquisition_seconds, sync_seconds, duration, acquire, sync):
    origin = datetime.fromisoformat(start)
    acquisition_index, sync_index = 0, 1
    elapsed = 0
    while not stop.is_set():
        next_acquisition = acquisition_index * acquisition_seconds
        next_sync = sync_index * sync_seconds
        elapsed = min(next_acquisition, next_sync)
        if duration is not None and elapsed > duration:
            return duration
        if next_acquisition <= next_sync:
            acquire((origin + timedelta(seconds=elapsed)).isoformat())
            acquisition_index += 1
        else:
            if sync is not None:
                sync()
            sync_index += 1
    return elapsed
