// officer.js — Case Officer Dashboard

document.addEventListener('DOMContentLoaded', function() {
    // staff-inbox.js handles unread count polling on this page
});

// Quick status update from the inline select on the cases table row.
function quickUpdateStatus(caseId, newStatus) {
    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('status', newStatus);

    fetch('/officer/case/update-status', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (!data.success) {
            alert('Could not update status: ' + (data.error || 'Unknown error'));
            // Reload so the select reverts to the real current value.
            location.reload();
        }
    })
    .catch(function(e) {
        console.error(e);
        alert('Network error. Status may not have been saved.');
        location.reload();
    });
}


// Filter the cases table by status or search text.
function filterCases() {
    var statusFilter = document.getElementById('statusFilter');
    var searchInput  = document.getElementById('searchInput');
    var table        = document.getElementById('casesTable');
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

// Filter by a quick-filter button (org, counsellor, active, resolved).
function filterOfficerCases(filterType, button) {
    var table = document.getElementById('casesTable');
    if (!table) return;

    document.querySelectorAll('.case-filter-btn').forEach(function(btn) {
        btn.classList.toggle('active', btn === button);
    });

    table.querySelectorAll('tbody tr').forEach(function(row) {
        var status = row.getAttribute('data-status');
        var show = false;
        if      (filterType === 'org')        show = row.getAttribute('data-has-org') === 'true';
        else if (filterType === 'counsellor') show = row.getAttribute('data-has-counsellor') === 'true';
        else if (filterType === 'solving')    show = status !== 'resolved' && status !== 'closed';
        else if (filterType === 'solved')     show = status === 'resolved' || status === 'closed';
        row.style.display = show ? '' : 'none';
    });
}

// Open the case detail modal and load the case fragment.
function openCaseDetail(caseId) {
    var modal   = document.getElementById('caseModal');
    var content = document.getElementById('caseDetailContent');
    if (content) content.innerHTML = '<div class="loading">Loading case details...</div>';
    if (modal) modal.classList.remove('hidden');

    fetch('/api/cases/' + caseId + '/fragment?role=case_officer')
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

// Helpers used in case fragment actions below.
// All fetch with a FormData body to stay consistent.

function offSendSurvivorMsg(caseId) {
    var textarea = document.getElementById('offMsg_' + caseId);
    var feedback = document.getElementById('offMsgFb_' + caseId);
    var message  = textarea ? textarea.value.trim() : '';

    if (!message) { showFeedback(feedback, 'Please enter a message.', 'error'); return; }

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('message', message);
    formData.append('internal', 'false');

    fetch('/case/send-message', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            textarea.value = '';
            showFeedback(feedback, 'Message sent to survivor.', 'success');
            refreshMessages(caseId);
        } else {
            showFeedback(feedback, data.error || 'Failed.', 'error');
        }
    })
    .catch(function() { showFeedback(feedback, 'Network error.', 'error'); });
}

// Post a note from the officer, and prepend it to the notes list immediately.
function offSaveNote(caseId, noteType, textareaId, feedbackId, listId) {
    var textarea = document.getElementById(textareaId);
    var feedback = document.getElementById(feedbackId);
    var listEl   = document.getElementById(listId);
    var content  = textarea ? textarea.value.trim() : '';

    if (!content) { showFeedback(feedback, 'Please write a note.', 'error'); return; }

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('content', content);

    fetch('/officer/case/add-note', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            if (listEl) {
                var noteEl = document.createElement('div');
                noteEl.className = 'card-purple';
                noteEl.innerHTML = '<small class="text-light-gray">Just now</small>'
                                 + '<p class="text-sm">' + escapeHtml(content) + '</p>';
                listEl.insertBefore(noteEl, listEl.firstChild);
            }
            textarea.value = '';
            showFeedback(feedback, (noteType === 'shared' ? 'Shared' : 'Private') + ' note saved.', 'success');
        } else {
            showFeedback(feedback, data.error || 'Failed.', 'error');
        }
    })
    .catch(function() { showFeedback(feedback, 'Network error.', 'error'); });
}

