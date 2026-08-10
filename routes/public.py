from flask import Blueprint, render_template
from models import get_published_awareness, get_active_hotlines

public_bp = Blueprint('public', __name__)

@public_bp.route('/')
def index():
    return render_template('index.html')

@public_bp.route('/awareness')
def awareness():
    posts = get_published_awareness()
    for post in posts:
        post['_id'] = str(post['_id'])
    return render_template('user/awareness.html', posts=posts)

@public_bp.route('/support')
def support():
    hotlines = get_active_hotlines()
    for hotline in hotlines:
        hotline['_id'] = str(hotline['_id'])
    return render_template('user/support.html', hotlines=hotlines)
