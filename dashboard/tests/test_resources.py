import sqlite3
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from helpers import cleanup, login, make_app, make_env
from panel.resources import Resources, _rates
from panel.xray import Ledger


class ResourceTest(unittest.TestCase):
    def setUp(self):
        root = make_env()
        self.addCleanup(cleanup, root)
        app, self.ctx = make_app(root)
        self.client = app.test_client()

    def test_metrics_are_authenticated_and_sampled_without_requests(self):
        url = '/monitor/api/resources'
        self.assertEqual(self.client.get(url).status_code, 401)
        login(self.client)
        self.assertIsNone(self.client.get(url).get_json()['current'])
        with patch('panel.resources.time.time', return_value=time.time() - 5):
            self.ctx.resources.sample()
        self.assertIsNone(self.client.get(url).get_json()['current']['cpu'])
        self.ctx.resources.sample()
        snapshot = self.client.get(url).get_json()
        self.assertEqual(len(snapshot['series']), 2)
        self.assertIn('cpu', snapshot['current'])
        self.assertGreater(snapshot['current']['ram']['total'], 0)
        self.assertEqual(snapshot['current'], self.client.get('/monitor/api/overview').get_json()['resources'])

    def test_incremental_window_resets_after_restart_or_expired_cursor(self):
        login(self.client)
        url = '/monitor/api/resources'
        def read(after):
            return self.client.get(url, query_string={'after': after}).get_json()
        first = int(time.time() * 1000) - 6000
        self.ctx.resources.rows.extend([{'t': first}, {'t': first + 5000}])
        self.assertEqual(read(first)['series'], [{'t': first + 5000}])
        self.assertEqual(read(first + 5000)['series'], [])
        self.assertTrue(read(first)['incremental'])
        self.ctx.resources.rows.popleft()
        fallback = read(first)
        self.assertFalse(fallback['incremental'])
        self.assertEqual(fallback['series'], [{'t': first + 5000}])

    def test_denied_measurement_remains_unknown_and_expired_points_drop(self):
        sampler = Resources(self.ctx.settings.data_dir)
        with patch('panel.resources.psutil.virtual_memory', side_effect=PermissionError), patch('panel.resources.time.time', return_value=10):
            sampler.sample()
        self.assertIsNone(sampler.latest['memory'])
        self.assertIsNone(sampler.current())
        self.assertEqual(sampler.snapshot(3600)['series'], [])

    def test_usage_matches_alarm_convention(self):
        usage = {'total': 1000, 'used': 820, 'free': 130, 'percent': 82.0}
        with patch('panel.resources.system.disk', return_value=usage):
            self.ctx.resources.sample()
        self.assertEqual(self.ctx.resources.current()['disk'], usage)

    def test_no_spike_on_counter_reset_or_suspend(self):
        a = SimpleNamespace(read_bytes=100, write_bytes=50)
        b = SimpleNamespace(read_bytes=125, write_bytes=10)
        self.assertEqual(_rates(a, b, 5), (5, None))
        self.assertEqual(_rates(a, b, 20), (None, None))
        self.assertEqual(_rates(None, b, 5), (None, None))

    def test_independent_readonly_wal_snapshot(self):
        ledger = Ledger(self.ctx.settings)
        self.addCleanup(ledger.db.close)
        ledger.ingest('a', 'g', {'in': (1, 2)}, 60, '2026-12-01')
        with ledger.readonly() as reader:
            self.assertEqual(reader.execute('SELECT up FROM daily').fetchone()['up'], 0)
            ledger.ingest('a', 'g', {'in': (11, 4)}, 65, '2026-12-01')
            self.assertEqual(reader.execute('SELECT up FROM daily').fetchone()['up'], 0)
            with self.assertRaises(sqlite3.OperationalError):
                reader.execute('DELETE FROM daily')
        with self.assertRaises(sqlite3.ProgrammingError):
            reader.execute('SELECT 1')
        with ledger.readonly() as reader:
            self.assertEqual(reader.execute('SELECT up FROM daily').fetchone()['up'], 10)
