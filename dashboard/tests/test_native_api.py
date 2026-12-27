"""Optional real-core check: SINGBOX_TEST_BINARY=/path/to/sing-box python -m unittest ..."""
import http.server
import json
import os
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from helpers import cleanup, login, make_app, make_env, pb
from panel.collector import Collector
import grpc


@unittest.skipUnless(os.environ.get('SINGBOX_TEST_BINARY'), 'set SINGBOX_TEST_BINARY for the real-core test')
class NativeApiTest(unittest.TestCase):
    def test_managed_service_supports_authenticated_lifecycle_stream(self):
        binary = str(Path(os.environ['SINGBOX_TEST_BINARY']).resolve())
        with tempfile.TemporaryDirectory() as tmp:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
            config = {'outbounds': [{'type': 'direct', 'tag': 'direct'}],
                      'services': [{'type': 'api', 'tag': 'fork-dashboard-api', 'listen': '127.0.0.1',
                                    'listen_port': port, 'secret': 'integration-secret', 'dashboard': False}]}
            Path(tmp, '09_dashboard_api.json').write_text(json.dumps(config))
            subprocess.run([binary, 'check', '-C', tmp], capture_output=True, check=True)
            process = subprocess.Popen([binary, 'run', '-C', tmp], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            channel = grpc.insecure_channel('127.0.0.1:%d' % port)
            try:
                grpc.channel_ready_future(channel).result(timeout=10)
                subscribe = channel.unary_stream(pb.SUBSCRIBE, request_serializer=pb.SubscribeConnectionsRequest.SerializeToString,
                                                 response_deserializer=pb.ConnectionEvents.FromString)
                stream = subscribe(pb.SubscribeConnectionsRequest(interval=1_000_000_000),
                                   metadata=[('authorization', 'Bearer integration-secret')], timeout=10)
                batch = next(stream)
                self.assertTrue(batch.reset)
                stream.cancel()
                with self.assertRaises(grpc.RpcError) as caught:
                    next(subscribe(pb.SubscribeConnectionsRequest(), timeout=5))
                self.assertEqual(caught.exception.code(), grpc.StatusCode.UNAUTHENTICATED)
            finally:
                channel.close()
                process.terminate()
                process.wait(timeout=10)

    def test_socks_http_traffic_reaches_history_and_insights(self):
        """Real loopback POST → SOCKS → HTTP echo; count once from the native lifecycle stream."""
        binary = str(Path(os.environ['SINGBOX_TEST_BINARY']).resolve())
        payload = b'sing-box-local-transfer-' * 4096

        class Echo(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers['Content-Length']))
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Echo)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.shutdown)
        with socket.socket() as api_socket, socket.socket() as socks_socket:
            api_socket.bind(('127.0.0.1', 0))
            socks_socket.bind(('127.0.0.1', 0))
            api_port, socks_port = api_socket.getsockname()[1], socks_socket.getsockname()[1]

        root = make_env(extra={'singbox': {'api_address': '127.0.0.1:%d' % api_port}})
        self.addCleanup(cleanup, root)
        app, ctx = make_app(root)
        self.addCleanup(ctx.store.writer.close)
        self.addCleanup(ctx.store.reader().close)
        config = {
            'inbounds': [{'type': 'socks', 'tag': 'local', 'listen': '127.0.0.1', 'listen_port': socks_port}],
            'outbounds': [{'type': 'direct', 'tag': 'local-exit'}],
            'services': [{'type': 'api', 'tag': 'dashboard', 'listen': '127.0.0.1', 'listen_port': api_port,
                          'secret': ctx.settings.secrets['api_secret'], 'dashboard': False}],
        }
        path = root / 'sing-box.json'
        path.write_text(json.dumps(config))
        subprocess.run([binary, 'check', '-c', str(path)], check=True, capture_output=True, timeout=10)
        process = subprocess.Popen([binary, 'run', '-c', str(path)], cwd=root,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait, timeout=10)
        self.addCleanup(process.terminate)
        collector = Collector(ctx)
        self.addCleanup(collector.channel.close)
        grpc.channel_ready_future(collector.channel).result(timeout=10)
        stream = collector.subscribe(pb.SubscribeConnectionsRequest(interval=collector.interval),
                                     metadata=collector.metadata, timeout=15)
        self.addCleanup(stream.cancel)
        first = next(stream)
        self.assertTrue(first.reset)
        ctx.store.ingest(first)
        # Use a single local SOCKS5 connection. Keep the complete HTTP bytes to independently
        # verify both counters without an external client or host proxy configuration.
        request = (b'POST /echo HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nContent-Length: %d\r\nConnection: close\r\n\r\n'
                   % (server.server_port, len(payload))) + payload
        with socket.create_connection(('127.0.0.1', socks_port), timeout=7) as sock, sock.makefile('rb') as reply:
            sock.sendall(b'\x05\x01\x00')
            self.assertEqual(reply.read(2), b'\x05\x00')
            sock.sendall(b'\x05\x01\x00\x01' + socket.inet_aton('127.0.0.1') + server.server_port.to_bytes(2, 'big'))
            self.assertEqual(reply.read(4), b'\x05\x00\x00\x01')
            self.assertEqual(len(reply.read(6)), 6)  # bound IPv4 address and port
            sock.sendall(request)
            response = reply.read()
        self.assertEqual(response.partition(b'\r\n\r\n')[2], payload)
        for batch in stream:
            ctx.store.ingest(batch)
            if any(event.type == pb.EVENT_CLOSED for event in batch.events):
                break
        stream.cancel()

        ledger = ctx.store.totals()
        self.assertEqual(ledger['connections'], 1)
        counters = {key: ledger[key] for key in ('upload', 'download')}
        self.assertEqual(counters, dict(upload=len(request), download=len(response)))
        client = app.test_client()
        login(client)
        params = dict(ip='127.0.0.1', inbound='socks/local', outbound='local-exit',
                      since='1h', min_bytes=len(payload) * 2)
        history = client.get('/monitor/api/history', query_string=params).get_json()
        self.assertEqual(history['summary'], dict(connections=1, **counters))
        self.assertEqual(history['total'], 1)
        self.assertEqual(history['rows'][0]['online'], 0)
        params['outbound'] = 'other'
        self.assertEqual(client.get('/monitor/api/history', query_string=params).get_json()['total'], 0)
        report = client.get('/monitor/api/insights?engine=singbox&days=7').get_json()
        self.assertEqual(report['engine'], 'singbox')
        self.assertEqual(report['today_ranking'], [dict(instance='', key='127.0.0.1', **counters)])
        self.assertEqual({key: report['today'][key] for key in counters}, counters)
        self.assertEqual(sum(n or 0 for n in report['hours'][report['today']['day']]), sum(counters.values()))
        self.assertEqual(report['inconsistent_days'], [])
