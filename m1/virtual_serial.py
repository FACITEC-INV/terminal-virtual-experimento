"""In-memory readline interface using the labels of sensor_service.py."""
from collections import deque

LABELS = {'DO (mg/L)': 'od', 'PH': 'ph', 'COND (µS/cm)': 'con',
          'Turbidez (NTU)': 'tur', 'TDS(ppm)': 'tsd', 'TEMP (C)': 'tem'}


class VirtualSerial:
    def __init__(self, generator):
        self.generator = generator
        self.lines = deque()

    def acquire(self):
        values = self.generator.sample()
        self.lines.extend(f'{label}: {values[key]}\n'.encode('utf-8') for label, key in LABELS.items())

    def readline(self):
        return self.lines.popleft() if self.lines else b''

    @property
    def in_waiting(self):
        return sum(map(len, self.lines))
