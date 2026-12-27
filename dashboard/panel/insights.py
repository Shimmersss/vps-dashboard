"""Calendar traffic reports from a single read snapshot of the selected ledger."""
import calendar
import sqlite3
from datetime import datetime, time, timedelta

from flask import current_app, jsonify, request

from . import db

DAY = timedelta(days=1)


def _midnight(day, tz):
    return int(datetime.combine(day, time.min, tzinfo=tz).timestamp())


def _dates(first, count):
    return [first + DAY * i for i in range(count)]


def _scope(ids):
    # An empty tuple means the sing-box database. Xray queries only include configured instances.
    return ' AND instance IN (%s)' % ','.join('?' * len(ids)) if ids else ''


def _valid_bytes(ids):
    # SUM skips NULL and coerces text, so validate every input row within the same scan.
    up, down = ('up', 'down') if ids else ('upload', 'download')
    return f"MIN(typeof({up})='integer' AND {up}>=0 AND typeof({down})='integer' AND {down}>=0)"


def _daily(c, ids, first, today):
    fields = 'SUM(up),SUM(down),COUNT(DISTINCT instance)' if ids else 'SUM(upload),SUM(download),1'
    sql = (f'SELECT day,{fields},{_valid_bytes(ids)} FROM daily '
           f'WHERE day BETWEEN ? AND ?{_scope(ids)} GROUP BY day')
    data = {}
    for day, up, down, sources, valid in c.execute(sql, (first.isoformat(), today.isoformat(), *ids)):
        if not valid:
            raise sqlite3.DataError('Invalid daily byte counters')
        data[day] = (up, down, sources)
    return data


def _ranking(c, ids, first, last):
    # Only the day table knows the exact attributed bytes in this calendar period.
    # Full lifetime bytes of a connection last seen in this period would overstate it.
    fields = 'instance,tag' if ids else "'' AS instance,ip"
    up, down = ('up', 'down') if ids else ('upload', 'download')
    sql = (f'SELECT {fields},SUM({up}) AS sent,SUM({down}) AS received FROM daily '
           f'WHERE day BETWEEN ? AND ?{_scope(ids)} GROUP BY 1,2 '
           'HAVING sent+received>0 ORDER BY sent+received DESC,1,2 LIMIT 10')
    rows = c.execute(sql, (first.isoformat(), last.isoformat(), *ids))
    return [dict(instance=instance, key=key, upload=up, download=down) for instance, key, up, down in rows]


def _hourly(c, ids, dates, now, estimated_before):
    """Hours are local wall-clock hours. Fold repeated hours and leave nonexistent ones empty."""
    tz = now.tzinfo
    bounds = [_midnight(day, tz) for day in dates + [dates[-1] + DAY]]
    # UTC hour bins straddle local hours in e.g. Kathmandu. Use minute rows there.
    whole = all(start % 3600 == 0 for start in bounds)
    table = 'minute' if ids else 'series_hour' if whole else 'series_minute'
    value = 'up+down' if ids else 'upload+download'
    group = '(ts/3600)*3600' if whole and ids else 'ts'
    sql = (f'SELECT {group},SUM({value}),{_valid_bytes(ids)} FROM {table} '
           f'WHERE ts>=? AND ts<=?{_scope(ids)} GROUP BY 1')
    grid = {day.isoformat(): [None] * 24 for day in dates}
    estimated_days = set()
    for ts, total, valid in c.execute(sql, (bounds[0], int(now.timestamp()), *ids)):
        if not valid or not isinstance(total, int):
            raise sqlite3.DataError('Invalid hourly byte counters')
        moment = datetime.fromtimestamp(ts, tz)
        day = moment.date().isoformat()
        cells = grid[day]
        cells[moment.hour] = (cells[moment.hour] or 0) + total
        if table == 'series_hour' and total and ts < estimated_before:
            # The first post-upgrade sample can share an hour with the migration.
            # Only v2+ deltas also appear in the minute table.
            if ts + 3600 > estimated_before:
                exact = c.execute('SELECT SUM(upload+download) FROM series_minute WHERE ts>=? AND ts<?',
                                  (ts, ts + 3600)).fetchone()[0]
                if exact == total:
                    continue
            estimated_days.add(day)
    return grid, table, sorted(estimated_days)


