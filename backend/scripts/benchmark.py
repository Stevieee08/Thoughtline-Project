"""Repeatable performance benchmark on a synthetic dataset.

    python scripts/benchmark.py --tickets 10000 --label after --out perf/results/after.json
    python scripts/benchmark.py --reload --tickets 50000       # force regenerate bigger data

Uses the dedicated database named by PERF_DB_NAME (default support_db_perf; created if missing).
Never touches the application or test databases.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import create_engine, text  # noqa: E402

from app.config import PerfConfig, _db_uri  # noqa: E402
from app.extensions import db  # noqa: E402
from perf import dataset, harness  # noqa: E402


def ensure_database():
    name = PerfConfig.SQLALCHEMY_DATABASE_URI.split("?")[0].rsplit("/", 1)[1]
    assert name.endswith("_perf"), name
    eng = create_engine(_db_uri(""))
    with eng.connect() as c:
        c.execute(text(f"CREATE DATABASE IF NOT EXISTS `{name}` CHARACTER SET utf8mb4"))
        c.commit()
    eng.dispose()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickets", type=int, default=10_000)
    ap.add_argument("--reload", action="store_true", help="drop and regenerate the dataset")
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--label", default="run")
    ap.add_argument("--baseline", action="store_true", help="skip scenarios using features added later")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    ensure_database()
    app = harness.make_app()
    with app.app_context():
        existing = 0
        try:
            existing = db.session.execute(text("SELECT COUNT(*) FROM support_requests")).scalar()
        except Exception:  # noqa: BLE001 - table missing on first run
            db.session.rollback()
        if a.reload or existing != a.tickets:
            print(f"Loading {a.tickets} synthetic tickets ...")
            dataset.reset_schema()
            dataset.load(a.tickets)
        f = harness.facts()
        env = harness.environment()
    results = harness.run_scenarios(app, f, n=a.runs, include_new=not a.baseline)
    report = {"label": a.label, "environment": env, "runs_per_scenario": a.runs, "results": results}
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        with open(a.out, "w", encoding="utf8") as fh:
            json.dump(report, fh, indent=2)
    print(json.dumps(env, indent=2))
    w = max(len(r["name"]) for r in results)
    print(f"\n{'scenario'.ljust(w)}  status  total   p50ms  p95ms  maxms  sql")
    for r in results:
        print(f"{r['name'].ljust(w)}  {r['status']:>6}  {str(r['total']):>6}  {r['p50_ms']:>6} {r['p95_ms']:>6} {r['max_ms']:>6}  {r['sql_statements']}")


if __name__ == "__main__":
    main()
