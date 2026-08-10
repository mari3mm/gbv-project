// admin.js — Admin Dashboard

document.addEventListener('DOMContentLoaded', function() {
    loadApprovedPosts();

    // Load relay requests when that tab is opened.
    document.querySelectorAll('.tab-btn[data-target="admin-relay"]').forEach(function(btn) {
        btn.addEventListener('click', loadAdminRelays);
    });

    // Read the current page context from data attributes on the root element.
    // edit_user.html and edit_organization.html both embed this data.
    var userRoot = document.getElementById('editUserRoot');
    if (userRoot) {
        window._editUserData = {
            username:    userRoot.getAttribute('data-username'),
            displayName: userRoot.getAttribute('data-display-name'),
            deleteUrl:   userRoot.getAttribute('data-delete-url'),
            usersUrl:    userRoot.getAttribute('data-users-url')
        };
    }

    var orgRoot = document.getElementById('editOrgRoot');
    if (orgRoot) {
        window._editOrgData = {
            username:  orgRoot.getAttribute('data-org-username'),
            deleteUrl: orgRoot.getAttribute('data-delete-url')
        };
    }

    updateOrgCount();

    // Delegated handler for the Edit button on the users table.
    // Each button carries the full user object as JSON in data-user.
    document.addEventListener('click', function(e) {
        var btn = e.target.closest('[data-action="edit"][data-user]');
        if (!btn) return;
        try {
            var user = JSON.parse(btn.getAttribute('data-user'));
            openEdit(user);
        } catch (err) {
            console.error('Could not parse user data for edit:', err);
        }
    });
});


// ASSIGN OFFICER MODAL

var selectedCaseId  = '';
var selectedOfficer = '';

function openAssignModal(caseId, currentOfficer) {
    selectedCaseId  = caseId;
    selectedOfficer = currentOfficer || '';

    var label = document.getElementById('assignModalCaseLabel');
    if (label) label.textContent = 'Case: ' + caseId;

    var officerList = [];
    try { officerList = JSON.parse(document.getElementById('officerData').textContent); } catch(e) {}

    var container = document.getElementById('assignOfficerList');
    if (container) {
        container.innerHTML = '';
        officerList.forEach(function(officer) {
            var div = document.createElement('div');
            div.className = 'assign-option'
                + (officer.overloaded ? ' overloaded' : '')
                + (officer.username === selectedOfficer ? ' current' : '');
            div.innerHTML = '<strong>' + escapeHtml(officer.name) + '</strong>'
                          + ' <span>(' + escapeHtml(officer.staff_id) + ')</span>'
                          + ' <span> - ' + officer.active_cases + ' active cases</span>';
            div.addEventListener('click', function() {
                container.querySelectorAll('.assign-option').forEach(function(el) { el.classList.remove('selected'); });
                div.classList.add('selected');
                selectedOfficer = officer.username;
                var btn = document.getElementById('confirmAssignBtn');
                if (btn) btn.disabled = false;
            });
            container.appendChild(div);
        });
    }

    var modal = document.getElementById('assignOfficerModal');
    if (modal) modal.classList.remove('hidden');
    var confirmBtn = document.getElementById('confirmAssignBtn');
    if (confirmBtn) confirmBtn.disabled = true;
}

function closeAssignModal() {
    var modal = document.getElementById('assignOfficerModal');
    if (modal) modal.classList.add('hidden');
    selectedCaseId  = '';
    selectedOfficer = '';
}

function confirmAssign() {
    if (!selectedCaseId || !selectedOfficer) return;

    var formData = new FormData();
    formData.append('case_id', selectedCaseId);
    formData.append('officer_username', selectedOfficer);

    fetch('/admin/case/assign-officer', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) { closeAssignModal(); location.reload(); }
        else alert('Error: ' + (data.error || 'Failed'));
    })
    .catch(function(e) { console.error(e); alert('Network error.'); });
}


// CASE DETAIL MODAL

function openCaseDetail(caseId) {
    var modal   = document.getElementById('caseModal');
    var content = document.getElementById('caseDetailContent');
    if (content) content.innerHTML = '<div class="loading">Loading case details...</div>';
    if (modal) modal.classList.remove('hidden');

    fetch('/api/cases/' + caseId + '/fragment?role=admin')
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

function adminDeleteCase(caseId) {
    if (!confirm('Delete case ' + caseId + '? This cannot be undone.')) return;

    fetch('/api/admin/cases/' + caseId, {
        method: 'DELETE',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) location.reload();
        else alert('Error: ' + (data.error || 'Failed'));
    })
    .catch(function(e) { console.error(e); alert('Network error.'); });
}