def _since(c, ids):
    if ids:
        rows = c.execute('SELECT MIN(first) FROM counters WHERE 1=1' + _scope(ids) + ' GROUP BY instance', ids)
        starts = [r[0] for r in rows if isinstance(r[0], int) and r[0] > 0]
        # An aggregate period cannot be considered comparable before all its sources joined.
        return (max(starts) if len(starts) == len(ids) else None), None
    meta = dict(c.execute("SELECT key,value FROM meta WHERE key IN ('tracking_since','series_estimated_before')"))
    try:
        return int(meta.get('tracking_since') or 0) / 1000 or None, int(meta.get('series_estimated_before') or 0)
    except (TypeError, ValueError, OverflowError):
        raise sqlite3.DataError('Invalid tracking timestamps') from None


def _period(days):
    observed = [row for row in days if row['upload'] is not None]
    return dict(start=days[0]['day'], end=days[-1]['day'], days=days,
                covered=sum(row['covered'] for row in days),
                upload=sum(row['upload'] for row in observed) if observed else None,
                download=sum(row['download'] for row in observed) if observed else None)


def _month(days, now):
    """Project only when the month has at least three prior days and no known day gaps."""
    result = _period(days)
    del result['days']
    length = calendar.monthrange(now.year, now.month)[1]
    completed = len(days) - 1
    estimate = None
    if completed >= 3 and result['covered'] == len(days):
        mean = sum(day['upload'] + day['download'] for day in days[:-1]) / completed
        start, end = (_midnight(now.date() + DAY * i, now.tzinfo) for i in (0, 1))
        fraction_left = (end - now.timestamp()) / (end - start)
        estimate = result['upload'] + result['download'] + round(mean * (length - now.day + fraction_left))
    return dict(**result, projected=estimate, length=length, elapsed=len(days))


def report(ctx, days, ids=(), now=None):
    """ids is empty for sing-box, otherwise the selected Xray instance IDs."""
    now = now or datetime.now(ctx.store.tz)
    today = now.date()
    first = today - DAY * days
    previous = first - DAY * days
    month_start = today.replace(day=1)
    dates = _dates(first, days + 1)
    snapshot = ctx.xray.ledger.readonly() if ids else db.tx(ctx.store.reader(), 'DEFERRED')
    with snapshot as c:
        since, estimated_before = _since(c, ids)
        daily = _daily(c, ids, min(month_start, previous), today)
        hourly, source, estimated_days = _hourly(c, ids, dates, now, estimated_before)
        ranking = _ranking(c, ids, first, today - DAY)
        today_ranking = _ranking(c, ids, today, today)

    def day_row(day):
        key = day.isoformat()
        up, down, sources = daily.get(key, (None, None, 0))
        covered = bool(since and since <= _midnight(day, now.tzinfo) and sources == (len(ids) or 1))
        return dict(day=key, upload=up, download=down, covered=covered)

    current_days = [day_row(day) for day in dates]
    current = _period(current_days[:-1])
    prior = _period([day_row(day) for day in _dates(previous, days)])
    change = None
    if current['covered'] == prior['covered'] == days:
        baseline = prior['upload'] + prior['download']
        if baseline:
            change = (current['upload'] + current['download'] - baseline) / baseline
    mismatch = [row['day'] for row in current_days
                if (row['upload'] or 0) + (row['download'] or 0) != sum(v or 0 for v in hourly[row['day']])]
    return dict(engine='xray' if ids else 'singbox', instances=ids, timezone=str(now.tzinfo),
                as_of=now.isoformat(timespec='seconds'), current=current, previous=prior, change=change,
                today=current_days[-1], month=_month([day_row(d) for d in _dates(month_start, now.day)], now),
                hours=hourly, hour_source=source, estimated_hours=bool(estimated_days),
                estimated_days=estimated_days, inconsistent_days=mismatch,
                ranking=ranking, today_ranking=today_ranking)


def register(bp, ctx):
    @bp.get('/api/insights')
    def insights():
        engine = request.args.get('engine')
        days = request.args.get('days', '7')
        instance = request.args.get('instance', '')
        if engine not in ('singbox', 'xray') or days not in ('7', '14', '30'):
            return jsonify(error='请选择监控来源及 7、14 或 30 天的周期'), 400
        ids = ()
        if engine == 'xray':
            ids = tuple(i['id'] for i in ctx.xray.instances)
            if not ids:
                return jsonify(error='未启用 Xray'), 409
            if instance:
                if instance not in ids:
                    return jsonify(error='未找到该 Xray 实例'), 400
                ids = (instance,)
        elif not ctx.singbox_enabled:
            return jsonify(error='未启用 sing-box'), 409
        elif instance:
            return jsonify(error='实例筛选仅适用于 Xray'), 400
        try:
            return jsonify(report(ctx, int(days), ids))
        except sqlite3.Error:
            current_app.logger.exception('Traffic report unavailable')
            return jsonify(error='暂时无法读取流量账本，请稍后重试'), 503
