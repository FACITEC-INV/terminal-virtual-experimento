"""Reproducible synthetic values; parameters are not regulatory limits."""
import random


class MeasurementGenerator:
    def __init__(self, settings, seed):
        self.settings = settings
        self.random = random.Random(seed)
        self.values = {k: settings[k][0] for k in ('ph', 'con', 'od', 'tur', 'tem')}

    def sample(self):
        s = self.settings
        for key in ('tem', 'ph', 'con', 'tur', 'od'):
            center, low, high = s[key]
            if key == 'od':
                center -= s['oxygen_temperature_slope'] * (self.values['tem'] - s['tem'][0])
            value = self.values[key]
            step = (high - low) * s['noise_fraction']
            self.values[key] = min(high, max(low, value + .05 * (center - value) + self.random.uniform(-step, step)))
        result = {k: round(v, s['precision']) for k, v in self.values.items()}
        result['tsd'] = round(result['con'] * s['tds_factor'], s['precision'])
        return result