function closureDecision(caseId, decision) {
    var reason = '';
    if (decision === 'reject') {
        reason = prompt('Please enter a reason for rejecting this closure request:');
        if (reason === null) return; // user cancelled the prompt
        reason = reason.trim();
        if (!reason) {
            alert('A reason is required when rejecting a closure request.');
            return;
        }
    }

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('decision', decision);
    if (reason) formData.append('reason', reason);

    fetch('/api/admin/cases/closure-decision', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) location.reload();
        else alert('Error: ' + (data.error || 'Failed'));
    })
    .catch(function(e) { console.error(e); alert('Network error.'); });
}

function filterAssignedCases() {
    var statusFilter = document.getElementById('assignedStatusFilter');
    var searchInput  = document.getElementById('assignedSearchInput');
    var table        = document.getElementById('assignedCasesTable');
    if (!table) return;

    var status = statusFilter ? statusFilter.value : 'all';
    var search = searchInput  ? searchInput.value.toLowerCase() : '';

    table.querySelectorAll('tbody tr').forEach(function(row) {
        var statusMatch = status === 'all' || row.getAttribute('data-status') === status;
        var searchMatch = !search || row.textContent.toLowerCase().includes(search)
                       || (row.getAttribute('data-case-id') || '').toLowerCase().includes(search);
        row.style.display = (statusMatch && searchMatch) ? '' : 'none';
    });
}


// PARTNER CONTENT

function approvePartnerContent(itemId) {
    fetch('/api/admin/partner-content/' + itemId + '/approve', {
        method: 'POST',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var card = document.getElementById('pc-' + itemId);
            if (card) card.remove();
        } else {
            alert('Error approving content');
        }
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}

function rejectPartnerContent(itemId) {
    if (!confirm('Reject this content?')) return;

    fetch('/api/admin/partner-content/' + itemId, {
        method: 'DELETE',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var card = document.getElementById('pc-' + itemId);
            if (card) card.remove();
        } else {
            alert('Error');
        }
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}


// SEND CASE TO ORG

function sendCaseToOrg() {
    var caseSelect = document.getElementById('sendCaseId');
    var orgSelect  = document.getElementById('sendToOrg');
    var noteInput  = document.getElementById('sendCaseNote');
    var feedback   = document.getElementById('sendCaseFeedback');

    var caseId = caseSelect ? caseSelect.value : '';
    var org    = orgSelect  ? orgSelect.value  : '';

    if (!caseId || !org) {
        showFeedback(feedback, 'Please select both a case and an organization.', 'error');
        return;
    }

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('partner_username', org);
    if (noteInput && noteInput.value.trim()) formData.append('note', noteInput.value.trim());

    fetch('/admin/case/send-to-org', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            showFeedback(feedback, 'Case sent successfully!', 'success');
            if (caseSelect) caseSelect.value = '';
            if (orgSelect)  orgSelect.value  = '';
            if (noteInput)  noteInput.value  = '';
        } else {
            showFeedback(feedback, data.error || 'Failed to send case.', 'error');
        }
    })
    .catch(function(e) { console.error(e); showFeedback(feedback, 'Network error.', 'error'); });
}


// ADD / DELETE ORG

function openAddOrgModal() {
    var modal = document.getElementById('addOrgModal');
    if (modal) modal.classList.remove('hidden');
}

function closeAddOrgModal() {
    var modal = document.getElementById('addOrgModal');
    if (modal) modal.classList.add('hidden');
}

function submitAddOrg() {
    var feedback = document.getElementById('addOrgFeedback');
    var fields   = ['org_full_name', 'org_username', 'org_password', 'org_email', 'org_staff_id'];

    // Check all required fields are filled.
    var missing = false;
    for (var i = 0; i < fields.length; i++) {
        var el = document.getElementById(fields[i]);
        if (!el || !el.value.trim()) { missing = true; break; }
    }
    if (missing) {
        showFeedback(feedback, 'Please fill in all required fields.', 'error');
        return;
    }

    var formData = new FormData();
    formData.append('full_name',   document.getElementById('org_full_name').value.trim());
    formData.append('username',    document.getElementById('org_username').value.trim());
    formData.append('password',    document.getElementById('org_password').value);
    formData.append('email',       document.getElementById('org_email').value.trim());
    formData.append('staff_id',    document.getElementById('org_staff_id').value.trim());
    formData.append('area_of_profession', (document.getElementById('org_area')        || {value: ''}).value.trim());
    formData.append('nationality',        (document.getElementById('org_nationality')  || {value: ''}).value.trim());
    formData.append('org_name',           (document.getElementById('org_org_name')     || {value: ''}).value.trim());
    formData.append('role', 'partner_org');

    fetch('/admin/organisation/create', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) location.reload();
        else showFeedback(feedback, data.error || 'Failed to create organization.', 'error');
    })
    .catch(function(e) { console.error(e); showFeedback(feedback, 'Network error.', 'error'); });
}

function deleteOrg(username) {
    if (!confirm('Remove organization @' + username + '?')) return;

    var formData = new FormData();
    formData.append('username', username);

    fetch('/admin/organisation/delete', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) location.reload();
        else alert('Error: ' + (data.error || 'Failed'));
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}


// ASSIGN COUNSELLOR TO ORG MODAL

var selectedOrgUsername        = '';
var selectedCounsellorUsername = '';

function openAssignCounsellorModal(orgUsername, orgName, currentCounsellor) {
    selectedOrgUsername        = orgUsername;
    selectedCounsellorUsername = currentCounsellor;

    var label = document.getElementById('assignCounsellorOrgLabel');
    if (label) label.textContent = 'Organization: ' + orgName;

    var counsellorList = [];
    try { counsellorList = JSON.parse(document.getElementById('counsellorData').textContent); } catch(e) {}

    var container = document.getElementById('assignCounsellorList');
    if (container) {
        container.innerHTML = '';
        counsellorList.forEach(function(c) {
            var div = document.createElement('div');
            div.className = 'assign-option'
                + (c.overloaded ? ' overloaded' : '')
                + (c.username === selectedCounsellorUsername ? ' current' : '');
            div.innerHTML = '<strong>' + escapeHtml(c.name) + '</strong>'
                          + ' <span>(' + escapeHtml(c.staff_id) + ')</span>'
                          + ' <span> - ' + c.active_cases + ' active cases</span>';
            div.addEventListener('click', function() {
                container.querySelectorAll('.assign-option').forEach(function(el) { el.classList.remove('selected'); });
                div.classList.add('selected');
                selectedCounsellorUsername = c.username;
                var btn = document.getElementById('confirmAssignCounsellorBtn');
                if (btn) btn.disabled = false;
            });
            container.appendChild(div);
        });
    }

    var modal = document.getElementById('assignCounsellorOrgModal');
    if (modal) modal.classList.remove('hidden');
    var confirmBtn = document.getElementById('confirmAssignCounsellorBtn');
    if (confirmBtn) confirmBtn.disabled = true;
}

function closeAssignCounsellorModal() {
    var modal = document.getElementById('assignCounsellorOrgModal');
    if (modal) modal.classList.add('hidden');
    selectedOrgUsername        = '';
    selectedCounsellorUsername = '';
}

function confirmAssignCounsellor() {
    if (!selectedOrgUsername || !selectedCounsellorUsername) return;

    var formData = new FormData();
    formData.append('org_username', selectedOrgUsername);
    formData.append('counsellor_username', selectedCounsellorUsername);

    fetch('/admin/organisation/assign-counsellor', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) { closeAssignCounsellorModal(); location.reload(); }
        else alert('Error: ' + (data.error || 'Failed'));
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}

function clearCounsellorAssignment() {
    selectedCounsellorUsername = '';
    var container = document.getElementById('assignCounsellorList');
    if (container) {
        container.querySelectorAll('.assign-option').forEach(function(el) { el.classList.remove('selected'); });
    }
    var btn = document.getElementById('confirmAssignCounsellorBtn');
    if (btn) btn.disabled = false;
}


// FORUM MODERATION

function approvePost(postId) {
    fetch('/api/admin/forum/posts/' + postId + '/approve', {
        method: 'POST',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var card = document.getElementById('forum-post-' + postId);
            if (card) card.remove();
        } else {
            alert('Error approving post');
        }
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}

function deletePost(postId) {
    if (!confirm('Delete this post?')) return;

    fetch('/api/admin/forum/posts/' + postId, {
        method: 'DELETE',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var card = document.getElementById('forum-post-' + postId);
            if (card) card.remove();
            else location.reload();
        } else {
            alert('Error deleting post');
        }
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}

// Show the inline edit area for a post.
function startEdit(postId) {
    document.getElementById('post-content-view-' + postId).classList.add('hidden');
    document.getElementById('post-edit-area-'    + postId).classList.remove('hidden');
}

function cancelEdit(postId) {
    document.getElementById('post-content-view-' + postId).classList.remove('hidden');
    document.getElementById('post-edit-area-'    + postId).classList.add('hidden');
}

function saveEdit(postId) {
    var contentInput = document.getElementById('post-edit-input-' + postId);
    var feedback     = document.getElementById('edit-feedback-'   + postId);
    var content      = contentInput ? contentInput.value.trim() : '';

    if (!content) { showFeedback(feedback, 'Content cannot be empty.', 'error'); return; }

    var formData = new FormData();
    formData.append('body', content);

    fetch('/api/admin/forum/posts/' + postId, {
        method: 'PATCH', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var postText = document.getElementById('post-text-' + postId);
            if (postText) postText.textContent = content;
            cancelEdit(postId);
        } else {
            showFeedback(feedback, data.error || 'Failed to save.', 'error');
        }
    })
    .catch(function(e) { console.error(e); showFeedback(feedback, 'Network error.', 'error'); });
}


// APPROVED POSTS FEED

function loadApprovedPosts() {
    var container = document.getElementById('approvedPostsList');
    if (!container) return;

    fetch('/api/forum/posts?limit=50')
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success && data.posts && data.posts.length) {
            var html = '';
            data.posts.forEach(function(post) {
                html += '<div class="post-card">'
                      + '<div class="post-header">'
                      + '<strong>' + escapeHtml(post.author || 'Anonymous') + '</strong>'
                      + '<span>' + escapeHtml(post.created_at) + '</span>'
                      + '</div>'
                      + '<h4>' + escapeHtml(post.title || 'Untitled') + '</h4>'
                      + '<p>' + escapeHtml(post.body) + '</p>'
                      + '<p class="text-sm">' + post.comments + ' comments</p>'
                      + '</div>';
            });
            container.innerHTML = html;
        } else {
            container.innerHTML = '<p class="empty-feed">No approved posts.</p>';
        }
    })
    .catch(function(e) {
        console.error(e);
        container.innerHTML = '<p class="error">Failed to load posts.</p>';
    });
}


// AWARENESS CONTENT

function createAwareness() {
    var title    = document.getElementById('awTitle').value.trim();
    var category = document.getElementById('awCategory').value;
    var body     = document.getElementById('awBody').value.trim();
    var link     = document.getElementById('awLink').value.trim();
    var feedback = document.getElementById('awFeedback');

    if (!title || !body || !category) {
        showFeedback(feedback, 'Please fill in all required fields.', 'error');
        return;
    }

    var formData = new FormData();
    formData.append('title', title);
    formData.append('category', category);
    formData.append('body', body);
    if (link) formData.append('link', link);

    fetch('/api/admin/awareness', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) location.reload();
        else showFeedback(feedback, data.error || 'Failed.', 'error');
    })
    .catch(function(e) { console.error(e); showFeedback(feedback, 'Network error.', 'error'); });
}

var editingAwarenessId = '';

function openEditAwareness(id, title, category, body, link) {
    editingAwarenessId = id;
    document.getElementById('editAwId').value       = id;
    document.getElementById('editAwTitle').value    = title    || '';
    document.getElementById('editAwCategory').value = category || 'Other';
    document.getElementById('editAwBody').value     = body     || '';
    document.getElementById('editAwLink').value     = link     || '';

    var modal = document.getElementById('editAwarenessModal');
    if (modal) modal.classList.remove('hidden');
}

function closeEditAwareness() {
    editingAwarenessId = '';
    var modal = document.getElementById('editAwarenessModal');
    if (modal) modal.classList.add('hidden');
}

function saveEditAwareness() {
    var title    = document.getElementById('editAwTitle').value.trim();
    var category = document.getElementById('editAwCategory').value;
    var body     = document.getElementById('editAwBody').value.trim();
    var link     = document.getElementById('editAwLink').value.trim();
    var feedback = document.getElementById('editAwFeedback');

    if (!title || !body || !category) {
        showFeedback(feedback, 'Please fill in all required fields.', 'error');
        return;
    }

    var formData = new FormData();
    formData.append('title', title);
    formData.append('category', category);
    formData.append('body', body);
    if (link) formData.append('link', link);

    fetch('/api/admin/awareness/' + editingAwarenessId, {
        method: 'PATCH', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) location.reload();
        else showFeedback(feedback, data.error || 'Failed.', 'error');
    })
    .catch(function(e) { console.error(e); showFeedback(feedback, 'Network error.', 'error'); });
}

function toggleAwareness(id, publish, button) {
    var formData = new FormData();
    formData.append('published', publish);

    fetch('/api/admin/awareness/' + id + '/toggle', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            button.textContent = publish ? 'Unpublish' : 'Publish';
            button.onclick = function() { toggleAwareness(id, !publish, button); };
        } else {
            alert('Error toggling status');
        }
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}

function deleteAwareness(id) {
    if (!confirm('Delete this item?')) return;

    fetch('/api/admin/awareness/' + id, {
        method: 'DELETE',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var row = document.getElementById('aw-row-' + id);
            if (row) row.remove();
            else location.reload();
        } else {
            alert('Error deleting item');
        }
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}


// SUPPORT NUMBERS

function createSupportNumber() {
    var name     = document.getElementById('snName').value.trim();
    var number   = document.getElementById('snNumber').value.trim();
    var category = document.getElementById('snCategory').value;
    var note     = document.getElementById('snNote').value.trim();
    var feedback = document.getElementById('snFeedback');

    if (!name || !number) {
        showFeedback(feedback, 'Name and number are required.', 'error');
        return;
    }

    var formData = new FormData();
    formData.append('name', name);
    formData.append('phone', number);
    formData.append('category', category);
    formData.append('note', note);

    fetch('/api/admin/support-numbers', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) location.reload();
        else showFeedback(feedback, data.error || 'Failed.', 'error');
    })
    .catch(function(e) { console.error(e); showFeedback(feedback, 'Network error.', 'error'); });
}

