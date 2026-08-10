import os
import uuid
import secrets
from datetime import datetime, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, session, jsonify, current_app
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from decorators import login_required, role_required
from notifications import (
    notify_case_assigned, notify_counsellor_assigned,
    notify_new_case_message, notify_closure_decision,
    notify_partner_referral, notify_survivor,
)
from models import (
    get_case, get_all_cases, create_case, update_case, delete_case,
    get_notes_for_case, add_note, log_action,
    get_case_messages, save_message,
    get_inbox_threads, get_inbox_thread, mark_messages_read, count_unread,
    get_user_by_username, push_case_file, create_referral,
    cases as cases_collection,
)

case_bp = Blueprint('case', __name__)

ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'docx', 'doc', 'txt'}


#  Helpers

def allowed_file(filename):
    if '.' not in filename:     #checks if the filename contains a dot. If there is no dot, the file has no extension
        return False
    ext = filename.rsplit('.', 1)[-1].lower() #Splits the filename, actual name of file and extension are split, takes very last item after split and chsnge to lowercase
    return ext in ALLOWED_EXTENSIONS


def generate_case_id():
    for _ in range(10):
        candidate = 'GBV-' + str(secrets.randbelow(900000) + 100000)
        if not cases_collection.find_one({'case_id': candidate}):
            return candidate
    return 'GBV-' + uuid.uuid4().hex[:8].upper()


def generate_pin():
    return str(secrets.randbelow(9000) + 1000)


def save_uploaded_file(file):
    ext        = file.filename.rsplit('.', 1)[-1].lower()
    saved_name = uuid.uuid4().hex + '.' + ext
    original   = secure_filename(file.filename)    #security feature
    file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], saved_name))
    return saved_name, original, ext


def is_valid_email(email):
    return email and '@' in email and '.' in email.split('@')[-1]


# Survivor: report a case

@case_bp.route('/report', methods=['GET', 'POST'])
def report():
    if request.method != 'POST':
        return render_template('user/report.html')

    description    = request.form.get('description', '').strip()
    gbv_type       = request.form.get('gbv_type', 'Not specified')
    county         = request.form.get('county', '').strip()
    sub_county     = request.form.get('sub_county', '').strip()
    location       = request.form.get('location', '').strip()
    contact        = request.form.get('contact', '').strip()
    risk_level     = request.form.get('risk_level', 'Low').strip()
    reporting_mode = request.form.get('reporting_mode', 'anonymous').strip()
    survivor_email = request.form.get('survivor_email', '').strip()

    if risk_level not in ('Low', 'Medium', 'High', 'Emergency'):
        risk_level = 'Low'
    if reporting_mode not in ('anonymous', 'confidential', 'full'):
        reporting_mode = 'anonymous'

    if not description: 
        return jsonify({'success': False, 'errors': ['Please describe what happened.']}), 400
    if len(description) > 10000:
        return jsonify({'success': False, 'errors': ['Description is too long (max 10000 characters).']}), 400

    cutoff    = datetime.utcnow() - timedelta(seconds=60)
    duplicate = cases_collection.find_one({'description': description, 'created_at': {'$gte': cutoff}})
    if duplicate:
        return jsonify({'success': True, 'already_received': True, 'message': 'Your report has already been received.'})

    case_id = generate_case_id()
    pin     = generate_pin()

    uploaded_filename = None
    uploaded_original = None
    evidence_file = request.files.get('evidence')
    if evidence_file and evidence_file.filename:
        if not allowed_file(evidence_file.filename):
            return jsonify({'success': False, 'errors': ['File type not allowed. Use PDF, PNG, JPG, or DOCX.']}), 400
        uploaded_filename, uploaded_original, _ = save_uploaded_file(evidence_file)

    create_case({
        'case_id':               case_id,
        'pin_hash':              generate_password_hash(pin),
        'status':                'pending_review',
        'risk_level':            risk_level,
        'reporting_mode':        reporting_mode,
        'description':           description,
        'gbv_type':              gbv_type,
        'location':              location,
        'county':                county,
        'sub_county':            sub_county,
        'contact':               contact,
        'survivor_email':        survivor_email,
        'reporting_for':         request.form.get('reporting_for', 'self'),
        'victim_relation':       request.form.get('victim_relation', '').strip(),
        'assaulter_name':        request.form.get('assaulter_name', '').strip(),
        'assaulter_relation':    request.form.get('assaulter_relation', '').strip(),
        'assaulter_description': request.form.get('assaulter_description', '').strip(),
        'incident_date':         request.form.get('incident_date', '').strip(),
        'incident_time':         request.form.get('incident_time', '').strip(),
        'evidence_filename':     uploaded_filename,
        'evidence_original':     uploaded_original,
        'assigned_officer':      None,
        'assigned_counsellor':   None,
        'referred_partner':      None,
        'service_type':          None,
        'closure_requested':     False,
        'created_at':            datetime.utcnow(),
    })

    log_action('survivor', 'create', 'case', case_id,
               'New case: ' + case_id + ' | Risk: ' + risk_level + ' | Mode: ' + reporting_mode)

    if risk_level == 'Emergency':
        log_action('system', 'alert', 'case', case_id, 'EMERGENCY: ' + case_id + ' requires immediate attention')

    if is_valid_email(survivor_email):
        notify_survivor(survivor_email, case_id, pin, request.host_url)

    return jsonify({'success': True, 'case_id': case_id, 'pin': pin})


