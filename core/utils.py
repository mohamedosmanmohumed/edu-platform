from django.shortcuts import render
from django.contrib import messages
import logging

logger = logging.getLogger(__name__)

def render_error_page(request, error_title, error_message, error_details=None, error_suggestions=None):
    """Render a user-friendly error page"""
    context = {
        'error_title': error_title,
        'error_message': error_message,
        'error_details': error_details,
        'error_suggestions': error_suggestions or []
    }
    return render(request, 'core/error.html', context)

def log_and_show_error(request, error, user_message=None, log_level='error'):
    """Log an error and show a user-friendly message"""
    # Log the technical error
    log_func = getattr(logger, log_level)
    log_func(f"Error: {str(error)}", exc_info=True)
    
    # Show user-friendly message
    if user_message:
        messages.error(request, user_message)
    else:
        messages.error(request, "An error occurred. Please try again.")

def validate_required_fields(data, required_fields):
    """Validate that required fields are present in data"""
    missing_fields = []
    for field in required_fields:
        if not data.get(field):
            missing_fields.append(field)
    
    if missing_fields:
        raise ValueError(f"Missing required fields: {', '.join(missing_fields)}")
    
    return True

def safe_float_conversion(value, field_name="value", min_value=None, max_value=None):
    """Safely convert a value to float with validation"""
    try:
        float_val = float(value)
        
        if min_value is not None and float_val < min_value:
            raise ValueError(f"{field_name} must be at least {min_value}")
        
        if max_value is not None and float_val > max_value:
            raise ValueError(f"{field_name} must be at most {max_value}")
        
        return float_val
    except (ValueError, TypeError):
        raise ValueError(f"{field_name} must be a valid number")

def format_file_size(size_bytes):
    """Format file size in human readable format"""
    if size_bytes == 0:
        return "0B"
    
    size_names = ["B", "KB", "MB", "GB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
    
    return f"{size_bytes:.1f}{size_names[i]}"

def get_error_suggestions(error_type):
    """Get helpful suggestions based on error type"""
    suggestions = {
        'file_upload': [
            "Make sure the file is not corrupted",
            "Check that the file format is supported",
            "Ensure the file size is within limits",
            "Try uploading the file again"
        ],
        'database': [
            "Please try again in a few moments",
            "Check your internet connection",
            "Contact support if the problem persists"
        ],
        'permission': [
            "Make sure you're logged in",
            "Check that you have the required permissions",
            "Contact your administrator if needed"
        ],
        'validation': [
            "Check that all required fields are filled",
            "Ensure data is in the correct format",
            "Review the form and try again"
        ],
        'network': [
            "Check your internet connection",
            "Try refreshing the page",
            "Contact support if the problem persists"
        ]
    }
    
    return suggestions.get(error_type, [
        "Please try again",
        "Contact support if the problem persists"
    ]) 