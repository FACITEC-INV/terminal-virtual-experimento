import sys
import unittest
from datetime import timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pair_measurements import pair


class PairingTests(unittest.TestCase):
    def test_timezone_matching_and_no_ambiguous_pairing(self):
        original = {'id': 'a', 'device': 'device', 'timestamp': '2026-12-22T11:00:00+00:00'}
        remote = {'id': '1', 'dispositivo_id': 'device', 'fecha': '2026-12-22 08:00:00'}
        zone = timezone(timedelta(hours=-3))
        pairs, left, right, ambiguous = pair([original], [remote], zone)
        self.assertEqual(len(pairs), 1)
        self.assertEqual((left, right, ambiguous), ([], [], []))
        pairs, left, right, ambiguous = pair([original], [remote, dict(remote, id='2')], zone)
        self.assertEqual(len(pairs), 0)
        self.assertEqual((len(left), len(right), len(ambiguous)), (1, 2, 1))


if __name__ == '__main__':
    unittest.main()