# Survivor: follow up on an existing case

@case_bp.route('/followup', methods=['GET', 'POST'])
def followup():
    if request.method != 'POST':
        return render_template('user/followup.html')

    case_id = request.form.get('case_id', '').strip().upper()
    pin     = request.form.get('pin', '').strip()

    if not case_id or not pin:
        return render_template('user/followup.html', errors=['Case ID and PIN are required.'])

    case = get_case(case_id)
    if not case or not check_password_hash(case['pin_hash'], pin):
        return render_template('user/followup.html', errors=['Case ID or PIN is incorrect.'])

    session['case_id']           = case_id
    session['survivor_pin_hash'] = case['pin_hash']
    return redirect(url_for('case.case_view')) #generated a url


@case_bp.route('/case-view')
def case_view():                 #pulls out saved credentials in the session
    case_id  = session.get('case_id')
    pin_hash = session.get('survivor_pin_hash')

    if not case_id or not pin_hash:    # if a user types the case-view url directly into their broswer, the server immediately catches this and redirects them back to the login page.      
        return redirect(url_for('case.followup'))

    case = get_case(case_id)
    if not case or case.get('pin_hash') != pin_hash:
        session.pop('case_id', None)
        session.pop('survivor_pin_hash', None)
        return redirect(url_for('case.followup'))

    all_messages = get_case_messages(case_id)
    visible      = []
    for m in all_messages:
        if not m.get('internal'):
            visible.append(m)

    return render_template('user/case_view.html', case_data={'report': case, 'messages': visible})


@case_bp.route('/case/message', methods=['POST'])
def survivor_message():
    case_id  = session.get('case_id')
    pin_hash = session.get('survivor_pin_hash')

    if not case_id or not pin_hash:
        return jsonify({'success': False, 'error': 'No active case session.'}), 403

    case = get_case(case_id)
    if not case or case.get('pin_hash') != pin_hash:
        return jsonify({'success': False, 'error': 'Session invalid.'}), 403

    message_text = request.form.get('message', '').strip()
    if not message_text:
        return jsonify({'success': False, 'error': 'Message cannot be empty.'})
    if len(message_text) > 5000:
        return jsonify({'success': False, 'error': 'Message is too long (max 5000 characters).'}), 400

    save_message({
        'case_id':     case_id,
        'channel':     'case',
        'sender_role': 'survivor',
        'sender_name': 'Survivor',
        'message':     message_text,
        'internal':    False,
        'created_at':  datetime.utcnow(),
    })

    for field in ('assigned_officer', 'assigned_counsellor'):
        staff_username = case.get(field)
        if staff_username:
            staff_user = get_user_by_username(staff_username)
            if staff_user and staff_user.get('email'):
                notify_new_case_message(staff_user['email'], staff_user.get('full_name', staff_username), case_id, request.host_url)

    return jsonify({'success': True})


#  Staff: view case fragment

