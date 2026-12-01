"""Dependency-free, thread-safe metric registry with Prometheus text exposition.

Labels are restricted to bounded vocabularies (route template, status class, error code, variant).
No request payloads, feature values, credentials or filesystem paths are ever stored.
"""
import math
import threading
from collections import defaultdict

LATENCY_BUCKETS_MS = (5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000)


def _escape_help(text):
    return str(text).replace("\\", "\\\\").replace("\n", "\\n")


def _escape_label_value(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


class Registry:
    def __init__(self):
        self._lock = threading.Lock()
        self._meta = {}  # name -> (metric_type, help_text)
        self.reset()

    def reset(self):
        with getattr(self, "_lock", threading.Lock()):
            self.counters = defaultdict(float)      # (name, labels) -> value
            self.gauges = {}                        # (name, labels) -> value
            self.histograms = {}                    # (name, labels) -> {count, sum, bounds, buckets, values}
            self.info = {}

    @staticmethod
    def _key(name, labels):
        clean = {}
        for k, v in (labels or {}).items():
            clean[k] = "" if v is None else str(v)
        return name, tuple(sorted(clean.items()))

    def register_metric(self, name, metric_type, help_text):
        with self._lock:
            self._meta[name] = (metric_type, help_text)

    def init_counter(self, name, **labels):
        with self._lock:
            self.counters.setdefault(self._key(name, labels), 0.0)

    def inc(self, name, value=1.0, **labels):
        val = float(value)
        if not math.isfinite(val) or val < 0:
            raise ValueError(f"Counter increment must be finite and non-negative, got {value!r}")
        with self._lock:
            self.counters[self._key(name, labels)] += val

    def set_gauge(self, name, value, **labels):
        val = float(value)
        if not math.isfinite(val):
            raise ValueError(f"Gauge value must be finite, got {value!r}")
        with self._lock:
            self.gauges[self._key(name, labels)] = val

    def set_info(self, name, **labels):
        clean = {k: ("" if v is None else str(v)) for k, v in labels.items()}
        with self._lock:
            self.info[name] = clean

    def observe(self, name, value, buckets=LATENCY_BUCKETS_MS, keep=2048, **labels):
        val = float(value)
        if not math.isfinite(val):
            return
        bounds = tuple(sorted(buckets))
        with self._lock:
            key = self._key(name, labels)
            h = self.histograms.get(key)
            if h is None:
                h = {
                    "count": 0,
                    "sum": 0.0,
                    "bounds": bounds,
                    "buckets": {b: 0 for b in bounds},
                    "values": [],
                }
                self.histograms[key] = h
            h["count"] += 1
            h["sum"] += val
            for b in h["bounds"]:
                if val <= b:
                    h["buckets"][b] += 1
            h["values"].append(val)
            del h["values"][:-keep]          # bounded memory; used for p95/p99

    def counter(self, name, **labels):
        with self._lock:
            return self.counters.get(self._key(name, labels), 0.0)

    def counter_sum(self, name, **match):
        with self._lock:
            return sum(
                v for (n, lab), v in self.counters.items()
                if n == name and all(dict(lab).get(k) == str(x) for k, x in match.items())
            )

    def percentile(self, name, q, **labels):
        with self._lock:
            h = self.histograms.get(self._key(name, labels))
            vals = sorted(h["values"]) if h else []
        if not vals:
            return None
        return vals[min(len(vals) - 1, math.ceil(q * len(vals)) - 1)]

    def histogram_count(self, name, **labels):
        with self._lock:
            h = self.histograms.get(self._key(name, labels))
            return h["count"] if h else 0

    def snapshot(self):
        with self._lock:
            return {
                "counters": {f"{n}{dict(l)}": v for (n, l), v in self.counters.items()},
                "gauges": {f"{n}{dict(l)}": v for (n, l), v in self.gauges.items()},
                "histograms": {
                    f"{n}{dict(l)}": {"count": h["count"], "sum": h["sum"]}
                    for (n, l), h in self.histograms.items()
                },
            }

    def render_prometheus(self):
        def fmt(labels, extra=None):
            items = [(k, v) for k, v in labels] + list((extra or {}).items())
            if not items:
                return ""
            return "{" + ",".join(f'{k}="{_escape_label_value(v)}"' for k, v in items) + "}"

        lines = []
        with self._lock:
            by_family = {}  # name -> (metric_type, [sample_lines])

            for (n, l), v in sorted(self.counters.items()):
                by_family.setdefault(n, ("counter", []))[1].append(f"{n}{fmt(l)} {v}")

            for (n, l), v in sorted(self.gauges.items()):
                by_family.setdefault(n, ("gauge", []))[1].append(f"{n}{fmt(l)} {v}")

            for (n, l), h in sorted(self.histograms.items()):
                samples = by_family.setdefault(n, ("histogram", []))[1]
                for b in h["bounds"]:
                    samples.append(f"{n}_bucket{fmt(l, {'le': b})} {h['buckets'][b]}")
                samples.append(f"{n}_bucket{fmt(l, {'le': '+Inf'})} {h['count']}")
                samples.append(f"{n}_sum{fmt(l)} {h['sum']}")
                samples.append(f"{n}_count{fmt(l)} {h['count']}")

            for n, labels in sorted(self.info.items()):
                clean = sorted((k, "" if v is None else str(v)) for k, v in labels.items())
                by_family.setdefault(n, ("gauge", []))[1].append(f"{n}{fmt(clean)} 1")

            for name in sorted(by_family):
                inferred_type, samples = by_family[name]
                meta = self._meta.get(name)
                if meta is not None:
                    metric_type, help_text = meta
                    lines.append(f"# HELP {name} {_escape_help(help_text)}")
                else:
                    metric_type = inferred_type
                lines.append(f"# TYPE {name} {metric_type}")
                lines.extend(samples)

        return ("\n".join(lines) + "\n") if lines else ""


REGISTRY = Registry()
