import logging

from flask import jsonify
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException

log = logging.getLogger("support")


class AppError(Exception):
    def __init__(self, message: str, status: int = 400, code: str = "bad_request", details=None):
        super().__init__(message)
        self.message, self.status, self.code, self.details = message, status, code, details


def error_response(message, status, code, details=None):
    body = {"error": {"code": code, "message": message}}
    if details:
        body["error"]["details"] = details
    return jsonify(body), status


def register_error_handlers(app):
    @app.errorhandler(AppError)
    def _app_error(e):
        return error_response(e.message, e.status, e.code, e.details)

    @app.errorhandler(ValidationError)
    def _validation(e):
        details = [{"field": ".".join(str(p) for p in err["loc"]), "message": err["msg"]}
                   for err in e.errors(include_url=False, include_context=False, include_input=False)]
        return error_response("Validation failed", 422, "validation_error", details)

    @app.errorhandler(HTTPException)
    def _http(e):
        codes = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
                 405: "method_not_allowed", 429: "rate_limited"}
        return error_response(e.description if e.code != 500 else "Internal server error",
                              e.code or 500, codes.get(e.code, "http_error"))

    @app.errorhandler(Exception)
    def _unhandled(e):
        log.exception("Unhandled error")  # stack trace goes to logs only
        return error_response("Internal server error", 500, "internal_error")