@case_bp.route('/staff-case/<case_id>')
@role_required('admin', 'case_officer', 'support_counsellor', 'partner_org')
def staff_case_fragment(case_id):
    user  = session['user']
    role  = user['role']
    uname = user['username']
    case  = get_case(case_id)

    if not case:
        return '<p>Case not found.</p>', 404
    if role == 'case_officer'       and case.get('assigned_officer')    != uname:
        return '<p>Access denied.</p>', 403
    if role == 'support_counsellor' and case.get('assigned_counsellor') != uname:
        return '<p>Access denied.</p>', 403
    if role == 'partner_org'        and case.get('referred_partner')    != uname:
        return '<p>Access denied.</p>', 403

    return render_template('partials/case_fragment.html', case_data={
        'report':   case,
        'messages': get_case_messages(case_id),
        'notes':    get_notes_for_case(case_id),
    }, role=role)


# Staff: send message on a case

@case_bp.route('/case/send-message', methods=['POST'])
@role_required('admin', 'case_officer', 'support_counsellor', 'partner_org')
def staff_case_message():
    user         = session['user']
    role         = user['role']
    uname        = user['username']
    case_id      = request.form.get('case_id', '')
    message_text = request.form.get('message', '').strip()
    is_internal  = request.form.get('internal', 'false') == 'true'

    case = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'}), 404

    if role == 'case_officer'       and case.get('assigned_officer')    != uname:
        return jsonify({'success': False, 'error': 'Access denied.'}), 403
    if role == 'support_counsellor' and case.get('assigned_counsellor') != uname:
        return jsonify({'success': False, 'error': 'Access denied.'}), 403
    if role == 'partner_org'        and case.get('referred_partner')    != uname:
        return jsonify({'success': False, 'error': 'Access denied.'}), 403

    if not message_text:
        return jsonify({'success': False, 'error': 'Message cannot be empty.'})
    if len(message_text) > 5000:
        return jsonify({'success': False, 'error': 'Message is too long (max 5000 characters).'}), 400

    save_message({
        'case_id':     case_id,
        'channel':     'case',
        'sender_role': role,
        'sender_name': user.get('full_name', uname),
        'message':     message_text,
        'internal':    is_internal,
        'created_at':  datetime.utcnow(),
    })
    return jsonify({'success': True})


#  Admin case actions

@case_bp.route('/admin/case/assign-officer', methods=['POST'])
@role_required('admin')
def admin_assign_officer():
    case_id = request.form.get('case_id', '')
    officer = request.form.get('officer_username', '').strip()

    if not officer:
        return jsonify({'success': False, 'error': 'Officer username is required.'})
    if not get_case(case_id):
        return jsonify({'success': False, 'error': 'Case not found.'})

    officer_user = get_user_by_username(officer)
    if not officer_user or officer_user.get('role') != 'case_officer':
        return jsonify({'success': False, 'error': 'Case officer not found.'})

    update_case(case_id, {'assigned_officer': officer, 'status': 'assigned'})
    log_action(session['user']['username'], 'assign', 'case', case_id, 'Assigned to officer: ' + officer)
    notify_case_assigned(officer_user.get('email', ''), officer_user.get('full_name', officer), case_id, request.host_url)
    return jsonify({'success': True})


@case_bp.route('/admin/case/approve-closure', methods=['POST'])
@role_required('admin')
def admin_approve_closure():
    case_id = request.form.get('case_id', '')
    case    = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})

    update_case(case_id, {'closure_requested': False, 'status': 'closed'})
    log_action(session['user']['username'], 'close', 'case', case_id, 'Case closed after approval')

    requester_username = case.get('closure_requested_by')
    if requester_username:
        requester = get_user_by_username(requester_username)
        if requester:
            notify_closure_decision(requester.get('email', ''), requester.get('full_name', requester_username), case_id, True, '', request.host_url)
    return jsonify({'success': True})


@case_bp.route('/admin/case/reject-closure', methods=['POST'])
@role_required('admin')
def admin_reject_closure():
    case_id = request.form.get('case_id', '')
    reason  = request.form.get('reason', '')
    case    = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})

    update_case(case_id, {'closure_requested': False, 'closure_rejected_reason': reason})
    log_action(session['user']['username'], 'reject_closure', 'case', case_id, 'Rejection reason: ' + (reason or 'None given'))

    requester_username = case.get('closure_requested_by')
    if requester_username:
        requester = get_user_by_username(requester_username)
        if requester:
            notify_closure_decision(requester.get('email', ''), requester.get('full_name', requester_username), case_id, False, reason, request.host_url)
    return jsonify({'success': True})


