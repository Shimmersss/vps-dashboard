"""Read-only exit reliability report from completed probe rounds and the alert ledger."""
from collections import Counter, deque
from itertools import groupby
import json
import sqlite3
import time

from flask import current_app, jsonify, request

from .db import tx
from .probes import targets_for
from .store import RANGES

BINS = 24
INCIDENT_LIMIT = 20
ALERT_LIMIT = 50


def _p95(values):
    """Nearest rank. Retain only successful measurements, including real zeroes."""
    return sorted(values)[(95 * len(values) - 1) // 100] if values else None


def _summary_p95(histogram):
    # Keep only a count per timing for the entire fleet, rather than holding
    # all seven days of latency values from every exit at once.
    remaining = (95 * sum(histogram.values()) + 99) // 100
    for ms in sorted(histogram):
        remaining -= histogram[ms]
        if remaining <= 0:
            return ms
    return None


class _Target:
    """A single (exit, target). Missing rounds and stale gaps break an incident."""

    def __init__(self, name, configured):
        self.name = name
        self.configured = configured
        self.samples = self.failures = self.incident_count = 0
        self.last_at = self.last_ms = self.last_ok = None
        self.bins = [[0, 0, []] for _ in range(BINS)]
        self.incidents = deque(maxlen=INCIDENT_LIMIT)
        self.reasons = Counter()

    def observe(self, at, previous, stale_after, bucket, result):
        if not isinstance(result, dict) or result.get('ok') not in (0, 1):
            raise sqlite3.DataError('Invalid probe observation')
        ok = bool(result['ok'])
        ms = result.get('total_ms')
        if type(ms) is not int or ms < 0 or not ok:
            ms = None
        continued = self.last_ok is False and self.last_at == previous and at - previous <= stale_after
        self.last_at, self.last_ok, self.last_ms = at, ok, ms
        self.samples += 1
        self.bins[bucket][0] += 1
        if ok:
            if ms is not None:
                self.bins[bucket][2].append(ms)
            if continued:
                self.incidents[-1]['recovered'] = at
            return
        self.failures += 1
        self.bins[bucket][1] += 1
        error = result.get('error')
        error = error[:120] if isinstance(error, str) else ''
        self.reasons[error] += 1
        if not continued:
            self.incident_count += 1
            self.incidents.append({'start': at, 'count': 0, 'recovered': None})
        event = self.incidents[-1]
        event.update(last=at, count=event['count'] + 1, error=error)

    def report(self, latest_round, now, stale_after, all_times):
        if not self.configured:
            status = 'archived'
        elif self.last_at is None or self.last_at != latest_round:
            status = 'missing'
        elif now - self.last_at > stale_after:
            status = 'stale'
        else:
            status = 'ok' if self.last_ok else 'failed'
        times = [ms for _, _, values in self.bins for ms in values]
        all_times.update(times)
        return {
            'target': self.name, 'samples': self.samples, 'failures': self.failures, 'status': status,
            'last_at': self.last_at, 'last_ok': self.last_ok, 'last_ms': self.last_ms,
            'timed': len(times), 'p95_ms': _p95(times),
            'bins': [[n, failures, _p95(values)] for n, failures, values in self.bins],
            'incidents': list(reversed(self.incidents)), 'incident_count': self.incident_count,
            'reasons': self.reasons.most_common(3),
        }


def _exits(ctx, db, engine, since, now):
    if engine == 'singbox':
        for out in ctx.prober.outbounds():
            tag = out['tag']
            yield '', tag, out['label'], targets_for(ctx.settings, tag)
        return
    # Multiple inbound nodes can share one measured exit. Keep identical tags
    # in different instances separate. Don't copy live users or credentials.
    with ctx.xray.lock:
        sampled = set(ctx.xray.rows)
        active = {(node['instance'], node['outbound']) for nodes in ctx.xray.rows.values()
                  for node in nodes if node['probe'] and node['outbound']}
    instances = {i['id']: i.get('label') or i['id'] for i in ctx.xray.instances}
    # After a restart StatsService may be unavailable while the probe ledger
    # is intact. Preserve the evidence without declaring any route current.
    for instance in sorted(instances.keys() - sampled):
        tags = db.execute('''SELECT DISTINCT tag FROM probe_history WHERE instance=?
                             AND at>? AND at<=? ORDER BY tag''', (instance, since, now))
        for row in tags:
            if not isinstance(row['tag'], str):
                raise sqlite3.DataError('Invalid Xray exit tag')
            yield instance, row['tag'], instances[instance] + ' · ' + row['tag'], []
    for instance, tag in sorted(active):
        if instance in instances:
            yield instance, tag, instances[instance] + ' · ' + tag, ctx.settings.get('probes.targets') or []


def _xray_targets(raw):
    # A broken round must not be interpreted as an empty measurement or
    # silently inflate success rates by excluding malformed targets.
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError, RecursionError):
        raise sqlite3.DataError('Invalid Xray probe history JSON') from None
    if not isinstance(payload, dict) or not isinstance(payload.get('targets'), dict):
        raise sqlite3.DataError('Invalid Xray probe history structure')
    return payload['targets']


