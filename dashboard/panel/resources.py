"""Shared host metrics. A single sampler owns psutil's thread-local CPU baselines."""
from collections import deque
import logging
import os
import threading
import time

import psutil

from . import system

log = logging.getLogger(__name__)
INTERVAL = 5
WINDOW = 3600


def _read(fn):
    try:
        return fn()
    except (psutil.Error, OSError, NotImplementedError):
        return None


def _rates(previous, current, elapsed):
    if not previous or not current or not 0 < elapsed <= INTERVAL * 3:
        return None, None
    deltas = (current.read_bytes - previous.read_bytes, current.write_bytes - previous.write_bytes)
    return tuple(round(n / elapsed) if n >= 0 else None for n in deltas)


class Resources:
    """One hour in memory, no extra disk writes or per-request system commands."""

    def __init__(self, path):
        self.path = str(path)
        self.lock = threading.Lock()
        self.rows = deque(maxlen=WINDOW // INTERVAL)
        self.latest = None
        self.last_io = self.last_at = None

    def run(self, stop):
        while not stop.is_set():
            try:
                self.sample()
            except Exception:
                log.exception('host sampling failed')
            stop.wait(INTERVAL)

    def sample(self):
        now = time.monotonic()
        elapsed = now - self.last_at if self.last_at is not None else 0
        cpu = _read(psutil.cpu_percent)
        cores = _read(lambda: psutil.cpu_percent(percpu=True))
        if not 0 < elapsed <= INTERVAL * 3:
            cpu = cores = None  # first sample is a baseline, not 0% utilisation
        load = _read(os.getloadavg)
        memory = _read(psutil.virtual_memory)
        swap = _read(psutil.swap_memory)
        disk = _read(lambda: system.disk(self.path))
        io = _read(lambda: psutil.disk_io_counters(nowrap=False))
        read, write = _rates(self.last_io, io, elapsed)
        self.last_io, self.last_at = io, now
        boot = _read(psutil.boot_time)
        timestamp = time.time()
        row = dict(t=int(timestamp * 1000), cpu=cpu, memory=memory.percent if memory else None,
                   load=round(load[0], 2) if load else None, read=read, write=write)
        details = dict(
            cores=cores, threads=psutil.cpu_count(), uptime=max(0, int(timestamp - boot)) if boot else None,
            loads=[round(n, 2) for n in load] if load else None,
            ram={'total': memory.total, 'available': memory.available} if memory else None,
            swap={'used': swap.used, 'total': swap.total, 'percent': swap.percent} if swap else None,
            disk=disk,
        )
        with self.lock:
            if self.rows and row['t'] <= self.rows[-1]['t']:
                self.rows.clear()  # wall clock corrected backwards
            self.rows.append(row)
            self.latest = {**row, **details}

    def current(self):
        with self.lock:
            if self.latest and time.time() * 1000 - self.latest['t'] <= INTERVAL * 3000:
                return self.latest
        return None

    def snapshot(self, seconds, after=0):
        now = int(time.time() * 1000)
        with self.lock:
            # A cursor missing from the retained window indicates a restart or expired tab.
            # Always send a complete window then, so the UI can discard obsolete history.
            cutoff = now - seconds * 1000
            incremental = after > 0 and after >= cutoff and any(r['t'] == after for r in reversed(self.rows))
            rows = []
            for row in reversed(self.rows):
                if row['t'] < cutoff or (incremental and row['t'] <= after):
                    break
                rows.append(row)
            rows.reverse()
            return dict(now=now, interval=INTERVAL, current=self.latest, incremental=incremental, series=rows)
