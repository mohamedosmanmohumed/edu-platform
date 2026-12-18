import logging
from django.shortcuts import render
from django.contrib import messages
from django.http import Http404, HttpResponseServerError
from django.core.exceptions import ValidationError
from .exceptions import EduPlatformException

logger = logging.getLogger(__name__)

class ErrorHandlingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        return response

    def process_exception(self, request, exception):
        """Handle exceptions that occur during request processing"""
        try:
            if isinstance(exception, EduPlatformException):
                logger.error(f"Application error: {exception.message}", exc_info=True)
                messages.error(request, exception.user_message)
                # Show error page instead of redirecting
                return render(request, 'core/error.html', {
                    'error_title': 'Application Error',
                    'error_message': exception.user_message,
                    'error_details': str(exception)
                }, status=400)

            elif isinstance(exception, Http404):
                messages.error(request, "The page you're looking for doesn't exist.")
                # Show 404 page instead of redirecting
                return render(request, 'core/404.html', {
                    'error_title': 'Page Not Found',
                    'error_message': "The page you're looking for doesn't exist."
                }, status=404)

            elif isinstance(exception, ValidationError):
                if hasattr(exception, 'message_dict'):
                    for field, errors in exception.message_dict.items():
                        for error in errors:
                            messages.error(request, f"{field}: {error}")
                else:
                    messages.error(request, str(exception))
                # Return None to let Django handle the validation error normally
                return None
            else:
                logger.error(f"Unexpected error: {str(exception)}", exc_info=True)
                messages.error(request, "An unexpected error occurred. Please try again or contact support.")
                # Show error page instead of redirecting
                return render(request, 'core/error.html', {
                    'error_title': 'Unexpected Error',
                    'error_message': "An unexpected error occurred. Please try again or contact support.",
                    'error_details': str(exception)
                }, status=500)

        except Exception as e:
            logger.error(f"Error in error handling: {str(e)}", exc_info=True)
            messages.error(request, "A system error occurred. Please contact support.")
            # Show error page instead of redirecting
            return render(request, 'core/error.html', {
                'error_title': 'System Error',
                'error_message': "A system error occurred. Please contact support.",
                'error_details': str(e)
            }, status=500)

class RequestLoggingMiddleware:
    """Middleware to log all requests for debugging"""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        logger.info(f"Request: {request.method} {request.path} by {request.user}")
        response = self.get_response(request)
        logger.info(f"Response: {response.status_code} for {request.path}")
        return response 


class ProfileCompletionMiddleware:
    """Force users to complete their profile before accessing the app.

    Required fields: first_name, last_name, phone_number, gmail.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            if request.user.is_authenticated:
                # Allowed paths that should not be blocked
                path = request.path
                allowed_prefixes = (
                    '/login/', '/logout/', '/signup/', '/password_', '/reset/',
                    '/admin/', '/static/', '/media/',
                    '/profile/', '/redirect-after-login/',
                )
                if not path.startswith(allowed_prefixes):
                    profile = getattr(request.user, 'profile', None)
                    if profile is not None:
                        required_ok = all([
                            bool((profile.first_name or '').strip()),
                            bool((profile.last_name or '').strip()),
                            bool((profile.phone_number or '').strip()),
                            bool((profile.gmail or '').strip()),
                        ])
                        if not required_ok:
                            from django.shortcuts import redirect
                            from django.contrib import messages
                            messages.warning(request, 'Please complete your profile before continuing.')
                            return redirect('profile')
        except Exception:
            # Never block the request due to middleware error
            pass

        return self.get_response(request)