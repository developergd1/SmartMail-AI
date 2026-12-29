/* ==========================================================================
   GROWTH INDIA — SHARED FORM VALIDATION & POPUP CONTROLLER
   1. Indian 10-Digit Mobile Validation (^[6-9]\d{9}$ + fake pattern block)
   2. Strict Email Format Validation (format + TLD + disposable domain block)
   3. Shared CF7 Thank-You Modal & Duplicate Select Cleanup
   Supports: Contact Form 7, Elementor Pro Forms (.elementor-form), and HTML forms
   ========================================================================== */
(function () {
    'use strict';

    if (window.__giFormsLoaded) {
        return;
    }
    window.__giFormsLoaded = true;

    var FORM_SCOPE_SELECTOR = [
        '.gi-container2-section',
        '.gi-service-form-wrap',
        '.gi-support-form-wrap',
        '#giSupportForm',
        '#growth-contact-form',
        '.elementor-form'
    ].join(', ');

    var FAKE_MOBILE_NUMBERS = {
        '6666666666': true,
        '7777777777': true,
        '8888888888': true,
        '9999999999': true,
        '6789012345': true,
        '7890123456': true,
        '8901234567': true,
        '9012345678': true,
        '9876543210': true,
        '9876543211': true,
        '9988776655': true,
        '6543210987': true,
        '9000000000': true,
        '8000000000': true,
        '7000000000': true,
        '6000000000': true
    };

    var BLOCKED_EMAIL_DOMAINS = {
        'example.com': true,
        'example.org': true,
        'example.net': true,
        'test.com': true,
        'test.in': true,
        'abc.com': true,
        'xyz.com': true,
        'invalid.com': true,
        'domain.com': true,
        'email.com': true,
        'none.com': true,
        'na.com': true,
        'noemail.com': true,
        'mailinator.com': true,
        'tempmail.com': true,
        'temp-mail.org': true,
        'temp-mail.io': true,
        'guerrillamail.com': true,
        'guerrillamail.org': true,
        'guerrillamail.net': true,
        'sharklasers.com': true,
        'grr.la': true,
        'yopmail.com': true,
        'yopmail.fr': true,
        'yopmail.net': true,
        '10minutemail.com': true,
        '10minutemail.net': true,
        'trashmail.com': true,
        'trashmail.net': true,
        'throwawaymail.com': true,
        'fakeinbox.com': true,
        'getnada.com': true,
        'maildrop.cc': true,
        'dispostable.com': true,
        'mintemail.com': true,
        'mohmal.com': true,
        'tempail.com': true,
        'emailondeck.com': true,
        'burnermail.io': true,
        'mailnesia.com': true,
        'mytemp.email': true,
        'tempr.email': true,
        'discard.email': true
    };

    var STRICT_EMAIL_REGEX = /^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$/;

    function normalizeIndianMobileInput(raw) {
        var digits = String(raw || '').replace(/\D+/g, '');
        // Allow pasted +91XXXXXXXXXX or 0XXXXXXXXXX and normalize to 10 digits
        if (digits.length === 12 && digits.indexOf('91') === 0 && /^[6-9]/.test(digits.slice(2))) {
            digits = digits.slice(2);
        } else if (digits.length === 11 && digits.indexOf('0') === 0 && /^[6-9]/.test(digits.slice(1))) {
            digits = digits.slice(1);
        }
        return digits.slice(0, 10);
    }

    function validateIndianMobile(raw) {
        var val = String(raw || '').trim();
        if (!val) {
            return 'Phone number is required.';
        }
        var digits = val.replace(/\D+/g, '');
        if (digits.length !== val.length || digits.length !== 10) {
            return 'Enter a valid 10-digit Indian mobile number.';
        }
        if (!/^[6-9]\d{9}$/.test(digits)) {
            return 'Indian mobile number must be 10 digits starting with 6, 7, 8, or 9.';
        }
        if (/^(\d)\1{9}$/.test(digits) || FAKE_MOBILE_NUMBERS[digits]) {
            return 'Please enter a real, active 10-digit mobile number.';
        }
        return '';
    }

    function validateStrictEmail(raw) {
        var email = String(raw || '').trim().toLowerCase();
        if (!email) {
            return 'Email address is required.';
        }
        if (email.length > 254 || email.indexOf('..') !== -1) {
            return 'Please enter a valid email address (e.g. name@company.com).';
        }
        if (!STRICT_EMAIL_REGEX.test(email)) {
            return 'Please enter a valid email address (e.g. name@company.com).';
        }
        var parts = email.split('@');
        var local = parts[0] || '';
        var domain = parts[1] || '';
        if (!local || local.length > 64 || local.charAt(0) === '.' || local.charAt(local.length - 1) === '.') {
            return 'Please enter a valid email address.';
        }
        var domainLabels = domain.split('.');
        var tld = domainLabels[domainLabels.length - 1] || '';
        if (domainLabels.length < 2 || !/^[a-z]{2,}$/.test(tld)) {
            return 'Please enter an email with a valid domain extension (e.g. .com, .co, .in).';
        }
        if (BLOCKED_EMAIL_DOMAINS[domain]) {
            return 'Temporary or test email addresses are not allowed.';
        }
        return '';
    }

    function getFieldAnchor(input) {
        return input.closest('.wpcf7-form-control-wrap') || input;
    }

    function clearFieldError(input) {
        input.classList.remove('gi-input-invalid');
        input.removeAttribute('aria-invalid');
        if (typeof input.setCustomValidity === 'function') {
            input.setCustomValidity('');
        }
        var anchor = getFieldAnchor(input);
        var next = anchor.nextElementSibling;
        if (next && next.classList.contains('gi-field-error-msg')) {
            next.remove();
        }
        // Also remove any sibling tip in parent cell
        var container = input.closest('.gi-field-group, .form-group-cell, .gi-support-field, .gi-field, .form-field-unit, .elementor-field-group');
        if (container) {
            container.querySelectorAll('.gi-field-error-msg').forEach(function (el) {
                el.remove();
            });
        }
    }

    function showFieldError(input, message) {
        clearFieldError(input);
        if (!message) {
            return;
        }
        input.classList.add('gi-input-invalid');
        input.setAttribute('aria-invalid', 'true');

        var tip = document.createElement('span');
        tip.className = 'gi-field-error-msg';
        tip.setAttribute('role', 'alert');
        tip.textContent = message;

        var anchor = getFieldAnchor(input);
        if (anchor.parentNode) {
            anchor.parentNode.insertBefore(tip, anchor.nextSibling);
        }
    }

    function validateField(input) {
        if (!input || input.disabled) {
            return true;
        }
        var type = (input.getAttribute('type') || '').toLowerCase();
        var isRequired = input.hasAttribute('required') || input.classList.contains('wpcf7-validates-as-required') || input.getAttribute('aria-required') === 'true';
        var val = String(input.value || '').trim();

        if (!val && !isRequired) {
            clearFieldError(input);
            return true;
        }

        var error = '';
        if (type === 'tel') {
            error = validateIndianMobile(val);
        } else if (type === 'email') {
            error = validateStrictEmail(val);
        }

        if (error) {
            showFieldError(input, error);
            return false;
        }
        clearFieldError(input);
        return true;
    }

    function validateForm(form) {
        if (!form) {
            return true;
        }
        var firstInvalid = null;
        var inputs = form.querySelectorAll('input[type="tel"], input[type="email"]');
        inputs.forEach(function (input) {
            if (input.type === 'tel') {
                input.value = normalizeIndianMobileInput(input.value);
            }
            if (!validateField(input) && !firstInvalid) {
                firstInvalid = input;
            }
        });
        if (firstInvalid) {
            firstInvalid.focus();
            return false;
        }
        return true;
    }

    function enhanceFieldAttributes(root) {
        (root || document).querySelectorAll(FORM_SCOPE_SELECTOR).forEach(function (scope) {
            scope.querySelectorAll('input[type="tel"]').forEach(function (tel) {
                if (tel.dataset.giEnhanced) return;
                tel.dataset.giEnhanced = '1';
                tel.setAttribute('maxlength', '10');
                tel.setAttribute('inputmode', 'numeric');
                tel.setAttribute('pattern', '[6-9][0-9]{9}');
                tel.setAttribute('autocomplete', 'tel-national');
            });
            scope.querySelectorAll('input[type="email"]').forEach(function (email) {
                if (email.dataset.giEnhanced) return;
                email.dataset.giEnhanced = '1';
                email.setAttribute('autocomplete', 'email');
                email.setAttribute('inputmode', 'email');
            });
        });
    }

    // Live input sanitization & error clearing
    document.addEventListener('input', function (e) {
        var target = e.target;
        if (!target || !target.closest || !target.closest(FORM_SCOPE_SELECTOR)) {
            return;
        }
        if (target.type === 'tel') {
            var cleaned = normalizeIndianMobileInput(target.value);
            if (target.value !== cleaned) {
                target.value = cleaned;
            }
            if (cleaned.length === 10) {
                validateField(target);
            } else {
                clearFieldError(target);
            }
        } else if (target.type === 'email') {
            if (target.classList.contains('gi-input-invalid')) {
                validateField(target);
            }
        }
    }, true);

    // Validate on blur
    document.addEventListener('blur', function (e) {
        var target = e.target;
        if (!target || !target.closest || !target.closest(FORM_SCOPE_SELECTOR)) {
            return;
        }
        if (target.type === 'tel' || target.type === 'email') {
            if (String(target.value || '').trim() !== '') {
                validateField(target);
            }
        }
    }, true);

    // Capture-phase submit guard: blocks CF7 AJAX, Elementor AJAX, and HTML forms before dispatch
    document.addEventListener('submit', function (e) {
        var form = e.target;
        if (!form || !form.closest) {
            return;
        }
        var inScope = form.matches(FORM_SCOPE_SELECTOR) || form.closest(FORM_SCOPE_SELECTOR) || form.querySelector(FORM_SCOPE_SELECTOR);
        if (!inScope) {
            return;
        }
        if (!validateForm(form)) {
            e.preventDefault();
            e.stopImmediatePropagation();
        }
    }, true);

    /* ======================================================================
       SHARED CF7 THANK-YOU POPUP & SELECT CLEANUP
       (Used by .gi-container2-section and .gi-service-form-wrap)
       ====================================================================== */
    function initSharedPopupAndCleanups() {
        enhanceFieldAttributes(document);

        // Remove theme-injected duplicate select wrappers in service form
        function cleanDuplicateSelects() {
            document.querySelectorAll('.gi-service-form-wrap .nice-select, .gi-service-form-wrap .select2, .gi-service-form-wrap .select2-container, .gi-service-form-wrap .chosen-container').forEach(function (el) {
                el.remove();
            });
        }
        if (document.querySelector('.gi-service-form-wrap')) {
            cleanDuplicateSelects();
            setTimeout(cleanDuplicateSelects, 400);
            setTimeout(cleanDuplicateSelects, 1200);
        }

        var popup = document.getElementById('giThankYouPopup');
        if (!popup) {
            return;
        }

        document.querySelectorAll('#giThankYouPopup').forEach(function (el) {
            if (el !== popup) el.remove();
        });
        if (popup.parentElement && popup.parentElement !== document.body) {
            document.body.appendChild(popup);
        }

        function resetModalForms() {
            document.querySelectorAll('.gi-container2-section, .gi-service-form-wrap').forEach(function (wrap) {
                var form = wrap.querySelector('form') || wrap.closest('form');
                if (form && typeof form.reset === 'function') {
                    form.reset();
                }
                wrap.querySelectorAll('input[type="text"], input[type="email"], input[type="tel"], textarea').forEach(function (field) {
                    field.value = '';
                    clearFieldError(field);
                });
                wrap.querySelectorAll('input[type="checkbox"], input[type="radio"]').forEach(function (box) {
                    box.checked = false;
                });
                wrap.querySelectorAll('select').forEach(function (sel) {
                    sel.selectedIndex = 0;
                });
            });
        }

        function openThankYouPopup() {
            resetModalForms();
            var activePopup = document.getElementById('giThankYouPopup');
            if (activePopup) {
                activePopup.classList.add('is-active');
                document.body.style.overflow = 'hidden';
            }
            document.querySelectorAll('.gi-container2-section .wpcf7-response-output, .gi-service-form-wrap .wpcf7-response-output').forEach(function (out) {
                out.style.setProperty('display', 'none', 'important');
            });
        }

        function closeThankYouPopup() {
            var activePopup = document.getElementById('giThankYouPopup');
            if (activePopup) {
                activePopup.classList.remove('is-active');
                document.body.style.overflow = '';
            }
        }

        var closeBtn = document.getElementById('giThankYouCloseBtn');
        if (closeBtn && !closeBtn.dataset.giBound) {
            closeBtn.dataset.giBound = '1';
            closeBtn.addEventListener('click', function (e) {
                e.stopPropagation();
                closeThankYouPopup();
            });
        }

        if (!popup.dataset.giBound) {
            popup.dataset.giBound = '1';
            popup.addEventListener('click', function (e) {
                if (e.target === popup) {
                    closeThankYouPopup();
                }
            });
        }

        if (!window.__giCf7PopupEscBound) {
            window.__giCf7PopupEscBound = true;
            window.addEventListener('keydown', function (e) {
                var activePopup = document.getElementById('giThankYouPopup');
                if (e.key === 'Escape' && activePopup && activePopup.classList.contains('is-active')) {
                    closeThankYouPopup();
                }
            });
        }

        if (!window.__giCf7ListenersBound) {
            window.__giCf7ListenersBound = true;

            document.addEventListener('wpcf7mailsent', function () {
                openThankYouPopup();
            }, false);

            document.addEventListener('wpcf7submit', function (e) {
                if (e.detail && (e.detail.status === 'mail_sent' || (e.detail.apiResponse && e.detail.apiResponse.status === 'mail_sent'))) {
                    openThankYouPopup();
                }
            }, false);

            if (window.jQuery) {
                jQuery(document).on('wpcf7mailsent', function () {
                    openThankYouPopup();
                });
                jQuery(document).on('wpcf7submit', function (e, detail) {
                    if (detail && detail.status === 'mail_sent') {
                        openThankYouPopup();
                    }
                });
                jQuery(document).on('elementor/popup/show', function () {
                    enhanceFieldAttributes(document);
                });
            }

            // Standalone preview fallback (when CF7 JS is not present)
            document.addEventListener('submit', function (e) {
                var form = e.target;
                if (form && form.closest && (form.closest('.gi-container2-section') || form.closest('.gi-service-form-wrap'))) {
                    if (!window.wpcf7 && validateForm(form)) {
                        e.preventDefault();
                        openThankYouPopup();
                    }
                }
            }, false);

            try {
                var observer = new MutationObserver(function (mutations) {
                    mutations.forEach(function (m) {
                        if (m.target && m.target.classList && m.target.classList.contains('sent')) {
                            openThankYouPopup();
                        }
                    });
                });
                document.querySelectorAll('.gi-container2-section form, .gi-service-form-wrap form, form.wpcf7-form').forEach(function (f) {
                    observer.observe(f, { attributes: true, attributeFilter: ['class'] });
                });
            } catch (err) {}
        }
    }

    window.GIForms = {
        validateIndianMobile: validateIndianMobile,
        validateStrictEmail: validateStrictEmail,
        validateField: validateField,
        validateForm: validateForm
    };

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initSharedPopupAndCleanups);
    } else {
        initSharedPopupAndCleanups();
    }
})();