// Convenience wrappers so the HTML only needs to pass the case ID.
function offSaveSharedNote(caseId) {
    offSaveNote(caseId, 'shared',
        'offSharedNote_' + caseId, 'offSharedNoteFb_' + caseId, 'offSharedNotesList_' + caseId);
}

function offSavePrivateNote(caseId) {
    offSaveNote(caseId, 'private',
        'offPrivNote_' + caseId, 'offPrivNoteFb_' + caseId, 'offPrivNotesList_' + caseId);
}

// Update the file label when the user picks a file.
function offUpdateFileLabel(caseId, input) {
    var label = document.getElementById('offFileLabelText_' + caseId);
    if (label && input.files && input.files[0]) {
        label.textContent = input.files[0].name;
    }
}

// Upload an evidence file for a case.
function offUploadFile(caseId) {
    var fileInput = document.getElementById('offFile_' + caseId);
    var noteInput = document.getElementById('offFileNote_' + caseId);
    var feedback  = document.getElementById('offFileFb_' + caseId);

    if (!fileInput || !fileInput.files || !fileInput.files[0]) {
        showFeedback(feedback, 'Please select a file first.', 'error');
        return;
    }

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('file', fileInput.files[0]);
    formData.append('note', noteInput ? noteInput.value.trim() : '');

    fetch('/officer/case/upload-file', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            fileInput.value = '';
            if (noteInput) noteInput.value = '';
            var label = document.getElementById('offFileLabelText_' + caseId);
            if (label) label.textContent = 'Click to attach a file';
            showFeedback(feedback, 'File uploaded.', 'success');
        } else {
            showFeedback(feedback, data.error || 'Upload failed.', 'error');
        }
    })
    .catch(function() { showFeedback(feedback, 'Network error.', 'error'); });
}

// Submit a closure request for a case.
function offRequestClosure(caseId) {
    var textarea = document.getElementById('offClosureNote_' + caseId);
    var feedback = document.getElementById('offClosureFb_' + caseId);
    var note     = textarea ? textarea.value.trim() : '';

    if (!note) { showFeedback(feedback, 'Please provide a resolution summary.', 'error'); return; }

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('note', note);

    fetch('/officer/case/request-closure', {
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

// Submit a case to a partner organisation for approval.
function officerSubmitToPartner() {
    var caseSelect    = document.getElementById('officerPartnerCaseId');
    var partnerSelect = document.getElementById('officerPartnerUsername');
    var noteInput     = document.getElementById('officerPartnerNote');
    var fileInput     = document.getElementById('officerPartnerFile');
    var feedback      = document.getElementById('officerPartnerFeedback');
    var btn           = document.getElementById('officerPartnerSubmitBtn');

    var caseId  = caseSelect    ? caseSelect.value.trim()    : '';
    var partner = partnerSelect ? partnerSelect.value.trim() : '';

    if (!caseId || !partner) {
        showFeedback(feedback, 'Please select both a case and a partner.', 'error');
        return;
    }

    if (btn) btn.disabled = true;

    var formData = new FormData();
    formData.append('case_id', caseId);
    formData.append('partner_username', partner);
    if (noteInput && noteInput.value.trim()) formData.append('note', noteInput.value.trim());
    if (fileInput && fileInput.files && fileInput.files[0]) formData.append('file', fileInput.files[0]);

    fetch('/officer/case/submit-to-partner', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (btn) btn.disabled = false;
        if (data.success) {
            showFeedback(feedback, 'Case submitted to partner for approval.', 'success');
            if (caseSelect)    caseSelect.value    = '';
            if (partnerSelect) partnerSelect.value = '';
            if (noteInput)     noteInput.value     = '';
            if (fileInput)     fileInput.value     = '';
            setTimeout(function() { location.reload(); }, 1500);
        } else {
            showFeedback(feedback, data.error || 'Failed.', 'error');
        }
    })
    .catch(function(e) {
        console.error(e);
        if (btn) btn.disabled = false;
        showFeedback(feedback, 'Network error.', 'error');
    });
}

// Drag-and-drop file relay request to a partner (via admin).

function staffFsDrop(event) {
    event.preventDefault();
    event.stopPropagation();
    var dropArea = document.getElementById('staffFsDropArea');
    if (dropArea) dropArea.classList.remove('drag-over');
    if (event.dataTransfer.files && event.dataTransfer.files[0]) {
        var input = document.getElementById('staffFsFileInput');
        if (input) {
            input.files = event.dataTransfer.files;
            staffFsFileChosen(input);
        }
    }
}

function staffFsFileChosen(input) {
    var preview = document.getElementById('staffFsFilePreview');
    if (input.files && input.files[0] && preview) {
        preview.innerHTML = '<p>Selected: <strong>' + input.files[0].name + '</strong>'
                          + ' (' + formatFileSize(input.files[0].size) + ')</p>';
        preview.classList.remove('hidden');
    }
}

function staffFsSubmit() {
    var orgSelect   = document.getElementById('staffFsOrgSelect');
    var caseIdInput = document.getElementById('staffFsCaseId');
    var fileInput   = document.getElementById('staffFsFileInput');
    var noteInput   = document.getElementById('staffFsNote');
    var feedback    = document.getElementById('staffFsFeedback');

    var org    = orgSelect   ? orgSelect.value             : '';
    var caseId = caseIdInput ? caseIdInput.value.trim()    : '';
    var file   = fileInput   && fileInput.files ? fileInput.files[0] : null;
    var note   = noteInput   ? noteInput.value.trim()      : '';

    if (!org)  { showFeedback(feedback, 'Please select an organization.', 'error'); return; }
    if (!file) { showFeedback(feedback, 'Please select a file.', 'error'); return; }

    // NOTE: The relay system sends a text notification to admin — the actual file
    // must be uploaded to the case via "Upload File" so admin can access it there.
    var message = 'File sharing request: "' + file.name + '"'
                + ' (' + formatFileSize(file.size) + ')';
    if (caseId) message += ' — Case: ' + caseId;
    if (note)   message += '\n\nNote: ' + note;
    message += '\n\n[The file has been uploaded to the case record. Please retrieve it from there before forwarding to the partner.]';

    var formData = new FormData();
    formData.append('partner_username', org);
    formData.append('case_id', caseId);
    formData.append('message', message);

    fetch('/api/messages/relay/request', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) {
            showFeedback(feedback, 'Request submitted to Admin for approval. Upload the file to the case record so Admin can access it.', 'success');
            if (orgSelect)   orgSelect.value   = '';
            if (caseIdInput) caseIdInput.value = '';
            if (fileInput)   fileInput.value   = '';
            if (noteInput)   noteInput.value   = '';
            var preview = document.getElementById('staffFsFilePreview');
            if (preview) { preview.innerHTML = ''; preview.classList.add('hidden'); }
        } else {
            showFeedback(feedback, data.error || 'Failed.', 'error');
        }
    })
    .catch(function(e) {
        console.error(e);
        showFeedback(feedback, 'Network error.', 'error');
    });
}

// Assign counsellor modal — opened from the case row in the officer dashboard.

var selectedCounsellorCase     = '';
var selectedCounsellorUsername = '';

function openAssignCounsellorModal(caseId, currentCounsellor) {
    selectedCounsellorCase     = caseId;
    selectedCounsellorUsername = currentCounsellor || '';

    var label = document.getElementById('officerCounsellorCaseLabel');
    if (label) label.textContent = 'Case: ' + caseId;

    var list = [];
    try { list = JSON.parse(document.getElementById('officerCounsellorData').textContent); } catch(e) {}

    var container = document.getElementById('officerCounsellorList');
    if (container) {
        container.innerHTML = '';
        if (!list.length) {
            container.innerHTML = '<p class="assign-list-empty">No counsellors available.</p>';
        }
        list.forEach(function(c) {
            var div = document.createElement('div');
            div.className = 'assign-option'
                + (c.overloaded ? ' overloaded' : '')
                + (c.username === selectedCounsellorUsername ? ' current' : '');
            div.innerHTML = '<strong>' + escapeHtml(c.name) + '</strong>'
                          + ' <span>(' + escapeHtml(c.staff_id) + ')</span>'
                          + ' <span>&mdash; ' + c.active_cases + ' active cases</span>'
                          + (c.overloaded ? ' <span class="badge-overload">High load</span>' : '');
            div.addEventListener('click', function() {
                container.querySelectorAll('.assign-option').forEach(function(el) { el.classList.remove('selected'); });
                div.classList.add('selected');
                selectedCounsellorUsername = c.username;
                var btn = document.getElementById('officerConfirmCounsellorBtn');
                if (btn) btn.disabled = false;
            });
            container.appendChild(div);
        });
    }

    var modal = document.getElementById('officerAssignCounsellorModal');
    if (modal) modal.classList.remove('hidden');
    var confirmBtn = document.getElementById('officerConfirmCounsellorBtn');
    if (confirmBtn) confirmBtn.disabled = true;
}

