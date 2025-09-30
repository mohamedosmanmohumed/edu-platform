# Error Handling System Guide

## Overview
This Django education platform now includes a comprehensive error handling system that provides user-friendly error messages instead of confusing technical errors.

## Components

### 1. Custom Exceptions (`core/exceptions.py`)
- **EduPlatformException**: Base exception class
- **DataValidationError**: For data validation failures
- **PermissionDeniedError**: For permission issues
- **ResourceNotFoundError**: For missing resources
- **FileProcessingError**: For file upload/processing issues
- **DatabaseOperationError**: For database operation failures

### 2. Error Handling Middleware (`core/middleware.py`)
- **ErrorHandlingMiddleware**: Catches and handles exceptions globally
- **RequestLoggingMiddleware**: Logs all requests for debugging

### 3. Utility Functions (`core/utils.py`)
- **render_error_page()**: Renders user-friendly error pages
- **log_and_show_error()**: Logs errors and shows user messages
- **validate_required_fields()**: Validates required form fields
- **safe_float_conversion()**: Safe number conversion with validation
- **get_error_suggestions()**: Provides helpful suggestions based on error type

### 4. Enhanced Form Validation (`core/forms.py`)
- Phone number validation
- File upload validation (size and type)
- Student ID uniqueness validation
- Name format validation
- Academic year format validation
- Assignment score validation

### 5. Custom Error Pages
- **404 Error**: Page not found
- **500 Error**: Server error
- **Custom Error Template**: User-friendly error display

## Features

### User-Friendly Error Messages
Instead of technical Django errors, users see:
- Clear, understandable error messages
- Helpful suggestions for resolving issues
- Proper error categorization

### Comprehensive Logging
- All errors are logged with technical details
- Request/response logging for debugging
- Different log levels for different error types

### Form Validation
- Real-time validation feedback
- Custom validation rules
- File upload validation
- Data format validation

### Error Recovery
- Automatic redirects to appropriate pages
- Graceful error handling
- Fallback error messages

## Usage Examples

### In Views
```python
@safe_view
def my_view(request):
    try:
        # Your view logic
        pass
    except DataValidationError as e:
        messages.error(request, e.user_message)
    except Exception as e:
        logger.error(f"Unexpected error: {str(e)}")
        messages.error(request, "An error occurred. Please try again.")
```

### File Upload Validation
```python
validate_file_upload(
    file, 
    allowed_extensions=['xlsx', 'xls'],
    max_size_mb=20
)
```

### Custom Error Pages
```python
from .utils import render_error_page, get_error_suggestions

return render_error_page(
    request,
    "Upload Error",
    "Failed to process the uploaded file.",
    "The file format may be incorrect or corrupted.",
    get_error_suggestions('file_upload')
)
```

## Error Types and Messages

### File Upload Errors
- Invalid file type
- File too large
- Corrupted file
- Missing file

### Database Errors
- Connection issues
- Constraint violations
- Data integrity errors

### Permission Errors
- Unauthorized access
- Missing permissions
- Account termination

### Validation Errors
- Required field missing
- Invalid data format
- Duplicate entries
- Out of range values

## Configuration

### Settings (`settings.py`)
```python
MIDDLEWARE = [
    # ... other middleware
    'core.middleware.ErrorHandlingMiddleware',
    'core.middleware.RequestLoggingMiddleware',
]

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.FileHandler',
            'filename': BASE_DIR / 'logs' / 'django.log',
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'core': {
            'handlers': ['file'],
            'level': 'DEBUG',
            'propagate': False,
        },
    },
}
```

### URL Configuration (`urls.py`)
```python
handler404 = 'core.views.custom_404'
handler500 = 'core.views.custom_500'
```

## Testing the Error Handling

### Test Cases
1. **File Upload Errors**
   - Upload invalid file type
   - Upload oversized file
   - Upload corrupted file

2. **Form Validation Errors**
   - Submit form with missing required fields
   - Enter invalid data formats
   - Try to create duplicate entries

3. **Permission Errors**
   - Access unauthorized resources
   - Use terminated account
   - Access admin-only features

4. **Database Errors**
   - Network connectivity issues
   - Constraint violations
   - Data integrity issues

## Benefits

1. **Improved User Experience**
   - Clear error messages
   - Helpful suggestions
   - No technical jargon

2. **Better Debugging**
   - Comprehensive logging
   - Error categorization
   - Request tracking

3. **System Reliability**
   - Graceful error handling
   - Automatic recovery
   - Fallback mechanisms

4. **Maintainability**
   - Centralized error handling
   - Consistent error messages
   - Easy to extend

## Best Practices

1. **Always use the @safe_view decorator** for views that need error handling
2. **Log technical errors** but show user-friendly messages
3. **Provide helpful suggestions** for common errors
4. **Validate data early** to prevent downstream errors
5. **Use appropriate error types** for different scenarios
6. **Test error scenarios** thoroughly
7. **Monitor error logs** regularly

## Troubleshooting

### Common Issues
1. **Middleware not working**: Check MIDDLEWARE order in settings
2. **Logs not appearing**: Verify log file permissions and paths
3. **Custom errors not showing**: Ensure exception classes are imported
4. **Form validation not working**: Check form clean methods

### Debug Mode
When DEBUG = True:
- Detailed error pages are shown
- Custom error handlers are bypassed
- Full tracebacks are displayed

When DEBUG = False:
- Custom error pages are shown
- User-friendly messages are displayed
- Technical details are logged but not shown to users 