@case_bp.route('/admin/case/delete', methods=['POST'])
@role_required('admin')
def admin_delete():
    case_id = request.form.get('case_id', '')
    if not get_case(case_id):
        return jsonify({'success': False, 'error': 'Case not found.'})
    delete_case(case_id)
    log_action(session['user']['username'], 'delete', 'case', case_id, 'Case permanently deleted')
    return jsonify({'success': True})


# Officer case actions

@case_bp.route('/officer/case/update-status', methods=['POST'])
@role_required('case_officer')
def officer_update_status():
    case_id = request.form.get('case_id', '')
    status  = request.form.get('status', '')

    if status == 'closed':
        return jsonify({'success': False, 'error': 'Use the closure request form to close a case.'})
    if status not in ('assigned', 'in_progress', 'referred', 'resolved'):
        return jsonify({'success': False, 'error': 'Invalid status.'})

    case = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})
    if case.get('assigned_officer') != session['user']['username']:
        return jsonify({'success': False, 'error': 'You are not assigned to this case.'}), 403

    update_case(case_id, {'status': status})
    log_action(session['user']['username'], 'update_status', 'case', case_id, 'Status set to: ' + status)
    return jsonify({'success': True})


@case_bp.route('/officer/case/assign-counsellor', methods=['POST'])
@role_required('case_officer')
def officer_assign_counsellor():
    case_id    = request.form.get('case_id', '')
    counsellor = request.form.get('counsellor_username', '').strip()

    if not counsellor:
        return jsonify({'success': False, 'error': 'Counsellor username is required.'})

    case = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})
    if case.get('assigned_officer') != session['user']['username']:
        return jsonify({'success': False, 'error': 'You are not assigned to this case.'}), 403

    counsellor_user = get_user_by_username(counsellor)
    if not counsellor_user or counsellor_user.get('role') != 'support_counsellor':
        return jsonify({'success': False, 'error': 'Support counsellor not found.'})

    update_case(case_id, {'assigned_counsellor': counsellor})
    notify_counsellor_assigned(counsellor_user.get('email', ''), counsellor_user.get('full_name', counsellor), case_id, request.host_url)
    return jsonify({'success': True})


@case_bp.route('/officer/case/refer-partner', methods=['POST'])
@role_required('case_officer')
def officer_refer_partner():
    case_id      = request.form.get('case_id', '')
    partner      = request.form.get('partner_username', '')
    service_type = request.form.get('service_type', 'general').strip()

    if service_type not in ('medical', 'legal', 'shelter', 'counselling', 'general'):
        service_type = 'general'

    case = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})
    if case.get('assigned_officer') != session['user']['username']:
        return jsonify({'success': False, 'error': 'You are not assigned to this case.'}), 403

    update_case(case_id, {'referred_partner': partner, 'service_type': service_type, 'status': 'referred'})
    create_referral({
        'case_id':          case_id,
        'partner_username': partner,
        'service_type':     service_type,
        'referred_by':      session['user']['username'],
        'status':           'pending',
        'created_at':       datetime.utcnow(),
    })
    log_action(session['user']['username'], 'refer', 'case', case_id, 'Referred to ' + partner + ' for ' + service_type)

    partner_user = get_user_by_username(partner)
    if partner_user:
        notify_partner_referral(
            partner_user.get('email', ''),
            partner_user.get('full_name', partner_user.get('org_name', partner)),
            case_id, service_type, request.host_url,
        )
    return jsonify({'success': True})


@case_bp.route('/officer/case/request-closure', methods=['POST'])
@role_required('case_officer')
def officer_request_closure():
    case_id = request.form.get('case_id', '')
    note    = request.form.get('note', '')
    case    = get_case(case_id)

    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})
    if case.get('assigned_officer') != session['user']['username']:
        return jsonify({'success': False, 'error': 'You are not assigned to this case.'}), 403

    update_case(case_id, {
        'closure_requested':    True,
        'closure_requested_by': session['user']['username'],
        'closure_note':         note,
        'closure_requested_at': datetime.utcnow(),
    })
    log_action(session['user']['username'], 'request_closure', 'case', case_id, 'Officer requested closure')
    return jsonify({'success': True})


@case_bp.route('/officer/case/add-note', methods=['POST'])
@role_required('case_officer')
def officer_add_note():
    case_id = request.form.get('case_id', '')
    content = request.form.get('content', '').strip()

    if not content:
        return jsonify({'success': False, 'error': 'Note cannot be empty.'})

    case = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})
    if case.get('assigned_officer') != session['user']['username']:
        return jsonify({'success': False, 'error': 'You are not assigned to this case.'}), 403

    add_note({'case_id': case_id, 'author': session['user']['username'], 'type': 'officer', 'content': content, 'created_at': datetime.utcnow()})
    return jsonify({'success': True})