var editingSupportId = '';

function openEditSupportNumber(id, name, number, category, note) {
    editingSupportId = id;
    document.getElementById('editSnId').value       = id;
    document.getElementById('editSnName').value     = name     || '';
    document.getElementById('editSnNumber').value   = number   || '';
    document.getElementById('editSnCategory').value = category || 'Other';
    document.getElementById('editSnNote').value     = note     || '';

    var modal = document.getElementById('editSupportModal');
    if (modal) modal.classList.remove('hidden');
}

function closeEditSupportNumber() {
    editingSupportId = '';
    var modal = document.getElementById('editSupportModal');
    if (modal) modal.classList.add('hidden');
}

function saveEditSupportNumber() {
    var name     = document.getElementById('editSnName').value.trim();
    var number   = document.getElementById('editSnNumber').value.trim();
    var category = document.getElementById('editSnCategory').value;
    var note     = document.getElementById('editSnNote').value.trim();
    var feedback = document.getElementById('editSnFeedback');

    if (!name || !number) {
        showFeedback(feedback, 'Name and number are required.', 'error');
        return;
    }

    var formData = new FormData();
    formData.append('name', name);
    formData.append('phone', number);
    formData.append('category', category);
    formData.append('note', note);

    fetch('/api/admin/support-numbers/' + editingSupportId, {
        method: 'PATCH', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) location.reload();
        else showFeedback(feedback, data.error || 'Failed.', 'error');
    })
    .catch(function(e) { console.error(e); showFeedback(feedback, 'Network error.', 'error'); });
}

function toggleSupportNumber(id, active, button) {
    var formData = new FormData();
    formData.append('active', active);

    fetch('/api/admin/support-numbers/' + id + '/toggle', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            button.textContent = active ? 'Hide' : 'Show';
            button.onclick = function() { toggleSupportNumber(id, !active, button); };
        } else {
            alert('Error toggling status');
        }
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}

function deleteSupportNumber(id) {
    if (!confirm('Delete this hotline?')) return;

    fetch('/api/admin/support-numbers/' + id, {
        method: 'DELETE',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var row = document.getElementById('sn-row-' + id);
            if (row) row.remove();
            else location.reload();
        } else {
            alert('Error');
        }
    })
    .catch(function(e) { console.error(e); alert('Network error'); });
}


// ORG THREAD (admin ↔ partner messaging)

var currentOrgThread = '';

function adminOrgSelectChanged() {
    var select   = document.getElementById('adminOrgSelect');
    var header   = document.getElementById('adminOrgConvoHeader');
    var convoDiv = document.getElementById('adminOrgConvo');
    var orgUsername = select ? select.value : '';

    if (!orgUsername) {
        if (header)   { header.style.display = 'none'; header.textContent = ''; }
        if (convoDiv) convoDiv.innerHTML = '<p class="org-convo-hint">Select an organisation above to view messages.</p>';
        currentOrgThread = '';
        return;
    }

    currentOrgThread = orgUsername;
    if (header) {
        header.style.display = '';
        header.textContent = 'Conversation with ' + select.options[select.selectedIndex].text;
    }
    loadOrgThread(orgUsername);
}

function loadOrgThread(orgUsername) {
    var convoDiv = document.getElementById('adminOrgConvo');
    if (convoDiv) convoDiv.innerHTML = '<div class="loading">Loading...</div>';

    fetch('/api/messages/org-thread?with=' + encodeURIComponent(orgUsername))
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success && convoDiv) renderOrgMessages(data.messages, convoDiv);
    })
    .catch(function(e) {
        console.error(e);
        if (convoDiv) convoDiv.innerHTML = '<p class="error">Failed to load.</p>';
    });
}

function adminOrgReply() {
    var textArea = document.getElementById('adminOrgReplyText');
    var feedback = document.getElementById('adminOrgFeedback');
    if (!textArea || !currentOrgThread) return;

    var message = textArea.value.trim();
    if (!message) return;

    var formData = new FormData();
    formData.append('to', currentOrgThread);
    formData.append('body', message);

    fetch('/api/messages/org-send', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            textArea.value = '';
            loadOrgThread(currentOrgThread);
        } else {
            if (feedback) { feedback.textContent = data.error || 'Failed.'; feedback.className = 'text-sm error'; }
        }
    })
    .catch(function(e) { console.error(e); });
}

