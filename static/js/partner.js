// partner.js — Partner Organization Dashboard
document.addEventListener('DOMContentLoaded', function() {
    loadOrgMessages();
    // Refresh messages every 30 seconds
    setInterval(loadOrgMessages, 30000);
    // Send message when Enter is pressed (Shift+Enter = newline)
    var textArea = document.getElementById('orgMsgText');
    if (textArea) {
        textArea.addEventListener('keydown', function(e) {
            if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                orgSend();
            }
        });
    }
    // If the URL has #awareness, open that tab
    if (window.location.hash === '#awareness') {
        var btn = document.querySelector('.tab-btn[data-target="partner-awareness"]');
        if (btn) btn.click();
    }
});
function loadOrgMessages() {
    var threadDiv = document.getElementById('orgThread');
    if (!threadDiv) return;
    fetch('/api/messages/org-thread')
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            displayOrgMessages(data.messages, threadDiv);
        } else {
            threadDiv.innerHTML = '<p class="text-light-gray">No messages yet.</p>';
        }
    })
    .catch(function(e) {
        console.error(e);
        threadDiv.innerHTML = '<p class="error">Failed to load messages.</p>';
    });
}
function displayOrgMessages(messages, container) {
    if (!messages.length) {
        container.innerHTML = '<p class="text-light-gray">No messages yet. Start the conversation below.</p>';
        return;
    }
    var html = '';
    messages.forEach(function(msg) {
        var cssClass = msg.is_mine ? 'org-message-mine' : 'org-message-admin';
        var timestamp = msg.created_at ? new Date(msg.created_at).toLocaleString() : '';
        html += '<div class="org-message ' + cssClass + '">'
              + '<p>' + escapeHtml(msg.body) + '</p>'
              + '<small>' + timestamp + '</small>'
              + '</div>';
    });
    container.innerHTML = html;
    container.scrollTop = container.scrollHeight;
}
function orgSend() {
    var textArea = document.getElementById('orgMsgText');
    var btn      = document.querySelector('.org-send-btn');
    if (!textArea) return;
    var message = textArea.value.trim();
    if (!message) return;
    if (btn) {
        btn.disabled = true;
        btn.textContent = 'Sending...';
    }
    var formData = new FormData();
    formData.append('body', message);
    fetch('/api/messages/org-send', {
        method: 'POST',
        body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (btn) {
            btn.disabled = false;
            btn.textContent = 'Send to Admin';
        }
        if (data.success) {
            textArea.value = '';
            loadOrgMessages();
        } else {
            alert('Error: ' + (data.error || 'Failed to send message'));
        }
    })
    .catch(function(e) {
        console.error(e);
        if (btn) {
            btn.disabled = false;
            btn.textContent = 'Send to Admin';
        }
        alert('Network error');
    });
}
function openCaseDetail(caseId) {
    var modal = document.getElementById('caseModal');
    var content = document.getElementById('caseDetailContent');
    if (content) content.innerHTML = '<div class="loading">Loading case details...</div>';
    if (modal) modal.classList.remove('hidden');
    fetch('/api/cases/' + caseId + '/fragment?role=partner_org')
    .then(function(r) { return r.text(); })
    .then(function(html) {
        if (content) injectHtml(content, html);
    })
    .catch(function(e) {
        console.error(e);
        if (content) content.innerHTML = '<p class="error">Failed to load.</p>';
    });
}
function closeCaseModal() {
    var modal = document.getElementById('caseModal');
    if (modal) modal.classList.add('hidden');
}
function partnerApproveCase(caseId) {
    if (!confirm('Confirm acceptance of case ' + caseId + '?')) return;
    var formData = new FormData();
    formData.append('case_id', caseId);
    fetch('/partner/case/approve', {
        method: 'POST',
        body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            location.reload();
        } else {
            alert('Error: ' + (data.error || 'Could not approve case.'));
        }
    })
    .catch(function(e) { console.error(e); alert('Network error.'); });
}
function partnerRejectCase(caseId) {
    var reason = prompt('Reason for rejecting case ' + caseId + ':');
    if (reason === null) return;
    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('reason', reason.trim());
    fetch('/partner/case/reject', {
        method: 'POST',
        body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            location.reload();
        } else {
            alert('Error: ' + (data.error || 'Could not reject case.'));
        }
    })
    .catch(function(e) { console.error(e); alert('Network error.'); });
}
function partnerSubmitAwareness() {
    var titleEl  = document.getElementById('partnerAwTitle');
    var bodyEl   = document.getElementById('partnerAwBody');
    var feedback = document.getElementById('partnerAwFeedback');
    var btn      = document.getElementById('partnerAwSubmitBtn');
    var title = titleEl ? titleEl.value.trim() : '';
    var body  = bodyEl  ? bodyEl.value.trim()  : '';
    if (!title || !body) {
        showFeedback(feedback, 'Title and content are required.', 'error');
        return;
    }
    if (btn) {
        btn.disabled = true;
        btn.textContent = 'Submitting…';
    }
    var formData = new FormData();
    formData.append('title', title);
    formData.append('body', body);
    fetch('/partner/awareness/submit', {
        method: 'POST',
        body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (btn) {
            btn.disabled = false;
            btn.textContent = 'Submit for Review';
        }
        if (data.success) {
            var msg = data.already_submitted
                ? 'Already submitted — awaiting admin approval.'
                : 'Submitted! Your content will appear once approved.';
            showFeedback(feedback, msg, 'success');
            if (!data.already_submitted) {
                if (titleEl) titleEl.value = '';
                if (bodyEl)  bodyEl.value  = '';
                setTimeout(function() { location.reload(); }, 1800);
            }
        } else {
            showFeedback(feedback, data.error || 'Failed.', 'error');
        }
    })
    .catch(function(e) {
        console.error(e);
        if (btn) {
            btn.disabled = false;
            btn.textContent = 'Submit for Review';
        }
        showFeedback(feedback, 'Network error.', 'error');
    });
}