@case_bp.route('/officer/case/upload-file', methods=['POST'])
@role_required('case_officer')
def officer_upload_file():
    case_id = request.form.get('case_id', '')
    note    = request.form.get('note', '').strip()
    case    = get_case(case_id)

    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})
    if case.get('assigned_officer') != session['user']['username']:
        return jsonify({'success': False, 'error': 'You are not assigned to this case.'}), 403

    uploaded = request.files.get('file')
    if not uploaded or not uploaded.filename:
        return jsonify({'success': False, 'error': 'No file selected.'})
    if not allowed_file(uploaded.filename):
        return jsonify({'success': False, 'error': 'File type not allowed.'})

    saved_name, original, ext = save_uploaded_file(uploaded)
    push_case_file(case_id, 'officer_files', {
        'filename': saved_name, 'original_name': original, 'ext': ext,
        'file_note': note, 'created_at': datetime.utcnow(),
    })
    return jsonify({'success': True})


@case_bp.route('/officer/case/submit-to-partner', methods=['POST'])
@role_required('case_officer')
def officer_submit_to_partner():
    case_id = request.form.get('case_id', '').strip()
    partner = request.form.get('partner_username', '').strip()
    note    = request.form.get('note', '').strip()

    if not case_id or not partner:
        return jsonify({'success': False, 'error': 'Case ID and partner username are required.'})

    case = get_case(case_id)
    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})
    if case.get('assigned_officer') != session['user']['username']:
        return jsonify({'success': False, 'error': 'You are not assigned to this case.'}), 403

    partner_user = get_user_by_username(partner)
    if not partner_user or partner_user.get('role') != 'partner_org':
        return jsonify({'success': False, 'error': 'Partner organisation not found.'})

    uploaded = request.files.get('file')
    if uploaded and uploaded.filename:
        if not allowed_file(uploaded.filename):
            return jsonify({'success': False, 'error': 'File type not allowed.'})
        saved_name, original, ext = save_uploaded_file(uploaded)
        push_case_file(case_id, 'partner_referral_files', {
            'filename': saved_name, 'original_name': original, 'ext': ext,
            'file_note': note, 'uploaded_by': session['user']['username'],
            'created_at': datetime.utcnow(),
        })

    update_case(case_id, {
        'referred_partner':         partner,
        'partner_referral_note':    note,
        'pending_partner_approval': True,
        'partner_referral_by':      session['user']['username'],
        'partner_referral_at':      datetime.utcnow(),
    })
    create_referral({
        'case_id':          case_id,
        'partner_username': partner,
        'service_type':     'pending_approval',
        'referred_by':      session['user']['username'],
        'status':           'pending',
        'created_at':       datetime.utcnow(),
    })
    log_action(session['user']['username'], 'submit_to_partner', 'case', case_id, 'Submitted to ' + partner + ' for approval')

    if partner_user.get('email'):
        notify_partner_referral(
            partner_user['email'],
            partner_user.get('full_name', partner_user.get('org_name', partner)),
            case_id, 'pending approval', request.host_url,
        )
    return jsonify({'success': True})


#  Counsellor case actions

@case_bp.route('/counsellor/case/accept', methods=['POST'])
@role_required('support_counsellor')
def counsellor_accept():
    case_id = request.form.get('case_id', '')
    case    = get_case(case_id)

    if not case or case.get('assigned_counsellor') != session['user']['username']:
        return jsonify({'success': False, 'error': 'Not authorised for this case.'}), 403

    update_case(case_id, {'counsellor_accepted': True})
    log_action(session['user']['username'], 'accept', 'case', case_id, 'Counsellor accepted assignment')

    officer_username = case.get('assigned_officer')
    if officer_username:
        officer_user = get_user_by_username(officer_username)
        if officer_user:
            from notifications import _send
            _send(
                subject='[USIKIMYE] Counsellor accepted Case ' + case_id,
                recipients=[officer_user.get('email', '')],
                body=(
                    'Dear ' + officer_user.get('full_name', officer_username) + ',\n\n'
                    'The support counsellor assigned to case ' + case_id + ' has accepted and begun support.\n\n'
                    'Log in to view updates:\n' + request.host_url + 'dashboard\n\n'
                    'USIKIMYE Case Management System'
                ),
            )
    return jsonify({'success': True})


