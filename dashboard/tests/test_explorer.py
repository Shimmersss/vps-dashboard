"""Explorer integration with actual ingest, SQLite grouping, paginated APIs and CSV."""
import csv
import io
import unittest

from helpers import batch, cleanup, conn, event, login, make_app, make_env, pb


class ExplorerTest(unittest.TestCase):
    def setUp(self):
        root = make_env()
        self.addCleanup(cleanup, root)
        self.app, self.ctx = make_app(root)
        self.client = self.app.test_client()
        login(self.client)
        # Five connections, three groups. The same destination is reached via two exits.
        rows = [
            conn('a', up=10, down=15, outbound='edge'),
            conn('b', up=25, down=40, outbound='edge'),
            conn('c', up=500, down=1000, outbound='edge-alt'),
            conn('d', up=1, down=19, domain='sub.example.com', outbound='edge'),
            conn('e', up=8, down=22, domain='a_b.example.com', outbound='edge', closed=True),
        ]
        self.ctx.store.ingest(batch(*(event(pb.EVENT_NEW, row.id, row) for row in rows)))

    def history(self, **params):
        response = self.client.get('/monitor/api/history', query_string=params)
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_rollup_and_snapshot_time(self):
        data = self.ctx.store.history(min_bytes=25, limit=1)
        self.assertEqual(data['total'], 2)
        self.assertEqual(len(data['rows']), 1)
        self.assertEqual(data['summary'], dict(connections=4, upload=543, download=1077))
        live = self.client.get('/monitor/api/connections').get_json()
        self.assertEqual(len(live['rows']), 4)
        self.assertGreaterEqual(live['at'], live['rows'][0]['started'])

    def test_exit_filter_aggregates_only_matching_connections(self):
        for since in ('all', '1h'):
            data = self.history(since=since, outbound='edge', min_bytes=90)
            self.assertEqual(data['total'], 1)
            self.assertEqual(data['summary'], dict(connections=2, upload=35, download=55))
            row = data['rows'][0]
            self.assertEqual((row['outbounds'], row['online'], row['total']), ('edge', 2, 90))
            self.assertEqual(self.history(since=since, outbound='edge', min_bytes=91)['total'], 0)

    def test_exact_group_and_literal_search(self):
        params = dict(ip='8.8.8.8', domain='EXAMPLE.com.', protocol='tcp/tls', inbound='vless/vless-esa-ws-in')
        for since in ('all', '24h'):
            self.assertEqual(self.history(**params, since=since)['summary']['connections'], 3)
            for field in (*params, 'outbound'):
                bad = {**params, field: "x' OR 1=1 --"}
                self.assertEqual(self.history(**bad, since=since)['total'], 0)
        self.assertEqual(self.history(q='_')['total'], 1)
        self.assertEqual(self.history(q='%')['total'], 0)

    def test_online_sort_respects_filter_and_pagination(self):
        for _ in range(2):
            first = self.history(sort='online', outbound='edge', limit=1)
            next_page = self.history(sort='online', outbound='edge', limit=1, offset=1)
            self.assertEqual(first['total'], 3)
            self.assertEqual(first['rows'][0]['online'], 2)
            self.assertEqual(next_page['rows'][0]['online'], 1)
            self.assertEqual(first['summary'], next_page['summary'])
        self.assertEqual(self.history(sort='online', dir='asc')['rows'][0]['online'], 0)

    def test_summary_and_page_share_a_snapshot_across_ingest(self):
        # Trigger an actual WAL write after the summary, just before the page SELECT.
        store = self.ctx.store
        reader = store.reader()
        inserted = []

        def write_between_queries(statement):
            if ' ORDER BY ' in statement and not inserted:
                store.ingest(batch(event(pb.EVENT_NEW, 'later', conn('later', up=100, domain='later.test'))))
                inserted.append(True)

        reader.set_trace_callback(write_between_queries)
        try:
            page = store.history()
        finally:
            reader.set_trace_callback(None)
        self.assertTrue(inserted)
        self.assertEqual((page['total'], len(page['rows'])), (3, 3))
        self.assertEqual(page['summary']['upload'], sum(r['upload'] for r in page['rows']))
        self.assertEqual(store.history()['total'], 4)

    def test_export_applies_same_filters_and_order_across_pages(self):
        params = dict(outbound='edge', since='7d', min_bytes=25, q='example', sort='total', dir='asc', limit=1)
        first = self.history(**params)
        self.assertEqual(first['total'], 2)
        response = self.client.get('/monitor/api/export/history.csv', query_string=params)
        rows = list(csv.DictReader(io.StringIO(response.data.decode('utf-8-sig'))))
        self.assertEqual([(row['domain'], row['total']) for row in rows],
                         [('a_b.example.com', '30'), ('example.com', '90')])
        self.assertEqual(rows[0]['domain'], first['rows'][0]['domain'])
