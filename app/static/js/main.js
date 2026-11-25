document.addEventListener('DOMContentLoaded', function() {
    // 1. Auto-dismiss flash alerts after 5 seconds
    const alerts = document.querySelectorAll('.alert:not(.alert-permanent)');
    alerts.forEach(function(alert) {
        setTimeout(function() {
            if (alert && alert.parentNode) {
                var bsAlert = bootstrap.Alert.getOrCreateInstance(alert);
                bsAlert.close();
            }
        }, 5000);
    });

    // 2. Sidebar toggle for mobile
    const sidebar = document.getElementById('sidebar');
    const sidebarToggle = document.getElementById('sidebarToggle');
    const sidebarClose = document.getElementById('sidebarClose');
    const sidebarOverlay = document.getElementById('sidebarOverlay');

    function openSidebar() {
        if (sidebar) sidebar.classList.add('show');
        if (sidebarOverlay) sidebarOverlay.classList.add('show');
        document.body.style.overflow = 'hidden';
    }

    function closeSidebar() {
        if (sidebar) sidebar.classList.remove('show');
        if (sidebarOverlay) sidebarOverlay.classList.remove('show');
        document.body.style.overflow = '';
    }

    if (sidebarToggle) sidebarToggle.addEventListener('click', openSidebar);
    if (sidebarClose) sidebarClose.addEventListener('click', closeSidebar);
    if (sidebarOverlay) sidebarOverlay.addEventListener('click', closeSidebar);

    // 2b. Landing mobile offcanvas auto-close on anchor click
    const landingOffcanvasEl = document.getElementById('landingMobileNav');
    if (landingOffcanvasEl) {
        landingOffcanvasEl.querySelectorAll('.landing-mobile-link').forEach(function(link) {
            link.addEventListener('click', function() {
                const instance = bootstrap.Offcanvas.getInstance(landingOffcanvasEl);
                if (instance) instance.hide();
            });
        });
    }

    // 3. Confirm dialogs
    document.querySelectorAll('[data-confirm]').forEach(function(el) {
        el.addEventListener('click', function(e) {
            if (!confirm(el.getAttribute('data-confirm'))) {
                e.preventDefault();
            }
        });
    });

    // Also handle forms with onsubmit confirm
    document.querySelectorAll('form[data-confirm]').forEach(function(form) {
        form.addEventListener('submit', function(e) {
            if (!confirm(form.getAttribute('data-confirm'))) {
                e.preventDefault();
            }
        });
    });

    // 4. CSRF token helper
    window.getCSRFToken = function() {
        var meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute('content') : '';
    };

    // 5. Active sidebar link highlighting
    const currentPath = window.location.pathname.replace(/\/+$/, '') || '/';
    const navLinks = Array.from(document.querySelectorAll('.sidebar-nav .nav-link'));
    let exactMatch = null;
    let bestPrefixMatch = null;
    let maxPrefixLength = 0;

    navLinks.forEach(function(link) {
        link.classList.remove('active');
        const href = link.getAttribute('href');
        if (!href) return;

        const rawPath = href.split('?')[0].split('#')[0];
        const cleanHref = rawPath.replace(/\/+$/, '') || '/';

        if (cleanHref === currentPath) {
            exactMatch = link;
        } else if (cleanHref !== '/' && currentPath.startsWith(cleanHref + '/')) {
            if (cleanHref.length > maxPrefixLength) {
                maxPrefixLength = cleanHref.length;
                bestPrefixMatch = link;
            }
        }
    });

    const activeLink = exactMatch || bestPrefixMatch;
    if (activeLink) {
        activeLink.classList.add('active');
    }

    // 6. Tooltip initialization
    var tooltipTriggerList = [].slice.call(document.querySelectorAll('[data-bs-toggle="tooltip"]'));
    tooltipTriggerList.forEach(function(el) {
        new bootstrap.Tooltip(el);
    });

    // 7. Form select styling
    document.querySelectorAll('.form-select').forEach(function(select) {
        if (!select.value) select.classList.add('text-muted');
        select.addEventListener('change', function() {
            this.classList.toggle('text-muted', !this.value);
        });
    });

    // 8. Close sidebar on window resize to desktop
    window.addEventListener('resize', function() {
        if (window.innerWidth >= 992) {
            closeSidebar();
        }
    });

    // 8b. Landing page job modal dynamic populator
    const modalLoker = document.getElementById('modalLowonganDetail');
    if (modalLoker) {
        modalLoker.addEventListener('show.bs.modal', function(event) {
            const button = event.relatedTarget;
            if (!button) return;

            const posisi = button.getAttribute('data-posisi') || '-';
            const perusahaan = button.getAttribute('data-perusahaan') || '-';
            const lokasi = button.getAttribute('data-lokasi') || '-';
            const pendidikan = button.getAttribute('data-pendidikan') || '-';
            const gaji = button.getAttribute('data-gaji') || '-';
            const kebutuhan = button.getAttribute('data-kebutuhan') || '-';
            const deadline = button.getAttribute('data-deadline') || '-';
            const deskripsi = button.getAttribute('data-deskripsi') || 'Tidak ada rincian deskripsi tambahan.';
            const url = button.getAttribute('data-url') || '#';

            const setText = (id, val) => {
                const el = modalLoker.querySelector(id);
                if (el) el.textContent = val;
            };

            setText('#modalLokerPosisi', posisi);
            setText('#modalLokerPerusahaan', perusahaan);
            setText('#modalLokerLokasi', lokasi);
            setText('#modalLokerPendidikan', pendidikan);
            setText('#modalLokerGaji', gaji);
            setText('#modalLokerKebutuhan', kebutuhan);
            setText('#modalLokerDeadline', deadline);

            const elDesk = modalLoker.querySelector('#modalLokerDeskripsi');
            if (elDesk) elDesk.textContent = deskripsi;

            const elBtn = modalLoker.querySelector('#modalLokerBtnLamar');
            if (elBtn) elBtn.setAttribute('href', url);
        });
    }

    // 9. Real-time Notification Polling & Live Toast
    const navNotifBadge = document.getElementById('navNotifBadge');
    const dropdownNotifBadge = document.getElementById('dropdownNotifBadge');
    const toastEl = document.getElementById('liveNotifToast');
    const toastTitle = document.getElementById('liveNotifToastTitle');
    const toastMsg = document.getElementById('liveNotifToastMessage');
    const toastLink = document.getElementById('liveNotifToastLink');

    if (navNotifBadge) {
        let lastKnownLatestId = null;
        let isFirstCheck = true;

        function updateNotifBadges(count) {
            if (count > 0) {
                const text = count > 99 ? '99+' : count;
                if (navNotifBadge) {
                    navNotifBadge.textContent = text;
                    navNotifBadge.classList.remove('d-none');
                }
                if (dropdownNotifBadge) {
                    dropdownNotifBadge.textContent = text;
                    dropdownNotifBadge.classList.remove('d-none');
                }
            } else {
                if (navNotifBadge) navNotifBadge.classList.add('d-none');
                if (dropdownNotifBadge) dropdownNotifBadge.classList.add('d-none');
            }
        }

        function checkNotifications() {
            fetch('/api/notifikasi/status')
                .then(function(res) {
                    if (!res.ok) throw new Error('Not logged in or network error');
                    return res.json();
                })
                .then(function(data) {
                    updateNotifBadges(data.unread_count);

                    if (data.latest) {
                        const newId = data.latest.id;
                        if (!isFirstCheck && lastKnownLatestId !== null && newId > lastKnownLatestId) {
                            // New notification arrived in real time!
                            if (toastEl && toastTitle && toastMsg) {
                                toastTitle.textContent = data.latest.judul;
                                toastMsg.textContent = data.latest.pesan;
                                if (toastLink && data.latest.link) {
                                    toastLink.setAttribute('href', '/notifikasi/baca/' + newId);
                                }
                                const bsToast = bootstrap.Toast.getOrCreateInstance(toastEl, { delay: 6000 });
                                bsToast.show();
                            }
                            // If on /notifikasi page, automatically refresh content so the list updates live!
                            if (window.location.pathname === '/notifikasi') {
                                setTimeout(function() {
                                    window.location.reload();
                                }, 1500);
                            }
                        }
                        lastKnownLatestId = newId;
                    }
                    isFirstCheck = false;
                })
                .catch(function(err) {
                    // Silently ignore network / auth errors during polling
                });
        }

        // Run check initially after 2 seconds, then every 6 seconds
        setTimeout(checkNotifications, 2000);
        setInterval(checkNotifications, 6000);
    }

    // 10. Prevent double submission on submit buttons
    document.querySelectorAll('form').forEach(function(form) {
        form.addEventListener('submit', function() {
            const submitBtn = form.querySelector('button[type="submit"]');
            if (submitBtn && !form.hasAttribute('data-no-disable')) {
                setTimeout(function() {
                    submitBtn.disabled = true;
                }, 50);
            }
        });
    });

    // 11. Auth page enhancements (password toggle, role cards, password strength & match)
    document.querySelectorAll('[data-toggle-password]').forEach(function(btn) {
        btn.addEventListener('click', function() {
            const targetSelector = btn.getAttribute('data-toggle-password');
            const input = targetSelector ? document.querySelector(targetSelector) : null;
            if (!input) return;
            const icon = btn.querySelector('i');
            const isHidden = input.getAttribute('type') === 'password';
            input.setAttribute('type', isHidden ? 'text' : 'password');
            if (icon) {
                icon.classList.toggle('bi-eye', !isHidden);
                icon.classList.toggle('bi-eye-slash', isHidden);
            }
        });
    });

    const roleSelect = document.getElementById('role');
    const roleCards = document.querySelectorAll('.role-option-card');
    if (roleSelect && roleCards.length > 0) {
        function syncRoleCards(val) {
            roleCards.forEach(function(card) {
                card.classList.toggle('selected', card.getAttribute('data-role-value') === val);
            });
        }
        roleCards.forEach(function(card) {
            const pick = function() {
                const val = card.getAttribute('data-role-value');
                roleSelect.value = val;
                roleSelect.classList.remove('text-muted');
                syncRoleCards(val);
            };
            card.addEventListener('click', pick);
            card.addEventListener('keydown', function(e) {
                if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    pick();
                }
            });
        });
        roleSelect.addEventListener('change', function() {
            syncRoleCards(this.value);
        });
        if (roleSelect.value) {
            syncRoleCards(roleSelect.value);
        }
    }

    const regPassword = document.getElementById('password');
    const regConfirm = document.getElementById('confirm_password');
    const pwFill = document.getElementById('pwStrengthFill');
    const pwText = document.getElementById('pwStrengthText');
    const pwMatch = document.getElementById('pwMatchText');

    if (regPassword && pwFill && pwText) {
        function checkMatch() {
            if (!regConfirm || !pwMatch) return;
            const p1 = regPassword.value;
            const p2 = regConfirm.value;
            if (!p2) {
                pwMatch.textContent = '';
                pwMatch.className = 'd-block mt-2';
                return;
            }
            if (p1 === p2) {
                pwMatch.innerHTML = '<i class="bi bi-check-circle-fill me-1"></i>Password cocok';
                pwMatch.className = 'd-block mt-2 text-success fw-medium';
            } else {
                pwMatch.innerHTML = '<i class="bi bi-exclamation-circle-fill me-1"></i>Password belum cocok';
                pwMatch.className = 'd-block mt-2 text-danger fw-medium';
            }
        }

        regPassword.addEventListener('input', function() {
            const val = this.value;
            let score = 0;
            if (val.length >= 6) score++;
            if (val.length >= 9) score++;
            if (/[A-Z]/.test(val) && /[a-z]/.test(val)) score++;
            if (/[0-9]/.test(val) || /[^A-Za-z0-9]/.test(val)) score++;

            if (!val) {
                pwFill.style.width = '0%';
                pwFill.style.backgroundColor = '';
                pwText.textContent = 'Minimal 6 karakter';
                pwText.className = 'text-muted d-block mt-1';
            } else if (val.length < 6 || score <= 1) {
                pwFill.style.width = '30%';
                pwFill.style.backgroundColor = '#dc2626';
                pwText.textContent = 'Kekuatan: Lemah';
                pwText.className = 'text-danger d-block mt-1 fw-medium';
            } else if (score <= 2) {
                pwFill.style.width = '65%';
                pwFill.style.backgroundColor = '#f59e0b';
                pwText.textContent = 'Kekuatan: Cukup';
                pwText.className = 'text-warning d-block mt-1 fw-medium';
            } else {
                pwFill.style.width = '100%';
                pwFill.style.backgroundColor = '#16a34a';
                pwText.textContent = 'Kekuatan: Kuat';
                pwText.className = 'text-success d-block mt-1 fw-medium';
            }
            checkMatch();
        });

        if (regConfirm) {
            regConfirm.addEventListener('input', checkMatch);
        }
    }
});
