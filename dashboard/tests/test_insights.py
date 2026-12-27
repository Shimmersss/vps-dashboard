"""Calendar arithmetic and real SQLite accounting for traffic reports."""
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import helpers
from panel.insights import report


class InsightsTest(unittest.TestCase):
    def setUp(self):
        configured = [{'id': id_, 'service': 'xray.service', 'api_address': '127.0.0.1:12345'} for id_ in ['a', 'b']]
        self.root = helpers.make_env(base_path='/ops', extra={'xray': {'instances': configured, 'node_only': True}})
        self.app, self.ctx = helpers.make_app(self.root)
        self.store = self.ctx.store
        self.ledger = self.ctx.xray.ledger
        self.now = datetime(2024, 2, 15, 12, tzinfo=self.store.tz)
        self.start = self.now.replace(day=1, hour=0)
        self.store.writer.execute("UPDATE meta SET value=? WHERE key='tracking_since'", (str(int(self.start.timestamp() * 1000)),))
        self.store.writer.execute("UPDATE meta SET value=0 WHERE key='series_estimated_before'")

    def tearDown(self):
        for client in self.ctx.xray.clients.values():
            client.channel.close()
        self.ledger.db.close()
        self.store.reader().close()
        self.store.writer.close()
        helpers.cleanup(self.root)

    def add_day(self, day, up, down, ip='192.0.2.10'):
        stamp = self.now.replace(day=day, hour=9)
        self.store.writer.execute('INSERT INTO daily VALUES(?,?,?,?)', (stamp.date().isoformat(), ip, up, down))
        self.store.writer.execute('INSERT INTO series_hour VALUES(?,?,?,?,?,?)', (int(stamp.timestamp()), ip, 'a', 'b', up, down))

    def test_calendar_periods_budget_and_gap(self):
        for d in range(1, 16):
            self.add_day(d, 20, 80 if d < 8 else 180)
        result = report(self.ctx, 7, now=self.now)
        self.assertEqual(result['previous']['start'], '2024-02-01')
        self.assertEqual(result['current']['end'], '2024-02-14')
        self.assertEqual(result['change'], 1)
        self.assertEqual(result['hours']['2024-02-15'][9], 200)
        self.assertIsNone(result['hours']['2024-02-15'][10])
        self.assertEqual(result['inconsistent_days'], [])
        self.assertEqual(result['month']['length'], 29)
        # 2300 so far + 14.5 days at the prior 14 days' mean (150).
        self.assertEqual(result['month']['projected'], 4475)
        self.assertEqual(result['ranking'][0]['download'], 7 * 180)
        self.store.writer.execute("DELETE FROM daily WHERE day='2024-02-11'")
        missing = report(self.ctx, 7, now=self.now)
        self.assertIsNone(missing['change'])
        self.assertIsNone(missing['month']['projected'])
        self.assertIsNone(missing['current']['days'][3]['upload'])
        self.assertEqual(missing['inconsistent_days'], ['2024-02-11'])

    def test_empty_zero_and_unobserved_are_distinct(self):
        blank = report(self.ctx, 30, now=self.now)
        self.assertIsNone(blank['today']['upload'])
        self.assertIsNone(blank['month']['projected'])
        self.assertIsNone(blank['current']['download'])
        self.assertEqual(blank['ranking'], [])
        self.assertEqual(blank['current']['start'], '2024-01-16')
        for d in range(1, 16):
            self.add_day(d, 0, 0)
        zero = report(self.ctx, 7, now=self.now)
        self.assertIsNone(zero['change'])
        self.assertEqual(zero['month']['projected'], 0)
        self.assertEqual(zero['hours']['2024-02-15'][9], 0)
        self.assertIsNone(report(self.ctx, 7, now=self.now.replace(day=3))['month']['projected'])
        self.store.writer.execute("UPDATE meta SET value=? WHERE key='tracking_since'", (str(int(self.start.timestamp() * 1000 + 1)),))
        partial = report(self.ctx, 7, now=self.now)
        self.assertEqual(partial['previous']['covered'], 6)
        self.assertIsNone(partial['month']['projected'])

    def test_estimates_require_actual_pre_migration_counters(self):
        cutoff = self.now.replace(day=12, hour=9, minute=30)
        self.store.writer.execute("UPDATE meta SET value=? WHERE key='series_estimated_before'", (int(cutoff.timestamp()),))
        blank = report(self.ctx, 7, now=self.now)
        self.assertFalse(blank['estimated_hours'])
        self.assertEqual(blank['estimated_days'], [])
        # On a fresh database, the first exact ingest and the migration may share an hour.
        event = helpers.event(helpers.pb.EVENT_NEW, 'first', helpers.conn('first', up=1, down=9))
        with patch('panel.store.now_ms', return_value=int((cutoff + timedelta(minutes=5)).timestamp() * 1000)):
            self.store.ingest(helpers.batch(event))
        self.add_day(13, 1, 2)
        self.assertEqual(report(self.ctx, 7, now=self.now)['estimated_days'], [])
        self.add_day(10, 2, 3)
        self.add_day(11, 0, 0)
        self.add_day(12, 4, 5)
        mixed = report(self.ctx, 7, now=self.now)
        self.assertTrue(mixed['estimated_hours'])
        self.assertEqual(mixed['estimated_days'], ['2024-02-10', '2024-02-12'])
        self.assertEqual(report(self.ctx, 7, ('a',), self.now)['estimated_days'], [])

    def test_legacy_empty_metadata_has_unknown_coverage(self):
        self.store.writer.execute("UPDATE meta SET value='' WHERE key IN ('series_estimated_before','tracking_since')")
        for day in range(1, 16):
            self.add_day(day, 1, 2)
        result = report(self.ctx, 7, now=self.now)
        self.assertEqual(result['estimated_days'], [])
        self.assertEqual(result['current']['covered'], 0)
        self.assertIsNone(result['change'])
        self.assertIsNone(result['month']['projected'])

    def test_invalid_bytes_do_not_silently_reduce_totals(self):
        client = self.app.test_client()
        helpers.login(client, base='/ops')
        url = '/ops/api/insights?engine='
        day = self.store.day()
        # A valid second row would make SQLite SUM silently ignore the malformed row.
        self.store.writer.execute("INSERT INTO daily VALUES(?, '192.0.2.10', 1, 2)", (day,))
        self.store.writer.execute("INSERT INTO daily VALUES(?, '192.0.2.11', 1, 2)", (day,))
        for value in (None, -1, 'bad-counter', 0.5):
            self.store.writer.execute("UPDATE daily SET download=? WHERE ip='192.0.2.11'", (value,))
            with self.assertLogs(self.app.logger, level='ERROR'):
                response = client.get(url + 'singbox')
            self.assertEqual(response.status_code, 503)
            self.assertNotIn('bad-counter', response.get_data(as_text=True))
        self.store.writer.execute("UPDATE daily SET download=2")
        self.assertEqual(client.get(url + 'singbox').status_code, 200)
        with self.ledger.db:
            self.ledger.db.execute("INSERT INTO minute VALUES(?, 'a', NULL, 5)", (self.store.day_start(),))
        with self.assertLogs(self.app.logger, level='ERROR'):
            self.assertEqual(client.get(url + 'xray').status_code, 503)
        self.assertEqual(client.get(url + 'xray&instance=b').status_code, 200)

    def test_dst_fold_and_gap(self):
        tz = ZoneInfo('America/New_York')
        for moment in [datetime(2024, 11, 3, 1, fold=0, tzinfo=tz), datetime(2024, 11, 3, 1, fold=1, tzinfo=tz),
                       datetime(2024, 3, 10, 1, tzinfo=tz), datetime(2024, 3, 10, 3, tzinfo=tz)]:
            self.store.writer.execute('INSERT INTO series_hour VALUES(?,?,?,?,?,?)', (int(moment.timestamp()), 'ip', 'a', 'b', 3, 7))
        fall = report(self.ctx, 7, now=datetime(2024, 11, 4, tzinfo=tz))
        self.assertEqual(fall['hours']['2024-11-03'][1], 20)
        spring = report(self.ctx, 7, now=datetime(2024, 3, 11, tzinfo=tz))
        self.assertEqual(spring['hours']['2024-03-10'][1:4], [10, None, 10])

    def test_non_integer_utc_offset_uses_local_minutes(self):
        now = datetime(2024, 2, 16, 1, tzinfo=ZoneInfo('Asia/Kathmandu'))
        for minutes in [59, 61]:
            ts = int((now - timedelta(minutes=minutes)).timestamp())
            self.store.writer.execute('INSERT INTO series_minute VALUES(?,?,?,?,?,?)', (ts, 'ip', 'a', 'b', 1, minutes))
        result = report(self.ctx, 7, now=now)
        self.assertEqual(result['hour_source'], 'series_minute')
        self.assertEqual(result['hours']['2024-02-15'][23], 62)
        self.assertEqual(result['hours']['2024-02-16'][0], 60)

    def test_rank_ignores_lifetime_bytes_and_limits_output(self):
        event = helpers.event(helpers.pb.EVENT_NEW, 'long', helpers.conn('long', up=1_000_000, down=1))
        with patch('panel.store.now_ms', return_value=int((self.start - timedelta(days=30)).timestamp() * 1000)):
            self.store.ingest(helpers.batch(event))
        with patch('panel.store.now_ms', return_value=int((self.now - timedelta(days=1)).timestamp() * 1000)):
            self.store.ingest(helpers.batch(helpers.event(helpers.pb.EVENT_UPDATE, 'long', du=200, dd=400)))
        for i in range(1, 15):
            self.add_day(10, i, 1, ip='192.0.2.%d' % i)
        result = report(self.ctx, 7, now=self.now)
        self.assertEqual(len(result['ranking']), 10)
        self.assertEqual(result['ranking'][0], {'key': '8.8.8.8', 'instance': '', 'upload': 200, 'download': 400})
        self.assertEqual(result['current']['download'], 414)

    def test_xray_instance_filter_no_cross_ledger_and_missing_source(self):
        self.add_day(14, 10000, 50000)
        for key, traffic in [('a', 45), ('b', 5), ('retired', 50000)]:
            for day in range(1, 16):
                if day == 7 and key == 'a':
                    continue
                ts = int(self.start.replace(day=day).timestamp())
                self.ledger.ingest(key, 'g', {'relay': (traffic * day, 0)}, ts, self.store.day(ts))
        for kind in ['user', 'outbound']:
            for d in [13, 14]:
                ts = int(self.start.replace(day=d).timestamp())
                self.ledger.ingest('a', 'g', {'private': (1000000 * d, 0)}, ts, self.store.day(ts), kind)
        xray = report(self.ctx, 7, ('a', 'b'), self.now)
        self.assertEqual(xray['current']['upload'], 7 * 50 + 45)
        self.assertEqual(xray['current']['download'], 0)
        self.assertEqual(xray['hours']['2024-02-14'][0], 50)
        self.assertEqual(xray['previous']['covered'], 6)
        self.assertIsNone(xray['change'])
        self.assertIsNone(xray['month']['projected'])
        self.assertEqual([(r['instance'], r['key']) for r in xray['ranking']], [('a', 'relay'), ('b', 'relay')])
        self.assertNotIn('private', str(xray))
        alone = report(self.ctx, 7, ('b',), self.now)
        self.assertEqual(alone['hours']['2024-02-14'][0], 5)
        self.assertEqual(alone['current']['upload'], 7 * 5)
        self.assertEqual(alone['previous']['covered'], 7)
        self.assertAlmostEqual(alone['change'], 1 / 6)
        self.assertIsNotNone(alone['month']['projected'])

    def test_route_authentication_validation_and_scope(self):
        client = self.app.test_client()
        url = '/ops/api/insights'
        self.assertEqual(client.get(url).status_code, 401)
        helpers.login(client, base='/ops')
        for query in ['', '?engine=invalid', '?engine=singbox&days=365', '?engine=xray&instance=bad', '?engine=singbox&instance=b']:
            self.assertEqual(client.get(url + query).status_code, 400)
        for days in [7, 14, 30]:
            data = client.get(url + '?engine=xray&days=%s&instance=a' % days).get_json()
            self.assertEqual(data['instances'], ['a'])
            self.assertEqual(len(data['hours']), days + 1)
        self.assertEqual(client.get(url + '?engine=singbox').get_json()['engine'], 'singbox')
        self.ctx.singbox_enabled = False
        self.assertEqual(client.get(url + '?engine=singbox').status_code, 409)
        self.ctx.xray.instances = []
        self.assertEqual(client.get(url + '?engine=xray').status_code, 409)


if __name__ == '__main__':
    unittest.main()
