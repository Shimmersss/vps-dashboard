import json
import unittest
from unittest.mock import patch

import helpers
import test_xray_dashboard as fixtures


class ReliabilityTests(unittest.TestCase):
    setUp = fixtures.DashboardTest.setUp
    tearDown = fixtures.DashboardTest.tearDown

    def get(self, engine='singbox', span='24h'):
        with patch('panel.reliability.time.time', return_value=self.now):
            response = self.client.get('/monitor/api/reliability', query_string={'engine': engine, 'range': span})
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def probe(self, age, ok, ms=40, target='trace', tag='direct'):
        with self.ctx.store.write() as db:
            db.execute('INSERT INTO probes VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (self.now - age, tag, target, ok, '', '', '', 2, ms, '' if ok else 'HTTP 403'))

    @staticmethod
    def cell(data, target='trace', tag='direct'):
        row = next(row for row in data['rows'] if row['tag'] == tag)
        return next(cell for cell in row['cells'] if cell['target'] == target)

    def test_authentication_mode_and_window(self):
        url = '/monitor/api/reliability'
        self.assertEqual(self.app.test_client().get(url + '?engine=singbox').status_code, 401)
        for qs in ('', '?engine=both', '?engine=xray&range=30d'):
            self.assertEqual(self.client.get(url + qs).status_code, 400)
        self.ctx.singbox_enabled = False
        self.assertEqual(self.client.get(url + '?engine=singbox').status_code, 409)
        self.assertEqual(self.get('xray')['summary']['samples'], 0)
        with patch.object(self.ctx.xray, 'ledger', None):
            self.assertEqual(self.client.get(url + '?engine=xray').status_code, 409)

    def test_malformed_xray_history_returns_an_error_without_disclosing_row_content(self):
        ledger = self.ctx.xray.ledger
        for raw in (None, 'invalid-history', 'null', '[]', 'true', '{}', '{"targets":null}', '{"targets":[]}',
                    '{"targets":{"invalid-history":null}}', '{"targets":{"trace":{"ok":"false"}}}'):
            with self.subTest(raw=raw):
                with ledger.lock, ledger.db:
                    ledger.db.execute("INSERT OR REPLACE INTO probe_history VALUES('main','out-a',?,?)", (self.now, raw))
                with self.assertLogs(self.app.logger, level='ERROR') as logs:
                    response = self.client.get('/monitor/api/reliability?engine=xray')
                self.assertEqual(response.status_code, 503)
                self.assertIn('error', response.get_json())
                self.assertNotIn('invalid-history', response.get_data(as_text=True))
                self.assertNotIn('invalid-history', str(logs.output))
        self.assertEqual(self.get()['summary']['samples'], 0)

    def test_empty_round_is_unknown_and_invalid_timing_cannot_be_a_measurement(self):
        ledger = self.ctx.xray.ledger
        with ledger.lock, ledger.db:
            ledger.db.executemany("INSERT INTO probe_history VALUES('main','out-a',?,?)", [
                (self.now - 60, '{"targets":{"trace":{"ok":true,"total_ms":true}}}'),
                (self.now, '{"targets":{}}'),
            ])
        cell = self.cell(self.get('xray'), tag='out-a')
        self.assertEqual(cell['status'], 'missing')
        self.assertEqual(cell['samples'], 1)
        self.assertEqual(cell['timed'], 0)
        self.assertIsNone(cell['p95_ms'])

    def test_corrupt_singbox_records_return_service_error_and_subsequent_reads_work(self):
        for age, ok, target in [(0.5, 1, 'trace'), (0, 2, 'trace'), (0, 1, None)]:
            with self.subTest(age=age, ok=ok, target=target):
                self.probe(age, ok, target=target)
                with self.assertLogs(self.app.logger, level='ERROR'):
                    response = self.client.get('/monitor/api/reliability?engine=singbox')
                self.assertEqual(response.status_code, 503)
                with self.ctx.store.write() as db:
                    db.execute('DELETE FROM probes')
                self.assertEqual(self.get()['summary']['samples'], 0)

    def test_empty_disabled_and_outbound_overrides(self):
        self.ctx.settings.values['probes'].update(skip=['decodo-us-10003'],
            targets_by_outbound={'direct': [{'name': 'custom'}]})
        self.probe(100, 1, tag='decodo-us-10003')
        self.probe(100, 1, tag='removed')
        data = self.get()
        self.assertFalse(data['enabled'])
        self.assertEqual(data['summary']['samples'], 0)
        self.assertIsNone(data['summary']['p95_ms'])
        self.assertEqual(self.cell(data, 'custom')['status'], 'missing')
        self.assertEqual({r['tag'] for r in data['rows']}, {'direct', 'oxylabs-8001'})
        self.probe(100, 1)
        self.assertEqual(self.cell(self.get())['status'], 'archived')

    def test_p95_uses_successes_only_buckets_have_exact_boundaries(self):
        self.probe(3600, 1, 99999)
        self.probe(-1, 1, 99999)
        self.probe(0, 0, 88888)
        self.probe(3599, 0, 77777)
        for i in range(20):
            self.probe(3599 - i * 150, 1, i)
        data = self.get(span='1h')
        cell = self.cell(data)
        self.assertEqual((cell['samples'], cell['failures'], cell['timed']), (21, 1, 20))
        self.assertEqual(cell['bins'][0], [1, 0, 0])
        self.assertEqual(cell['bins'][-1], [1, 1, None])
        self.assertEqual(sum(b[0] for b in cell['bins']), 21)
        self.assertEqual(data['summary']['p95_ms'], 18)
        self.assertEqual(cell['status'], 'failed')
        self.assertIsNone(cell['last_ms'])

    def test_incidents_break_on_gaps_and_omitted_targets(self):
        self.probe(3000, 0)
        self.assertEqual(self.cell(self.get())['status'], 'stale')
        self.probe(1200, 0)
        self.probe(900, 1, target='YouTube')
        self.assertEqual(self.cell(self.get())['status'], 'missing')
        self.probe(600, 0)
        self.probe(300, 0)
        self.probe(0, 1)
        cell = self.cell(self.get())
        self.assertEqual(cell['status'], 'ok')
        self.assertEqual(cell['reasons'], [['HTTP 403', 4]])
        self.assertEqual([i['count'] for i in cell['incidents']], [2, 1, 1])
        self.assertEqual([i['recovered'] for i in cell['incidents']], [self.now, None, None])

    def test_no_cross_engine_or_cross_instance_aggregation(self):
        self.probe(0, 1, ms=777)
        ledger = self.ctx.xray.ledger
        node = self.ctx.xray.rows['main'][0]
        self.ctx.xray.rows['main'].append(node.copy())
        self.ctx.xray.instances.append(dict(self.ctx.xray.instances[0], id='second'))
        self.ctx.xray.rows['second'] = [dict(node, instance='second')]
        with patch('panel.xray.time.time', return_value=self.now):
            ledger.save_probes([
                ('main', 'out-a', {'targets': {'trace': {'ok': 1}, 'Instagram': {'ok': 1, 'total_ms': 22}}}),
                ('second', 'out-a', {'targets': {'trace': {'ok': 0, 'total_ms': 120, 'error': 'timeout'}}}),
                ('retired', 'out-a', {'targets': {'trace': {'ok': 1, 'total_ms': 900}}}),
            ])
        with self.ctx.store.write() as db:
            db.execute('INSERT INTO quality VALUES(?,?,?,?,?,?,?,?,?)',
                       (self.now, 'upstream', 'out-a', 1, 22, 35, 2, 1000, 5))
        xray = self.get('xray')
        self.assertEqual(len(xray['rows']), 2)
        self.assertTrue(all(row['network'] is None for row in xray['rows']))
        self.assertIsNone(self.cell(xray, tag='out-a')['p95_ms'])
        self.assertEqual(xray['summary']['samples'], 3)
        self.assertEqual(xray['summary']['p95_ms'], 22)
        self.assertEqual(xray['summary']['statuses']['failed'], 1)
        self.assertEqual(self.get()['summary']['p95_ms'], 777)
        self.assertNotIn('timeout', json.dumps(self.get()))

    def test_history_not_limited_to_recent_xray_details(self):
        ledger = self.ctx.xray.ledger
        result = json.dumps({'targets': {'trace': {'ok': 1, 'total_ms': 42}}})
        with ledger.lock, ledger.db:
            ledger.db.executemany("INSERT INTO probe_history VALUES('main','out-a',?,?)",
                                  [(self.now - i * 60, result) for i in range(1800)])
        data = self.get('xray', '7d')
        self.assertEqual(data['summary']['samples'], 1800)
        self.assertEqual(data['summary']['p95_ms'], 42)

    def test_cold_start_retains_evidence_without_inventing_current_routes(self):
        self.ctx.xray.rows.clear()
        with patch('panel.xray.time.time', return_value=self.now):
            self.ctx.xray.ledger.save_probes([
                ('main', 'out-a', {'targets': {'trace': {'ok': 1, 'total_ms': 7}}}),
                ('removed', 'out-a', {'targets': {'trace': {'ok': 1, 'total_ms': 77}}}),
            ])
        data = self.get('xray')
        self.assertEqual(data['summary']['samples'], 1)
        self.assertEqual(data['summary']['statuses'], {'archived': 1})
        self.assertEqual(self.cell(data, tag='out-a')['p95_ms'], 7)

    def test_upstream_quality_and_bounded_incident_details(self):
        for i in range(60):
            self.probe(i * 60, i % 2, tag='oxylabs-8001')
        with self.ctx.store.write() as db:
            db.executemany('INSERT INTO quality VALUES(?,?,?,?,?,?,?,?,?)', [
                (self.now, 'upstream', 'oxylabs-8001', 2, 3.5, 10, 2, 1000, 5),
                (self.now - 300, 'upstream', 'oxylabs-8001', 1, 3, 7, 1, 1000, 0),
                (self.now, 'direct', 'direct', 10, 400, 800, 5, 1000, 100),
            ])
        data = self.get()
        self.assertEqual(data['summary']['incident_count'], 30)
        self.assertEqual(len(self.cell(data, tag='oxylabs-8001')['incidents']), 20)
        network = {row['tag']: row['network'] for row in data['rows']}
        self.assertIsNone(network['direct'])
        self.assertEqual(network['oxylabs-8001']['peak_p90_ms'], 10)
        self.assertEqual(network['oxylabs-8001']['retrans_pct'], 0.25)

    def test_alerts_apply_source_before_limit_and_include_open_older_events(self):
        rows = [('collector', 'sing', self.now - 86401, 0),
                ('disk', 'shared', self.now - 86500, self.now - 20),
                ('cert', 'outside', self.now - 87000, self.now - 86500)]
        rows += [('xray:main', 'xray', self.now - i, 0) for i in range(150)]
        with self.ctx.store.write() as db:
            db.executemany('INSERT INTO alerts(key,message,opened,resolved) VALUES(?,?,?,?)', rows)
        sing = self.get()
        self.assertEqual([a['message'] for a in sing['alerts']], ['sing', 'shared'])
        self.assertFalse(sing['alerts_truncated'])
        xray = self.get('xray')
        self.assertEqual(len(xray['alerts']), 50)
        self.assertTrue(xray['alerts_truncated'])
        self.assertTrue(all(a['message'] == 'xray' and 'key' not in a for a in xray['alerts']))