def _rounds(db, instance, tag, since, now):
    if instance:
        rows = db.execute('''SELECT at,result FROM probe_history WHERE instance=? AND tag=?
                             AND at>? AND at<=? ORDER BY at''', (instance, tag, since, now))
        for row in rows:
            yield row['at'], _xray_targets(row['result'])
        return
    # Same-second duplicate writes count once, matching Prober.probe_health.
    rows = db.execute('''SELECT at,target,MAX(ok) ok,MAX(CASE WHEN ok=1 THEN total_ms END) total_ms,
                         MAX(error) error FROM probes WHERE outbound=? AND at>? AND at<=?
                         GROUP BY at,target ORDER BY at''', (tag, since, now))
    for at, group in groupby(rows, key=lambda row: row['at']):
        yield at, {row['target']: dict(row) for row in group}


def _network(db, tag, since, now):
    # Only sing-box upstream tags identify a path. The host-wide "direct"
    # segment also includes unrelated TCP sockets and cannot be attributed.
    row = db.execute("""SELECT COUNT(*) samples,MAX(ts) last_at,MAX(rtt_p90) peak_p90_ms,
                        SUM(sent) sent,SUM(retrans) retrans FROM quality
                        WHERE segment='upstream' AND key=? AND ts>? AND ts<=?""", (tag, since, now)).fetchone()
    if not row['samples']:
        return None
    return {'samples': row['samples'], 'last_at': row['last_at'], 'peak_p90_ms': row['peak_p90_ms'],
            'retrans_pct': round(100 * row['retrans'] / row['sent'], 3) if row['sent'] and row['retrans'] is not None else None}


def _alerts(ctx, engine, since, now):
    # Filter by engine before limiting; a burst on one core must not hide the other.
    rows = ctx.store.reader().execute('''SELECT id,key,level,message,opened,resolved,acked FROM alerts
                                        WHERE opened<=? AND (resolved=0 OR resolved>?)
                                        ORDER BY opened DESC,id DESC''', (now, since))
    visible = []
    while len(visible) <= ALERT_LIMIT:
        batch = rows.fetchmany(128)
        if not batch:
            break
        visible.extend(ctx.alerts.for_engine([dict(row) for row in batch], engine))
    for item in visible:
        del item['key']
    return visible[:ALERT_LIMIT], len(visible) > ALERT_LIMIT


def report(ctx, engine, span):
    now = int(time.time())
    since = now - RANGES[span]
    step = RANGES[span] // BINS
    stale_after = max(120, int(ctx.settings.get('probes.interval_seconds')) * 3)
    rows, times = [], Counter()
    reader = ctx.xray.ledger.readonly() if engine == 'xray' else tx(ctx.store.reader(), 'DEFERRED')
    with reader as db:
        for instance, tag, label, configured in _exits(ctx, db, engine, since, now):
            targets = {t['name']: _Target(t['name'], True) for t in configured}
            previous = None
            for at, results in _rounds(db, instance, tag, since, now):
                if not isinstance(at, int):
                    raise sqlite3.DataError('Invalid probe timestamp')
                index = (at - since - 1) // step
                for name, result in results.items():
                    if not isinstance(name, str):
                        raise sqlite3.DataError('Invalid probe target')
                    if name not in targets:
                        targets[name] = _Target(name, False)
                    targets[name].observe(at, previous, stale_after, index, result)
                previous = at
            rows.append({
                'instance': instance, 'tag': tag, 'label': label,
                'network': _network(db, tag, since, now) if engine == 'singbox' else None,
                'cells': [target.report(previous, now, stale_after, times) for target in targets.values()],
            })
    cells = [cell for row in rows for cell in row['cells']]
    summary = {key: sum(cell[key] for cell in cells) for key in ('samples', 'failures', 'incident_count', 'timed')}
    summary.update(p95_ms=_summary_p95(times), statuses=dict(Counter(c['status'] for c in cells)))
    alerts, truncated = _alerts(ctx, engine, since, now)
    return {
        'engine': engine, 'range': span, 'since': since, 'now': now, 'step': step,
        'stale_after': stale_after, 'enabled': bool(ctx.settings.get('probes.enabled')),
        'worker_error': ctx.prober.error if engine == 'singbox' else ctx.xray.probe_error,
        'rows': rows, 'summary': summary, 'alerts': alerts, 'alerts_truncated': truncated,
    }


def register(bp, ctx):
    @bp.get('/api/reliability')
    def reliability():
        engine = request.args.get('engine')
        span = request.args.get('range', '24h')
        if engine not in ('singbox', 'xray') or span not in ('1h', '6h', '24h', '7d'):
            return jsonify(error='无效的监控来源或时间范围'), 400
        if not (ctx.singbox_enabled if engine == 'singbox' else ctx.xray.ledger):
            return jsonify(error='该监控来源未启用'), 409
        try:
            return jsonify(report(ctx, engine, span))
        except sqlite3.Error:
            current_app.logger.exception('Reliability report unavailable')
            return jsonify(error='暂时无法读取探测记录，请稍后重试'), 503
