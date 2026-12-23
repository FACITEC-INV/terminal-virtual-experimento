import re
import time
from m1.virtual_serial import LABELS


def acquire(serial):
    serial.acquire()
    values = {}
    while serial.in_waiting:
        match = re.fullmatch(r'(.+?):\s*(-?\d+\.?\d*)', serial.readline().decode('utf-8').strip())
        if match and match[1] in LABELS:
            values[LABELS[match[1]]] = float(match[2])
    if set(values) != set(LABELS.values()):
        raise ValueError('Incomplete virtual serial measurement')
    return values


def periodic(stop, interval, callback, immediate=False):
    deadline = time.monotonic() + (0 if immediate else interval)
    while not stop.wait(max(0, deadline - time.monotonic())):
        callback()
        deadline += interval
        if deadline < time.monotonic():
            deadline = time.monotonic() + interval  # no accelerated catch-up