function closeAssignCounsellorModal() {
    var modal = document.getElementById('officerAssignCounsellorModal');
    if (modal) modal.classList.add('hidden');
    selectedCounsellorCase = '';
    selectedCounsellorUsername = '';
}

function confirmAssignCounsellor() {
    if (!selectedCounsellorCase || !selectedCounsellorUsername) return;

    var formData = new FormData();
    formData.append('case_id', selectedCounsellorCase);
    formData.append('counsellor_username', selectedCounsellorUsername);

    fetch('/officer/case/assign-counsellor', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) { closeAssignCounsellorModal(); location.reload(); }
        else alert('Error: ' + (data.error || 'Failed'));
    })
    .catch(function(e) { console.error(e); alert('Network error.'); });
}

// Refer partner modal — opened from the case row.

var selectedPartnerCase     = '';
var selectedPartnerUsername = '';

function openReferPartnerModal(caseId) {
    selectedPartnerCase     = caseId;
    selectedPartnerUsername = '';

    var label = document.getElementById('officerPartnerCaseLabel');
    if (label) label.textContent = 'Case: ' + caseId;

    var list = [];
    try { list = JSON.parse(document.getElementById('officerPartnerData').textContent); } catch(e) {}

    var container = document.getElementById('officerPartnerList');
    if (container) {
        container.innerHTML = '';
        if (!list.length) {
            container.innerHTML = '<p class="assign-list-empty">No partner organisations available.</p>';
        }
        list.forEach(function(p) {
            var div = document.createElement('div');
            div.className = 'assign-option';
            div.innerHTML = '<strong>' + escapeHtml(p.name) + '</strong>'
                          + ' <span>@' + escapeHtml(p.username) + '</span>';
            div.addEventListener('click', function() {
                container.querySelectorAll('.assign-option').forEach(function(el) { el.classList.remove('selected'); });
                div.classList.add('selected');
                selectedPartnerUsername = p.username;
                var btn = document.getElementById('officerConfirmPartnerBtn');
                if (btn) btn.disabled = false;
            });
            container.appendChild(div);
        });
    }

    var modal = document.getElementById('officerReferPartnerModal');
    if (modal) modal.classList.remove('hidden');
    var confirmBtn = document.getElementById('officerConfirmPartnerBtn');
    if (confirmBtn) confirmBtn.disabled = true;
}

function closeReferPartnerModal() {
    var modal = document.getElementById('officerReferPartnerModal');
    if (modal) modal.classList.add('hidden');
    selectedPartnerCase = '';
    selectedPartnerUsername = '';
}

function confirmReferPartner() {
    if (!selectedPartnerCase || !selectedPartnerUsername) return;

    var serviceTypeEl = document.getElementById('officerServiceType');
    var serviceType   = serviceTypeEl ? serviceTypeEl.value : 'general';

    var formData = new FormData();
    formData.append('case_id', selectedPartnerCase);
    formData.append('partner_username', selectedPartnerUsername);
    formData.append('service_type', serviceType);

    fetch('/officer/case/refer-partner', {
        method: 'POST', body: formData,
    })
    .then(function(r) { return r.json(); })
    .then(function(data) {
        if (data.success) { closeReferPartnerModal(); location.reload(); }
        else alert('Error: ' + (data.error || 'Failed'));
    })
    .catch(function(e) { console.error(e); alert('Network error.'); });
}
