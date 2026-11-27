"""Measure real timings against a running API in demo mode (it RESETS that database).

    python backend/scripts/benchmark.py --base http://127.0.0.1:8110 --runs 10

Prints a Markdown table; results are copied into BENCHMARKS.md by hand together with the machine description.
"""
import argparse
import platform
import statistics
import time
from pathlib import Path

import httpx

CSV = Path(__file__).resolve().parents[2] / "sample-data" / "leads_100.csv"


def pct(values, p):
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8110")
    ap.add_argument("--runs", type=int, default=10)
    a = ap.parse_args()
    c = httpx.Client(base_url=a.base, timeout=60)
    assert c.get("/api/meta").json()["mode"] == "demo", "benchmark requires demo mode"
    data = CSV.read_bytes()
    imp, score, server_ms, e2e = [], [], [], []
    for _ in range(a.runs):
        c.post("/api/demo/reset").raise_for_status()
        t0 = time.perf_counter()
        r = c.post("/api/leads/import", files={"file": ("leads.csv", data, "text/csv")})
        t1 = time.perf_counter()
        r.raise_for_status()
        server_ms.append(r.json()["duration_ms"])
        c.post("/api/leads/score-all").raise_for_status()
        t2 = time.perf_counter()
        imp.append((t1 - t0) * 1000)
        score.append((t2 - t1) * 1000)
        # one full lead lifecycle: draft -> approve -> sync (3 CRM writes)
        lead = c.get("/api/leads", params={"consent": "granted", "status": "scored"}).json()[0]
        t3 = time.perf_counter()
        d = c.post(f"/api/leads/{lead['id']}/drafts").json()
        c.post(f"/api/drafts/{d['id']}/approve", json={"reviewer": "Benchmark"}).raise_for_status()
        c.post("/api/crm/sync").raise_for_status()
        e2e.append((time.perf_counter() - t3) * 1000)
    lat = {}
    for path in ("/api/pipeline", "/api/leads", "/api/scoring/evaluation"):
        vals = []
        for _ in range(50):
            t = time.perf_counter()
            c.get(path).raise_for_status()
            vals.append((time.perf_counter() - t) * 1000)
        lat[path] = vals
    p = c.get("/api/pipeline").json()
    ev = c.get("/api/scoring/evaluation").json()
    print(f"Machine: {platform.platform()} · Python {platform.python_version()} · runs={a.runs}\n")
    print("| Measurement | median | p95 / max | n |\n|---|---|---|---|")
    print(f"| Import 100-row CSV, client wall-clock (ms) | {statistics.median(imp):.1f} | {max(imp):.1f} (max) | {a.runs} |")
    print(f"| Import 100-row CSV, server batch time (ms) | {statistics.median(server_ms):.1f} | {max(server_ms):.1f} (max) | {a.runs} |")
    print(f"| -> per row, server (ms) | {statistics.median(server_ms) / 100:.2f} | | {a.runs} |")
    print(f"| Score 84 valid leads (ms) | {statistics.median(score):.1f} | {max(score):.1f} (max) | {a.runs} |")
    print(f"| One lead: draft + approve + CRM sync (ms) | {statistics.median(e2e):.1f} | {max(e2e):.1f} (max) | {a.runs} |")
    for path, vals in lat.items():
        print(f"| GET {path} (ms) | {statistics.median(vals):.1f} | {pct(vals, 95):.1f} | 50 |")
    print(f"\nDuplicate rate: {p['totals']['duplicate_rate']} · invalid rate: {p['totals']['invalid_rate']} · "
          f"rows with missing fields: {p['totals']['rows_with_missing_fields']} / {p['totals']['rows_received']}")
    print(f"Scoring vs labelled set (n={ev['sample_size']}, positives={ev['positives']}): Tier A precision {ev['tier_a']['precision']} "
          f"recall {ev['tier_a']['recall']}; A-or-B precision {ev['tier_a_or_b']['precision']} recall {ev['tier_a_or_b']['recall']}; "
          f"P@10 {ev['precision_at_10']}; AUC {ev['ranking_auc']}")
    print(f"Cost per lead (estimate, 1 draft): {p['cost_per_lead']['value']}")


if __name__ == "__main__":
    main()