@case_bp.route('/counsellor/case/update-status', methods=['POST'])
@role_required('support_counsellor')
def counsellor_update_status():
    case_id = request.form.get('case_id', '')
    status  = request.form.get('status', '')

    if status not in ('in_progress', 'referred', 'resolved'):
        return jsonify({'success': False, 'error': 'Invalid status.'})

    case = get_case(case_id)
    if not case or case.get('assigned_counsellor') != session['user']['username']:
        return jsonify({'success': False, 'error': 'Not authorised for this case.'}), 403
    if not case.get('counsellor_accepted'):
        return jsonify({'success': False, 'error': 'You must accept the case before updating its status.'}), 403

    update_case(case_id, {'status': status})
    log_action(session['user']['username'], 'update_status', 'case', case_id, 'Counsellor set status to: ' + status)
    return jsonify({'success': True})


@case_bp.route('/counsellor/case/request-closure', methods=['POST'])
@role_required('support_counsellor')
def counsellor_request_closure():
    case_id = request.form.get('case_id', '')
    note    = request.form.get('note', '')
    case    = get_case(case_id)

    if not case or case.get('assigned_counsellor') != session['user']['username']:
        return jsonify({'success': False, 'error': 'Not authorised for this case.'}), 403

    update_case(case_id, {
        'closure_requested':    True,
        'closure_requested_by': session['user']['username'],
        'closure_note':         note,
        'closure_requested_at': datetime.utcnow(),
    })
    log_action(session['user']['username'], 'request_closure', 'case', case_id, 'Counsellor requested closure')
    return jsonify({'success': True})


@case_bp.route('/counsellor/case/add-note', methods=['POST'])
@role_required('support_counsellor')
def counsellor_add_note():
    case_id = request.form.get('case_id', '')
    content = request.form.get('content', '').strip()
    case    = get_case(case_id)

    if not case or case.get('assigned_counsellor') != session['user']['username']:
        return jsonify({'success': False, 'error': 'Not authorised for this case.'}), 403
    if not content:
        return jsonify({'success': False, 'error': 'Note cannot be empty.'})

    add_note({'case_id': case_id, 'author': session['user']['username'], 'type': 'counsellor', 'content': content, 'created_at': datetime.utcnow()})
    return jsonify({'success': True})


@case_bp.route('/counsellor/case/upload-note', methods=['POST'])
@role_required('support_counsellor')
def counsellor_upload_note():
    case_id  = request.form.get('case_id', '')
    note     = request.form.get('note', '').strip()
    case     = get_case(case_id)

    if not case or case.get('assigned_counsellor') != session['user']['username']:
        return jsonify({'success': False, 'error': 'Not authorised for this case.'}), 403

    uploaded = request.files.get('file')
    if not uploaded or not uploaded.filename:
        return jsonify({'success': False, 'error': 'No file selected.'})
    if not allowed_file(uploaded.filename):
        return jsonify({'success': False, 'error': 'File type not allowed.'})

    saved_name, original, ext = save_uploaded_file(uploaded)
    push_case_file(case_id, 'counselor_note_files', {
        'filename': saved_name, 'original_name': original, 'ext': ext,
        'note': note, 'created_at': datetime.utcnow(),
    })
    return jsonify({'success': True})


# Partner case actions

def _email_officer_partner_decision(case, case_id, accepted, reason):
    from notifications import _send
    officer_username = case.get('assigned_officer')
    if not officer_username:
        return
    officer_user = get_user_by_username(officer_username)
    if not officer_user:
        return

    if accepted:
        subject = '[USIKIMYE] Partner accepted referral — Case ' + case_id
        body    = (
            'Dear ' + officer_user.get('full_name', officer_username) + ',\n\n'
            'The partner organisation accepted the referral for case ' + case_id + '.\n\n'
            'USIKIMYE Case Management System'
        )
    else:
        subject = '[USIKIMYE] Partner rejected referral — Case ' + case_id
        body    = (
            'Dear ' + officer_user.get('full_name', officer_username) + ',\n\n'
            'The partner organisation rejected the referral for case ' + case_id + '.\n\n'
            'Reason: ' + (reason or 'No reason provided.') + '\n\n'
            'Log in to reassign the case:\n' + request.host_url + 'dashboard\n\n'
            'USIKIMYE Case Management System'
        )
    _send(subject=subject, recipients=[officer_user.get('email', '')], body=body)


