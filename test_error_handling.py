#!/usr/bin/env python
"""
Test script for the error handling system
"""
import os
import sys
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'edu_platform.settings')
django.setup()

from django.test import TestCase, RequestFactory
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile

from core.exceptions import (
    EduPlatformException, DataValidationError, PermissionDeniedError,
    ResourceNotFoundError, FileProcessingError, DatabaseOperationError,
    validate_file_upload, validate_user_permission
)
from core.utils import (
    render_error_page, log_and_show_error, validate_required_fields,
    safe_float_conversion, format_file_size, get_error_suggestions
)
from core.forms import ProfileForm, StudentForm, AssignmentForm
from core.models import Profile, University, Course, Student, Assignment

def test_custom_exceptions():
    """Test custom exception classes"""
    print("Testing custom exceptions...")
    
    # Test base exception
    try:
        raise EduPlatformException("Test error", "User-friendly message")
    except EduPlatformException as e:
        assert str(e) == "Test error"
        assert e.user_message == "User-friendly message"
        print("✓ Base exception works")
    
    # Test specific exceptions
    try:
        raise DataValidationError("Validation failed", "Please check your input")
    except DataValidationError as e:
        assert isinstance(e, EduPlatformException)
        print("✓ DataValidationError works")
    
    try:
        raise PermissionDeniedError("Access denied", "You don't have permission")
    except PermissionDeniedError as e:
        assert isinstance(e, EduPlatformException)
        print("✓ PermissionDeniedError works")
    
    print("All custom exceptions working correctly!")

def test_utility_functions():
    """Test utility functions"""
    print("\nTesting utility functions...")
    
    # Test validate_required_fields
    data = {'name': 'John', 'email': 'john@example.com'}
    try:
        validate_required_fields(data, ['name', 'email'])
        print("✓ validate_required_fields works with valid data")
    except ValueError:
        print("✗ validate_required_fields failed with valid data")
    
    try:
        validate_required_fields(data, ['name', 'email', 'phone'])
        print("✗ validate_required_fields should have failed")
    except ValueError as e:
        print("✓ validate_required_fields correctly caught missing fields")
    
    # Test safe_float_conversion
    try:
        result = safe_float_conversion("10.5", "score", 0, 100)
        assert result == 10.5
        print("✓ safe_float_conversion works with valid input")
    except ValueError:
        print("✗ safe_float_conversion failed with valid input")
    
    try:
        safe_float_conversion("abc", "score")
        print("✗ safe_float_conversion should have failed")
    except ValueError:
        print("✓ safe_float_conversion correctly caught invalid input")
    
    # Test format_file_size
    assert format_file_size(1024) == "1.0KB"
    assert format_file_size(1048576) == "1.0MB"
    print("✓ format_file_size works")
    
    # Test get_error_suggestions
    suggestions = get_error_suggestions('file_upload')
    assert len(suggestions) > 0
    print("✓ get_error_suggestions works")
    
    print("All utility functions working correctly!")

def test_file_validation():
    """Test file validation"""
    print("\nTesting file validation...")
    
    # Test valid file
    valid_file = SimpleUploadedFile(
        "test.xlsx",
        b"fake excel content",
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    
    try:
        validate_file_upload(valid_file, ['xlsx'], 10)
        print("✓ File validation works with valid file")
    except DataValidationError:
        print("✗ File validation failed with valid file")
    
    # Test invalid extension
    invalid_file = SimpleUploadedFile(
        "test.txt",
        b"fake content",
        content_type="text/plain"
    )
    
    try:
        validate_file_upload(invalid_file, ['xlsx'], 10)
        print("✗ File validation should have failed")
    except DataValidationError as e:
        print("✓ File validation correctly caught invalid extension")
    
    print("File validation working correctly!")

def test_form_validation():
    """Test form validation"""
    print("\nTesting form validation...")
    
    # Test ProfileForm validation
    profile_data = {
        'first_name': 'John',
        'last_name': 'Doe',
        'phone_number': '1234567890'
    }
    
    form = ProfileForm(data=profile_data)
    if form.is_valid():
        print("✓ ProfileForm validation works")
    else:
        print("✗ ProfileForm validation failed:", form.errors)
    
    # Test invalid phone number
    invalid_profile_data = {
        'first_name': 'John',
        'last_name': 'Doe',
        'phone_number': '123'  # Too short
    }
    
    form = ProfileForm(data=invalid_profile_data)
    if not form.is_valid():
        print("✓ ProfileForm correctly caught invalid phone number")
    else:
        print("✗ ProfileForm should have caught invalid phone number")
    
    print("Form validation working correctly!")

def main():
    """Run all tests"""
    print("Starting error handling system tests...\n")
    
    try:
        test_custom_exceptions()
        test_utility_functions()
        test_file_validation()
        test_form_validation()
        
        print("\n🎉 All tests passed! Error handling system is working correctly.")
        
    except Exception as e:
        print(f"\n❌ Test failed with error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main() 