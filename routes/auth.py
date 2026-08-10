# routes/auth.py
# Login, logout, dashboard routing, profile management, and admin user pages.
# Staff log in with their staff_id and password (not username).

import os
import uuid
import re
from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, session, jsonify, current_app
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from decorators import login_required, role_required
from models import (
    get_user_by_staff_id, get_user_by_username, get_user_by_email,
    get_all_users, get_users_by_role, create_user, update_user, delete_user,
    get_all_cases, get_unassigned_cases, get_cases_assigned_to,
    get_cases_for_partner, get_all_awareness, get_all_hotlines,
    get_pending_posts, get_published_awareness, log_action,
    clear_officer_cases, clear_counsellor_cases,
)

auth_bp = Blueprint('auth', __name__)

ALLOWED_AVATAR_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}
VALID_ROLES = ['admin', 'case_officer', 'support_counsellor', 'partner_org']

ROLE_DASHBOARDS = {
    'admin':              'dashboards/admin.html',
    'case_officer':       'dashboards/officer.html',
    'support_counsellor': 'dashboards/counsellor.html',
    'partner_org':        'dashboards/partner.html',
}


#  Validation helpers

def validate_password(password):
    if len(password) < 8:
        return False, 'Password must be at least 8 characters long.'
    if not re.search(r'[A-Za-z]', password):
        return False, 'Password must contain at least one letter.'
    if not re.search(r'[0-9]', password):
        return False, 'Password must contain at least one number.'
    return True, ''


def validate_email(email):
    return bool(re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]{2,}$', email))


# ── Login / Logout ────────────────────────────────────────────────────────────

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if 'user' in session:
        return redirect(url_for('auth.dashboard'))

    if request.method == 'POST':
        staff_id = request.form.get('staff_id', '').strip()
        password = request.form.get('password', '')

        if not staff_id:
            return render_template('login.html', error='Please enter your Staff ID.')

        user = get_user_by_staff_id(staff_id)
        if not user:
            return render_template('login.html', error='No account found with that Staff ID.')
        if not user.get('active', True):
            return render_template('login.html', error='This account has been deactivated. Contact an administrator.')
        if not check_password_hash(user['password'], password):
            return render_template('login.html', error='Incorrect password. Please try again.')

        log_action(staff_id, 'login', 'session', '', 'Login from ' + request.remote_addr)
        session.permanent = True
        session['user'] = {
            'username':  user['username'],
            'staff_id':  user['staff_id'],
            'full_name': user.get('full_name', user['username']),
            'email':     user.get('email', ''),
            'role':      user['role'],
            'avatar':    user.get('avatar', ''),
        }
        return redirect(url_for('auth.dashboard'))

    return render_template('login.html')


@auth_bp.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('auth.login'))


#  Dashboard
@auth_bp.route('/dashboard')
@login_required
def dashboard():
    role     = session['user']['role']
    username = session['user']['username']

    template = ROLE_DASHBOARDS.get(role)
    if not template:
        session.clear()
        return redirect(url_for('auth.login'))

    if role == 'admin':
        context = _build_admin_context()
    elif role == 'case_officer':
        context = _build_officer_context(username)
    elif role == 'support_counsellor':
        context = _build_counsellor_context(username)
    else:
        context = _build_partner_context(username)

    return render_template(template, **context)


# Dashboard context builders
# Each function fetches data from the DB and returns a dict of template variables.

def _count_workload(all_cases):
    """Count how many active cases each staff member is assigned to.
    Returns a dict like {'alice': 3, 'bob': 1}.
    """
    workload = {}
    for case in all_cases:
        if case.get('status') in ('closed', 'resolved'):
            continue
        for field in ('assigned_officer', 'assigned_counsellor'):
            name = case.get(field)
            if name:
                workload[name] = workload.get(name, 0) + 1
    return workload


def _annotate_staff(all_staff, role, workload):
    """Return staff members of a given role with their active case count added.
    'overloaded' is True when someone has 5 or more active cases.
    """
    result = []
    for s in all_staff:
        if s['role'] != role:
            continue
        s['active_cases'] = workload.get(s['username'], 0)
        s['overloaded']   = s['active_cases'] >= 5
        result.append(s)
    return result


