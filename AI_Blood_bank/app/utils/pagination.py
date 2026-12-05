from flask import current_app, request


def paginate(query, per_page=None):
    page = request.args.get("page", 1, type=int) or 1
    per_page = per_page or current_app.config.get("PAGE_SIZE", 15)
    return query.paginate(page=max(page, 1), per_page=per_page, error_out=False)
