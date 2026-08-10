// core.js — loaded on every page
// Shared helpers used by all other scripts.

// Safely escape user text before inserting it into HTML.
function escapeHtml(text) {
    var div = document.createElement('div');
    div.textContent = text || '';
    return div.innerHTML;
}
window.escapeHtml = escapeHtml;

// Show a success or error message inside a feedback element.
function showFeedback(el, msg, type) {
    if (!el) return;
    el.textContent = msg;
    el.className = 'form-feedback ' + type;
    el.classList.remove('hidden');
}
window.showFeedback = showFeedback;

// Insert HTML into a container and re-run any <script> tags inside it.
// Needed because innerHTML does not execute scripts by default.
function injectHtml(container, html) {
    container.innerHTML = html;
    container.querySelectorAll('script').forEach(function(old) {
        var fresh = document.createElement('script');
        if (old.src) {
            fresh.src = old.src;
        } else {
            fresh.textContent = old.textContent;
        }
        old.parentNode.replaceChild(fresh, old);
    });
}
window.injectHtml = injectHtml;

// Refresh just the messages section inside a case fragment.
function refreshMessages(caseId) {
    var div = document.getElementById('fragmentMessages');
    if (!div) return;

    fetch('/api/cases/' + caseId + '/fragment')
    .then(function(r) { return r.text(); })
    .then(function(html) {
        var tmp = document.createElement('div');
        tmp.innerHTML = html;
        var updated = tmp.querySelector('#fragmentMessages');
        if (updated) {
            div.innerHTML = updated.innerHTML;
            div.scrollTop = div.scrollHeight;
        }
    })
    .catch(function(e) { console.error(e); });
}
window.refreshMessages = refreshMessages;

// Convert a byte count into a human-readable string (e.g. "1.5 MB").
function formatFileSize(bytes) {
    if (!bytes) return '0 Bytes';
    var sizes = ['Bytes', 'KB', 'MB', 'GB'];
    var i = Math.floor(Math.log(bytes) / Math.log(1024));
    return parseFloat((bytes / Math.pow(1024, i)).toFixed(2)) + ' ' + sizes[i];
}
window.formatFileSize = formatFileSize;

// Activate a tab panel and its first sub-tab.
// Works on any tab nav + sibling panels structure.
function switchTabScoped(nav, container, targetPanel) {
    // Deactivate all top-level tab buttons and panels.
    nav.querySelectorAll('.tab-btn').forEach(function(btn) {
        btn.classList.toggle('active', btn.getAttribute('data-target') === targetPanel);
    });
    Array.from(container.children).forEach(function(child) {
        if (child.classList.contains('panel')) {
            child.classList.toggle('active', child.getAttribute('data-panel') === targetPanel);
        }
    });

    // If the newly shown panel has sub-tabs, activate the first one.
    var panel = container.querySelector('[data-panel="' + targetPanel + '"]');
    if (!panel) return;
    var firstSubNav = panel.querySelector('.tab-nav');
    if (!firstSubNav) return;
    var firstBtn = firstSubNav.querySelector('.tab-btn');
    if (!firstBtn) return;
    var firstTarget = firstBtn.getAttribute('data-target');
    firstSubNav.querySelectorAll('.tab-btn').forEach(function(btn) {
        btn.classList.toggle('active', btn === firstBtn);
    });
    Array.from(panel.children).forEach(function(child) {
        if (child.classList.contains('panel')) {
            child.classList.toggle('active', child.getAttribute('data-panel') === firstTarget);
        }
    });
}
window.switchTabScoped = switchTabScoped;

// Password show/hide toggle — used on login, followup, profile, and admin pages.
function togglePw(fieldId, btn) {
    var field = document.getElementById(fieldId);
    if (!field) return;
    field.type = field.type === 'password' ? 'text' : 'password';
    btn.textContent = field.type === 'password' ? 'Show' : 'Hide';
}
window.togglePw = togglePw;
// Alias used on admin pages — identical behaviour to togglePw.
function toggleFieldPassword(fieldId, btn) { togglePw(fieldId, btn); }
window.toggleFieldPassword = toggleFieldPassword;


