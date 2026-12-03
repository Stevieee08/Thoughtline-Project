"""Minimal background job runner.

A single in-process worker thread keeps slow work (embedding generation, SLA sweeps) out of the request path.
This is adequate for a single-process deployment / demo. For multiple processes or durable retries, replace
``submit`` with a real queue (e.g. Celery or RQ + Redis); call sites do not need to change.
"""
import logging
from concurrent.futures import ThreadPoolExecutor

from flask import current_app

from ..extensions import db

log = logging.getLogger("support.jobs")
_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="support-bg")


def submit(fn, *args, **kwargs):
    """Run ``fn`` in the background (own app context + session) or inline when BACKGROUND_JOBS is off.

    Failures are logged and swallowed: background work must never break the caller.
    """
    app = current_app._get_current_object()
    if not app.config.get("BACKGROUND_JOBS", True):
        try:
            fn(*args, **kwargs)
        except Exception:
            log.exception("inline job %s failed", getattr(fn, "__name__", fn))
            db.session.rollback()
        return None

    def run():
        with app.app_context():
            try:
                fn(*args, **kwargs)
            except Exception:
                log.exception("background job %s failed", getattr(fn, "__name__", fn))
                db.session.rollback()
            finally:
                db.session.remove()

    return _executor.submit(run)
