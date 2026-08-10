// staff-inbox.js — messaging inbox: conversations, relay requests, unread count polling

var currentRecipient = '';
var myUsername = '';

document.addEventListener('DOMContentLoaded', function() {

    var dashboardRoot = document.getElementById('dashboardRoot');
    if (dashboardRoot) {
        myUsername = dashboardRoot.getAttribute('data-username');
    }

    var siRecipient = document.getElementById('siRecipient');
    if (siRecipient) {
        siRecipient.addEventListener('change', siSelectRecipient);
    }

    var siText = document.getElementById('siText');
    if (siText) {
        siText.addEventListener('keydown', function(e) {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                siSend();
            }
        });
    }

    // only start polling once, even if multiple scripts load
    if (!window._unreadCountIntervalStarted) {
        window._unreadCountIntervalStarted = true;
        loadUnreadCount();

        window._unreadPollInterval = setInterval(loadUnreadCount, 60000);

        document.addEventListener('visibilitychange', function() {
            if (document.hidden) {
                clearInterval(window._unreadPollInterval);
            } else {
                loadUnreadCount();
                window._unreadPollInterval = setInterval(loadUnreadCount, 60000);
            }
        });
    }
});

function siSelectRecipient() {
    var select      = document.getElementById('siRecipient');
    var messagesDiv = document.getElementById('siMessages');
    var composeDiv  = document.getElementById('siCompose');
    var statusSpan  = document.getElementById('siStatus');
    var recipient   = select.value;

    if (!recipient) {
        if (messagesDiv) messagesDiv.innerHTML = '<p class="si-hint">Select a colleague above to view or start a conversation.</p>';
        if (composeDiv) composeDiv.classList.add('hidden');
        currentRecipient = '';
        return;
    }

    currentRecipient = recipient;
    if (messagesDiv) messagesDiv.innerHTML = '<p class="si-hint">Loading messages...</p>';
    if (composeDiv)  composeDiv.classList.remove('hidden');

    fetch('/api/messages/thread?with=' + encodeURIComponent(recipient))
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            displayMessages(data.messages, recipient);
            if (statusSpan) statusSpan.textContent = 'Conversation loaded';
        } else {
            if (messagesDiv) messagesDiv.innerHTML = '<p class="si-hint error">Error: ' + (data.error || 'Unknown error') + '</p>';
        }
    })
    .catch(function(e) {
        console.error(e);
        if (messagesDiv) messagesDiv.innerHTML = '<p class="si-hint error">Network error. Please try again.</p>';
    });
}

function displayMessages(msgs, recipient) {
    var messagesDiv = document.getElementById('siMessages');
    if (!messagesDiv) return;

    if (!msgs.length) {
        messagesDiv.innerHTML = '<p class="si-hint">No messages yet. Start the conversation below.</p>';
        return;
    }

    messagesDiv.innerHTML = '';
    msgs.forEach(function(msg) {
        var isMine = msg.from === myUsername;
        var div = document.createElement('div');
        div.className = 'si-message ' + (isMine ? 'sent' : 'received');
        div.innerHTML =
            '<div class="si-message-meta">' +
            (isMine ? '' : '<strong>' + escapeHtml(msg.from) + '</strong> &middot; ') +
            escapeHtml(msg.sent_at) +
            '</div>' +
            '<p style="margin:0;white-space:pre-wrap;word-break:break-word;">' +
            escapeHtml(msg.message) +
            '</p>';
        messagesDiv.appendChild(div);
    });

    messagesDiv.scrollTop = messagesDiv.scrollHeight;
}

function siSend() {
    var textArea = document.getElementById('siText');
    var sendBtn  = document.getElementById('siSendBtn');
    if (!textArea || !currentRecipient) return;

    var message = textArea.value.trim();
    if (!message) return;
    if (message.length > 1000) {
        alert('Message is too long. Please keep it under 1000 characters.');
        return;
    }

    if (sendBtn) sendBtn.disabled = true;

    var formData = new FormData();
    formData.append('to', currentRecipient);
    formData.append('message', message);

    fetch('/api/messages/send', {
        method: 'POST',
        body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (sendBtn) sendBtn.disabled = false;
        if (data.success) {
            textArea.value = '';
            siSelectRecipient();
            siUpdateCharCount();
        } else {
            alert('Failed to send: ' + (data.error || 'Unknown error'));
        }
    })
    .catch(function(e) {
        console.error(e);
        if (sendBtn) sendBtn.disabled = false;
        alert('Network error. Please try again.');
    });
}

function siHandleInput(textarea) {
    textarea.style.height = 'auto';
    textarea.style.height = textarea.scrollHeight + 'px';
    siUpdateCharCount();

    var sendBtn = document.getElementById('siSendBtn');
    if (sendBtn) sendBtn.disabled = textarea.value.trim().length === 0 || textarea.value.length > 1000;
}

function siUpdateCharCount() {
    var textArea  = document.getElementById('siText');
    var charCount = document.getElementById('siCharCount');
    if (textArea && charCount) {
        var len = textArea.value.length;
        charCount.textContent = len + ' / 1000';
        charCount.style.color = len > 1000 ? 'var(--color-text-danger)' : '';
    }
}

function submitRelayRequest() {
    var orgSelect   = document.getElementById('relayOrgSelect');
    var caseIdInput = document.getElementById('relayCaseId');
    var msgText     = document.getElementById('relayMsgText');
    var feedback    = document.getElementById('relayFeedback');

    var org     = orgSelect   ? orgSelect.value          : '';
    var caseId  = caseIdInput ? caseIdInput.value.trim() : '';
    var message = msgText     ? msgText.value.trim()     : '';

    if (!org) {
        if (feedback) { feedback.textContent = 'Please select a partner organisation.'; feedback.className = 'text-sm error'; }
        return;
    }
    if (!message) {
        if (feedback) { feedback.textContent = 'Please enter a message.'; feedback.className = 'text-sm error'; }
        return;
    }

    var formData = new FormData();
    formData.append('partner_username', org);
    formData.append('case_id', caseId);
    formData.append('message', message);

    fetch('/api/messages/relay/request', {
        method: 'POST',
        body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            if (msgText)     msgText.value     = '';
            if (caseIdInput) caseIdInput.value = '';
            if (feedback) { feedback.textContent = 'Request submitted to Admin for approval.'; feedback.className = 'text-sm success'; }
        } else {
            if (feedback) { feedback.textContent = data.error || 'Failed.'; feedback.className = 'text-sm error'; }
        }
    })
    .catch(function(e) {
        console.error(e);
        if (feedback) { feedback.textContent = 'Network error. Please try again.'; feedback.className = 'text-sm error'; }
    });
}

function loadUnreadCount() {
    fetch('/api/messages/unread-count')
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) updateInboxBadge(data.count, data.relay_count || 0);
    })
    .catch(function(e) { console.error(e); });
}

function updateInboxBadge(count, relayCount) {
    document.querySelectorAll('#inboxTabBadge, #adminMsgBadge, #adminStaffMsgBadge').forEach(function(badge) {
        if (count > 0) {
            badge.textContent = count;
            badge.classList.remove('hidden');
        } else {
            badge.classList.add('hidden');
        }
    });

    var relayBadge = document.getElementById('adminRelayBadge');
    if (relayBadge) {
        if (relayCount > 0) {
            relayBadge.textContent = relayCount;
            relayBadge.classList.remove('hidden');
        } else {
            relayBadge.classList.add('hidden');
        }
    }
}