function renderOrgMessages(msgs, container) {
    if (!msgs.length) {
        container.innerHTML = '<p class="org-convo-hint">No messages yet. Start the conversation below.</p>';
        return;
    }
    var html = '';
    msgs.forEach(function(msg) {
        html += '<div class="org-msg-bubble ' + (msg.is_mine ? 'mine' : 'theirs') + '">'
              + '<p style="margin:0">' + escapeHtml(msg.body) + '</p>'
              + '<small>' + escapeHtml(msg.created_at) + '</small>'
              + '</div>';
    });
    container.innerHTML = html;
    container.scrollTop = container.scrollHeight;
}


// RELAY PANEL

function loadAdminRelays() {
    var list = document.getElementById('adminRelayList');
    if (!list) return;

    list.innerHTML = '<div class="relay-loading">Loading relay requests&hellip;</div>';

    fetch('/api/admin/relay/list')
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) renderRelayList(data.relays);
        else list.innerHTML = '<p class="relay-empty">Failed to load.</p>';
    })
    .catch(function(e) { console.error(e); list.innerHTML = '<p class="relay-empty">Network error.</p>'; });
}

function renderRelayList(relays) {
    var list = document.getElementById('adminRelayList');
    if (!list) return;

    if (!relays || !relays.length) {
        list.innerHTML = '<div class="relay-empty"><p>No relay requests at the moment.</p></div>';
        return;
    }

    // Map status to a CSS class and display label.
    var statusMap = {
        pending:   { cls: 'relay-status-pending',   label: 'Pending' },
        forwarded: { cls: 'relay-status-forwarded', label: 'Forwarded' },
        dismissed: { cls: 'relay-status-dismissed', label: 'Dismissed' }
    };

    var html = '';
    relays.forEach(function(r) {
        var s = statusMap[r.status] || statusMap.dismissed;

        html += '<div class="relay-card" id="relay-card-' + r.id + '">'
              + '<div class="relay-card-header">'
              + '<div class="relay-meta">'
              + '<span class="relay-from">' + escapeHtml(r.from_full || r.from) + '</span>'
              + (r.from_role ? ' <span class="relay-role">' + escapeHtml(r.from_role) + '</span>' : '')
              + ' <span class="relay-arrow">&#8594;</span>'
              + ' <span class="relay-partner">Partner: <strong>' + escapeHtml(r.partner_username) + '</strong></span>'
              + (r.case_id ? ' <span class="relay-case-id">Case: ' + escapeHtml(r.case_id) + '</span>' : '')
              + '</div>'
              + '<div class="relay-header-right">'
              + '<span class="relay-time">' + escapeHtml(r.created_at) + '</span>'
              + '<span class="relay-status-badge ' + s.cls + '">' + s.label + '</span>'
              + '</div>'
              + '</div>'
              + '<div class="relay-message-body">' + escapeHtml(r.message) + '</div>';

        if (r.status === 'pending') {
            html += '<div class="relay-card-actions">'
                  + '<input type="text" id="relay-note-' + r.id + '" class="relay-note-input" placeholder="Optional note&hellip;" maxlength="300">'
                  + '<div class="relay-action-btns">'
                  + '<button class="btn btn-primary btn-small" onclick="forwardRelay(\'' + r.id + '\')">&#8594; Forward to Partner</button>'
                  + '<button class="btn btn-secondary btn-small" onclick="dismissRelay(\'' + r.id + '\')">Dismiss</button>'
                  + '</div>'
                  + '<div class="relay-feedback hidden" id="relay-fb-' + r.id + '"></div>'
                  + '</div>';
        }
        html += '</div>';
    });
    list.innerHTML = html;
}

function forwardRelay(id) {
    var noteInput = document.getElementById('relay-note-' + id);
    var fb        = document.getElementById('relay-fb-'   + id);
    var formData  = new FormData();
    if (noteInput && noteInput.value.trim()) formData.append('note', noteInput.value.trim());

    fetch('/api/admin/relay/' + id + '/forward', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var card = document.getElementById('relay-card-' + id);
            if (card) {
                var badge = card.querySelector('.relay-status-badge');
                if (badge) { badge.className = 'relay-status-badge relay-status-forwarded'; badge.textContent = 'Forwarded'; }
                var actions = card.querySelector('.relay-card-actions');
                if (actions) actions.remove();
            }
        } else {
            if (fb) { fb.textContent = data.error || 'Failed.'; fb.className = 'relay-feedback error'; fb.classList.remove('hidden'); }
        }
    })
    .catch(function(e) {
        console.error(e);
        if (fb) { fb.textContent = 'Network error.'; fb.className = 'relay-feedback error'; fb.classList.remove('hidden'); }
    });
}

