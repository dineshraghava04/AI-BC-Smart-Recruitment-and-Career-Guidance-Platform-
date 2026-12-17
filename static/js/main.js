/**
NEXUS - AI & Blockchain Recruitment Platform
 * Mobile menu, animations, form validation, interactions
 */

(function () {
    'use strict';

    // Mobile Menu Toggle
    const mobileMenuBtn = document.getElementById('mobileMenuBtn');
    const navLinks = document.getElementById('navLinks');

    if (mobileMenuBtn && navLinks) {
        mobileMenuBtn.addEventListener('click', function () {
            navLinks.classList.toggle('active');
            mobileMenuBtn.innerHTML = navLinks.classList.contains('active')
                ? '<i class="fas fa-times"></i>'
                : '<i class="fas fa-bars"></i>';
        });

        // Close mobile menu when clicking a link
        document.querySelectorAll('.nav-link').forEach(function (link) {
            link.addEventListener('click', function () {
                navLinks.classList.remove('active');
                mobileMenuBtn.innerHTML = '<i class="fas fa-bars"></i>';
            });
        });
    }

    // Blockchain Visualization
    function createConnection(x1, y1, x2, y2, container) {
        const length = Math.sqrt(Math.pow(x2 - x1, 2) + Math.pow(y2 - y1, 2));
        const angle = Math.atan2(y2 - y1, x2 - x1) * (180 / Math.PI);

        const connector = document.createElement('div');
        connector.className = 'block-connector';
        connector.style.width = length + 'px';
        connector.style.left = x1 + 'px';
        connector.style.top = y1 + 'px';
        connector.style.transform = 'rotate(' + angle + 'deg)';
        connector.style.background = 'linear-gradient(90deg, #00d4aa, #2563eb, #00d4aa)';
        connector.style.backgroundSize = '200% 100%';
        connector.style.animation = 'flow 3s linear infinite';

        container.appendChild(connector);
    }

    function createBlockchainVisual(container) {
        const nodes = 7;
        const centerX = container.clientWidth / 2;
        const centerY = container.clientHeight / 2;
        const radius = Math.min(centerX, centerY) * 0.8;

        for (let i = 0; i < nodes; i++) {
            const angle = (i / nodes) * 2 * Math.PI;
            const x = centerX + radius * Math.cos(angle);
            const y = centerY + radius * Math.sin(angle);

            const node = document.createElement('div');
            node.className = 'block-node';
            node.style.left = x + 'px';
            node.style.top = y + 'px';
            node.style.animation = 'pulse 2s infinite ' + (i * 0.3) + 's';
            container.appendChild(node);

            if (i < nodes - 1) {
                const nextAngle = ((i + 1) / nodes) * 2 * Math.PI;
                const nextX = centerX + radius * Math.cos(nextAngle);
                const nextY = centerY + radius * Math.sin(nextAngle);
                createConnection(x, y, nextX, nextY, container);
            }

            if (i === nodes - 1) {
                const firstAngle = 0;
                const firstX = centerX + radius * Math.cos(firstAngle);
                const firstY = centerY + radius * Math.sin(firstAngle);
                createConnection(x, y, firstX, firstY, container);
            }
        }
    }

    // Admin CheckUser: tab switcher (exposed for onclick in template)
    function showTab(tabName, btn) {
        document.querySelectorAll('.tab-content').forEach(function (tab) {
            tab.classList.remove('active');
        });
        document.querySelectorAll('.tab-btn').forEach(function (b) {
            b.classList.remove('active');
        });
        const tabEl = document.getElementById(tabName + '-tab');
        if (tabEl) tabEl.classList.add('active');
        if (btn) btn.classList.add('active');
    }
    window.showTab = showTab;

    // Admin CheckUser: verify modal + table filters (only when present)
    function initCheckUserPage() {
        const modal = document.getElementById('verifyModal');
        const modalName = document.getElementById('verifyModalName');
        const modalUsername = document.getElementById('verifyModalUsername');
        const modalPassword = document.getElementById('verifyModalPassword');
        const modalMsg = document.getElementById('verifyModalMsg');
        const modalButtons = document.getElementById('verifyModalButtons');
        const acceptBtn = document.getElementById('verifyAcceptBtn');
        const declineBtn = document.getElementById('verifyDeclineBtn');
        const closeBtn = document.getElementById('verifyCloseBtn');
        let currentActionCell = null;

        function openModal(btn) {
            const username = btn.getAttribute('data-username');
            const password = btn.getAttribute('data-password');
            const name = btn.getAttribute('data-name') || username;
            modalUsername.value = username;
            modalPassword.value = password;
            modalName.textContent = 'User: ' + name;
            modalMsg.className = 'modal-msg';
            modalMsg.textContent = '';
            modalMsg.style.display = 'none';
            modalButtons.style.display = 'flex';
            currentActionCell = btn.closest('td');
            modal.classList.add('active');
        }

        function closeModal() {
            modal.classList.remove('active');
            currentActionCell = null;
        }

        function submitStatus(status) {
            const form = new FormData();
            form.append('username', modalUsername.value);
            form.append('password', modalPassword.value);
            form.append('t1', status);
            form.append('ajax', '1');
            modalButtons.style.display = 'none';
            modalMsg.style.display = 'block';
            modalMsg.textContent = 'Submitting...';
            fetch('/SubmitStatus', { method: 'POST', body: form })
                .then(function (r) { return r.json(); })
                .then(function (data) {
                    modalMsg.className = 'modal-msg ' + (data.success ? 'success' : 'error');
                    modalMsg.textContent = data.message || (data.success ? 'Done.' : 'Failed.');
                    if (data.success && currentActionCell) {
                        const row = currentActionCell.closest('tr');
                        const statusBadge = row ? row.querySelector('.status-badge') : null;
                        const actionDiv = currentActionCell.querySelector('.verify-actions');
                        if (statusBadge) {
                            statusBadge.textContent = data.status === 'accepted' ? 'Verified' : 'Declined';
                            statusBadge.className = 'status-badge ' + (data.status === 'accepted' ? 'submitted' : 'rejected');
                        }
                        if (actionDiv) {
                            actionDiv.innerHTML = '<span class="status-badge ' + (data.status === 'accepted' ? 'submitted' : 'rejected') + '">' + (data.status === 'accepted' ? 'Verified' : 'Declined') + '</span>';
                        }
                    }
                    setTimeout(closeModal, 2000);
                })
                .catch(function () {
                    modalMsg.className = 'modal-msg error';
                    modalMsg.textContent = 'Request failed.';
                    modalButtons.style.display = 'flex';
                });
        }

        if (acceptBtn) acceptBtn.addEventListener('click', function () { submitStatus('accepted'); });
        if (declineBtn) declineBtn.addEventListener('click', function () { submitStatus('declined'); });
        if (closeBtn) closeBtn.addEventListener('click', closeModal);
        if (modal) modal.addEventListener('click', function (e) {
            if (e.target === modal) closeModal();
        });
        document.querySelectorAll('.verify-btn').forEach(function (btn) {
            btn.addEventListener('click', function () { openModal(this); });
        });

        // Table filters: search + status
        function applyFilters(container) {
            const tableId = container.getAttribute('data-table-id');
            const table = tableId ? document.getElementById(tableId) : null;
            if (!table) return;
            const searchInput = container.querySelector('.filter-search');
            const statusSelect = container.querySelector('.filter-status');
            const searchTerm = (searchInput && searchInput.value) ? searchInput.value.trim().toLowerCase() : '';
            const statusTerm = (statusSelect && statusSelect.value) ? statusSelect.value.trim().toLowerCase() : '';
            const tbody = table.querySelector('tbody');
            if (!tbody) return;
            const dataRows = tbody.querySelectorAll('tr.data-row');
            const staticNoData = tbody.querySelector('tr.no-data-row-static');
            let visibleCount = 0;
            dataRows.forEach(function (tr) {
                const search = (tr.getAttribute('data-search') || '').toLowerCase();
                const status = (tr.getAttribute('data-status') || '').toLowerCase();
                const matchSearch = !searchTerm || search.indexOf(searchTerm) !== -1;
                const matchStatus = !statusTerm || status === statusTerm;
                const show = matchSearch && matchStatus;
                tr.style.display = show ? '' : 'none';
                if (show) visibleCount++;
            });
            if (staticNoData) staticNoData.style.display = (dataRows.length === 0) ? '' : 'none';
            let noResultsRow = tbody.querySelector('tr.filter-no-results');
            if (dataRows.length > 0) {
                if (visibleCount === 0) {
                    if (!noResultsRow) {
                        noResultsRow = document.createElement('tr');
                        noResultsRow.className = 'no-data-row filter-no-results';
                        const colCount = (tableId === 'recruiters-table') ? 7 : 8;
                        noResultsRow.innerHTML = '<td colspan="' + colCount + '" class="no-data"><i class="fa-solid fa-search"></i><p>No rows match the filter.</p></td>';
                        tbody.appendChild(noResultsRow);
                    }
                    noResultsRow.style.display = '';
                } else if (noResultsRow) noResultsRow.style.display = 'none';
            }
        }
        document.querySelectorAll('.table-filters').forEach(function (container) {
            const btn = container.querySelector('.filter-apply-btn');
            const searchInput = container.querySelector('.filter-search');
            const statusSelect = container.querySelector('.filter-status');
            if (btn) btn.addEventListener('click', function () { applyFilters(container); });
            if (searchInput) searchInput.addEventListener('input', function () { applyFilters(container); });
            if (searchInput) searchInput.addEventListener('keydown', function (e) { if (e.key === 'Enter') applyFilters(container); });
            if (statusSelect) statusSelect.addEventListener('change', function () { applyFilters(container); });
        });
    }

    // Initialize on DOM ready
    function init() {
        const visualContainer = document.getElementById('blockchainVisual');
        if (visualContainer) {
            createBlockchainVisual(visualContainer);
        }

        if (document.getElementById('verifyModal') || document.querySelector('.table-filters')) {
            initCheckUserPage();
        }

        // Scroll animation for feature cards
        const observerOptions = {
            threshold: 0.1,
            rootMargin: '0px 0px -50px 0px'
        };

        const observer = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (entry.isIntersecting) {
                    entry.target.style.opacity = '1';
                    entry.target.style.transform = 'translateY(0)';
                }
            });
        }, observerOptions);

        document.querySelectorAll('.feature-card').forEach(function (card) {
            card.style.opacity = '0';
            card.style.transform = 'translateY(20px)';
            card.style.transition = 'opacity 0.6s ease, transform 0.6s ease';
            observer.observe(card);
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
