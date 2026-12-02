from functools import wraps

from flask import abort, redirect, session, url_for


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user"):
            return redirect(url_for("login", next=requested_path()))
        return view(*args, **kwargs)

    return wrapped


def requested_path():
    from flask import request

    return request.full_path


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            user = session.get("user", {})
            if user.get("role") not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator
