from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import render, redirect
from django.contrib import messages
import logging

logger = logging.getLogger(__name__)

class EduPlatformException(Exception):
    """Base exception for the education platform"""
    def __init__(self, message, user_message=None, error_code=None):
        self.message = message
        self.user_message = user_message or message
        self.error_code = error_code
        super().__init__(self.message)

class DataValidationError(EduPlatformException):
    """Raised when data validation fails"""
    pass

class PermissionDeniedError(EduPlatformException):
    """Raised when user doesn't have permission"""
    pass

class ResourceNotFoundError(EduPlatformException):
    """Raised when a resource is not found"""
    pass

class FileProcessingError(EduPlatformException):
    """Raised when file processing fails"""
    pass

class DatabaseOperationError(EduPlatformException):
    """Raised when database operations fail"""
    pass

def handle_exception(request, exception):
    """Central exception handler"""
    if isinstance(exception, EduPlatformException):
        # Log the technical error
        logger.error(f"Application error: {exception.message}", exc_info=True)
        
        # Show user-friendly message
        messages.error(request, exception.user_message)
        
        # Redirect to appropriate page
        if isinstance(exception, PermissionDeniedError):
            return redirect('dashboard')
        elif isinstance(exception, ResourceNotFoundError):
            return redirect('dashboard')
        else:
            return redirect('dashboard')
    
    elif isinstance(exception, Http404):
        messages.error(request, "The page you're looking for doesn't exist.")
        return redirect('dashboard')
    
    elif isinstance(exception, ValidationError):
        # Handle form validation errors
        if hasattr(exception, 'message_dict'):
            for field, errors in exception.message_dict.items():
                for error in errors:
                    messages.error(request, f"{field}: {error}")
        else:
            messages.error(request, str(exception))
        return None  # Let the view handle the redirect
    
    else:
        # Log unexpected errors
        logger.error(f"Unexpected error: {str(exception)}", exc_info=True)
        messages.error(request, "An unexpected error occurred. Please try again or contact support.")
        return redirect('dashboard')

def safe_view(view_func):
    """Decorator to add error handling to views"""
    def wrapper(request, *args, **kwargs):
        try:
            return view_func(request, *args, **kwargs)
        except Exception as e:
            result = handle_exception(request, e)
            if result:
                return result
            # If handle_exception returns None, re-raise for form handling
            raise
    return wrapper

def validate_user_permission(user, resource_owner):
    """Validate if user has permission to access a resource"""
    if not user.is_authenticated:
        raise PermissionDeniedError(
            "You must be logged in to access this resource.",
            "Please log in to continue."
        )
    
    if user.is_superuser:
        return True
    
    if hasattr(resource_owner, 'created_by') and resource_owner.created_by != user:
        raise PermissionDeniedError(
            f"User {user.username} attempted to access resource owned by {resource_owner.created_by.username}",
            "You don't have permission to access this resource."
        )
    
    return True

def validate_file_upload(file, allowed_extensions=None, max_size_mb=10):
    """Validate uploaded files"""
    if not file:
        raise DataValidationError(
            "No file provided",
            "Please select a file to upload."
        )
    
    if allowed_extensions:
        file_extension = file.name.split('.')[-1].lower()
        if file_extension not in allowed_extensions:
            raise DataValidationError(
                f"Invalid file type: {file_extension}",
                f"Please upload a file with one of these extensions: {', '.join(allowed_extensions)}"
            )
    
    if file.size > max_size_mb * 1024 * 1024:
        raise DataValidationError(
            f"File too large: {file.size} bytes",
            f"File size must be less than {max_size_mb}MB."
        )
    
    return True 