function dismissRelay(id) {
    if (!confirm('Dismiss this relay request?')) return;

    fetch('/api/admin/relay/' + id + '/dismiss', {
        method: 'POST',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var card = document.getElementById('relay-card-' + id);
            if (card) {
                var badge = card.querySelector('.relay-status-badge');
                if (badge) { badge.className = 'relay-status-badge relay-status-dismissed'; badge.textContent = 'Dismissed'; }
                var actions = card.querySelector('.relay-card-actions');
                if (actions) actions.remove();
            }
        }
    })
    .catch(function(e) { console.error(e); });
}


// STAFF MANAGEMENT (admin/users.html)

function toggleRegister() {
    var body  = document.getElementById('registerBody');
    var label = document.getElementById('toggleLabel');
    if (!body) return;
    var wasHidden = body.classList.toggle('hidden');
    if (label) label.textContent = wasHidden ? 'Expand' : 'Collapse';
}

function submitCreate(event) {
    event.preventDefault();
    var form    = document.getElementById('createForm');
    var alertEl = document.getElementById('createAlert');
    var btn     = document.getElementById('registerBtn');

    if (btn) { btn.disabled = true; btn.textContent = 'Creating...'; }

    fetch('/admin/staff/create', {
        method: 'POST', body: new FormData(form),
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (btn) { btn.disabled = false; btn.textContent = 'Register Staff Member'; }
        if (data.success) {
            if (alertEl) { alertEl.textContent = 'Staff member created successfully!'; alertEl.className = 'su-alert success'; alertEl.classList.remove('hidden'); }
            setTimeout(function() { location.reload(); }, 1000);
        } else {
            if (alertEl) { alertEl.textContent = data.error || 'Failed.'; alertEl.className = 'su-alert error'; alertEl.classList.remove('hidden'); }
        }
    })
    .catch(function(e) {
        console.error(e);
        if (btn) { btn.disabled = false; btn.textContent = 'Register Staff Member'; }
    });
}

function openEdit(user) {
    var fields = ['username', 'full_name', 'email', 'id_number', 'nationality', 'area_of_profession', 'staff_id'];
    fields.forEach(function(key) {
        var el = document.getElementById('e_' + key);
        if (el) el.value = user[key] || '';
    });
    var modal = document.getElementById('editModal');
    if (modal) modal.classList.remove('hidden');
}

function closeEdit() {
    var modal = document.getElementById('editModal');
    if (modal) modal.classList.add('hidden');
}

function submitEdit(event) {
    event.preventDefault();
    var form    = document.getElementById('editForm');
    var alertEl = document.getElementById('editAlert');
    var btn     = document.getElementById('editSaveBtn');

    if (btn) { btn.disabled = true; btn.textContent = 'Saving...'; }

    fetch('/admin/staff/update', {
        method: 'POST', body: new FormData(form),
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (btn) { btn.disabled = false; btn.textContent = 'Save Changes'; }
        if (data.success) { closeEdit(); location.reload(); }
        else {
            if (alertEl) { alertEl.textContent = data.error || 'Failed.'; alertEl.className = 'su-alert error'; alertEl.classList.remove('hidden'); }
        }
    })
    .catch(function(e) {
        console.error(e);
        if (btn) { btn.disabled = false; btn.textContent = 'Save Changes'; }
    });
}

function openDelete(username, displayName) {
    var usernameInput = document.getElementById('deleteTargetUsername');
    if (usernameInput) usernameInput.value = username;
    var nameEl = document.getElementById('deleteTargetName');
    if (nameEl) nameEl.textContent = displayName;
    var modal = document.getElementById('deleteModal');
    if (modal) modal.classList.remove('hidden');
}

function closeDelete() {
    var modal = document.getElementById('deleteModal');
    if (modal) modal.classList.add('hidden');
}

function submitDelete() {
    var usernameInput = document.getElementById('deleteTargetUsername');
    var username      = usernameInput ? usernameInput.value : '';
    var alertEl       = document.getElementById('deleteAlert');
    var btn           = document.getElementById('deleteConfirmBtn');

    if (btn) { btn.disabled = true; btn.textContent = 'Removing...'; }

    fetch('/api/admin/staff/' + encodeURIComponent(username), {
        method: 'DELETE',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            closeDelete();
            var row = document.getElementById('row-' + username);
            if (row) row.remove();
            // Update the staff count label.
            var table = document.getElementById('usersTable');
            var label = document.getElementById('countLabel');
            if (table && label) {
                label.textContent = table.querySelectorAll('tbody tr.su-row:not([style*="none"])').length + ' staff';
            }
        } else {
            if (alertEl) { alertEl.textContent = data.error || 'Failed.'; alertEl.className = 'su-alert error'; alertEl.classList.remove('hidden'); }
            if (btn) { btn.disabled = false; btn.textContent = 'Yes, Remove'; }
        }
    })
    .catch(function(e) {
        console.error(e);
        if (btn) { btn.disabled = false; btn.textContent = 'Yes, Remove'; }
    });
}

