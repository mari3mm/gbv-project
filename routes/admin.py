"""
routes/admin.py — Admin-only and partner org routes not served by api.py.
"""

from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, session
from werkzeug.security import generate_password_hash
from decorators import role_required
from models import (
    awareness_posts,
    create_awareness,
    get_user_by_username, get_user_by_staff_id, get_user_by_email,
    create_user, delete_user, update_user, update_case, get_case, log_action,
    create_referral,
)
from notifications import notify_partner_referral
from routes.auth import validate_password, validate_email

admin_bp = Blueprint('admin', __name__)

def get_data():
    return request.get_json(silent=True) or request.form.to_dict()


@admin_bp.route('/admin/case/send-to-org', methods=['POST'])
@role_required('admin')
def case_send_to_org():
    data    = get_data()
    case_id = (data.get('case_id') or '').strip()
    partner = (data.get('partner_username') or '').strip()
    if not case_id or not partner:
        return jsonify({'success': False, 'error': 'Case ID and partner username are required.'}), 400
    if not get_case(case_id):
        return jsonify({'success': False, 'error': 'Case not found.'}), 404
    partner_user = get_user_by_username(partner)
    if not partner_user or partner_user.get('role') != 'partner_org':
        return jsonify({'success': False, 'error': 'Partner organisation not found.'}), 404

    update_case(case_id, {'referred_partner': partner, 'status': 'referred'})
    create_referral({
        'case_id':          case_id,
        'partner_username': partner,
        'service_type':     'general',
        'referred_by':      session['user']['username'],
        'status':           'pending',
        'created_at':       datetime.utcnow(),
    })
    log_action(session['user']['username'], 'refer', 'case', case_id,
               'Admin sent case to partner org ' + partner)
    # Notify the partner org by email.
    notify_partner_referral(
        partner_user.get('email', ''),
        partner_user.get('full_name', partner_user.get('org_name', partner)),
        case_id, 'general', request.host_url,
    )
    return jsonify({'success': True})


@admin_bp.route('/admin/organisation/create', methods=['POST'])
@role_required('admin')
def organisation_create():
    data     = request.form.to_dict()
    username = data.get('username', '').strip()
    staff_id = data.get('staff_id', '').strip()
    email    = data.get('email', '').strip()
    password = data.get('password', '')

    if not username or not staff_id or not email or not password:
        return jsonify({'success': False, 'error': 'All fields are required.'})
    if not validate_email(email):
        return jsonify({'success': False, 'error': 'Invalid email address.'})
    ok, err = validate_password(password)
    if not ok:
        return jsonify({'success': False, 'error': err})
    if get_user_by_username(username):
        return jsonify({'success': False, 'error': 'Username already exists.'})
    if get_user_by_staff_id(staff_id):
        return jsonify({'success': False, 'error': 'Staff ID ' + staff_id + ' is already in use.'})
    if get_user_by_email(email):
        return jsonify({'success': False, 'error': 'Email ' + email + ' is already registered.'})

    create_user({
        'username':   username,
        'password':   generate_password_hash(password),
        'role':       'partner_org',
        'staff_id':   staff_id,
        'full_name':  data.get('full_name', '').strip(),
        'org_name':   data.get('org_name', '').strip(),
        'email':      email,
        'created_at': datetime.utcnow(),
        'active':     True,
    })
    log_action(session['user']['username'], 'create', 'user', username,
               'Partner org account created: ' + username)
    return jsonify({'success': True})


@admin_bp.route('/admin/organisation/delete', methods=['POST'])
@role_required('admin')
def organisation_delete():
    username = (get_data().get('username') or '').strip()
    if not get_user_by_username(username):
        return jsonify({'success': False, 'error': 'Organisation not found.'})
    delete_user(username)
    log_action(session['user']['username'], 'delete', 'user', username,
               'Partner org account deleted: ' + username)
    return jsonify({'success': True})


@admin_bp.route('/admin/organisation/assign-counsellor', methods=['POST'])
@role_required('admin')
def organisation_assign_counsellor():
    data       = get_data()
    org        = (data.get('org_username') or '').strip()
    counsellor = (data.get('counsellor_username') or '').strip()
    if not org or not counsellor:
        return jsonify({'success': False, 'error': 'Both org and counsellor usernames are required.'}), 400
    update_user(org, {'assigned_counsellor': counsellor})
    return jsonify({'success': True})


@admin_bp.route('/partner/awareness/submit', methods=['POST'])
@role_required('partner_org')
def partner_awareness_submit():
    data  = get_data()
    title = (data.get('title') or '').strip()
    body  = (data.get('body') or '').strip()
    if not title or not body:
        return jsonify({'success': False, 'error': 'Title and content are required.'}), 400
    if len(title) > 200 or len(body) > 20000:
        return jsonify({'success': False, 'error': 'Input too long.'}), 400

    # Prevent duplicate submission within 5 minutes.
    cutoff = datetime.utcnow() - timedelta(minutes=5)
    if awareness_posts.find_one({'title': title, 'body': body,
                                  'created_by': session['user']['username'],
                                  'created_at': {'$gte': cutoff}}):
        return jsonify({'success': True, 'already_submitted': True})

    create_awareness({
        'title': title, 'body': body,
        'published':            False,
        'submitted_by_partner': True,
        'created_by':           session['user']['username'],
        'created_at':           datetime.utcnow(),
    })
    log_action(session['user']['username'], 'create', 'awareness', '', 'Partner submitted: ' + title)
    return jsonify({'success': True})
