// counsellor.js — Support Counsellor Dashboard

document.addEventListener('DOMContentLoaded', function() {
    loadForumPosts();
    // staff-inbox.js handles unread count polling on this page
});

// Accept a case assignment — called from both the new-assignment banner
// and from the cases table row. Both use the same backend endpoint.
function acceptCase(caseId) {
    fragAcceptCase(caseId);
}


// Filter the cases table by status, risk, or search text.
function filterCases() {
    var statusFilter = document.getElementById('statusFilter');
    var riskFilter   = document.getElementById('riskFilter');
    var searchInput  = document.getElementById('searchInput');
    var table        = document.getElementById('casesTable');
    if (!table) return;

    var status = statusFilter ? statusFilter.value : 'all';
    var risk   = riskFilter   ? riskFilter.value   : 'all';
    var search = searchInput  ? searchInput.value.toLowerCase() : '';

    table.querySelectorAll('tbody tr').forEach(function(row) {
        var statusMatch = status === 'all' || row.getAttribute('data-status') === status;
        var riskMatch   = risk   === 'all' || row.getAttribute('data-risk')   === risk;
        var searchMatch = !search || row.textContent.toLowerCase().includes(search)
                       || (row.getAttribute('data-case-id') || '').toLowerCase().includes(search);
        row.style.display = (statusMatch && riskMatch && searchMatch) ? '' : 'none';
    });
}

// Open the case detail modal and load the case fragment.
function openCaseDetail(caseId) {
    var modal   = document.getElementById('caseModal');
    var content = document.getElementById('caseDetailContent');
    if (content) content.innerHTML = '<div class="loading">Loading case details...</div>';
    if (modal) modal.classList.remove('hidden');

    fetch('/api/cases/' + caseId + '/fragment?role=support_counsellor')
    .then(function(r) { return r.text(); })
    .then(function(html) { if (content) injectHtml(content, html); })
    .catch(function(e) {
        console.error(e);
        if (content) content.innerHTML = '<p class="error">Failed to load.</p>';
    });
}

function closeCaseModal() {
    var modal = document.getElementById('caseModal');
    if (modal) modal.classList.add('hidden');
}

// Accept an assigned case from inside the case fragment panel.
function fragAcceptCase(caseId) {
    var btn = document.getElementById('accept-btn-' + caseId);
    if (btn) { btn.disabled = true; btn.textContent = 'Accepting...'; }

    var formData = new FormData();
    formData.append('case_id', caseId);

    fetch('/counsellor/case/accept', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            location.reload();
        } else {
            alert(data.error || 'Failed.');
            if (btn) { btn.disabled = false; btn.textContent = 'Accept & Begin Support'; }
        }
    })
    .catch(function() {
        alert('Network error.');
        if (btn) { btn.disabled = false; btn.textContent = 'Accept & Begin Support'; }
    });
}

// Save a status update from inside the case fragment panel.
function fragSaveStatus(caseId) {
    var select   = document.getElementById('fragStatus_' + caseId);
    var feedback = document.getElementById('fragStatusFeedback_' + caseId);
    var status   = select ? select.value : '';

    if (!status) { showFeedback(feedback, 'Please choose a status.', 'error'); return; }

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('status', status);

    fetch('/counsellor/case/update-status', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        showFeedback(feedback, data.success ? 'Status updated to: ' + status : (data.error || 'Failed.'),
                     data.success ? 'success' : 'error');
    })
    .catch(function() { showFeedback(feedback, 'Network error.', 'error'); });
}

// Save a private counsellor note from inside the case fragment panel.
function fragSavePrivateNote(caseId) {
    var textarea = document.getElementById('fragPrivateNote_' + caseId);
    var feedback = document.getElementById('fragPrivateNoteFeedback_' + caseId);
    var content  = textarea ? textarea.value.trim() : '';

    if (!content) { showFeedback(feedback, 'Please write a note before saving.', 'error'); return; }

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('content', content);

    fetch('/counsellor/case/add-note', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            textarea.value = '';
            showFeedback(feedback, 'Note saved.', 'success');
        } else {
            showFeedback(feedback, data.error || 'Failed.', 'error');
        }
    })
    .catch(function() { showFeedback(feedback, 'Network error.', 'error'); });
}

// Submit a closure request from inside the case fragment panel.
function fragSubmitClosure(caseId) {
    var textarea = document.getElementById('fragClosureNote_' + caseId);
    var feedback = document.getElementById('fragClosureFeedback_' + caseId);
    var note     = textarea ? textarea.value.trim() : '';

    if (!note) { showFeedback(feedback, 'Please provide a closure summary.', 'error'); return; }

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('note', note);

    fetch('/counsellor/case/request-closure', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            textarea.value = '';
            showFeedback(feedback, 'Closure request submitted. Awaiting admin approval.', 'success');
        } else {
            showFeedback(feedback, data.error || 'Failed.', 'error');
        }
    })
    .catch(function() { showFeedback(feedback, 'Network error.', 'error'); });
}

// Load and display recent approved forum posts in the counsellor view.
function loadForumPosts() {
    var container = document.getElementById('counselorForumPosts');
    if (!container) return;

    fetch('/api/forum/posts?limit=10')
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (!data.success || !data.posts || !data.posts.length) {
            container.innerHTML = '<p class="empty-feed">No posts available.</p>';
            return;
        }
        var html = '';
        data.posts.forEach(function(post) {
            var preview = post.body.length > 200
                ? post.body.substring(0, 200) + '...'
                : post.body;
            html += '<div class="post-card">'
                  + '<h4>' + escapeHtml(post.title || 'Untitled') + '</h4>'
                  + '<p>' + escapeHtml(preview) + '</p>'
                  + '<p class="text-sm">By: ' + escapeHtml(post.author || 'Anonymous') + '</p>'
                  + '</div>';
        });
        container.innerHTML = html;
    })
    .catch(function(e) {
        console.error(e);
        container.innerHTML = '<p class="error">Failed to load posts.</p>';
    });
}
