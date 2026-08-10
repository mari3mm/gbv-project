# routes/forum.py
# Community forum: public users submit posts (need approval), counsellors auto-publish.

from datetime import datetime, timedelta
from bson import ObjectId
from flask import Blueprint, render_template, request, session, jsonify
from models import create_forum_post, get_approved_posts, add_comment, delete_comment, forum_posts
from decorators import role_required

forum_bp = Blueprint('forum', __name__)


@forum_bp.route('/forum')
def forum():
    posts = get_approved_posts()

    # MongoDB _id fields must be strings before Jinja can render them.
    for post in posts:
        post['_id'] = str(post['_id'])
        for comment in post.get('comments', []):
            comment['_id'] = str(comment.get('_id', ''))

    user           = session.get('user')
    counselor_mode = bool(user and user.get('role') == 'support_counsellor')
    counselor_name = user.get('username', '') if counselor_mode else ''

    return render_template('user/forum.html',
        posts=posts,
        counselor_mode=counselor_mode,
        counselor_username=counselor_name,
    )


@forum_bp.route('/forum/post', methods=['POST'])
def forum_post():
    data     = request.get_json(silent=True) or request.form.to_dict()
    content  = (data.get('content') or '').strip()
    category = (data.get('category') or 'General').strip()

    if not content:
        return jsonify({'success': False, 'errors': ['Message content is required.']}), 400
    if len(content) > 5000:
        return jsonify({'success': False, 'errors': ['Post is too long (max 5000 characters).']}), 400

    # Check who is posting — logged-in counsellors are auto-approved, everyone else goes to review.
    user         = session.get('user')
    is_counselor = bool(user and user.get('role') == 'support_counsellor')

    if is_counselor:
        nickname = 'Counselor ' + user['username']
        approved = True
    else:
        nickname = (data.get('nickname') or data.get('author') or 'Anonymous').strip()
        approved = False

    # Reject the same post submitted twice within 60 seconds.
    cutoff    = datetime.utcnow() - timedelta(seconds=60)
    duplicate = forum_posts.find_one({
        'content':    content,
        'nickname':   nickname,
        'created_at': {'$gte': cutoff},
    })
    if duplicate:
        msg = 'Post published.' if is_counselor else 'Post submitted for review.'
        return jsonify({'success': True, 'message': msg})

    create_forum_post({
        'nickname':          nickname,
        'content':           content,
        'category':          category,
        'approved':          approved,
        'is_counselor_post': is_counselor,
        'comments':          [],
        'created_at':        datetime.utcnow(),
    })

    msg = 'Post published.' if is_counselor else 'Post submitted for review.'
    return jsonify({'success': True, 'message': msg})


@forum_bp.route('/forum/comment', methods=['POST'])
def forum_comment():
    data     = request.get_json(silent=True) or request.form.to_dict()
    post_id  = (data.get('post_id') or '').strip()
    content  = (data.get('content') or '').strip()
    nickname = (data.get('nickname') or 'Anonymous').strip()

    if not post_id or not content:
        return jsonify({'success': False, 'error': 'Post ID and comment content are required.'}), 400
    if len(content) > 2000:
        return jsonify({'success': False, 'error': 'Comment is too long (max 2000 characters).'}), 400

    # Validate that post_id is a proper MongoDB ObjectId before querying.
    try:
        post_oid = ObjectId(post_id)
    except Exception:
        return jsonify({'success': False, 'error': 'Invalid post ID.'}), 400

    # Reject the same comment submitted twice within 60 seconds.
    cutoff = datetime.utcnow() - timedelta(seconds=60)
    already_exists = forum_posts.find_one({
        '_id':      post_oid,
        'comments': {'$elemMatch': {
            'nickname':   nickname,
            'content':    content,
            'created_at': {'$gte': cutoff},
        }},
    })
    if already_exists:
        return jsonify({'success': True})

    add_comment(post_id, {
        '_id':        ObjectId(),
        'nickname':   nickname,
        'content':    content,
        'created_at': datetime.utcnow(),
    })
    return jsonify({'success': True})


# Comment deletion — uses comment_id (not index) so concurrent deletes are safe.
@forum_bp.route('/admin/forum/delete-comment', methods=['POST'])
@role_required('admin', 'support_counsellor')
def admin_delete_comment():
    data       = request.get_json(silent=True) or request.form.to_dict()
    post_id    = data.get('post_id', '')
    comment_id = data.get('comment_id', '')

    if not post_id or not comment_id:
        return jsonify({'success': False, 'error': 'post_id and comment_id are required.'}), 400

    delete_comment(post_id, comment_id)
    return jsonify({'success': True})
