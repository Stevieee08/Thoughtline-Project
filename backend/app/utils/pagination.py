from flask import request

from ..errors import AppError


def get_page_args(default_per_page=20, max_per_page=100):
    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", default_per_page))
    except ValueError:
        raise AppError("page and per_page must be integers", 400, "bad_pagination")
    if page < 1 or per_page < 1:
        raise AppError("page and per_page must be positive", 400, "bad_pagination")
    return page, min(per_page, max_per_page)


def paginate(query, serialize, default_per_page=20):
    page, per_page = get_page_args(default_per_page)
    total = query.count()
    items = query.limit(per_page).offset((page - 1) * per_page).all()
    return {
        "items": [serialize(i) for i in items],
        "page": page, "per_page": per_page, "total": total,
        "pages": max(1, -(-total // per_page)),
    }