def _build_admin_context():
    all_staff = get_all_users()
    all_cases = get_all_cases()
    workload  = _count_workload(all_cases)

    # Fetch awareness once — used in two places below.
    all_awareness = get_all_awareness()

    # Find partner usernames so we can filter their submitted content.
    partner_usernames = set()
    for s in all_staff:
        if s['role'] == 'partner_org':
            partner_usernames.add(s['username'])

    # Awareness items submitted by partners that have not been published yet.
    pending_partner_content = []
    for item in all_awareness:
        if not item.get('published') and item.get('created_by') in partner_usernames:
            item['_id'] = str(item['_id'])
            pending_partner_content.append(item)

    # Cases where the officer or counsellor has asked to close but admin has not decided yet.
    pending_closures = []
    for c in all_cases:
        if c.get('closure_requested') and c.get('status') != 'closed':
            pending_closures.append(c)

    # Cases sent to a partner org and waiting for the partner to accept or reject.
    pending_partner_approvals = []
    for c in all_cases:
        if c.get('pending_partner_approval'):
            pending_partner_approvals.append(c)

    # Simple counts for the dashboard summary badges.
    new_count    = 0
    review_count = 0
    closed_count = 0
    for c in all_cases:
        status = c.get('status')
        if status == 'pending_review':
            new_count += 1
        elif status in ('assigned', 'in_progress', 'referred'):
            review_count += 1
        elif status in ('resolved', 'closed'):
            closed_count += 1

    partner_list = []
    for s in all_staff:
        if s['role'] == 'partner_org':
            partner_list.append(s)

    return {
        'cases':                     all_cases,
        'unassigned_cases':          get_unassigned_cases(),
        'pending_closures':          pending_closures,
        'pending_partner_approvals': pending_partner_approvals,
        'new_count':                 new_count,
        'review_count':              review_count,
        'closed_count':              closed_count,
        'pending_posts':             get_pending_posts(),
        'pending_partner_content':   pending_partner_content,
        'awareness_items':           all_awareness,
        'hotlines':                  get_all_hotlines(),
        'officer_list':              _annotate_staff(all_staff, 'case_officer', workload),
        'counsellor_list':           _annotate_staff(all_staff, 'support_counsellor', workload),
        'partner_list':              partner_list,
        'all_staff':                 all_staff,
    }


def _build_officer_context(username):
    all_staff = get_all_users()
    my_cases  = get_cases_assigned_to(username)
    workload  = _count_workload(get_all_cases())

    new_count    = 0
    review_count = 0
    closed_count = 0
    for c in my_cases:
        status = c.get('status')
        if status == 'pending_review':
            new_count += 1
        elif status in ('assigned', 'in_progress', 'referred'):
            review_count += 1
        elif status in ('resolved', 'closed'):
            closed_count += 1

    partner_list = []
    for s in all_staff:
        if s['role'] == 'partner_org':
            partner_list.append(s)

    return {
        'cases':           my_cases,
        'new_count':       new_count,
        'review_count':    review_count,
        'closed_count':    closed_count,
        'counsellor_list': _annotate_staff(all_staff, 'support_counsellor', workload),
        'partner_list':    partner_list,
        'all_staff':       all_staff,
    }


def _build_counsellor_context(username):
    my_cases  = get_cases_assigned_to(username)
    all_staff = get_all_users()

    new_count     = 0
    support_count = 0
    closed_count  = 0
    for c in my_cases:
        status = c.get('status')
        if status in ('assigned', 'pending_review'):
            new_count += 1
        elif status in ('in_progress', 'referred'):
            support_count += 1
        elif status in ('resolved', 'closed'):
            closed_count += 1

    # Cases assigned to this counsellor that they have not accepted yet.
    new_assignments = []
    for c in my_cases:
        if c.get('assigned_counsellor') == username and not c.get('counsellor_accepted'):
            new_assignments.append(c)

    # Counsellors DM staff but reach partner orgs via the relay system.
    staff_without_partners = []
    for s in all_staff:
        if s['role'] != 'partner_org':
            staff_without_partners.append(s)

    return {
        'cases':           my_cases,
        'new_count':       new_count,
        'support_count':   support_count,
        'closed_count':    closed_count,
        'new_assignments': new_assignments,
        'all_staff':       staff_without_partners,
    }


def _build_partner_context(username):
    partner_cases = get_cases_for_partner(username)
    all_awareness = get_all_awareness()

    new_count     = 0
    support_count = 0
    closed_count  = 0
    for c in partner_cases:
        status = c.get('status')
        if status in ('referred', 'assigned'):
            new_count += 1
        elif status == 'in_progress':
            support_count += 1
        elif status in ('resolved', 'closed'):
            closed_count += 1

    # Awareness content this partner submitted (published or pending).
    my_awareness = []
    for a in all_awareness:
        if a.get('created_by') == username:
            a['_id'] = str(a['_id'])
            my_awareness.append(a)

    return {
        'cases':            partner_cases,
        'new_count':        new_count,
        'support_count':    support_count,
        'closed_count':     closed_count,
        'platform_content': get_published_awareness(),
        'my_awareness':     my_awareness,
    }


# Staff management (admin only)

@auth_bp.route('/admin/staff/create', methods=['POST'])
@role_required('admin')
def create_staff():
    data      = request.form.to_dict()
    username  = data.get('username', '').strip()
    staff_id  = data.get('staff_id', '').strip()
    email     = data.get('email', '').strip()
    password  = data.get('password', '')
    role      = data.get('role', 'case_officer').strip()

    if not username or not staff_id or not email or not password:
        return jsonify({'success': False, 'error': 'All fields are required.'})
    if not validate_email(email):
        return jsonify({'success': False, 'error': 'Invalid email address.'})
    if role not in VALID_ROLES:
        return jsonify({'success': False, 'error': 'Invalid role selected.'})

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
        'username':           username,
        'password':           generate_password_hash(password),
        'role':               role,
        'staff_id':           staff_id,
        'full_name':          data.get('full_name', '').strip(),
        'email':              email,
        'org_name':           data.get('org_name', '').strip(),
        'id_number':          data.get('id_number', '').strip(),
        'nationality':        data.get('nationality', '').strip(),
        'area_of_profession': data.get('area_of_profession', '').strip(),
        'created_at':         datetime.utcnow(),
        'active':             True,
    })
    log_action(session['user']['username'], 'create', 'user', username,
               'Staff account created: ' + username + ' (' + role + ')')
    return jsonify({'success': True})


@auth_bp.route('/admin/staff/update', methods=['POST'])
@role_required('admin')
def update_staff():
    username = request.form.get('username', '').strip()
    user     = get_user_by_username(username)

    if not user:
        return jsonify({'success': False, 'error': 'User not found.'})
    if user['role'] == 'admin':
        return jsonify({'success': False, 'error': 'Admin accounts cannot be edited here.'})

    fields   = {}
    old_role = user['role']

    role = request.form.get('role', '').strip()
    if role and role in VALID_ROLES:
        fields['role'] = role

    email = request.form.get('email', '').strip()
    if email:
        if not validate_email(email):
            return jsonify({'success': False, 'error': 'Invalid email address.'})
        existing = get_user_by_email(email)
        if existing and existing['username'] != username:
            return jsonify({'success': False, 'error': 'Email is already used by another account.'})
        fields['email'] = email

    for field in ('full_name', 'org_name', 'staff_id', 'id_number', 'nationality', 'area_of_profession'):
        val = request.form.get(field, '').strip()
        if val:
            fields[field] = val

    new_password = request.form.get('new_password', '').strip()
    if new_password:
        ok, err = validate_password(new_password)
        if not ok:
            return jsonify({'success': False, 'error': err})
        fields['password'] = generate_password_hash(new_password)

    if not fields:
        return jsonify({'success': False, 'error': 'No fields to update.'})

    update_user(username, fields)

    # When a role changes, clear case assignments so no orphaned cases are left.
    new_role = fields.get('role', old_role)
    if new_role != old_role:
        if old_role == 'case_officer':
            clear_officer_cases(username)
            log_action(session['user']['username'], 'cascade_unassign', 'user', username,
                       'Cleared officer cases — role changed from ' + old_role + ' to ' + new_role)
        elif old_role == 'support_counsellor':
            clear_counsellor_cases(username)
            log_action(session['user']['username'], 'cascade_unassign', 'user', username,
                       'Cleared counsellor cases — role changed from ' + old_role + ' to ' + new_role)

    detail = 'Staff account updated: ' + username
    if new_role != old_role:
        detail += ' (role: ' + old_role + ' to ' + new_role + ')'
    log_action(session['user']['username'], 'update', 'user', username, detail)
    return jsonify({'success': True})


# Staff deletion is handled by DELETE /api/admin/staff/<username> in routes/api.py.


# Profile

@auth_bp.route('/profile')
@login_required
def profile():
    username = session['user']['username']
    user = get_user_by_username(username)
    if not user:
        return redirect(url_for('auth.logout'))
    user['_id'] = str(user.get('_id', ''))
    return render_template('user/profile.html', user=user)


@auth_bp.route('/profile/update', methods=['POST'])
@login_required
def profile_update():
    username = session['user']['username']
    user     = get_user_by_username(username)
    if not user:
        return jsonify({'success': False, 'error': 'User not found.'})

    fields = {}

    full_name = request.form.get('full_name', '').strip()
    if full_name:
        fields['full_name'] = full_name

    email = request.form.get('email', '').strip()
    if email and email != user.get('email'):
        if not validate_email(email):
            return jsonify({'success': False, 'error': 'Invalid email address.'})
        existing = get_user_by_email(email)
        if existing and existing['username'] != username:
            return jsonify({'success': False, 'error': 'That email is already used by another account.'})
        fields['email'] = email

    new_password = request.form.get('new_password', '').strip()
    if new_password:
        current_password = request.form.get('current_password', '').strip()
        if not current_password or not check_password_hash(user['password'], current_password):
            return jsonify({'success': False, 'error': 'Current password is incorrect.'})
        ok, err = validate_password(new_password)
        if not ok:
            return jsonify({'success': False, 'error': err})
        fields['password'] = generate_password_hash(new_password)

    avatar_file = request.files.get('avatar')
    if avatar_file and avatar_file.filename:
        ext = avatar_file.filename.rsplit('.', 1)[-1].lower()
        if ext not in ALLOWED_AVATAR_EXTENSIONS:
            return jsonify({'success': False, 'error': 'Image must be PNG, JPG, GIF, or WEBP.'})
        filename = 'avatar_' + username + '_' + uuid.uuid4().hex[:8] + '.' + ext
        avatar_file.save(os.path.join(current_app.config['UPLOAD_FOLDER'], filename))
        # Delete the old avatar file so stale files do not accumulate on disk.
        old_avatar = user.get('avatar', '')
        if old_avatar:
            old_path = os.path.join(current_app.config['UPLOAD_FOLDER'], old_avatar)
            if os.path.isfile(old_path):
                try:
                    os.remove(old_path)
                except Exception:
                    pass
        fields['avatar'] = filename

    if not fields:
        return jsonify({'success': False, 'error': 'No changes were submitted.'})

    update_user(username, fields)

    # Keep the session cookie in sync with the updated values.
    for key in ('full_name', 'email', 'avatar'):
        if key in fields:
            session['user'][key] = fields[key]

    return jsonify({'success': True, 'message': 'Profile updated successfully.'})


# Admin pages

@auth_bp.route('/admin/users')
@role_required('admin')
def admin_users():
    return render_template('admin/users.html', users=get_all_users())


@auth_bp.route('/admin/users/edit/<username>')
@role_required('admin')
def admin_edit_user(username):
    user = get_user_by_username(username)
    if not user:
        return redirect(url_for('auth.admin_users'))
    return render_template('admin/edit_user.html', user=user)


@auth_bp.route('/admin/organizations')
@role_required('admin')
def admin_orgs():
    return render_template('admin/organizations.html', organizations=get_users_by_role('partner_org'))


@auth_bp.route('/admin/organizations/edit/<org_username>')
@role_required('admin')
def admin_edit_org(org_username):
    org = get_user_by_username(org_username)
    if not org or org.get('role') != 'partner_org':
        return redirect(url_for('auth.admin_orgs'))
    return render_template('admin/edit_organization.html', org=org)
