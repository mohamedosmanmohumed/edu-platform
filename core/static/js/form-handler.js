/**
 * Form Handler for AJAX submissions
 * Handles form validation and submission with progress feedback
 */

class FormHandler {
    constructor() {
        this.forms = new Map();
        this.init();
    }

    init() {
        this.setupFormListeners();
        this.setupFileUploads();
        this.setupValidation();
    }

    setupFormListeners() {
        // Handle all forms with data-ajax attribute
        document.addEventListener('DOMContentLoaded', () => {
            const ajaxForms = document.querySelectorAll('form[data-ajax="true"]');
            ajaxForms.forEach(form => {
                this.registerForm(form);
            });
        });

        // Handle dynamically added forms
        document.addEventListener('submit', (e) => {
            const form = e.target;
            if (form.hasAttribute('data-ajax') && !this.forms.has(form)) {
                this.registerForm(form);
            }
        });
    }

    registerForm(form) {
        this.forms.set(form, {
            originalAction: form.action,
            originalMethod: form.method,
            submitButton: form.querySelector('button[type="submit"]'),
            isSubmitting: false
        });

        form.addEventListener('submit', (e) => {
            if (form.hasAttribute('data-ajax')) {
                e.preventDefault();
                this.handleAjaxSubmit(form);
            }
        });
    }

    async handleAjaxSubmit(form) {
        const formData = this.forms.get(form);
        if (formData.isSubmitting) return;

        formData.isSubmitting = true;
        const submitBtn = formData.submitButton;
        const originalText = submitBtn ? submitBtn.innerHTML : '';

        try {
            // Show loading state
            if (submitBtn) {
                submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i>Processing...';
                submitBtn.disabled = true;
            }

            // Validate form
            if (!this.validateForm(form)) {
                throw new Error('Please correct the errors in the form.');
            }

            // Prepare form data
            const data = new FormData(form);
            const url = form.action || window.location.pathname;
            const method = form.method.toUpperCase();

            // Show progress for file uploads
            let progressElement = null;
            if (this.hasFileUploads(form)) {
                progressElement = window.messageHandler.showProgress('Uploading files...');
            }

            // Make AJAX request
            const response = await this.makeRequest(url, method, data, progressElement);

            // Handle success
            this.handleSuccess(form, response);

        } catch (error) {
            // Handle error
            this.handleError(form, error);
        } finally {
            // Reset form state
            formData.isSubmitting = false;
            if (submitBtn) {
                submitBtn.innerHTML = originalText;
                submitBtn.disabled = false;
            }
        }
    }

    async makeRequest(url, method, data, progressElement) {
        const options = {
            method: method,
            headers: {
                'X-Requested-With': 'XMLHttpRequest',
                'X-CSRFToken': this.getCSRFToken()
            }
        };

        if (method === 'GET') {
            const params = new URLSearchParams(data);
            url += '?' + params.toString();
        } else {
            options.body = data;
        }

        const response = await fetch(url, options);
        const contentType = response.headers.get('content-type');

        if (contentType && contentType.includes('application/json')) {
            const jsonResponse = await response.json();
            
            if (!response.ok) {
                throw new Error(jsonResponse.message || `HTTP ${response.status}`);
            }
            
            return jsonResponse;
        } else {
            const textResponse = await response.text();
            
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${textResponse}`);
            }
            
            return { message: textResponse, success: true };
        }
    }

    handleSuccess(form, response) {
        // Show success message
        const message = response.message || 'Operation completed successfully!';
        window.messageHandler.showSuccess(message);

        // Handle redirect if specified
        if (response.redirect) {
            setTimeout(() => {
                window.location.href = response.redirect;
            }, 1500);
        }

        // Reset form if specified
        if (response.reset_form !== false) {
            form.reset();
        }

        // Trigger custom success event
        const event = new CustomEvent('form:success', {
            detail: { form, response }
        });
        document.dispatchEvent(event);
    }

    handleError(form, error) {
        // Show error message
        const message = error.message || 'An error occurred. Please try again.';
        window.messageHandler.showError(message);

        // Handle validation errors
        if (error.validation_errors) {
            this.displayValidationErrors(form, error.validation_errors);
        }

        // Trigger custom error event
        const event = new CustomEvent('form:error', {
            detail: { form, error }
        });
        document.dispatchEvent(event);
    }

    validateForm(form) {
        // Clear previous validation errors
        this.clearValidationErrors(form);

        let isValid = true;
        const requiredFields = form.querySelectorAll('[required]');
        
        requiredFields.forEach(field => {
            if (!field.value.trim()) {
                this.showFieldError(field, 'This field is required.');
                isValid = false;
            }
        });

        // Custom validation for specific fields
        const emailFields = form.querySelectorAll('input[type="email"]');
        emailFields.forEach(field => {
            if (field.value && !this.isValidEmail(field.value)) {
                this.showFieldError(field, 'Please enter a valid email address.');
                isValid = false;
            }
        });

        const phoneFields = form.querySelectorAll('input[name*="phone"]');
        phoneFields.forEach(field => {
            if (field.value && !this.isValidPhone(field.value)) {
                this.showFieldError(field, 'Please enter a valid phone number.');
                isValid = false;
            }
        });

        return isValid;
    }

    showFieldError(field, message) {
        field.classList.add('is-invalid');
        
        let errorDiv = field.parentNode.querySelector('.invalid-feedback');
        if (!errorDiv) {
            errorDiv = document.createElement('div');
            errorDiv.className = 'invalid-feedback';
            field.parentNode.appendChild(errorDiv);
        }
        errorDiv.textContent = message;
    }

    clearValidationErrors(form) {
        const invalidFields = form.querySelectorAll('.is-invalid');
        invalidFields.forEach(field => {
            field.classList.remove('is-invalid');
        });

        const errorMessages = form.querySelectorAll('.invalid-feedback');
        errorMessages.forEach(error => {
            error.remove();
        });
    }

    displayValidationErrors(form, errors) {
        Object.keys(errors).forEach(fieldName => {
            const field = form.querySelector(`[name="${fieldName}"]`);
            if (field) {
                this.showFieldError(field, errors[fieldName].join(', '));
            }
        });
    }

    setupFileUploads() {
        // Handle file upload progress
        document.addEventListener('change', (e) => {
            if (e.target.type === 'file') {
                this.handleFileSelection(e.target);
            }
        });
    }

    handleFileSelection(fileInput) {
        const files = fileInput.files;
        if (files.length > 0) {
            const file = files[0];
            const maxSize = fileInput.getAttribute('data-max-size');
            
            if (maxSize && file.size > parseInt(maxSize)) {
                const maxSizeMB = Math.round(parseInt(maxSize) / (1024 * 1024));
                window.messageHandler.showError(`File size must be less than ${maxSizeMB}MB.`);
                fileInput.value = '';
                return;
            }

            // Show file info
            const fileInfo = document.createElement('div');
            fileInfo.className = 'file-info mt-2';
            fileInfo.innerHTML = `
                <small class="text-muted">
                    <i class="fas fa-file me-1"></i>
                    ${file.name} (${this.formatFileSize(file.size)})
                </small>
            `;

            const existingInfo = fileInput.parentNode.querySelector('.file-info');
            if (existingInfo) {
                existingInfo.remove();
            }
            fileInput.parentNode.appendChild(fileInfo);
        }
    }

    setupValidation() {
        // Real-time validation
        document.addEventListener('input', (e) => {
            const field = e.target;
            if (field.hasAttribute('data-validate')) {
                this.validateField(field);
            }
        });

        // Blur validation
        document.addEventListener('blur', (e) => {
            const field = e.target;
            if (field.hasAttribute('data-validate')) {
                this.validateField(field);
            }
        }, true);
    }

    validateField(field) {
        const validationType = field.getAttribute('data-validate');
        const value = field.value.trim();
        let isValid = true;
        let message = '';

        switch (validationType) {
            case 'email':
                if (value && !this.isValidEmail(value)) {
                    isValid = false;
                    message = 'Please enter a valid email address.';
                }
                break;
            case 'phone':
                if (value && !this.isValidPhone(value)) {
                    isValid = false;
                    message = 'Please enter a valid phone number.';
                }
                break;
            case 'required':
                if (!value) {
                    isValid = false;
                    message = 'This field is required.';
                }
                break;
        }

        if (!isValid) {
            this.showFieldError(field, message);
        } else {
            field.classList.remove('is-invalid');
            const errorDiv = field.parentNode.querySelector('.invalid-feedback');
            if (errorDiv) {
                errorDiv.remove();
            }
        }
    }

    // Utility methods
    isValidEmail(email) {
        const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        return emailRegex.test(email);
    }

    isValidPhone(phone) {
        const phoneRegex = /^[\+]?[1-9][\d]{0,15}$/;
        const cleanPhone = phone.replace(/[\s\-\(\)]/g, '');
        return phoneRegex.test(cleanPhone);
    }

    formatFileSize(bytes) {
        if (bytes === 0) return '0 Bytes';
        const k = 1024;
        const sizes = ['Bytes', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
    }

    hasFileUploads(form) {
        return form.querySelector('input[type="file"]') !== null;
    }

    getCSRFToken() {
        const token = document.querySelector('meta[name="csrf-token"]');
        return token ? token.getAttribute('content') : '';
    }

    // Public methods for external use
    submitForm(formId) {
        const form = document.getElementById(formId);
        if (form) {
            form.dispatchEvent(new Event('submit'));
        }
    }

    resetForm(formId) {
        const form = document.getElementById(formId);
        if (form) {
            form.reset();
            this.clearValidationErrors(form);
        }
    }
}

// Initialize form handler when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    window.formHandler = new FormHandler();
});

// Export for use in other scripts
if (typeof module !== 'undefined' && module.exports) {
    module.exports = FormHandler;
} 