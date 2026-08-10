import logging
from flask import current_app

logger = logging.getLogger(__name__)


def _send(subject, recipients, body):
    """Send one email. Swallows all errors so mail failures never crash a route."""
    try:
        from flask_mail import Message
        mail_user = current_app.config.get('MAIL_USERNAME', '')
        if not mail_user or mail_user == 'your-email@example.com':
            return
        msg = Message(subject=subject, recipients=recipients, body=body)
        current_app.mail.send(msg)
    except Exception as exc:
        logger.warning('Email failed (%s): %s', subject, exc)


def notify_case_assigned(officer_email, officer_name, case_id, host_url):
    if not officer_email:
        return
    _send(
        subject='[USIKIMYE] New case assigned: ' + case_id,
        recipients=[officer_email],
        body=(
            'Dear ' + officer_name + ',\n\n'
            'Case ' + case_id + ' has been assigned to you for investigation.\n\n'
            'Log in to review it:\n' + host_url + 'dashboard\n\n'
            'USIKIMYE Case Management System'
        ),
    )


def notify_counsellor_assigned(counsellor_email, counsellor_name, case_id, host_url):
    if not counsellor_email:
        return
    _send(
        subject='[USIKIMYE] New case for counselling: ' + case_id,
        recipients=[counsellor_email],
        body=(
            'Dear ' + counsellor_name + ',\n\n'
            'Case ' + case_id + ' has been assigned to you for support counselling.\n'
            'Log in to review and accept:\n' + host_url + 'dashboard\n\n'
            'USIKIMYE Case Management System'
        ),
    )


def notify_new_case_message(staff_email, staff_name, case_id, host_url):
    if not staff_email:
        return
    _send(
        subject='[USIKIMYE] New message from survivor — Case ' + case_id,
        recipients=[staff_email],
        body=(
            'Dear ' + staff_name + ',\n\n'
            'The survivor on case ' + case_id + ' has sent a new message.\n'
            'Log in to read and respond:\n' + host_url + 'dashboard\n\n'
            'USIKIMYE Case Management System'
        ),
    )


def notify_closure_decision(requester_email, requester_name, case_id, approved, reason, host_url):
    if not requester_email:
        return
    if approved:
        subject = '[USIKIMYE] Case ' + case_id + ' has been closed'
        body = (
            'Dear ' + requester_name + ',\n\n'
            'Your closure request for case ' + case_id + ' has been approved.\n'
            'The case is now marked as closed.\n\n'
            'USIKIMYE Case Management System'
        )
    else:
        subject = '[USIKIMYE] Closure request rejected — Case ' + case_id
        body = (
            'Dear ' + requester_name + ',\n\n'
            'Your closure request for case ' + case_id + ' was rejected by the administrator.\n\n'
            'Reason: ' + (reason or 'No reason provided.') + '\n\n'
            'Log in to continue working the case:\n' + host_url + 'dashboard\n\n'
            'USIKIMYE Case Management System'
        )
    _send(subject=subject, recipients=[requester_email], body=body)


def notify_partner_referral(partner_email, partner_name, case_id, service_type, host_url):
    if not partner_email:
        return
    _send(
        subject='[USIKIMYE] New case referral: ' + case_id,
        recipients=[partner_email],
        body=(
            'Dear ' + partner_name + ',\n\n'
            'Case ' + case_id + ' has been referred to your organisation for ' + service_type + ' support.\n\n'
            'Log in to review the referral:\n' + host_url + 'dashboard\n\n'
            'USIKIMYE Case Management System'
        ),
    )


def notify_survivor(survivor_email, case_id, pin, host_url):
    """Send the case ID and PIN to the survivor if they provided an email address."""
    if not survivor_email:
        return
    _send(
        subject='[USIKIMYE] Your report has been received — Case ' + case_id,
        recipients=[survivor_email],
        body=(
            'Your report has been received.\n\n'
            'Case ID : ' + case_id + '\n'
            'PIN     : ' + pin + '\n\n'
            'Keep these safe. Use them to check your case status at:\n'
            + host_url + 'followup\n\n'
            'If you did not submit this report, please ignore this email.\n\n'
            'USIKIMYE Case Management System'
        ),
    )
