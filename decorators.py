from functools import wraps
from flask import session, redirect, url_for, abort, request, jsonify

def _wants_json():
    if request.path.startswith('/api/'):
        return True
    return request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html

def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user' not in session:
            if _wants_json():
                return jsonify({'error': 'You must be logged in.', 'success': False}), 401
            return redirect(url_for('auth.login'))
        return f(*args, **kwargs)
    return wrapper

def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if 'user' not in session:
                if _wants_json():
                    return jsonify({'error': 'You must be logged in.', 'success': False}), 401
                return redirect(url_for('auth.login'))
            if session['user'].get('role', '') not in roles:
                abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator
