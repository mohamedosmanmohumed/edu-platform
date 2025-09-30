/**
 * Message handling system for Django education platform
 * Provides toast notifications and alert messages for better UX
 */

class MessageHandler {
    constructor() {
        this.messageContainer = null;
        this.toastContainer = null;
        this.init();
    }

    init() {
        this.createMessageContainer();
        this.createToastContainer();
        this.handleDjangoMessages();
        this.setupFormValidation();
        this.setupAjaxHandlers();
    }

    createMessageContainer() {
        // Create a container for Django messages
        this.messageContainer = document.createElement('div');
        this.messageContainer.id = 'message-container';
        this.messageContainer.className = 'message-container position-fixed top-0 end-0 p-3';
        this.messageContainer.style.zIndex = '9999';
        document.body.appendChild(this.messageContainer);
    }

    createToastContainer() {
        // Create a container for toast notifications
        this.toastContainer = document.createElement('div');
        this.toastContainer.id = 'toast-container';
        this.toastContainer.className = 'toast-container position-fixed top-0 end-0 p-3';
        this.toastContainer.style.zIndex = '10000';
        document.body.appendChild(this.toastContainer);
    }

    showMessage(message, type = 'info', duration = 5000) {
        const alertClass = this.getAlertClass(type);
        const icon = this.getIcon(type);
        
        const alertDiv = document.createElement('div');
        alertDiv.className = `alert ${alertClass} alert-dismissible fade show`;
        alertDiv.innerHTML = `
            <i class="${icon} me-2"></i>
            ${message}
            <button type="button" class="btn-close" data-bs-dismiss="alert"></button>
        `;

        this.messageContainer.appendChild(alertDiv);

        // Auto-remove after duration
        setTimeout(() => {
            if (alertDiv.parentNode) {
                alertDiv.remove();
            }
        }, duration);

        return alertDiv;
    }

    showToast(message, type = 'info', duration = 4000) {
        const toastClass = this.getToastClass(type);
        const icon = this.getIcon(type);
        
        const toastDiv = document.createElement('div');
        toastDiv.className = `toast ${toastClass}`;
        toastDiv.innerHTML = `
            <div class="toast-header">
                <i class="${icon} me-2"></i>
                <strong class="me-auto">${this.getToastTitle(type)}</strong>
                <button type="button" class="btn-close" data-bs-dismiss="toast"></button>
            </div>
            <div class="toast-body">
                ${message}
            </div>
        `;

        this.toastContainer.appendChild(toastDiv);

        // Initialize Bootstrap toast
        const toast = new bootstrap.Toast(toastDiv, {
            autohide: true,
            delay: duration
        });
        toast.show();

        // Remove from DOM after hiding
        toastDiv.addEventListener('hidden.bs.toast', () => {
            if (toastDiv.parentNode) {
                toastDiv.remove();
            }
        });

        return toastDiv;
    }

    showSuccess(message, useToast = true) {
        return useToast ? 
            this.showToast(message, 'success') : 
            this.showMessage(message, 'success');
    }

    showError(message, useToast = true) {
        return useToast ? 
            this.showToast(message, 'error') : 
            this.showMessage(message, 'danger');
    }

    showWarning(message, useToast = true) {
        return useToast ? 
            this.showToast(message, 'warning') : 
            this.showMessage(message, 'warning');
    }

    showInfo(message, useToast = true) {
        return useToast ? 
            this.showToast(message, 'info') : 
            this.showMessage(message, 'info');
    }

    getAlertClass(type) {
        const classes = {
            'success': 'alert-success',
            'error': 'alert-danger',
            'warning': 'alert-warning',
            'info': 'alert-info',
            'danger': 'alert-danger'
        };
        return classes[type] || 'alert-info';
    }

    getToastClass(type) {
        const classes = {
            'success': 'bg-success text-white',
            'error': 'bg-danger text-white',
            'warning': 'bg-warning text-dark',
            'info': 'bg-info text-white',
            'danger': 'bg-danger text-white'
        };
        return classes[type] || 'bg-info text-white';
    }

    getIcon(type) {
        const icons = {
            'success': 'fas fa-check-circle',
            'error': 'fas fa-exclamation-circle',
            'warning': 'fas fa-exclamation-triangle',
            'info': 'fas fa-info-circle',
            'danger': 'fas fa-times-circle'
        };
        return icons[type] || 'fas fa-info-circle';
    }

    getToastTitle(type) {
        const titles = {
            'success': 'Success',
            'error': 'Error',
            'warning': 'Warning',
            'info': 'Information',
            'danger': 'Error'
        };
        return titles[type] || 'Information';
    }

    handleDjangoMessages() {
        // Handle Django messages that are already in the DOM
        const djangoMessages = document.querySelectorAll('.alert');
        djangoMessages.forEach(message => {
            const type = this.getDjangoMessageType(message);
            const text = message.textContent.trim();
            
            // Remove the original message
            message.remove();
            
            // Show as toast
            this.showToast(text, type);
        });
    }

    getDjangoMessageType(messageElement) {
        const classes = messageElement.className;
        if (classes.includes('alert-success')) return 'success';
        if (classes.includes('alert-danger')) return 'error';
        if (classes.includes('alert-warning')) return 'warning';
        if (classes.includes('alert-info')) return 'info';
        return 'info';
    }

    setupFormValidation() {
        // Handle form submission messages
        document.addEventListener('submit', (e) => {
            const form = e.target;
            const submitBtn = form.querySelector('button[type="submit"]');
            
            if (submitBtn) {
                const originalText = submitBtn.innerHTML;
                submitBtn.innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i>Processing...';
                submitBtn.disabled = true;
                
                // Re-enable button after a delay (in case of client-side validation)
                setTimeout(() => {
                    submitBtn.innerHTML = originalText;
                    submitBtn.disabled = false;
                }, 3000);
            }
        });

        // Handle form validation errors
        document.addEventListener('invalid', (e) => {
            e.preventDefault();
            const field = e.target;
            const message = field.validationMessage || 'Please fill in this field correctly.';
            this.showError(message);
        }, true);
    }

    setupAjaxHandlers() {
        // Handle AJAX responses
        document.addEventListener('ajax:success', (e) => {
            const response = e.detail;
            if (response.message) {
                this.showSuccess(response.message);
            }
        });

        document.addEventListener('ajax:error', (e) => {
            const response = e.detail;
            const message = response.message || 'An error occurred. Please try again.';
            this.showError(message);
        });
    }

    // Progress bar for long operations
    showProgress(operation, total = 100) {
        const progressDiv = document.createElement('div');
        progressDiv.className = 'progress-container position-fixed top-50 start-50 translate-middle';
        progressDiv.style.zIndex = '10001';
        progressDiv.innerHTML = `
            <div class="card">
                <div class="card-body text-center">
                    <h6>${operation}</h6>
                    <div class="progress">
                        <div class="progress-bar" role="progressbar" style="width: 0%"></div>
                    </div>
                    <small class="text-muted mt-2">0%</small>
                </div>
            </div>
        `;
        
        document.body.appendChild(progressDiv);
        return progressDiv;
    }

    updateProgress(progressElement, percentage) {
        const progressBar = progressElement.querySelector('.progress-bar');
        const percentageText = progressElement.querySelector('small');
        
        progressBar.style.width = `${percentage}%`;
        percentageText.textContent = `${percentage}%`;
        
        if (percentage >= 100) {
            setTimeout(() => {
                if (progressElement.parentNode) {
                    progressElement.remove();
                }
            }, 1000);
        }
    }

    // Confirmation dialogs
    confirm(message, callback) {
        const modal = document.createElement('div');
        modal.className = 'modal fade';
        modal.innerHTML = `
            <div class="modal-dialog">
                <div class="modal-content">
                    <div class="modal-header">
                        <h5 class="modal-title">Confirm Action</h5>
                        <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
                    </div>
                    <div class="modal-body">
                        ${message}
                    </div>
                    <div class="modal-footer">
                        <button type="button" class="btn btn-secondary" data-bs-dismiss="modal">Cancel</button>
                        <button type="button" class="btn btn-primary confirm-btn">Confirm</button>
                    </div>
                </div>
            </div>
        `;
        
        document.body.appendChild(modal);
        
        const modalInstance = new bootstrap.Modal(modal);
        modalInstance.show();
        
        modal.querySelector('.confirm-btn').addEventListener('click', () => {
            modalInstance.hide();
            if (callback) callback(true);
        });
        
        modal.addEventListener('hidden.bs.modal', () => {
            if (modal.parentNode) {
                modal.remove();
            }
        });
    }
}

// Initialize message handler when DOM is ready
document.addEventListener('DOMContentLoaded', () => {
    window.messageHandler = new MessageHandler();
});

// Export for use in other scripts
if (typeof module !== 'undefined' && module.exports) {
    module.exports = MessageHandler;
} 