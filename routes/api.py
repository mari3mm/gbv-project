"""
routes/api.py — JSON API endpoints called by all dashboard JavaScript files.

All responses are JSON with a 'success' key.
All POST endpoints read data from either a JSON body or a form post via get_data().
"""

import logging
from datetime import datetime
from flask import Blueprint, request, session, jsonify, render_template, current_app
from decorators import login_required, role_required
from bson.objectid import ObjectId
from models import (
    get_user_by_username, get_users_by_role,
    get_case, update_case, delete_case,
    get_case_messages, get_notes_for_case,
    save_message, get_inbox_thread, count_unread, mark_messages_read,
    get_approved_posts, approve_post, delete_post, forum_posts,
    create_awareness, update_awareness, delete_awareness, awareness_posts,
    create_hotline, update_hotline, delete_hotline, messages,
    log_action, add_note, delete_user,
)
from notifications import notify_closure_decision

api_bp = Blueprint('api', __name__, url_prefix='/api')
logger = logging.getLogger(__name__)


# Shared helpers

def get_data():
    """Read POST data from either a JSON body or form fields."""
    return request.get_json(silent=True) or request.form.to_dict()

def to_oid(id_string):
    """Convert a string to a MongoDB ObjectId, or return None if invalid."""
    try:
        return ObjectId(id_string)
    except Exception:
        return None


# Staff DM (direct message) endpoints

@api_bp.route('/messages/unread-count')
@role_required('admin', 'case_officer', 'support_counsellor', 'partner_org')
def messages_unread_count():
    return jsonify({'success': True, 'count': count_unread(session['user']['username'])})

@api_bp.route('/messages/thread')
@role_required('admin', 'case_officer', 'support_counsellor', 'partner_org')
def messages_thread():
    """Return the full message thread between the current user and ?with=<username>."""
    me    = session['user']['username']
    other = request.args.get('with', '').strip()

    if not other:
        return jsonify({'success': False, 'error': 'Missing ?with= parameter'}), 400
    if other == me:
        return jsonify({'success': False, 'error': 'Cannot open a conversation with yourself.'}), 400
    if not get_user_by_username(other):
        return jsonify({'success': True, 'messages': []})

    thread = get_inbox_thread(me, other)
    mark_messages_read(me, other)

    result = []
    for m in thread:
        result.append({
            'id':      str(m['_id']),
            'from':    m.get('from'),
            'message': m.get('message'),
            'sent_at': m['created_at'].strftime('%b %d, %H:%M') if m.get('created_at') else '',
        })
    return jsonify({'success': True, 'messages': result})

@api_bp.route('/messages/send', methods=['POST'])
@role_required('admin', 'case_officer', 'support_counsellor', 'partner_org')
def messages_send():
    me   = session['user']['username']
    data = get_data()
    to   = (data.get('to') or '').strip()
    msg  = (data.get('message') or '').strip()

    if not msg:
        return jsonify({'success': False, 'error': 'Message is required.'}), 400
    if len(msg) > 1000:
        return jsonify({'success': False, 'error': 'Message is too long (max 1000 characters).'}), 400
    if not to:
        return jsonify({'success': False, 'error': 'Recipient is required.'}), 400
    if to == me:
        return jsonify({'success': False, 'error': 'You cannot message yourself.'}), 400
    if not get_user_by_username(to):
        return jsonify({'success': False, 'error': 'Recipient not found.'}), 400

    save_message({'channel': 'staff', 'from': me, 'to': to, 'message': msg,
                  'read': False, 'created_at': datetime.utcnow()})
    return jsonify({'success': True})


# Relay request endpoints (officer → admin → partner)

@api_bp.route('/messages/relay/request', methods=['POST'])
@role_required('case_officer', 'admin')
def messages_relay_request():
    """An officer sends a relay request asking admin to forward a message to a partner."""
    me      = session['user']['username']
    me_full = session['user'].get('full_name') or me
    me_role = session['user'].get('role', '').replace('_', ' ').title()
    data    = get_data()

    partner = (data.get('partner_username') or '').strip()
    case_id = (data.get('case_id') or '').strip()
    msg     = (data.get('message') or '').strip()

    if not msg:
        return jsonify({'success': False, 'error': 'Message is required.'}), 400
    if len(msg) > 2000:
        return jsonify({'success': False, 'error': 'Message is too long (max 2000 characters).'}), 400
    if partner and not get_user_by_username(partner):
        return jsonify({'success': False, 'error': 'Partner organisation not found.'}), 404

    admins = get_users_by_role('admin')
    if not admins:
        return jsonify({'success': False, 'error': 'No admin account found. Contact your system administrator.'}), 503
    admin_username = admins[0]['username']

    save_message({
        'channel': 'staff', 'type': 'relay',
        'from': me, 'from_full': me_full, 'from_role': me_role,
        'to': admin_username, 'partner_username': partner,
        'case_id': case_id or None, 'message': msg,
        'read': False, 'status': 'pending', 'created_at': datetime.utcnow(),
    })
    return jsonify({'success': True})


# Org thread endpoints (admin ↔ partner direct messaging)

@api_bp.route('/messages/org-thread')
@role_required('admin', 'partner_org')
def messages_org_thread():
    """Return the message thread between this user and their org counterpart."""
    me   = session['user']['username']
    role = session['user'].get('role', '')

    admins = get_users_by_role('admin')
    if not admins:
        return jsonify({'success': False, 'error': 'No admin account found. Contact your system administrator.'}), 503
    admin_username = admins[0]['username']

    if role == 'partner_org':
        partner_username = me
    elif role == 'admin':
        partner_username = request.args.get('with', '').strip()
        if not partner_username:
            return jsonify({'success': False, 'error': 'Missing ?with= parameter'}), 400
    else:
        return jsonify({'success': False, 'error': 'Not authorised.'}), 403

    thread = get_inbox_thread(admin_username, partner_username)
    mark_messages_read(me, admin_username if role == 'partner_org' else partner_username)

    result = []
    for m in thread:
        result.append({
            'id':         str(m['_id']),
            'from':       m.get('from'),
            'body':       m.get('message', ''),
            'is_mine':    m.get('from') == me,
            'created_at': m['created_at'].isoformat() if m.get('created_at') else '',
        })
    return jsonify({'success': True, 'messages': result})

@api_bp.route('/messages/org-send', methods=['POST'])
@role_required('admin', 'partner_org')
def messages_org_send():
    me   = session['user']['username']
    role = session['user'].get('role', '')
    data = get_data()
    body = (data.get('body') or '').strip()

    if not body:
        return jsonify({'success': False, 'error': 'Message body is required.'}), 400

    admins = get_users_by_role('admin')
    if not admins:
        return jsonify({'success': False, 'error': 'No admin account found. Contact your system administrator.'}), 503
    admin_username = admins[0]['username']

    if role == 'partner_org':
        to_user = admin_username
    elif role == 'admin':
        to_user = (data.get('to') or '').strip()
        if not to_user:
            return jsonify({'success': False, 'error': 'Missing recipient.'}), 400
    else:
        return jsonify({'success': False, 'error': 'Not authorised.'}), 403

    save_message({'channel': 'staff', 'from': me, 'to': to_user,
                  'message': body, 'read': False, 'created_at': datetime.utcnow()})
    return jsonify({'success': True})


# Case fragment (AJAX-loaded case detail panel)

@api_bp.route('/cases/<case_id>/fragment')
@login_required
def case_fragment(case_id):
    """Return the HTML case fragment for the given case ID.
    Access rules:
      admin              — any case
      case_officer       — only cases assigned to them
      support_counsellor — only cases assigned to them
      partner_org        — only cases referred to them
    """
    user = session['user']
    role = user.get('role', '')
    uname = user['username']

    case = get_case(case_id)
    if not case:
        return '<p class="text-danger">Case not found.</p>', 404

    if role == 'case_officer' and case.get('assigned_officer') != uname:
        return '<p class="text-danger">Access denied.</p>', 403
    if role == 'support_counsellor' and case.get('assigned_counsellor') != uname:
        return '<p class="text-danger">Access denied.</p>', 403
    if role == 'partner_org' and case.get('referred_partner') != uname:
        return '<p class="text-danger">Access denied.</p>', 403

    case['_id'] = str(case['_id'])
    return render_template('partials/case_fragment.html', case_data={
        'report':   case,
        'messages': get_case_messages(case_id),
        'notes':    get_notes_for_case(case_id),
    }, role=role)


# Admin case management

@api_bp.route('/admin/cases/<case_id>', methods=['DELETE'])
@role_required('admin')
def admin_cases_delete(case_id):
    if not get_case(case_id):
        return jsonify({'success': False, 'error': 'Case not found.'}), 404
    delete_case(case_id)
    log_action(session['user']['username'], 'delete', 'case', case_id, 'Case ' + case_id + ' deleted')
    return jsonify({'success': True})

@api_bp.route('/admin/cases/closure-decision', methods=['POST'])
@role_required('admin')
def admin_cases_closure_decision():
    data     = get_data()
    case_id  = (data.get('case_id') or '').strip()
    decision = (data.get('decision') or '').strip()
    reason   = (data.get('reason') or '').strip()

    if not case_id or decision not in ('approve', 'reject'):
        return jsonify({'success': False, 'error': "case_id and decision ('approve'|'reject') are required."}), 400

    case = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'}), 404

    approved = (decision == 'approve')
    if approved:
        update_case(case_id, {'status': 'closed', 'closure_requested': False})
        log_action(session['user']['username'], 'close', 'case', case_id, 'Case closed after approval')
    else:
        update_case(case_id, {'closure_requested': False, 'closure_rejected_reason': reason})
        log_action(session['user']['username'], 'reject_closure', 'case', case_id,
                   'Closure request rejected. Reason: ' + (reason or 'None given'))

    # Notify the requester by email.
    requester_uname = case.get('closure_requested_by')
    if requester_uname:
        requester = get_user_by_username(requester_uname)
        if requester:
            notify_closure_decision(
                requester.get('email', ''), requester.get('full_name', requester_uname),
                case_id, approved, reason, request.host_url,
            )
    return jsonify({'success': True})


# Forum endpoints

@api_bp.route('/forum/posts')
@login_required
def forum_posts_list():
    try:
        limit = max(1, min(int(request.args.get('limit', 20)), 100))
    except (ValueError, TypeError):
        limit = 20

    posts  = get_approved_posts()[:limit]
    result = []
    for p in posts:
        result.append({
            'id':         str(p['_id']),
            'title':      (p.get('content', '') or '')[:60],
            'body':       p.get('content', ''),
            'author':     p.get('nickname', 'Anonymous'),
            'created_at': p['created_at'].isoformat() if p.get('created_at') else '',
            'comments':   len(p.get('comments', [])),
        })
    return jsonify({'success': True, 'posts': result})

@api_bp.route('/admin/forum/posts/<post_id>/approve', methods=['POST'])
@role_required('admin', 'support_counsellor')
def admin_forum_approve(post_id):
    approve_post(post_id)
    return jsonify({'success': True})

@api_bp.route('/admin/forum/posts/<post_id>', methods=['DELETE'])
@role_required('admin', 'support_counsellor')
def admin_forum_delete(post_id):
    delete_post(post_id)
    return jsonify({'success': True})

@api_bp.route('/admin/forum/posts/<post_id>', methods=['PATCH'])
@role_required('admin', 'support_counsellor')
def admin_forum_edit(post_id):
    data = get_data()
    body = (data.get('body') or '').strip()

    if not body:
        return jsonify({'success': False, 'error': 'Post body is required.'}), 400

    oid = to_oid(post_id)
    if not oid:
        return jsonify({'success': False, 'error': 'Invalid post ID.'}), 400

    update = {'content': body, 'body': body, 'edited_at': datetime.utcnow()}
    if data.get('title'):
        update['title'] = data['title'].strip()
    forum_posts.update_one({'_id': oid}, {'$set': update})
    return jsonify({'success': True})


# Support numbers (hotlines)

@api_bp.route('/admin/support-numbers', methods=['POST'])
@role_required('admin')
def admin_support_numbers_create():
    data  = get_data()
    name  = (data.get('name') or '').strip()
    phone = (data.get('phone') or '').strip()

    if not name or not phone:
        return jsonify({'success': False, 'error': 'Name and number are required.'}), 400

    create_hotline({
        'name': name, 'phone': phone,
        'category':   (data.get('category') or 'Other').strip(),
        'note':       (data.get('note') or '').strip(),
        'active':     True,
        'created_by': session['user']['username'],
        'created_at': datetime.utcnow(),
    })
    return jsonify({'success': True})

@api_bp.route('/admin/support-numbers/<item_id>/toggle', methods=['POST'])
@role_required('admin')
def admin_support_numbers_toggle(item_id):
    data   = get_data()
    active = data.get('active', True)
    if isinstance(active, str):
        active = active.lower() == 'true'
    update_hotline(item_id, {'active': bool(active)})
    return jsonify({'success': True})

@api_bp.route('/admin/support-numbers/<item_id>', methods=['DELETE'])
@role_required('admin')
def admin_support_numbers_delete(item_id):
    delete_hotline(item_id)
    return jsonify({'success': True})

@api_bp.route('/admin/support-numbers/<item_id>', methods=['PATCH'])
@role_required('admin')
def admin_support_numbers_update(item_id):
    data  = get_data()
    name  = (data.get('name') or '').strip()
    phone = (data.get('phone') or '').strip()

    if not name or not phone:
        return jsonify({'success': False, 'error': 'Name and number are required.'}), 400

    update_hotline(item_id, {
        'name': name, 'phone': phone,
        'category':   (data.get('category') or 'Other').strip(),
        'note':       (data.get('note') or '').strip(),
        'updated_at': datetime.utcnow(),
    })
    return jsonify({'success': True})


# Awareness posts

@api_bp.route('/admin/awareness', methods=['POST'])
@role_required('admin')
def admin_awareness_create():
    data  = get_data()
    title = (data.get('title') or '').strip()
    body  = (data.get('body') or '').strip()

    if not title or not body:
        return jsonify({'success': False, 'error': 'Title and body are required.'}), 400

    create_awareness({
        'title': title, 'body': body,
        'category':   (data.get('category') or '').strip(),
        'link':       (data.get('link') or '').strip(),
        'published':  bool(data.get('published', False)),
        'created_by': session['user']['username'],
        'created_at': datetime.utcnow(),
    })
    return jsonify({'success': True})

@api_bp.route('/admin/awareness/<item_id>/toggle', methods=['POST'])
@role_required('admin')
def admin_awareness_toggle(item_id):
    data      = get_data()
    published = data.get('published', True)
    if isinstance(published, str):
        published = published.lower() == 'true'
    update_awareness(item_id, {'published': bool(published)})
    return jsonify({'success': True})

@api_bp.route('/admin/awareness/<item_id>', methods=['DELETE'])
@role_required('admin')
def admin_awareness_delete(item_id):
    delete_awareness(item_id)
    return jsonify({'success': True})

@api_bp.route('/admin/awareness/<item_id>', methods=['PATCH'])
@role_required('admin')
def admin_awareness_update(item_id):
    data  = get_data()
    title = (data.get('title') or '').strip()
    body  = (data.get('body') or '').strip()

    if not title or not body:
        return jsonify({'success': False, 'error': 'Title and body are required.'}), 400

    update_awareness(item_id, {
        'title': title, 'body': body,
        'category':   (data.get('category') or '').strip(),
        'link':       (data.get('link') or '').strip(),
        'updated_at': datetime.utcnow(),
    })
    return jsonify({'success': True})


# Staff lists

@api_bp.route('/staff/counsellors')
@role_required('case_officer', 'admin')
def staff_counsellors_list():
    counsellors = get_users_by_role('support_counsellor')
    result = []
    for c in counsellors:
        result.append({
            'username':  c['username'],
            'full_name': c.get('full_name', c['username']),
            'staff_id':  c.get('staff_id', ''),
        })
    return jsonify({'success': True, 'counsellors': result})

@api_bp.route('/admin/staff/<username>', methods=['DELETE'])
@role_required('admin')
def admin_staff_delete(username):
    user = get_user_by_username(username)
    if not user:
        return jsonify({'success': False, 'error': 'User not found.'}), 404
    if user['role'] == 'admin':
        return jsonify({'success': False, 'error': 'Admin accounts cannot be deleted here.'}), 400
    delete_user(username)
    log_action(session['user']['username'], 'delete', 'user', username,
               'Staff account deleted: ' + username)
    return jsonify({'success': True})


# Partner content moderation

@api_bp.route('/admin/partner-content/<item_id>/approve', methods=['POST'])
@role_required('admin')
def admin_partner_content_approve(item_id):
    oid = to_oid(item_id)
    if not oid:
        return jsonify({'success': False, 'error': 'Invalid ID.'}), 400
    awareness_posts.update_one({'_id': oid}, {'$set': {'published': True, 'approved_at': datetime.utcnow()}})
    return jsonify({'success': True})

@api_bp.route('/admin/partner-content/<item_id>', methods=['DELETE'])
@role_required('admin')
def admin_partner_content_delete(item_id):
    oid = to_oid(item_id)
    if not oid:
        return jsonify({'success': False, 'error': 'Invalid ID.'}), 400
    awareness_posts.delete_one({'_id': oid})
    return jsonify({'success': True})


# Admin relay management (admin reviews and forwards officer→partner relay requests)

@api_bp.route('/admin/relay/list')
@role_required('admin')
def admin_relay_list():
    # All relay messages are shown — not filtered to the current admin's username —
    # because relay requests always route to admins[0] which may differ from whoever is logged in.
    relay_msgs = list(messages.find(
        {'channel': 'staff', 'type': 'relay'}
    ).sort('created_at', -1))

    result = []
    for m in relay_msgs:
        result.append({
            'id':               str(m['_id']),
            'from':             m.get('from'),
            'from_full':        m.get('from_full', m.get('from')),
            'from_role':        m.get('from_role', ''),
            'partner_username': m.get('partner_username', ''),
            'case_id':          m.get('case_id') or '',
            'message':          m.get('message', ''),
            'status':           m.get('status', 'pending'),
            'read':             m.get('read', False),
            'created_at':       m['created_at'].strftime('%b %d, %Y %H:%M') if m.get('created_at') else '',
        })
    return jsonify({'success': True, 'relays': result})

@api_bp.route('/admin/relay/<relay_id>/forward', methods=['POST'])
@role_required('admin')
def admin_relay_forward(relay_id):
    oid = to_oid(relay_id)
    if not oid:
        return jsonify({'success': False, 'error': 'Invalid relay ID.'}), 400

    relay = messages.find_one({'_id': oid, 'type': 'relay'})
    if not relay:
        return jsonify({'success': False, 'error': 'Relay request not found.'}), 404

    partner = relay.get('partner_username', '')
    if not partner:
        return jsonify({'success': False, 'error': 'No partner specified on this relay.'}), 400

    data       = get_data()
    admin_note = (data.get('note') or '').strip()
    sender     = relay.get('from_full') or relay.get('from')
    case_ref   = relay.get('case_id') or 'N/A'

    body = 'Message from ' + sender + ' regarding case ' + case_ref + ':\n\n' + relay.get('message', '')
    if admin_note:
        body += '\n\n[Admin note: ' + admin_note + ']'

    save_message({'channel': 'staff', 'from': session['user']['username'], 'to': partner,
                  'message': body, 'read': False, 'created_at': datetime.utcnow()})
    messages.update_one({'_id': oid}, {'$set': {'status': 'forwarded', 'read': True}})
    return jsonify({'success': True})

@api_bp.route('/admin/relay/<relay_id>/dismiss', methods=['POST'])
@role_required('admin')
def admin_relay_dismiss(relay_id):
    oid = to_oid(relay_id)
    if not oid:
        return jsonify({'success': False, 'error': 'Invalid relay ID.'}), 400
    messages.update_one({'_id': oid}, {'$set': {'status': 'dismissed', 'read': True}})
    return jsonify({'success': True})


# Email sending

@api_bp.route('/counsellor/send-email', methods=['POST'])
@role_required('support_counsellor', 'case_officer', 'admin')
def counsellor_send_email():
    from flask_mail import Message as MailMessage

    data         = get_data()
    case_id      = (data.get('case_id') or '').strip()
    to_address   = (data.get('to') or '').strip()
    message_body = (data.get('message') or '').strip()
    subject      = (data.get('subject') or 'Support regarding your case ' + case_id).strip()

    if not to_address or not message_body:
        return jsonify({'success': False, 'error': 'Recipient email and message are required.'}), 400
    if '@' not in to_address or '.' not in to_address.split('@')[-1]:
        return jsonify({'success': False, 'error': 'Please enter a valid email address.'}), 400
    if len(message_body) > 10000:
        return jsonify({'success': False, 'error': 'Message is too long (max 10000 characters).'}), 400
    if len(subject) > 200:
        return jsonify({'success': False, 'error': 'Subject is too long (max 200 characters).'}), 400

    sender_username = session['user']['username']
    sender_role     = session['user']['role']
    sender_name     = session['user'].get('full_name') or sender_username

    # Verify the sender is assigned to this case (not needed for admin).
    # If case_id is given but doesn't exist, block non-admins — prevents sending without a real case context.
    if case_id:
        case = get_case(case_id)
        if not case:
            if sender_role != 'admin':
                return jsonify({'success': False, 'error': 'Case not found.'}), 404
        else:
            if sender_role == 'support_counsellor' and case.get('assigned_counsellor') != sender_username:
                return jsonify({'success': False, 'error': 'You are not assigned to this case.'}), 403
            if sender_role == 'case_officer' and case.get('assigned_officer') != sender_username:
                return jsonify({'success': False, 'error': 'You are not assigned to this case.'}), 403

    mail_user = current_app.config.get('MAIL_USERNAME', '')
    if not mail_user or mail_user in ('your-email@gmail.com', ''):
        return jsonify({
            'success': False,
            'error': 'Email is not configured. Open the .env file and set MAIL_USERNAME and MAIL_PASSWORD, then restart.'
        }), 503

    mail_msg = MailMessage(
        subject    = subject,
        recipients = [to_address],
        body = (
            f"{message_body}\n\n"
            f"---\n"
            f"Sent by {sender_name} (USIKIMYE Support Team)\n"
            f"Case reference: {case_id or 'N/A'}\n"
            f"Track your case at: {request.host_url}followup\n"
            f"If you did not submit a report, please ignore this email."
        )
    )

    try:
        current_app.mail.send(mail_msg)
        if case_id:
            add_note({
                'case_id':    case_id,
                'author':     sender_username,
                'type':       'email_sent',
                'content':    'Email sent to ' + to_address + '. Subject: ' + subject,
                'created_at': datetime.utcnow(),
            })
        return jsonify({'success': True, 'message': 'Email sent to ' + to_address + '.'})
    except Exception as exc:
        logger.error(f"Email send failed: {exc}")
        return jsonify({'success': False, 'error': 'Could not send email: ' + str(exc)}), 500


# PDF export

@api_bp.route('/cases/<case_id>/download-pdf')
@role_required('admin', 'case_officer', 'support_counsellor')
def download_case_pdf(case_id):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
    from reportlab.lib.enums import TA_CENTER
    from io import BytesIO
    from flask import send_file
    from datetime import timezone, timedelta

    case = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'}), 404

    # Officers and counsellors may only download PDFs for their own assigned cases.
    role  = session['user']['role']
    uname = session['user']['username']
    if role == 'case_officer' and case.get('assigned_officer') != uname:
        return jsonify({'success': False, 'error': 'Access denied.'}), 403
    if role == 'support_counsellor' and case.get('assigned_counsellor') != uname:
        return jsonify({'success': False, 'error': 'Access denied.'}), 403

    notes         = get_notes_for_case(case_id)
    case_messages = get_case_messages(case_id)

    def fmt(dt):
        """Format a datetime to local time (UTC+3), or return a dash."""
        if not dt:
            return '—'
        try:
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone(timedelta(hours=3))).strftime('%d %b %Y, %H:%M')
        except Exception:
            return str(dt)

    buffer = BytesIO()
    doc    = SimpleDocTemplate(buffer, pagesize=A4,
                               leftMargin=2*cm, rightMargin=2*cm,
                               topMargin=2*cm, bottomMargin=2*cm)

    styles     = getSampleStyleSheet()
    title_style = ParagraphStyle('Title', parent=styles['Heading1'],
                                 fontSize=18, textColor=colors.HexColor('#2E4057'),
                                 spaceAfter=6, alignment=TA_CENTER)
    sub_style   = ParagraphStyle('Sub', parent=styles['Normal'],
                                 fontSize=10, textColor=colors.grey, alignment=TA_CENTER)
    h2_style    = ParagraphStyle('H2', parent=styles['Heading2'],
                                 fontSize=12, textColor=colors.HexColor('#1A6B4A'),
                                 spaceBefore=14, spaceAfter=4)
    body_style  = ParagraphStyle('Body', parent=styles['Normal'], fontSize=10, leading=15)
    small_style = ParagraphStyle('Small', parent=styles['Normal'],
                                 fontSize=9, textColor=colors.grey)

    story = [
        Paragraph('USIKIMYE', title_style),
        Paragraph('GBV Case Report', sub_style),
        Spacer(1, 0.3*cm),
        HRFlowable(width='100%', thickness=1, color=colors.HexColor('#2E4057')),
        Spacer(1, 0.4*cm),
    ]

    story.append(Paragraph('Case Overview', h2_style))
    overview_data = [
        ['Case ID',    case.get('case_id', '—'),             'Status',       case.get('status', '—').replace('_', ' ').title()],
        ['Type',       case.get('gbv_type', '—'),            'Risk Level',   case.get('risk_level', '—')],
        ['County',     case.get('county', '—'),              'Sub-County',   case.get('sub_county', '—')],
        ['Reported',   fmt(case.get('created_at')),          'Mode',         case.get('reporting_mode', '—').title()],
        ['Officer',    case.get('assigned_officer') or '—',  'Counsellor',   case.get('assigned_counsellor') or '—'],
        ['Partner',    case.get('referred_partner') or '—',  'Incident Date',case.get('incident_date') or '—'],
    ]
    tbl = Table(overview_data, colWidths=[3.5*cm, 5.5*cm, 3.5*cm, 5.5*cm])
    tbl.setStyle(TableStyle([
        ('FONTNAME',       (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE',       (0, 0), (-1, -1), 9),
        ('FONTNAME',       (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME',       (2, 0), (2, -1), 'Helvetica-Bold'),
        ('TEXTCOLOR',      (0, 0), (0, -1), colors.HexColor('#2E4057')),
        ('TEXTCOLOR',      (2, 0), (2, -1), colors.HexColor('#2E4057')),
        ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colors.HexColor('#F9FAFB'), colors.white]),
        ('GRID',           (0, 0), (-1, -1), 0.4, colors.HexColor('#E2E8F0')),
        ('PADDING',        (0, 0), (-1, -1), 5),
        ('VALIGN',         (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 0.4*cm))

    story.append(Paragraph('Incident Description', h2_style))
    story.append(HRFlowable(width='100%', thickness=0.5, color=colors.HexColor('#E2E8F0')))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph((case.get('description') or '—').replace('\n', '<br/>'), body_style))
    story.append(Spacer(1, 0.3*cm))

    perp_name = case.get('assaulter_name', '')
    perp_rel  = case.get('assaulter_relation', '')
    perp_desc = case.get('assaulter_description', '')
    if any([perp_name, perp_rel, perp_desc]):
        story.append(Paragraph('Perpetrator Information', h2_style))
        story.append(HRFlowable(width='100%', thickness=0.5, color=colors.HexColor('#E2E8F0')))
        story.append(Spacer(1, 0.2*cm))
        if perp_name: story.append(Paragraph('<b>Name:</b> ' + perp_name, body_style))
        if perp_rel:  story.append(Paragraph('<b>Relation:</b> ' + perp_rel, body_style))
        if perp_desc: story.append(Paragraph('<b>Description:</b> ' + perp_desc, body_style))
        story.append(Spacer(1, 0.3*cm))

    if notes:
        story.append(Paragraph('Case Notes', h2_style))
        story.append(HRFlowable(width='100%', thickness=0.5, color=colors.HexColor('#E2E8F0')))
        story.append(Spacer(1, 0.2*cm))
        for note in notes:
            note_label = (
                '<b>' + note.get('author', 'Unknown') + '</b>'
                + ' (' + note.get('type', '').replace('_', ' ').title() + ')'
                + ' — ' + fmt(note.get('created_at'))
            )
            story.append(Paragraph(note_label, small_style))
            story.append(Paragraph((note.get('content') or '').replace('\n', '<br/>'), body_style))
            story.append(Spacer(1, 0.25*cm))

    public_msgs = []
    for m in case_messages:
        if not m.get('internal'):
            public_msgs.append(m)

    if public_msgs:
        story.append(Paragraph('Case Messages', h2_style))
        story.append(HRFlowable(width='100%', thickness=0.5, color=colors.HexColor('#E2E8F0')))
        story.append(Spacer(1, 0.2*cm))
        for msg in public_msgs:
            sender_label = (
                '<b>' + msg.get('sender_name', 'Unknown') + '</b>'
                + ' (' + msg.get('sender_role', '').replace('_', ' ').title() + ')'
                + ' — ' + fmt(msg.get('created_at'))
            )
            story.append(Paragraph(sender_label, small_style))
            story.append(Paragraph((msg.get('message') or '').replace('\n', '<br/>'), body_style))
            story.append(Spacer(1, 0.2*cm))

    story += [
        Spacer(1, 0.5*cm),
        HRFlowable(width='100%', thickness=0.5, color=colors.grey),
        Spacer(1, 0.15*cm),
        Paragraph('Generated by USIKIMYE GBV System — ' + fmt(datetime.utcnow()) + ' | Confidential', small_style),
    ]

    doc.build(story)
    buffer.seek(0)
    return send_file(buffer, mimetype='application/pdf', as_attachment=True,
                     download_name='case_' + case_id + '_report.pdf')