@case_bp.route('/partner/case/approve', methods=['POST'])
@role_required('partner_org')
def partner_approve_case():
    case_id = request.form.get('case_id', '').strip()
    case    = get_case(case_id)

    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})
    if case.get('referred_partner') != session['user']['username']:
        return jsonify({'success': False, 'error': 'Access denied.'}), 403

    update_case(case_id, {
        'pending_partner_approval': False,
        'partner_approved':         True,
        'partner_approved_at':      datetime.utcnow(),
    })
    log_action(session['user']['username'], 'approve_referral', 'case', case_id, 'Partner accepted referral')
    _email_officer_partner_decision(case, case_id, accepted=True, reason='')
    return jsonify({'success': True})


@case_bp.route('/partner/case/reject', methods=['POST'])
@role_required('partner_org')
def partner_reject_case():
    case_id = request.form.get('case_id', '').strip()
    reason  = request.form.get('reason', '').strip()
    case    = get_case(case_id)

    if not case:
        return jsonify({'success': False, 'error': 'Case not found.'})
    if case.get('referred_partner') != session['user']['username']:
        return jsonify({'success': False, 'error': 'Access denied.'}), 403

    update_case(case_id, {
        'pending_partner_approval': False,
        'partner_approved':         False,
        'referred_partner':         None,
        'partner_rejection_reason': reason,
        'partner_rejected_at':      datetime.utcnow(),
    })
    log_action(session['user']['username'], 'reject_referral', 'case', case_id, 'Rejection reason: ' + (reason or 'None given'))
    _email_officer_partner_decision(case, case_id, accepted=False, reason=reason)
    return jsonify({'success': True})


#  Staff inbox (DM threads between staff members)

@case_bp.route('/staff/inbox')
@role_required('admin', 'case_officer', 'support_counsellor')
def staff_inbox():
    me      = session['user']['username']
    threads = {}

    for message in get_inbox_threads(me):
        other = message['to'] if message['from'] == me else message['from']
        if other not in threads:
            threads[other] = {'partner': other, 'unread': 0, 'last': ''}
        threads[other]['last'] = message.get('message', '')
        if message.get('to') == me and not message.get('read'):
            threads[other]['unread'] += 1

    return jsonify({'success': True, 'threads': list(threads.values()), 'total_unread': count_unread(me)})


@case_bp.route('/staff/inbox/<username>')
@role_required('admin', 'case_officer', 'support_counsellor')
def staff_inbox_conversation(username):
    me = session['user']['username']

    if not get_user_by_username(username):
        return jsonify({'success': False, 'error': 'User not found.'}), 404
    if username == me:
        return jsonify({'success': False, 'error': 'Cannot open a conversation with yourself.'}), 400

    thread = get_inbox_thread(me, username)
    mark_messages_read(me, username)

    result = []
    for m in thread:
        result.append({
            'id':      str(m['_id']),
            'from':    m.get('from'),
            'message': m.get('message'),
            'sent_at': m['created_at'].strftime('%b %d, %H:%M') if m.get('created_at') else '',
        })
    return jsonify({'success': True, 'messages': result})


@case_bp.route('/staff/inbox/send', methods=['POST'])
@role_required('admin', 'case_officer', 'support_counsellor')
def staff_inbox_send():
    me           = session['user']['username']
    to           = request.form.get('to', '').strip()
    message_text = request.form.get('message', '').strip()

    if not to or not message_text:
        return jsonify({'success': False, 'error': 'Recipient and message are required.'})
    if len(message_text) > 1000:
        return jsonify({'success': False, 'error': 'Message is too long (max 1000 characters).'}), 400
    if to == me:
        return jsonify({'success': False, 'error': 'You cannot send a message to yourself.'})

    recipient = get_user_by_username(to)
    if not recipient:
        return jsonify({'success': False, 'error': 'Recipient not found.'})
    if recipient.get('role') == 'partner_org':
        return jsonify({'success': False, 'error': 'Use the organisation message channel to contact partner orgs.'}), 400

    save_message({'channel': 'staff', 'from': me, 'to': to, 'message': message_text, 'read': False, 'created_at': datetime.utcnow()})
    return jsonify({'success': True})