// Disable a .submit-once button while its form is submitting, auto-restore after 8s.
function handleSubmitOnceClick(event) {
    var btn = event.target.closest('.submit-once');
    if (!btn || btn.disabled) return;
    var original = btn.textContent;
    btn.disabled = true;
    btn.textContent = 'Submitting…';
    setTimeout(function() {
        btn.disabled = false;
        btn.textContent = original;
    }, 8000);
}
document.addEventListener('click', handleSubmitOnceClick);


// Page-ready setup
document.addEventListener('DOMContentLoaded', function() {

    // Mobile nav toggle
    var navToggle = document.getElementById('navToggle');
    var navLinks  = document.getElementById('navLinks');
    if (navToggle && navLinks) {
        navToggle.addEventListener('click', function() {
            navLinks.classList.toggle('open');
        });
    }

    // Auto-hide flash messages after 5 seconds
    document.querySelectorAll('.alert').forEach(function(alert) {
        setTimeout(function() {
            alert.style.transition = 'opacity 0.3s';
            alert.style.opacity = '0';
            setTimeout(function() { alert.style.display = 'none'; }, 300);
        }, 5000);
    });

    // Show/Hide password toggle.
    // Works for buttons with data-pw-toggle="fieldId" (preferred)
    // or .pw-toggle buttons inside .pw-row / .su-pw-wrap wrappers (fallback).
    document.querySelectorAll('[data-pw-toggle], .pw-toggle, .su-pw-toggle').forEach(function(btn) {
        btn.addEventListener('click', function() {
            var fieldId = this.getAttribute('data-pw-toggle');
            var input;
            if (fieldId) {
                input = document.getElementById(fieldId);
            } else {
                var wrapper = this.closest('.pw-row, .su-pw-wrap');
                input = wrapper
                    ? wrapper.querySelector('input[type="password"], input[type="text"]')
                    : null;
            }
            if (!input) return;
            input.type = input.type === 'password' ? 'text' : 'password';
            this.textContent = input.type === 'password' ? 'Show' : 'Hide';
        });
    });

    // Nav user dropdown — open/close and keyboard support
    var userBtn  = document.getElementById('navUserBtn');
    var userMenu = document.getElementById('navUserMenu');
    if (userBtn && userMenu) {
        userBtn.addEventListener('click', function(e) {
            e.stopPropagation();
            var open = userMenu.classList.contains('hidden');
            userMenu.classList.toggle('hidden', !open);
            userBtn.setAttribute('aria-expanded', String(open));
        });
        document.addEventListener('click', function(e) {
            if (!userMenu.classList.contains('hidden') &&
                !userMenu.contains(e.target) && !userBtn.contains(e.target)) {
                userMenu.classList.add('hidden');
                userBtn.setAttribute('aria-expanded', 'false');
            }
        });
        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape' && !userMenu.classList.contains('hidden')) {
                userMenu.classList.add('hidden');
                userBtn.setAttribute('aria-expanded', 'false');
                userBtn.focus();
            }
        });
    }

    // Tab navigation — delegate clicks on all .tab-nav elements
    document.querySelectorAll('.tab-nav').forEach(function(nav) {
        nav.querySelectorAll('.tab-btn').forEach(function(btn) {
            btn.addEventListener('click', function() {
                var target = this.getAttribute('data-target');
                if (target) switchTabScoped(nav, nav.parentElement, target);
            });
        });
    });

    // Close a modal by clicking its backdrop
    document.addEventListener('click', function(e) {
        document.querySelectorAll('.modal:not(.hidden)').forEach(function(modal) {
            if (e.target === modal) modal.classList.add('hidden');
        });
    });

    // Generic page refresh button
    var refreshBtn = document.querySelector('[data-action="refresh"]');
    if (refreshBtn) {
        refreshBtn.addEventListener('click', function() { location.reload(); });
    }
});