function filterUsers() {
    var roleFilter  = document.getElementById('roleFilter');
    var searchInput = document.getElementById('searchInput');
    var table       = document.getElementById('usersTable');
    if (!table) return;

    var role   = roleFilter  ? roleFilter.value  : 'all';
    var search = searchInput ? searchInput.value.toLowerCase() : '';
    var count  = 0;

    table.querySelectorAll('tbody tr.su-row').forEach(function(row) {
        var match = (role === 'all' || row.getAttribute('data-role') === role)
                 && (!search || (row.getAttribute('data-search') || '').includes(search));
        row.style.display = match ? '' : 'none';
        if (match) count++;
    });

    var label = document.getElementById('countLabel');
    if (label) label.textContent = count + ' staff';
}

// FORWARDED RESOURCES

function approveForwardedResource(itemId) {
    if (!confirm('Approve this resource and publish it as awareness content?')) return;
    var formData = new FormData();
    fetch('/api/admin/partner-content/' + itemId + '/approve', {
        method: 'POST',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var card = document.getElementById('fwd-res-' + itemId);
            if (card) card.remove();
        } else {
            alert('Error approving resource: ' + (data.error || 'Unknown error'));
        }
    })
    .catch(function(e) { console.error(e); alert('Network error.'); });
}

function rejectForwardedResource(itemId) {
    if (!confirm('Reject and remove this forwarded resource?')) return;
    fetch('/api/admin/partner-content/' + itemId, {
        method: 'DELETE',
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            var card = document.getElementById('fwd-res-' + itemId);
            if (card) card.remove();
        } else {
            alert('Error rejecting resource: ' + (data.error || 'Unknown error'));
        }
    })
    .catch(function(e) { console.error(e); alert('Network error.'); });
}


// ORGANIZATIONS PAGE

function filterOrgs() {
    var searchInput = document.getElementById('searchInput');
    var grid        = document.getElementById('orgsGrid');
    if (!grid) return;

    var search = searchInput ? searchInput.value.toLowerCase() : '';
    var count  = 0;

    grid.querySelectorAll('.org-card').forEach(function(card) {
        var match = !search || (card.getAttribute('data-search') || '').includes(search);
        card.style.display = match ? '' : 'none';
        if (match) count++;
    });

    var label = document.getElementById('countLabel');
    if (label) label.textContent = count + ' organizations';
}

function updateOrgCount() {
    var grid  = document.getElementById('orgsGrid');
    var label = document.getElementById('countLabel');
    if (!grid || !label) return;
    label.textContent = grid.querySelectorAll('.org-card').length + ' organizations';
}

function showActionMsg(message, type) {
    var msgDiv = document.getElementById('actionMsg');
    if (!msgDiv) return;
    msgDiv.textContent = message;
    msgDiv.className = type;
    msgDiv.classList.remove('hidden');
    setTimeout(function() { msgDiv.classList.add('hidden'); }, 5000);
}


// EDIT USER / EDIT ORG PAGES
// The delete action is shared between edit_user.html and edit_organization.html.
// The page type is detected from which root element is present.

function confirmDelete() {
    if (document.getElementById('editUserRoot')) {
        var userData = window._editUserData;
        if (!userData) return;
        if (!confirm('Remove "' + userData.displayName + '"? This cannot be undone.')) return;

        var formData = new FormData();
        formData.append('username', userData.username);

        fetch(userData.deleteUrl, {
            method: 'POST', body: formData,
        })
        .then(function(r) { return r.json(); })
        .then(function(data) {
            if (data.success) window.location.href = userData.usersUrl;
            else alert('Error: ' + (data.error || 'Failed to remove user'));
        })
        .catch(function(e) { console.error(e); alert('Network error'); });

    } else if (document.getElementById('editOrgRoot')) {
        var orgData = window._editOrgData;
        if (!orgData) return;
        if (!confirm('Remove this organization? This cannot be undone.')) return;

        var formData = new FormData();
        formData.append('username', orgData.username);

        fetch(orgData.deleteUrl, {
            method: 'POST', body: formData,
        })
        .then(function(r) { return r.json(); })
        .then(function(data) {
            if (data.success) window.location.href = '/admin/organizations';
            else alert('Error: ' + (data.error || 'Failed to remove organization'));
        })
        .catch(function(e) { console.error(e); alert('Network error'); });
    }
}
