from django.contrib.auth import views as auth_views, login, get_user_model
from .forms import UserCreationForm
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import FormView
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth.decorators import user_passes_test
from django.contrib import messages
from django.db.models import Q, Sum, F, Case, When, Value, FloatField, ExpressionWrapper
from django.db import models
from django.db.models.functions import Least, Greatest, Round
from django.db import IntegrityError
from django.urls import reverse_lazy
from .forms import CustomAuthenticationForm
from django.db import transaction
import openpyxl
from openpyxl.styles import Font, PatternFill
from django.db.models.functions import Coalesce
from django.http import JsonResponse, HttpResponse, HttpResponseRedirect
from django.urls import reverse
from django.utils import timezone
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.base import ContentFile
from django.core.exceptions import ValidationError
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template.loader import render_to_string
from urllib.parse import quote
import os
import json
import tempfile
from datetime import datetime, timedelta
import logging
import requests
import io
import zipfile
import csv

from .models import (
    User, Profile, University, Course, Student, 
    Assignment, AssignmentSubmission, Exam, ExamSubmission,
    Bonus, BonusSubmission
)
from .forms import (
    ProfileForm, CustomAuthenticationForm, CustomPasswordChangeForm,
    UniversityForm, CourseForm, StudentForm, StudentBulkUploadForm,
    AssignmentForm, ExamForm, BonusForm
)
from .exceptions import (
    EduPlatformException, DataValidationError, PermissionDeniedError, 
    ResourceNotFoundError, FileProcessingError, DatabaseOperationError,
    safe_view, validate_user_permission, validate_file_upload
)
import logging

logger = logging.getLogger(__name__)

# Create your views here.

# --- Helpers to rescale scores when total marks change ---
def _scale_value(old_score, old_total, new_total):
    try:
        if old_total in (None, 0):
            return float(old_score)
        scaled = (float(old_score) * float(new_total)) / float(old_total)
        # Round to 2 decimals to avoid long floats in DB
        return round(scaled, 2)
    except Exception:
        return float(old_score)

def scale_assignment_scores(assignment, old_total, new_total):
    """Rescale all AssignmentSubmission marks when assignment total changes.
    Returns the number of rows updated.
    """
    if old_total == new_total:
        return 0
    qs = AssignmentSubmission.objects.filter(assignment=assignment)
    if not qs.exists():
        return 0
    if not old_total or float(old_total) <= 0 or not new_total or float(new_total) <= 0:
        return 0
    # Compute scaled value, clamp to [0, new_total], and round to 2 decimals
    scale_expr = ExpressionWrapper(
        F('marks_obtained') * Value(float(new_total)) / Value(float(old_total)),
        output_field=FloatField()
    )
    clamped = Least(Greatest(scale_expr, Value(0.0)), Value(float(new_total)))
    rounded = Round(clamped, 2)
    updated_count = qs.update(marks_obtained=rounded)
    return updated_count

def scale_bonus_scores(bonus, old_max, new_max):
    """Rescale all BonusSubmission points when bonus max changes.
    Returns the number of rows updated.
    """
    if old_max == new_max:
        return 0
    qs = BonusSubmission.objects.filter(bonus=bonus)
    if not qs.exists():
        return 0
    if not old_max or float(old_max) <= 0 or not new_max or float(new_max) <= 0:
        return 0
    scale_expr = ExpressionWrapper(
        F('points') * Value(float(new_max)) / Value(float(old_max)),
        output_field=FloatField()
    )
    clamped = Least(Greatest(scale_expr, Value(0.0)), Value(float(new_max)))
    rounded = Round(clamped, 2)
    return qs.update(points=rounded)

def scale_exam_scores(exam, old_total, new_total):
    """Rescale all ExamSubmission marks when exam total changes.
    Returns the number of rows updated.
    """
    if old_total == new_total:
        return 0
    qs = ExamSubmission.objects.filter(exam=exam)
    if not qs.exists():
        return 0
    if not old_total or float(old_total) <= 0 or not new_total or float(new_total) <= 0:
        return 0
    scale_expr = ExpressionWrapper(
        F('marks_obtained') * Value(float(new_total)) / Value(float(old_total)),
        output_field=FloatField()
    )
    clamped = Least(Greatest(scale_expr, Value(0.0)), Value(float(new_total)))
    rounded = Round(clamped, 2)
    updated_count = qs.update(marks_obtained=rounded)
    return updated_count

class CustomLoginView(auth_views.LoginView):
    template_name = 'core/login.html'
    authentication_form = CustomAuthenticationForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        remember_me = form.cleaned_data.get('remember_me', False)
        login(self.request, form.get_user())
        
        if remember_me:
            # Set session to expire in 30 days (or any other duration you prefer)
            self.request.session.set_expiry(timedelta(days=30).total_seconds())
        else:
            # Session will expire when the user closes the browser
            self.request.session.set_expiry(0)
            
        return super().form_valid(form)
    
    def get_success_url(self):
        next_url = self.request.GET.get('next')
        return next_url if next_url else reverse_lazy('dashboard')

@safe_view
def signup(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
        
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    user = form.save(commit=False)
                    # Persist the email from our custom form
                    user.email = form.cleaned_data.get('email', '')
                    user.is_active = True  # Set to False if email verification is needed
                    user.save()
                    # Do NOT manually create Profile here; a post_save signal creates it.
                    
                    messages.success(
                        request,
                        'Your account has been created successfully! You can now log in.'
                    )
                    
                    # Log the user in after signup
                    login(request, user)
                    return redirect('dashboard')
                    
                    # If email verification is needed, uncomment this:
                    # send_verification_email(request, user)
                    # messages.info(request, 'Please check your email to verify your account.')
                    
                    return redirect('login')
                    
            except Exception as e:
                logger.error(f"Error during user registration: {str(e)}")
                messages.error(
                    request,
                    'An error occurred while creating your account. Please try again.'
                )
        else:
            # Log form errors for debugging
            logger.warning(f"Form validation errors: {form.errors}")
            
            # Add error messages for each field with errors
            for field, errors in form.errors.items():
                for error in errors:
                    messages.error(request, f"{form.fields[field].label}: {error}")
    else:
        form = UserCreationForm()
    
    return render(request, 'core/signup.html', {
        'form': form,
        'title': 'Create an Account'
    })

@login_required
@safe_view
def profile(request):
    try:
        if request.method == 'POST':
            form = ProfileForm(request.POST, request.FILES, instance=request.user.profile)
            if form.is_valid():
                try:
                    # Validate file upload if provided
                    if 'profile_photo' in request.FILES:
                        validate_file_upload(
                            request.FILES['profile_photo'], 
                            allowed_extensions=['jpg', 'jpeg', 'png', 'gif'],
                            max_size_mb=5
                        )
                    
                    form.save()
                    messages.success(request, 'Profile updated successfully!')
                    return redirect('profile')
                except DataValidationError as e:
                    messages.error(request, e.user_message)
                except Exception as e:
                    logger.error(f"Error updating profile: {str(e)}")
                    raise DatabaseOperationError(
                        f"Database error during profile update: {str(e)}",
                        "Failed to update profile. Please try again."
                    )
            else:
                # Handle form validation errors
                for field, errors in form.errors.items():
                    for error in errors:
                        messages.error(request, f"{field}: {error}")
        else:
            form = ProfileForm(instance=request.user.profile)
        return render(request, 'core/profile.html', {'form': form})
    except Exception as e:
        logger.error(f"Unexpected error in profile: {str(e)}")
        messages.error(request, "An error occurred while updating your profile. Please try again.")
        return render(request, 'core/profile.html', {'form': ProfileForm(instance=request.user.profile)})

@login_required
def dashboard(request):
    profile = request.user.profile
    first_name = profile.first_name if profile.first_name else request.user.first_name
    return render(request, 'core/dashboard.html', {'first_name': first_name, 'profile': profile})

@login_required
def logout_view(request):
    from django.contrib.auth import logout
    logout(request)
    messages.success(request, 'You have been successfully logged out.')
    return redirect('login')

@user_passes_test(lambda u: u.is_superuser)
def admin_dashboard(request):
    users = User.objects.all().select_related('profile')
    return render(request, 'core/admin_dashboard.html', {'users': users})

@user_passes_test(lambda u: u.is_superuser)
def user_tracking(request, user_id):
    user = User.objects.select_related('profile').get(pk=user_id)
    return render(request, 'core/user_tracking.html', {'tracked_user': user})

@user_passes_test(lambda u: u.is_superuser)
def edit_user(request, user_id):
    user = get_object_or_404(User, pk=user_id)
    if request.method == 'POST':
        user_form = ProfileForm(request.POST, request.FILES, instance=user.profile)
        if user_form.is_valid():
            user_form.save()
            user.username = request.POST.get('username', user.username)
            user.email = request.POST.get('email', user.email)
            user.save()
            messages.success(request, 'User updated successfully.')
            return redirect('admin_dashboard')
    else:
        user_form = ProfileForm(instance=user.profile)
    return render(request, 'core/edit_user.html', {'user_obj': user, 'form': user_form})

@user_passes_test(lambda u: u.is_superuser)
def delete_user(request, user_id):
    user = get_object_or_404(User, pk=user_id)
    if request.method == 'POST':
        user.delete()
        messages.success(request, 'User deleted successfully.')
        return redirect('admin_dashboard')
    return render(request, 'core/delete_user_confirm.html', {'user_obj': user})

@user_passes_test(lambda u: u.is_superuser)
def terminate_user(request, user_id):
    user = get_object_or_404(User, pk=user_id)
    user.profile.terminated = True
    user.profile.save()
    messages.success(request, 'User terminated successfully.')
    return redirect('admin_dashboard')

@user_passes_test(lambda u: u.is_superuser)
def reactivate_user(request, user_id):
    user = get_object_or_404(User, pk=user_id)
    user.profile.terminated = False
    user.profile.save()
    messages.success(request, 'User reactivated successfully.')
    return redirect('admin_dashboard')

@login_required
@safe_view
def register_university(request):
    try:
        if request.method == 'POST':
            form = UniversityForm(request.POST, request.FILES)
            if form.is_valid():
                try:
                    # Validate file upload if provided
                    if 'logo' in request.FILES:
                        validate_file_upload(
                            request.FILES['logo'], 
                            allowed_extensions=['jpg', 'jpeg', 'png', 'gif', 'webp'],
                            max_size_mb=10
                        )
                    
                    university = form.save(commit=False)
                    university.created_by = request.user
                    university.save()
                    messages.success(request, 'University registered successfully!')
                    return redirect('list_universities')
                except DataValidationError as e:
                    messages.error(request, e.user_message)
                except Exception as e:
                    logger.error(f"Error creating university: {str(e)}")
                    raise DatabaseOperationError(
                        f"Database error during university creation: {str(e)}",
                        "Failed to register university. Please try again."
                    )
            else:
                # Handle form validation errors
                for field, errors in form.errors.items():
                    for error in errors:
                        messages.error(request, f"{field}: {error}")
        else:
            form = UniversityForm()
        return render(request, 'core/register_university.html', {'form': form})
    except Exception as e:
        logger.error(f"Unexpected error in register_university: {str(e)}")
        messages.error(request, "An error occurred while registering the university. Please try again.")
        return render(request, 'core/register_university.html', {'form': UniversityForm()})

@login_required
def list_universities(request):
    universities = University.objects.filter(created_by=request.user).order_by('-created_at')
    return render(request, 'core/list_universities.html', {'universities': universities})

@login_required
def register_course(request):
    user_universities = University.objects.filter(created_by=request.user)
    if request.method == 'POST':
        form = CourseForm(request.POST)
        form.fields['university'].queryset = user_universities
        if form.is_valid():
            course = form.save(commit=False)
            course.created_by = request.user
            course.save()
            messages.success(request, 'Course registered successfully!')
            return redirect('list_courses')
    else:
        form = CourseForm()
        form.fields['university'].queryset = user_universities
    return render(request, 'core/register_course.html', {'form': form})

@login_required
def list_courses(request):
    courses = Course.objects.filter(created_by=request.user).order_by('-created_at')
    return render(request, 'core/list_courses.html', {'courses': courses})

@login_required
def register_student(request):
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    if request.method == 'POST':
        form = StudentForm(request.POST, created_by=request.user)
        form.fields['university'].queryset = user_universities
        form.fields['course'].queryset = user_courses
        if form.is_valid():
            try:
                student = form.save(commit=False)
                student.created_by = request.user
                student.save()
                messages.success(request, 'Student registered successfully!')
                return redirect('list_students')
            except Exception as e:
                # Handle potential uniqueness constraint violations gracefully
                messages.error(request, 'A student with identical details already exists.')
        else:
            messages.error(request, 'Please correct the errors below and try again.')
    else:
        form = StudentForm(created_by=request.user)
        form.fields['university'].queryset = user_universities
        form.fields['course'].queryset = user_courses.none()
    return render(request, 'core/register_student.html', {'form': form})

@login_required
@safe_view
def bulk_upload_students(request):
    try:
        user_universities = University.objects.filter(created_by=request.user)
        user_courses = Course.objects.filter(created_by=request.user)
        errors = []
        
        # Log available universities and courses for debugging
        logger.info(f"User {request.user.username} has {user_universities.count()} universities and {user_courses.count()} courses")
        logger.info(f"Universities: {list(user_universities.values_list('name', flat=True))}")
        logger.info(f"Courses: {list(user_courses.values_list('name', flat=True))}")
        
        if request.method == 'POST':
            form = StudentBulkUploadForm(request.POST, request.FILES)
            logger.info(f"Bulk upload POST request received. Files: {request.FILES}")
            logger.info(f"Form is valid: {form.is_valid()}")
            if not form.is_valid():
                logger.error(f"Form errors: {form.errors}")
                for field, field_errors in form.errors.items():
                    for error in field_errors:
                        messages.error(request, f"❌ {field}: {error}")
                return render(request, 'core/bulk_upload_students.html', {'form': form, 'errors': errors})
            
            file = form.cleaned_data['file']
            logger.info(f"Processing file: {file.name}, size: {file.size} bytes")
            try:
                # Validate file upload
                validate_file_upload(
                    file, 
                    allowed_extensions=['xlsx'],
                    max_size_mb=20
                )
                logger.info("File validation passed")
                
                wb = openpyxl.load_workbook(file)
                ws = wb.active
                headers = [cell.value for cell in next(ws.iter_rows(min_row=1, max_row=1))]
                expected_headers = ['student_id', 'full_name', 'class_name', 'shift', 'type', 'university', 'course', 'academic_year']
                logger.info(f"Excel headers found: {headers}")
                logger.info(f"Expected headers: {expected_headers}")
                
                if headers != expected_headers:
                    logger.error(f"Header mismatch: {headers} vs {expected_headers}")
                    raise DataValidationError(
                        f"Invalid headers: {headers}",
                        f"Excel file must have these exact headers: {', '.join(expected_headers)}"
                    )
                
                success_count = 0
                error_count = 0
                total_rows = 0
                students_to_create = []
                
                # First pass: validate all rows
                for i, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                    total_rows += 1
                    logger.info(f"Processing row {i}: {row}")
                    
                    # Skip empty rows
                    if not any(row):
                        logger.info(f"Row {i}: Skipping empty row")
                        continue
                        
                    try:
                        row_data = dict(zip(headers, row))
                        logger.info(f"Row {i} data: {row_data}")
                        
                        # Validate required fields
                        if not row_data.get('student_id') or not row_data.get('full_name'):
                            error_msg = f"Row {i}: Student ID and Full Name are required"
                            errors.append(error_msg)
                            logger.warning(error_msg)
                            error_count += 1
                            continue
                        
                        # Validate university exists
                        try:
                            university = user_universities.get(name=row_data['university'])
                            logger.info(f"Row {i}: Found university: {university.name}")
                        except University.DoesNotExist:
                            error_msg = f"Row {i}: University '{row_data['university']}' not found. Available universities: {list(user_universities.values_list('name', flat=True))}"
                            errors.append(error_msg)
                            logger.warning(error_msg)
                            error_count += 1
                            continue
                        
                        # Validate course exists
                        try:
                            course = user_courses.get(name=row_data['course'], university=university)
                            logger.info(f"Row {i}: Found course: {course.name}")
                        except Course.DoesNotExist:
                            error_msg = f"Row {i}: Course '{row_data['course']}' not found for university '{row_data['university']}'. Available courses: {list(user_courses.filter(university=university).values_list('name', flat=True))}"
                            errors.append(error_msg)
                            logger.warning(error_msg)
                            error_count += 1
                            continue
                        
                        # Validate shift and type
                        if row_data['shift'] not in dict(Student.SHIFT_CHOICES):
                            error_msg = f"Row {i}: Invalid shift '{row_data['shift']}'. Must be one of: {', '.join(dict(Student.SHIFT_CHOICES).keys())}"
                            errors.append(error_msg)
                            logger.warning(error_msg)
                            error_count += 1
                            continue
                            
                        if row_data['type'] not in dict(Student.TYPE_CHOICES):
                            error_msg = f"Row {i}: Invalid type '{row_data['type']}'. Must be one of: {', '.join(dict(Student.TYPE_CHOICES).keys())}"
                            errors.append(error_msg)
                            logger.warning(error_msg)
                            error_count += 1
                            continue
                        
                        # Check for exact duplicate record (all fields match for this creator)
                        academic_year = row_data.get('academic_year', '2024-2025')
                        class_name_val = row_data.get('class_name') or ''
                        dup_filters = {
                            'student_id': row_data['student_id'],
                            'full_name': row_data['full_name'],
                            'class_name': class_name_val,
                            'shift': row_data['shift'],
                            'type': row_data['type'],
                            'university': university,
                            'course': course,
                            'academic_year': academic_year,
                            'created_by': request.user,
                        }
                        if Student.objects.filter(**dup_filters).exists():
                            error_msg = f"Row {i}: An identical student record already exists"
                            errors.append(error_msg)
                            logger.warning(error_msg)
                            error_count += 1
                            continue
                        
                        # Validate academic year format
                        academic_year = row_data.get('academic_year', '2024-2025')
                        if academic_year:
                            # Validate academic year format (e.g., 2024-2025)
                            import re
                            if not re.match(r'^\d{4}-\d{4}$', academic_year):
                                error_msg = f"Row {i}: Invalid academic year format '{academic_year}'. Must be YYYY-YYYY (e.g., 2024-2025)"
                                errors.append(error_msg)
                                logger.warning(error_msg)
                                error_count += 1
                                continue
                            
                            # Check if years are consecutive
                            try:
                                start_year, end_year = academic_year.split('-')
                                if int(end_year) - int(start_year) != 1:
                                    error_msg = f"Row {i}: Invalid academic year '{academic_year}'. End year must be one year after start year"
                                    errors.append(error_msg)
                                    logger.warning(error_msg)
                                    error_count += 1
                                    continue
                            except ValueError:
                                error_msg = f"Row {i}: Invalid academic year format '{academic_year}'"
                                errors.append(error_msg)
                                logger.warning(error_msg)
                                error_count += 1
                                continue
                        
                        # Collect student data for batch creation
                        students_to_create.append({
                            'student_id': row_data['student_id'],
                            'full_name': row_data['full_name'],
                            'class_name': row_data['class_name'] or '',
                            'shift': row_data['shift'],
                            'type': row_data['type'],
                            'university': university,
                            'course': course,
                            'academic_year': academic_year,
                            'created_by': request.user,
                            'row_num': i
                        })
                        logger.info(f"Row {i}: Validated student data for {row_data['full_name']}")
                        
                    except Exception as e:
                        error_msg = f"Row {i}: Unexpected error: {str(e)}"
                        logger.error(error_msg)
                        errors.append(error_msg)
                        error_count += 1
                
                # If any errors found in validation, do NOT save anything (all-or-nothing)
                if error_count > 0 or not students_to_create:
                    logger.warning(f"Bulk upload aborted: {error_count} errors found during validation. 0 saved.")
                    error_message = f'❌ No students were uploaded due to errors. {error_count} errors found.'
                    messages.error(request, error_message)
                    return render(request, 'core/bulk_upload_students.html', {'form': StudentBulkUploadForm(), 'errors': errors})

                # Second pass: Create all validated students in a single transaction (atomic)
                logger.info(f"Attempting to create {len(students_to_create)} students in a single transaction")
                try:
                    with transaction.atomic():
                        objs = []
                        for student_data in students_to_create:
                            data = student_data.copy()
                            data.pop('row_num', None)  # remove helper key
                            objs.append(Student(**data))
                        Student.objects.bulk_create(objs)
                        success_count = len(objs)
                        logger.info(f"Bulk create succeeded for {success_count} students")
                except IntegrityError as e:
                    # Any integrity error should rollback the whole batch
                    logger.error(f"Bulk create failed with IntegrityError: {str(e)}")
                    messages.error(request, '❌ Upload failed due to a data integrity issue. No students were saved.')
                    return render(request, 'core/bulk_upload_students.html', {'form': StudentBulkUploadForm(), 'errors': errors})
                except Exception as e:
                    logger.error(f"Bulk create failed: {str(e)}")
                    messages.error(request, f'❌ Upload failed: {str(e)}')
                    return render(request, 'core/bulk_upload_students.html', {'form': StudentBulkUploadForm(), 'errors': errors})

                # Success (all-or-nothing)
                messages.success(request, f'✅ Students registered successfully! {success_count} students uploaded.')
                return redirect('list_students')
                    
            except DataValidationError as e:
                messages.error(request, f"❌ {e.user_message}")
                logger.error(f"Data validation error in bulk upload: {e.user_message}")
            except Exception as e:
                logger.error(f"Error processing Excel file: {str(e)}")
                messages.error(request, f"❌ Could not process the uploaded file. Error: {str(e)}")
        else:
            form = StudentBulkUploadForm()
            
        return render(request, 'core/bulk_upload_students.html', {'form': form, 'errors': errors})
    except Exception as e:
        logger.error(f"Unexpected error in bulk_upload_students: {str(e)}")
        messages.error(request, f"❌ An error occurred while uploading students: {str(e)}")
        return render(request, 'core/bulk_upload_students.html', {'form': StudentBulkUploadForm(), 'errors': []})

@login_required
def get_courses_for_university(request):
    """AJAX endpoint to get courses for a specific university"""
    university_id = request.GET.get('university_id')
    if university_id:
        courses = Course.objects.filter(university_id=university_id, created_by=request.user)
        course_data = [{'id': course.id, 'name': course.name} for course in courses]
        return JsonResponse({'courses': course_data})
    return JsonResponse({'courses': []})

@login_required
def get_classes_for_course(request):
    """AJAX endpoint to get class names for a specific course"""
    course_id = request.GET.get('course_id')
    if course_id:
        class_names = Student.objects.filter(
            course_id=course_id, 
            created_by=request.user
        ).values_list('class_name', flat=True).distinct().exclude(
            class_name__isnull=True
        ).exclude(class_name__exact='')
        class_data = [{'name': class_name} for class_name in class_names]
        return JsonResponse({'classes': class_data})
    return JsonResponse({'classes': []})

@login_required
def get_academic_years_for_class(request):
    """AJAX endpoint to get academic years for a specific class"""
    course_id = request.GET.get('course_id')
    class_name = request.GET.get('class_name')
    
    students = Student.objects.filter(created_by=request.user)
    
    if course_id:
        students = students.filter(course_id=course_id)
    if class_name:
        students = students.filter(class_name=class_name)
    
    academic_years = students.values_list('academic_year', flat=True).distinct().exclude(
        academic_year__isnull=True
    ).exclude(academic_year__exact='')
    
    year_data = [{'year': year} for year in academic_years]
    return JsonResponse({'academic_years': year_data})

@login_required
def list_students(request):
    students = Student.objects.filter(created_by=request.user)
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    university_id = request.GET.get('university')
    course_id = request.GET.get('course')
    class_name = request.GET.get('class_name')
    shift = request.GET.get('shift')
    type_ = request.GET.get('type')
    student_id = request.GET.get('student_id')
    full_name = request.GET.get('full_name')
    academic_year = request.GET.get('academic_year')
    if university_id:
        students = students.filter(university_id=university_id)
        user_courses = user_courses.filter(university_id=university_id)
    if course_id:
        students = students.filter(course_id=course_id)
    if class_name:
        students = students.filter(class_name__icontains=class_name)
    if shift:
        students = students.filter(shift=shift)
    if type_:
        students = students.filter(type=type_)
    if student_id:
        students = students.filter(student_id__icontains=student_id)
    if full_name:
        students = students.filter(full_name__icontains=full_name)
    if academic_year:
        students = students.filter(academic_year__icontains=academic_year)
    students = students.order_by('full_name')

    # Build available academic years from filtered students
    academic_years_qs = students.values_list('academic_year', flat=True).distinct()
    academic_years = sorted([y for y in academic_years_qs if y])

    # Build class names list for selected course (cascading behavior)
    class_names = []
    if course_id:
        class_names_qs = Student.objects.filter(
            created_by=request.user,
            course_id=course_id
        ).values_list('class_name', flat=True).distinct().exclude(
            class_name__isnull=True
        ).exclude(class_name__exact='')
        class_names = list(class_names_qs)

    # Build class names list for selected course (cascading behavior)
    class_names = []
    if course_id:
        class_names_qs = Student.objects.filter(
            created_by=request.user,
            course_id=course_id
        ).values_list('class_name', flat=True).distinct().exclude(
            class_name__isnull=True
        ).exclude(class_name__exact='')
        class_names = list(class_names_qs)
    return render(request, 'core/list_students.html', {
        'students': students,
        'universities': user_universities,
        'courses': user_courses,
        'selected_university': university_id,
        'selected_course': course_id,
        'class_name': class_name or '',
        'selected_shift': shift,
        'selected_type': type_,
        'shift_choices': Student.SHIFT_CHOICES,
        'type_choices': Student.TYPE_CHOICES,
        'student_id': student_id or '',
        'full_name': full_name or '',
        'selected_academic_year': academic_year or '',
        'academic_years': academic_years,
    })

@login_required
def edit_student(request, student_id):
    student = get_object_or_404(Student, pk=student_id, created_by=request.user)
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    if request.method == 'POST':
        form = StudentForm(request.POST, instance=student, created_by=request.user)
        form.fields['university'].queryset = user_universities
        form.fields['course'].queryset = user_courses
        if form.is_valid():
            try:
                form.save()
                messages.success(request, 'Student updated successfully!')
                return redirect('list_students')
            except Exception:
                messages.error(request, 'A student with identical details already exists.')
        else:
            messages.error(request, 'Please correct the errors below and try again.')
    else:
        form = StudentForm(instance=student, created_by=request.user)
        form.fields['university'].queryset = user_universities
        form.fields['course'].queryset = user_courses.filter(university=student.university)
    return render(request, 'core/edit_student.html', {'form': form, 'student': student})

@login_required
def delete_student(request, student_id):
    student = get_object_or_404(Student, pk=student_id, created_by=request.user)
    if request.method == 'POST':
        student.delete()
        messages.success(request, 'Student deleted successfully!')
        return redirect('list_students')
    return render(request, 'core/delete_student_confirm.html', {'student': student})

@login_required
def export_students_excel(request):
    students = Student.objects.filter(created_by=request.user)
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    university_id = request.GET.get('university')
    course_id = request.GET.get('course')
    class_name = request.GET.get('class_name')
    shift = request.GET.get('shift')
    type_ = request.GET.get('type')
    student_id = request.GET.get('student_id')
    full_name = request.GET.get('full_name')
    academic_year = request.GET.get('academic_year')
    if university_id:
        students = students.filter(university_id=university_id)
        user_courses = user_courses.filter(university_id=university_id)
    if course_id:
        students = students.filter(course_id=course_id)
    if class_name:
        students = students.filter(class_name__icontains=class_name)
    if shift:
        students = students.filter(shift=shift)
    if type_:
        students = students.filter(type=type_)
    if student_id:
        students = students.filter(student_id__icontains=student_id)
    if full_name:
        students = students.filter(full_name__icontains=full_name)
    if academic_year:
        students = students.filter(academic_year__icontains=academic_year)
    students = students.order_by('full_name')

    # Determine filename
    filename = ''
    if university_id:
        try:
            uni_name = user_universities.get(id=university_id).name.replace(' ', '_')
            filename += f'{uni_name}'
        except Exception:
            pass
    if class_name:
        if filename:
            filename += '_'
        filename += f'{class_name.replace(" ", "_")}'
    if not filename:
        filename = 'students'
    filename += '.xlsx'

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Students'
    headers = ['Student ID', 'Full Name', 'Class Name', 'Shift', 'Type', 'University', 'Course', 'Academic Year', 'Registered At']
    ws.append(headers)
    for student in students:
        ws.append([
            student.student_id,
            student.full_name,
            student.class_name,
            student.get_shift_display(),
            student.get_type_display(),
            student.university.name,
            student.course.name,
            student.academic_year,
            student.created_at.strftime('%Y-%m-%d %H:%M'),
        ])
    for col_num in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col_num)].width = 18
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename={filename}'
    wb.save(response)
    return response

@login_required
def create_assignment(request):
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    if request.method == 'POST':
        form = AssignmentForm(request.POST)
        form.fields['university'].queryset = user_universities
        selected_university = request.POST.get('university')
        if selected_university:
            form.fields['course'].queryset = user_courses.filter(university_id=selected_university)
        else:
            # No university selected yet; keep courses empty to avoid confusion
            form.fields['course'].queryset = user_courses.none()
        if form.is_valid():
            assignment = form.save(commit=False)
            assignment.created_by = request.user
            assignment.save()
            messages.success(request, 'Assignment created successfully!')
            return redirect('dashboard')
    else:
        form = AssignmentForm()
        form.fields['university'].queryset = user_universities
        form.fields['course'].queryset = user_courses.none()
    return render(request, 'core/create_assignment.html', {'form': form})

@login_required
def list_assignments(request):
    assignments = Assignment.objects.filter(created_by=request.user)
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    university_id = request.GET.get('university')
    course_id = request.GET.get('course')
    if university_id:
        assignments = assignments.filter(course__university_id=university_id)
        user_courses = user_courses.filter(university_id=university_id)
    if course_id:
        assignments = assignments.filter(course_id=course_id)
    assignments = assignments.order_by('-created_at')
    return render(request, 'core/list_assignments.html', {
        'assignments': assignments,
        'universities': user_universities,
        'courses': user_courses,
        'selected_university': university_id,
        'selected_course': course_id,
    })

@login_required
def view_assignment(request, assignment_id):
    assignment = get_object_or_404(Assignment, pk=assignment_id)
    return render(request, 'core/view_assignment.html', {'assignment': assignment})

@login_required
def edit_assignment(request, assignment_id):
    assignment = get_object_or_404(Assignment, pk=assignment_id, created_by=request.user)
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    if request.method == 'POST':
        form = AssignmentForm(request.POST, instance=assignment)
        form.fields['university'].queryset = user_universities
        selected_university = request.POST.get('university')
        if selected_university:
            form.fields['course'].queryset = user_courses.filter(university_id=selected_university)
        else:
            form.fields['course'].queryset = user_courses.filter(university=assignment.course.university)
        if form.is_valid():
            old_total = assignment.total_marks
            instance = form.save(commit=False)
            new_total = instance.total_marks
            logger.info(f"Editing assignment {assignment.id}: old_total={old_total}, new_total={new_total}")
            with transaction.atomic():
                instance.save()
                if 'rescale_now' in request.POST:
                    # Manual rescale from provided previous total -> new total
                    try:
                        from_total_raw = request.POST.get('from_total', '').strip()
                        if not from_total_raw:
                            messages.error(request, 'Please provide the previous total marks to rescale from.')
                            return redirect('edit_assignment', assignment_id=assignment.id)
                        from_total = float(from_total_raw)
                        if from_total <= 0:
                            messages.error(request, 'Previous total marks must be greater than 0.')
                            return redirect('edit_assignment', assignment_id=assignment.id)
                        total_before = AssignmentSubmission.objects.filter(assignment=instance).count()
                        updated = scale_assignment_scores(instance, from_total, new_total)
                        messages.success(request, f'Rescaled {updated} / {total_before} assignment score(s) from {from_total} to {new_total}.')
                        return redirect('edit_assignment', assignment_id=assignment.id)
                    except ValueError:
                        messages.error(request, 'Invalid previous total marks value.')
                        return redirect('edit_assignment', assignment_id=assignment.id)
                else:
                    # Automatic rescale if total changed
                    if new_total != old_total:
                        total_before = AssignmentSubmission.objects.filter(assignment=instance).count()
                        updated = scale_assignment_scores(instance, old_total, new_total)
                        messages.info(
                            request,
                            f'Total marks changed from {old_total} to {new_total}. Rescaled {updated} / {total_before} student score(s).'
                        )
            messages.success(request, 'Assignment updated successfully!')
            return redirect('list_assignments')
        else:
            # Surface validation errors
            for field, errs in form.errors.items():
                for err in errs:
                    messages.error(request, f"{field}: {err}")
    else:
        form = AssignmentForm(instance=assignment)
        form.fields['university'].queryset = user_universities
        form.fields['course'].queryset = user_courses.filter(university=assignment.course.university)
        form.initial['university'] = assignment.course.university.id
    return render(request, 'core/edit_assignment.html', {'form': form, 'assignment': assignment})

@login_required
def delete_assignment(request, assignment_id):
    assignment = get_object_or_404(Assignment, pk=assignment_id, created_by=request.user)
    if request.method == 'POST':
        assignment.delete()
        messages.success(request, 'Assignment deleted successfully!')
        return redirect('list_assignments')
    return render(request, 'core/delete_assignment_confirm.html', {'assignment': assignment})

@login_required
@safe_view
def register_assignment_scores(request):
    try:
        student_id = request.GET.get('student_id')
        user_universities = University.objects.filter(created_by=request.user)
        university_id = request.GET.get('university')
        course_id = request.GET.get('course')
        class_name = request.GET.get('class_name')
        academic_year = request.GET.get('academic_year')
        assignment_id = request.GET.get('assignment')
        user_courses = Course.objects.filter(created_by=request.user)
        assignments = Assignment.objects.filter(created_by=request.user)
        selected_university = None
        selected_course = None
        selected_class_name = None
        selected_academic_year = None
        selected_assignment = None
        students = []
        scores = {}
        
        try:
            if university_id:
                selected_university = get_object_or_404(University, pk=university_id, created_by=request.user)
                user_courses = user_courses.filter(university=selected_university)
            if course_id:
                selected_course = get_object_or_404(Course, pk=course_id, created_by=request.user)
                assignments = assignments.filter(course=selected_course)
            if academic_year:
                selected_academic_year = academic_year
                assignments = assignments.filter(academic_year=selected_academic_year)
            if class_name:
                selected_class_name = class_name
            if assignment_id:
                selected_assignment = get_object_or_404(Assignment, pk=assignment_id, created_by=request.user)
                # If no academic year explicitly chosen, default to the assignment's academic year
                if not selected_academic_year:
                    selected_academic_year = selected_assignment.academic_year
                # Always filter students to the selected course and academic year to ensure consistency
                students = Student.objects.filter(course=selected_assignment.course)
                if selected_academic_year:
                    students = students.filter(academic_year=selected_academic_year)
                if selected_class_name:
                    students = students.filter(class_name__iexact=selected_class_name)
                if student_id:
                    students = students.filter(student_id__icontains=student_id)
                students = students.order_by('full_name')
                for student in students:
                    sub = AssignmentSubmission.objects.filter(assignment=selected_assignment, student=student).first()
                    scores[student.id] = sub.marks_obtained if sub else ''
        except Exception as e:
            logger.error(f"Error loading assignment scores data: {str(e)}")
            messages.error(request, "Error loading assignment data. Please try again.")
            return redirect('dashboard')
        
        if request.method == 'POST' and selected_assignment:
            is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.POST.get('is_ajax') == '1'
            error_messages = []
            saved_count = 0
            error_count = 0
            
            try:
                for student in students:
                    score = request.POST.get(f'score_{student.id}')
                    try:
                        if score is not None and score != '':
                            # Validate score using Decimal for exact precision
                            from decimal import Decimal, InvalidOperation
                            try:
                                score_val = Decimal(score)
                            except InvalidOperation:
                                error_msg = f"Invalid score format for {student.full_name}. Please enter a valid number."
                                if not is_ajax:
                                    messages.warning(request, error_msg)
                                error_messages.append(error_msg)
                                error_count += 1
                                continue
                            
                            if score_val < 0 or score_val > selected_assignment.total_marks:
                                error_msg = f"Score for {student.full_name} must be between 0 and {selected_assignment.total_marks}"
                                if not is_ajax:
                                    messages.warning(request, error_msg)
                                error_messages.append(error_msg)
                                error_count += 1
                                continue
                            
                            sub, created = AssignmentSubmission.objects.get_or_create(
                                assignment=selected_assignment, student=student,
                                defaults={'created_by': request.user, 'marks_obtained': score_val}
                            )
                            if not created:
                                sub.marks_obtained = score_val
                                sub.save()
                            saved_count += 1
                    except ValueError:
                        error_msg = f"Invalid score format for {student.full_name}. Please enter a valid number."
                        if not is_ajax:
                            messages.warning(request, error_msg)
                        error_messages.append(error_msg)
                        error_count += 1
                        continue
                    except Exception as e:
                        error_msg = f"Error saving score for {student.full_name}"
                        logger.error(f"{error_msg}: {str(e)}")
                        if not is_ajax:
                            messages.warning(request, error_msg)
                        error_messages.append(error_msg)
                        error_count += 1
                        continue
                
                # Handle AJAX response
                if is_ajax:
                    if saved_count > 0:
                        message = f'Assignment scores saved successfully! {saved_count} scores updated.'
                        if error_count > 0:
                            message += f' {error_count} scores had errors and were not saved.'
                        return JsonResponse({
                            'status': 'success',
                            'message': message,
                            'errors': error_messages[:5]  # Return first 5 errors if any
                        })
                    else:
                        return JsonResponse({
                            'status': 'error',
                            'message': 'No scores were saved. Please check your input and try again.',
                            'errors': error_messages[:5]  # Return first 5 errors
                        }, status=400)
                
                # Handle non-AJAX response
                if saved_count > 0:
                    messages.success(request, f'Successfully saved {saved_count} scores.')
                    if error_count > 0:
                        messages.warning(request, f'{error_count} scores had errors and were not saved.')
                else:
                    messages.error(request, 'No scores were saved. Please check your input and try again.')
                
                return redirect(request.path)
                    
            except Exception as e:
                logger.error(f"Error saving assignment scores: {str(e)}")
                error_msg = "Failed to save scores. Please try again."
                if is_ajax:
                    return JsonResponse({
                        'status': 'error',
                        'message': error_msg,
                        'errors': [str(e)]
                    }, status=500)
                else:
                    messages.error(request, error_msg)
                    return redirect(request.path)
        
        # Get unique class names and academic years for the selected course
        class_names = []
        academic_years = []
        if selected_course:
            base_students = Student.objects.filter(course=selected_course)
            class_names = base_students.values_list('class_name', flat=True).distinct()
            academic_years = base_students.values_list('academic_year', flat=True).distinct()
        
        return render(request, 'core/register_assignment_scores.html', {
            'universities': user_universities,
            'courses': user_courses,
            'assignments': assignments,
            'selected_university': selected_university,
            'selected_course': selected_course,
            'selected_class_name': selected_class_name,
            'selected_academic_year': selected_academic_year,
            'selected_assignment': selected_assignment,
            'class_names': class_names,
            'academic_years': academic_years,
            'students': students,
            'scores': scores,
            'student_id': student_id or '',
        })
    except Exception as e:
        logger.error(f"Unexpected error in register_assignment_scores: {str(e)}")
        messages.error(request, "An error occurred while registering assignment scores. Please try again.")
        return redirect('dashboard')

@login_required
def assignment_scores_list(request, assignment_id):
    assignment = get_object_or_404(Assignment, pk=assignment_id)
    
    # Get filter parameters from URL
    class_name = request.GET.get('class_name')
    student_id = request.GET.get('student_id')
    
    # Get ALL students for this assignment's course (ordered A→Z)
    students = Student.objects.filter(course=assignment.course)
    
    # Apply filters to the students
    if class_name:
        students = students.filter(class_name__icontains=class_name)
    if student_id:
        students = students.filter(student_id__icontains=student_id)
    
    # Ensure alphabetical ordering
    students = students.order_by('full_name')

    # Get submissions for this assignment
    submissions = AssignmentSubmission.objects.filter(assignment=assignment).select_related('student')
    
    # Create scores dictionary only for students who have submissions
    scores = {}
    for submission in submissions:
        scores[str(submission.student.student_id)] = submission
    
    return render(request, 'core/assignment_scores_list.html', {
        'assignment': assignment,
        'students': students,
        'scores': scores,
        'class_name': class_name or '',
        'student_id': student_id or '',
    })

@login_required
def download_student_template(request):
    """Download a sample Excel template for bulk student upload"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Students Template"
    
    # Headers
    headers = ['student_id', 'full_name', 'class_name', 'shift', 'type', 'university', 'course', 'academic_year']
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color="CCCCCC", end_color="CCCCCC", fill_type="solid")
    
    # Sample data
    sample_data = [
        ['12345', 'John Doe', '10A', 'morning', 'regular', 'My University', 'Math 101', '2024-2025'],
        ['12346', 'Jane Smith', '10B', 'afternoon', 'regular', 'My University', 'Physics 101', '2024-2025'],
    ]
    
    for row, data in enumerate(sample_data, 2):
        for col, value in enumerate(data, 1):
            ws.cell(row=row, column=col, value=value)
    
    # Set column widths
    for col in range(1, len(headers) + 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 15
    
    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename=student_upload_template.xlsx'
    wb.save(response)
    return response

def home_redirect(request):
    return redirect('login')

def redirect_after_login(request):
    if request.user.is_superuser:
        return redirect('admin_dashboard')
    else:
        return redirect('dashboard')

def custom_404(request, exception):
    """Custom 404 error handler"""
    from .utils import render_error_page, get_error_suggestions
    
    error_suggestions = get_error_suggestions('permission')
    return render_error_page(
        request,
        "Page Not Found",
        "The page you're looking for doesn't exist.",
        "The URL you entered may be incorrect or the page may have been moved.",
        error_suggestions
    )

def custom_500(request):
    """Custom 500 error handler"""
    from .utils import render_error_page, get_error_suggestions
    
    error_suggestions = get_error_suggestions('database')
    return render_error_page(
        request,
        "Server Error",
        "Something went wrong on our end.",
        "We're working to fix the problem. Please try again later.",
        error_suggestions
    )

@login_required
def demo_messages(request):
    """Demo page for the JavaScript message system"""
    return render(request, 'core/demo_messages.html')

# Mid-Exam Views
@login_required
def create_exam(request):
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    if request.method == 'POST':
        form = ExamForm(request.POST)
        form.fields['university'].queryset = user_universities
        selected_university = request.POST.get('university')
        if selected_university:
            form.fields['course'].queryset = user_courses.filter(university_id=selected_university)
        else:
            form.fields['course'].queryset = user_courses.none()
        if form.is_valid():
            exam = form.save(commit=False)
            exam.created_by = request.user
            exam.save()
            messages.success(request, 'Exam created successfully!')
            return redirect('dashboard')
    else:
        form = ExamForm()
        form.fields['university'].queryset = user_universities
        form.fields['course'].queryset = user_courses.none()
    return render(request, 'core/create_exam.html', {'form': form})

@login_required
def list_exams(request):
    exams = Exam.objects.filter(created_by=request.user)
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    university_id = request.GET.get('university')
    course_id = request.GET.get('course')
    exam_type = request.GET.get('exam_type')
    if university_id:
        exams = exams.filter(course__university_id=university_id)
        user_courses = user_courses.filter(university_id=university_id)
    if course_id:
        exams = exams.filter(course_id=course_id)
    if exam_type:
        exams = exams.filter(exam_type=exam_type)
    exams = exams.order_by('-created_at')
    return render(request, 'core/list_exams.html', {
        'exams': exams,
        'universities': user_universities,
        'courses': user_courses,
        'selected_university': university_id,
        'selected_course': course_id,
        'selected_exam_type': exam_type,
    })

@login_required
def view_exam(request, exam_id):
    exam = get_object_or_404(Exam, pk=exam_id)
    return render(request, 'core/view_exam.html', {'exam': exam})

@login_required
def edit_exam(request, exam_id):
    exam = get_object_or_404(Exam, pk=exam_id, created_by=request.user)
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    if request.method == 'POST':
        form = ExamForm(request.POST, instance=exam)
        form.fields['university'].queryset = user_universities
        selected_university = request.POST.get('university')
        if selected_university:
            form.fields['course'].queryset = user_courses.filter(university_id=selected_university)
        else:
            form.fields['course'].queryset = user_courses.filter(university=exam.course.university)
        if form.is_valid():
            old_total = exam.total_marks
            instance = form.save(commit=False)
            new_total = instance.total_marks
            logger.info(f"Editing exam {exam.id}: old_total={old_total}, new_total={new_total}")
            with transaction.atomic():
                instance.save()
                if 'rescale_now' in request.POST:
                    try:
                        from_total_raw = request.POST.get('from_total', '').strip()
                        if not from_total_raw:
                            messages.error(request, 'Please provide the previous total marks to rescale from.')
                            return redirect('edit_exam', exam_id=exam.id)
                        from_total = float(from_total_raw)
                        if from_total <= 0:
                            messages.error(request, 'Previous total marks must be greater than 0.')
                            return redirect('edit_exam', exam_id=exam.id)
                        total_before = ExamSubmission.objects.filter(exam=instance).count()
                        updated = scale_exam_scores(instance, from_total, new_total)
                        messages.success(request, f'Rescaled {updated} / {total_before} exam score(s) from {from_total} to {new_total}.')
                        return redirect('edit_exam', exam_id=exam.id)
                    except ValueError:
                        messages.error(request, 'Invalid previous total marks value.')
                        return redirect('edit_exam', exam_id=exam.id)
                else:
                    # Automatic rescale if total changed
                    if new_total != old_total:
                        total_before = ExamSubmission.objects.filter(exam=instance).count()
                        updated = scale_exam_scores(instance, old_total, new_total)
                        messages.info(
                            request,
                            f'Total marks changed from {old_total} to {new_total}. Rescaled {updated} / {total_before} student score(s).'
                        )
            messages.success(request, 'Exam updated successfully!')
            return redirect('list_exams')
        else:
            for field, errs in form.errors.items():
                for err in errs:
                    messages.error(request, f"{field}: {err}")
    else:
        form = ExamForm(instance=exam)
        form.fields['university'].queryset = user_universities
        form.fields['course'].queryset = user_courses.filter(university=exam.course.university)
        form.initial['university'] = exam.course.university.id
    return render(request, 'core/edit_exam.html', {'form': form, 'exam': exam})

@login_required
def delete_exam(request, exam_id):
    exam = get_object_or_404(Exam, pk=exam_id, created_by=request.user)
    if request.method == 'POST':
        exam.delete()
        messages.success(request, 'Exam deleted successfully!')
        return redirect('list_exams')
    return render(request, 'core/delete_exam_confirm.html', {'exam': exam})

@login_required
@safe_view
def register_exam_scores(request):
    try:
        student_id = request.GET.get('student_id')
        user_universities = University.objects.filter(created_by=request.user)
        university_id = request.GET.get('university')
        course_id = request.GET.get('course')
        class_name = request.GET.get('class_name')
        academic_year = request.GET.get('academic_year')
        exam_id = request.GET.get('exam')
        exam_type = request.GET.get('exam_type')
        user_courses = Course.objects.filter(created_by=request.user)
        exams = Exam.objects.filter(created_by=request.user)
        selected_university = None
        selected_course = None
        selected_class_name = None
        selected_academic_year = None
        selected_exam = None
        students = []
        scores = {}
        
        try:
            if university_id:
                selected_university = get_object_or_404(University, pk=university_id, created_by=request.user)
                user_courses = user_courses.filter(university=selected_university)
            if course_id:
                selected_course = get_object_or_404(Course, pk=course_id, created_by=request.user)
                exams = exams.filter(course=selected_course)
            if exam_type:
                exams = exams.filter(exam_type=exam_type)
            if class_name:
                selected_class_name = class_name
            if academic_year:
                selected_academic_year = academic_year
                exams = exams.filter(academic_year=selected_academic_year)
            if exam_id:
                selected_exam = get_object_or_404(Exam, pk=exam_id, created_by=request.user)
                # If academic year not chosen explicitly, adopt the exam's academic year
                if not selected_academic_year:
                    selected_academic_year = selected_exam.academic_year
                students = Student.objects.filter(course=selected_exam.course)
                if selected_class_name:
                    students = students.filter(class_name__iexact=selected_class_name)
                if selected_academic_year:
                    students = students.filter(academic_year=selected_academic_year)
                if student_id:
                    students = students.filter(student_id__icontains=student_id)
                students = students.order_by('full_name')
                for student in students:
                    sub = ExamSubmission.objects.filter(exam=selected_exam, student=student).first()
                    scores[student.id] = sub.marks_obtained if sub else ''
                
                # Debug logging
                logger.info(f"Register exam scores: Found {len(scores)} existing scores for {len(students)} students")
                logger.info(f"Selected exam: {selected_exam.name} (ID: {selected_exam.id}) created by: {selected_exam.created_by.username}")
                logger.info(f"Current user: {request.user.username}")
        except Exception as e:
            logger.error(f"Error loading exam scores data: {str(e)}")
            messages.error(request, "Error loading exam data. Please try again.")
            return redirect('dashboard')
        
        if request.method == 'POST' and selected_exam:
            try:
                is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.POST.get('is_ajax') == '1'
                error_messages = []
                saved_count = 0
                error_count = 0
                
                for student in students:
                    score = request.POST.get(f'score_{student.id}')
                    try:
                        if score is not None and score != '':
                            # Validate score using Decimal for exact precision
                            from decimal import Decimal, InvalidOperation
                            try:
                                score_val = Decimal(score)
                            except InvalidOperation:
                                error_msg = f"Invalid score format for {student.full_name}. Please enter a valid number."
                                if not is_ajax:
                                    messages.warning(request, error_msg)
                                error_messages.append(error_msg)
                                error_count += 1
                                continue
                            
                            if score_val < 0 or score_val > selected_exam.total_marks:
                                error_msg = f"Score for {student.full_name} must be between 0 and {selected_exam.total_marks}"
                                if not is_ajax:
                                    messages.warning(request, error_msg)
                                error_messages.append(error_msg)
                                error_count += 1
                                continue
                            
                            sub, created = ExamSubmission.objects.get_or_create(
                                exam=selected_exam, student=student,
                                defaults={'created_by': request.user, 'marks_obtained': score_val}
                            )
                            if not created:
                                sub.marks_obtained = score_val
                                sub.save()
                            saved_count += 1
                    except ValueError:
                        error_msg = f"Invalid score format for {student.full_name}. Please enter a valid number."
                        if not is_ajax:
                            messages.warning(request, error_msg)
                        error_messages.append(error_msg)
                        error_count += 1
                        continue
                    except Exception as e:
                        error_msg = f"Error saving score for {student.full_name}"
                        logger.error(f"{error_msg}: {str(e)}")
                        if not is_ajax:
                            messages.warning(request, error_msg)
                        error_messages.append(error_msg)
                        error_count += 1
                        continue
                
                # Always return JSON for AJAX requests
                is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.POST.get('is_ajax') == '1'
                
                if saved_count > 0:
                    message = f'Exam scores saved successfully! {saved_count} scores updated.'
                    if error_count > 0:
                        message += f' {error_count} scores had errors and were not saved.'
                    
                    logger.info(f"Exam scores saved: {saved_count} scores, {error_count} errors")
                    
                    if is_ajax:
                        return JsonResponse({
                            'status': 'success',
                            'message': message,
                            'errors': []
                        })
                    else:
                        messages.success(request, message)
                        return redirect(request.path)
                else:
                    error_message = 'No scores were saved. Please check your input and try again.'
                    if is_ajax:
                        return JsonResponse({
                            'status': 'error',
                            'message': error_message,
                            'errors': []
                        }, status=400)
                    else:
                        messages.error(request, error_message)
                        return redirect(request.path)
                    
                    
            except Exception as e:
                logger.error(f"Error saving exam scores: {str(e)}")
                raise DatabaseOperationError(
                    f"Database error during score saving: {str(e)}",
                    "Failed to save scores. Please try again."
                )
        
        # Get unique class names and academic years for the selected course
        class_names = []
        academic_years = []
        if selected_course:
            class_names = Student.objects.filter(course=selected_course).values_list('class_name', flat=True).distinct()
            academic_years = Student.objects.filter(course=selected_course).values_list('academic_year', flat=True).distinct()
        
        return render(request, 'core/register_exam_scores.html', {
            'universities': user_universities,
            'courses': user_courses,
            'exams': exams,
            'selected_university': selected_university,
            'selected_course': selected_course,
            'selected_class_name': selected_class_name,
            'selected_academic_year': selected_academic_year,
            'academic_years': academic_years,
            'selected_exam': selected_exam,
            'class_names': class_names,
            'students': students,
            'scores': scores,
            'student_id': student_id or '',
            'selected_exam_type': exam_type,
        })
    except Exception as e:
        logger.error(f"Unexpected error in register_exam_scores: {str(e)}")
        messages.error(request, "An error occurred while registering exam scores. Please try again.")
        return redirect('dashboard')

@login_required
@safe_view
def exam_scores_list(request, exam_id):
    exam = get_object_or_404(Exam, pk=exam_id)
    
    # Get filter parameters from URL
    class_name = request.GET.get('class_name')
    academic_year = request.GET.get('academic_year')
    student_id = request.GET.get('student_id')
    
    # Get students for this exam's course created by the current user (ordered A→Z)
    students = Student.objects.filter(course=exam.course, created_by=request.user)
    
    # Apply filters to the students
    if class_name:
        students = students.filter(class_name__iexact=class_name)
    if academic_year:
        students = students.filter(academic_year=academic_year)
    if student_id:
        students = students.filter(student_id__icontains=student_id)
    
    # Get submissions for this exam (all submissions, not filtered by user)
    submissions = ExamSubmission.objects.filter(exam=exam).select_related('student')
    
    # Debug: Check all submissions for this exam regardless of user
    all_submissions = ExamSubmission.objects.filter(exam=exam)
    logger.info(f"All submissions for exam {exam_id}: {all_submissions.count()}")
    logger.info(f"Submissions found: {submissions.count()}")
    logger.info(f"Exam created by: {exam.created_by.username}")
    logger.info(f"Current user: {request.user.username}")
    
    # Create scores dictionary for all students, with submissions for those who have them
    scores = {}
    for student in students:
        submission = submissions.filter(student=student).first()
        if submission:
            scores[str(student.student_id)] = submission
            logger.info(f"Found submission for student {student.student_id}: {submission.marks_obtained}")
        else:
            logger.info(f"No submission found for student {student.student_id}")
    
    # Debug logging
    # Ensure alphabetical ordering
    students = students.order_by('full_name')

    logger.info(f"Exam {exam_id} scores list: Found {len(submissions)} submissions for {students.count()} students")
    logger.info(f"Scores dictionary keys: {list(scores.keys())}")
    logger.info(f"Students found: {[s.student_id for s in students]}")
    logger.info(f"Submissions found: {[s.student.student_id for s in submissions]}")
    
    return render(request, 'core/exam_scores_list.html', {
        'exam': exam,
        'students': students,
        'scores': scores,
        'class_name': class_name or '',
        'academic_year': academic_year or '',
        'student_id': student_id or '',
    })

@login_required
@safe_view
def backup_data(request):
    """Download a ZIP backup (natural keys) of all datasets owned by the current user."""
    user = request.user

    buf = io.BytesIO()
    ts = timezone.now().strftime('%Y%m%d_%H%M%S')
    base = f"backup_{ts}"
    with zipfile.ZipFile(buf, mode='w', compression=zipfile.ZIP_DEFLATED) as zf:
        # Universities
        uni_rows = [
            {
                'name': u.name,
                'address': u.address,
                'description': u.description,
            }
            for u in University.objects.filter(created_by=user)
        ]
        s = io.StringIO(); w = csv.DictWriter(s, fieldnames=['name','address','description']); w.writeheader(); [w.writerow(r) for r in uni_rows]
        zf.writestr(f"{base}/universities/universities.csv", s.getvalue().encode('utf-8'))

        # Courses
        course_rows = [
            {
                'name': c.name,
                'university': c.university.name if c.university else '',
                'description': c.description,
            }
            for c in Course.objects.filter(created_by=user).select_related('university')
        ]
        s = io.StringIO(); w = csv.DictWriter(s, fieldnames=['name','university','description']); w.writeheader(); [w.writerow(r) for r in course_rows]
        zf.writestr(f"{base}/courses/courses.csv", s.getvalue().encode('utf-8'))

        # Students
        student_rows = [
            {
                'student_id': st.student_id,
                'full_name': st.full_name,
                'class_name': st.class_name or '',
                'shift': st.shift or '',
                'type': st.type or '',
                'university': st.university.name if st.university else '',
                'course': st.course.name if st.course else '',
                'academic_year': st.academic_year or '',
            }
            for st in Student.objects.filter(created_by=user).select_related('course','university')
        ]
        s = io.StringIO(); w = csv.DictWriter(s, fieldnames=['student_id','full_name','class_name','shift','type','university','course','academic_year']); w.writeheader(); [w.writerow(r) for r in student_rows]
        zf.writestr(f"{base}/students/students.csv", s.getvalue().encode('utf-8'))

        # Assignments
        assignment_rows = [
            {
                'name': a.name,
                'course': a.course.name if a.course else '',
                'university': a.course.university.name if a.course and a.course.university else '',
                'description': a.description or '',
                'submission_date': a.submission_date.isoformat() if a.submission_date else '',
                'total_marks': a.total_marks,
                'academic_year': a.academic_year or '',
            }
            for a in Assignment.objects.filter(created_by=user).select_related('course','course__university')
        ]
        s = io.StringIO(); w = csv.DictWriter(s, fieldnames=['name','course','university','description','submission_date','total_marks','academic_year']); w.writeheader(); [w.writerow(r) for r in assignment_rows]
        zf.writestr(f"{base}/assignments/assignments.csv", s.getvalue().encode('utf-8'))

        # Assignment Submissions
        a_sub_rows = [
            {
                'assignment': sub.assignment.name,
                'course': sub.assignment.course.name if sub.assignment.course else '',
                'student_id': sub.student.student_id,
                'marks_obtained': sub.marks_obtained,
            }
            for sub in AssignmentSubmission.objects.filter(created_by=user).select_related('assignment','assignment__course','student')
        ]
        s = io.StringIO(); w = csv.DictWriter(s, fieldnames=['assignment','course','student_id','marks_obtained']); w.writeheader(); [w.writerow(r) for r in a_sub_rows]
        zf.writestr(f"{base}/assignment_submissions/assignment_submissions.csv", s.getvalue().encode('utf-8'))

        # Exams
        exam_rows = [
            {
                'name': e.name,
                'course': e.course.name if e.course else '',
                'university': e.course.university.name if e.course and e.course.university else '',
                'exam_type': e.exam_type,
                'total_marks': e.total_marks,
                'exam_date': e.exam_date.isoformat() if e.exam_date else '',
                'academic_year': e.academic_year or '',
            }
            for e in Exam.objects.filter(created_by=user).select_related('course','course__university')
        ]
        s = io.StringIO(); w = csv.DictWriter(s, fieldnames=['name','course','university','exam_type','total_marks','exam_date','academic_year']); w.writeheader(); [w.writerow(r) for r in exam_rows]
        zf.writestr(f"{base}/exams/exams.csv", s.getvalue().encode('utf-8'))

        # Exam Submissions
        e_sub_rows = [
            {
                'exam': sub.exam.name,
                'course': sub.exam.course.name if sub.exam.course else '',
                'student_id': sub.student.student_id,
                'marks_obtained': sub.marks_obtained,
            }
            for sub in ExamSubmission.objects.filter(created_by=user).select_related('exam','exam__course','student')
        ]
        s = io.StringIO(); w = csv.DictWriter(s, fieldnames=['exam','course','student_id','marks_obtained']); w.writeheader(); [w.writerow(r) for r in e_sub_rows]
        zf.writestr(f"{base}/exam_submissions/exam_submissions.csv", s.getvalue().encode('utf-8'))

        # Bonuses
        bonus_rows = [
            {
                'name': b.name,
                'course': b.course.name if b.course else '',
                'university': b.course.university.name if b.course and b.course.university else '',
                'applies_to': b.applies_to,
                'max_bonus': b.max_bonus,
                'bonus_date': b.bonus_date.isoformat() if b.bonus_date else '',
                'academic_year': b.academic_year or '',
                'description': b.description or '',
            }
            for b in Bonus.objects.filter(created_by=user).select_related('course','course__university')
        ]
        s = io.StringIO(); w = csv.DictWriter(s, fieldnames=['name','course','university','applies_to','max_bonus','bonus_date','academic_year','description']); w.writeheader(); [w.writerow(r) for r in bonus_rows]
        zf.writestr(f"{base}/bonuses/bonuses.csv", s.getvalue().encode('utf-8'))

        # Bonus Submissions
        b_sub_rows = [
            {
                'bonus': sub.bonus.name,
                'course': sub.bonus.course.name if sub.bonus.course else '',
                'student_id': sub.student.student_id,
                'points': sub.points,
            }
            for sub in BonusSubmission.objects.filter(created_by=user).select_related('bonus','bonus__course','student')
        ]
        s = io.StringIO(); w = csv.DictWriter(s, fieldnames=['bonus','course','student_id','points']); w.writeheader(); [w.writerow(r) for r in b_sub_rows]
        zf.writestr(f"{base}/bonus_submissions/bonus_submissions.csv", s.getvalue().encode('utf-8'))

    buf.seek(0)
    filename = f"edu_platform_backup_{ts}.zip"
    resp = HttpResponse(buf.getvalue(), content_type='application/zip')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp

@login_required
@safe_view
def import_students_csv(request):
    """Import students from a CSV produced by backup_students().
    Expected headers: student_id, full_name, class_name, shift, type, university, course, academic_year
    """
    if request.method == 'GET':
        return render(request, 'core/import_students_csv.html')

    file = request.FILES.get('file')
    if not file:
        messages.error(request, 'Please upload a CSV file.')
        return redirect('import_students_csv')

    # Parse CSV
    try:
        text_stream = io.TextIOWrapper(file.file, encoding='utf-8')
        reader = csv.DictReader(text_stream)
    except Exception:
        messages.error(request, 'Invalid file format. Please upload a valid CSV.')
        return redirect('import_students_csv')

    created = 0
    updated = 0
    errors = 0
    error_rows = []

    for idx, row in enumerate(reader, start=2):
        try:
            sid = (row.get('student_id') or '').strip()
            fullname = (row.get('full_name') or '').strip()
            class_name = (row.get('class_name') or '').strip()
            shift = (row.get('shift') or '').strip()
            stype = (row.get('type') or '').strip()
            uni_name = (row.get('university') or '').strip()
            course_name = (row.get('course') or '').strip()
            ay = (row.get('academic_year') or '').strip()

            if not sid or not fullname or not course_name or not uni_name:
                raise ValueError('Missing required fields (student_id, full_name, university, course).')

            # Get or create University and Course for this user
            uni, _ = University.objects.get_or_create(
                name=uni_name,
                created_by=request.user,
                defaults={}
            )
            course, _ = Course.objects.get_or_create(
                name=course_name,
                university=uni,
                created_by=request.user,
                defaults={}
            )

            # Create/update Student
            obj, was_created = Student.objects.update_or_create(
                created_by=request.user,
                student_id=sid,
                course=course,
                defaults={
                    'full_name': fullname,
                    'class_name': class_name or None,
                    'shift': shift or None,
                    'type': stype or None,
                    'academic_year': ay or None,
                }
            )
            if was_created:
                created += 1
            else:
                updated += 1
        except Exception as e:
            errors += 1
            error_rows.append({'row': idx, 'error': str(e)})

    # Show result summary
    if created:
        messages.success(request, f'Created {created} students.')
    if updated:
        messages.info(request, f'Updated {updated} students.')
    if errors:
        messages.warning(request, f'{errors} rows had errors and were skipped.')

    return render(request, 'core/import_students_csv.html', {
        'created': created,
        'updated': updated,
        'errors': errors,
        'error_rows': error_rows[:20],
    })

@login_required
@safe_view
def import_backup_zip(request):
    """Import data from a ZIP produced by backup_data().
    Currently imports students along with their university and course.
    Other datasets in the ZIP are safely ignored.
    """
    if request.method == 'GET':
        return render(request, 'core/import_backup_zip.html')

    upload = request.FILES.get('file')
    if not upload:
        messages.error(request, 'Please upload a ZIP file.')
        return redirect('import_backup_zip')

    # Validate ZIP
    try:
        buf = io.BytesIO(upload.read())
        with zipfile.ZipFile(buf) as zf:
            # Locate dataset CSVs inside backup_YYYY.../<dataset>/<dataset>.csv
            def find_path(dataset_name):
                target = f"/{dataset_name}/{dataset_name}.csv"
                for name in zf.namelist():
                    lower = name.lower()
                    if lower.endswith(target) and f"/{dataset_name}/" in lower:
                        return name
                return None

            students_csv_path = find_path('students')
            courses_csv_path = find_path('courses')
            universities_csv_path = find_path('universities')
            assignments_csv_path = find_path('assignments')
            a_submissions_csv_path = find_path('assignment_submissions')
            exams_csv_path = find_path('exams')
            e_submissions_csv_path = find_path('exam_submissions')
            bonuses_csv_path = find_path('bonuses')
            b_submissions_csv_path = find_path('bonus_submissions')

            created = 0
            updated = 0
            errors = 0
            error_rows = []

            if not students_csv_path:
                messages.warning(request, 'No students.csv found in the uploaded backup. Nothing to import.')
            else:
                # Build lookup maps from IDs -> names using exported datasets
                university_id_to_name = {}
                if universities_csv_path:
                    try:
                        with zf.open(universities_csv_path, 'r') as f_uni:
                            uni_reader = csv.DictReader(io.TextIOWrapper(f_uni, encoding='utf-8'))
                            for uni_row in uni_reader:
                                uid = (uni_row.get('id') or '').strip()
                                uname = (uni_row.get('name') or '').strip()
                                if uid:
                                    university_id_to_name[uid] = uname
                    except Exception as e:
                        # Non-fatal; continue without map
                        logger.info('universities.csv read issue: %s', e)

                course_id_to_names = {}
                if courses_csv_path:
                    try:
                        with zf.open(courses_csv_path, 'r') as f_course:
                            course_reader = csv.DictReader(io.TextIOWrapper(f_course, encoding='utf-8'))
                            for c_row in course_reader:
                                cid = (c_row.get('id') or '').strip()
                                cname = (c_row.get('name') or '').strip()
                                uni_id = (c_row.get('university_id') or '').strip()
                                uname = university_id_to_name.get(uni_id, '').strip()
                                if cid:
                                    course_id_to_names[cid] = (cname, uname)
                    except Exception as e:
                        logger.info('courses.csv read issue: %s', e)

                # Import students
                with zf.open(students_csv_path, 'r') as f:
                    text_stream = io.TextIOWrapper(f, encoding='utf-8')
                    reader = csv.DictReader(text_stream)
                    headers = [h.lower() for h in (reader.fieldnames or [])]

                    for idx, row in enumerate(reader, start=2):
                        try:
                            sid = (row.get('student_id') or '').strip()
                            fullname = (row.get('full_name') or '').strip()
                            class_name = (row.get('class_name') or '').strip()
                            shift = (row.get('shift') or '').strip()
                            stype = (row.get('type') or '').strip()
                            ay = (row.get('academic_year') or '').strip()

                            # Two formats supported:
                            # 1) Human-friendly (from backup_students): has 'course' and 'university' names
                            # 2) Raw values (from backup_data): has 'course_id' but not names
                            if 'course' in headers or 'university' in headers:
                                course_name = (row.get('course') or '').strip()
                                uni_name = (row.get('university') or '').strip()
                            else:
                                course_id = (row.get('course_id') or '').strip()
                                course_name, uni_name = course_id_to_names.get(course_id, ('', ''))

                            if not sid or not fullname or not course_name or not uni_name:
                                raise ValueError('Missing required student, course, or university fields.')

                            uni, _ = University.objects.get_or_create(
                                name=uni_name,
                                created_by=request.user,
                                defaults={}
                            )
                            course, _ = Course.objects.get_or_create(
                                name=course_name,
                                university=uni,
                                created_by=request.user,
                                defaults={}
                            )

                            _, was_created = Student.objects.update_or_create(
                                created_by=request.user,
                                student_id=sid,
                                course=course,
                                defaults={
                                    'full_name': fullname,
                                    'class_name': class_name or None,
                                    'shift': shift or None,
                                    'type': stype or None,
                                    'academic_year': ay or None,
                                    'university': uni,
                                }
                            )
                            if was_created:
                                created += 1
                            else:
                                updated += 1
                        except Exception as e:
                            errors += 1
                            error_rows.append({'row': idx, 'error': str(e)})

                # Import assignments
                if assignments_csv_path:
                    with zf.open(assignments_csv_path, 'r') as f_a:
                        a_reader = csv.DictReader(io.TextIOWrapper(f_a, encoding='utf-8'))
                        for row in a_reader:
                            try:
                                a_name = (row.get('name') or '').strip()
                                course_name = (row.get('course') or '').strip()
                                uni_name = (row.get('university') or '').strip()
                                submission_date = (row.get('submission_date') or '').strip()
                                total_marks = row.get('total_marks')
                                description = (row.get('description') or '').strip()
                                ay = (row.get('academic_year') or '').strip()
                                if not a_name or not course_name or not uni_name:
                                    continue
                                uni, _ = University.objects.get_or_create(name=uni_name, created_by=request.user, defaults={})
                                course, _ = Course.objects.get_or_create(name=course_name, university=uni, created_by=request.user, defaults={})
                                defaults = {
                                    'description': description or '',
                                    'submission_date': submission_date or None,
                                    'total_marks': int(total_marks) if str(total_marks).isdigit() else 0,
                                    'academic_year': ay or '',
                                }
                                Assignment.objects.update_or_create(
                                    created_by=request.user,
                                    name=a_name,
                                    course=course,
                                    defaults=defaults
                                )
                            except Exception as e:
                                logger.info('Assignment import issue: %s', e)

                # Import exams
                if exams_csv_path:
                    with zf.open(exams_csv_path, 'r') as f_e:
                        e_reader = csv.DictReader(io.TextIOWrapper(f_e, encoding='utf-8'))
                        for row in e_reader:
                            try:
                                e_name = (row.get('name') or '').strip()
                                course_name = (row.get('course') or '').strip()
                                uni_name = (row.get('university') or '').strip()
                                exam_type = (row.get('exam_type') or '').strip() or 'mid'
                                total_marks = row.get('total_marks')
                                exam_date = (row.get('exam_date') or '').strip()
                                ay = (row.get('academic_year') or '').strip()
                                if not e_name or not course_name or not uni_name:
                                    continue
                                uni, _ = University.objects.get_or_create(name=uni_name, created_by=request.user, defaults={})
                                course, _ = Course.objects.get_or_create(name=course_name, university=uni, created_by=request.user, defaults={})
                                defaults = {
                                    'description': (row.get('description') or '').strip(),
                                    'exam_type': exam_type,
                                    'total_marks': int(total_marks) if str(total_marks).isdigit() else 0,
                                    'exam_date': exam_date or None,
                                    'academic_year': ay or '',
                                }
                                Exam.objects.update_or_create(
                                    created_by=request.user,
                                    name=e_name,
                                    course=course,
                                    defaults=defaults
                                )
                            except Exception as e:
                                logger.info('Exam import issue: %s', e)

                # Import bonuses
                if bonuses_csv_path:
                    with zf.open(bonuses_csv_path, 'r') as f_b:
                        b_reader = csv.DictReader(io.TextIOWrapper(f_b, encoding='utf-8'))
                        for row in b_reader:
                            try:
                                b_name = (row.get('name') or '').strip()
                                course_name = (row.get('course') or '').strip()
                                uni_name = (row.get('university') or '').strip()
                                applies_to = (row.get('applies_to') or '').strip() or 'assignments'
                                max_bonus = row.get('max_bonus')
                                bonus_date = (row.get('bonus_date') or '').strip()
                                ay = (row.get('academic_year') or '').strip()
                                description = (row.get('description') or '').strip()
                                if not b_name or not course_name or not uni_name:
                                    continue
                                uni, _ = University.objects.get_or_create(name=uni_name, created_by=request.user, defaults={})
                                course, _ = Course.objects.get_or_create(name=course_name, university=uni, created_by=request.user, defaults={})
                                defaults = {
                                    'applies_to': applies_to,
                                    'max_bonus': int(max_bonus) if str(max_bonus).isdigit() else 10,
                                    'bonus_date': bonus_date or None,
                                    'academic_year': ay or '',
                                    'description': description or '',
                                }
                                Bonus.objects.update_or_create(
                                    created_by=request.user,
                                    name=b_name,
                                    course=course,
                                    defaults=defaults
                                )
                            except Exception as e:
                                logger.info('Bonus import issue: %s', e)

                # Import assignment submissions
                if a_submissions_csv_path:
                    with zf.open(a_submissions_csv_path, 'r') as f_as:
                        as_reader = csv.DictReader(io.TextIOWrapper(f_as, encoding='utf-8'))
                        for row in as_reader:
                            try:
                                a_name = (row.get('assignment') or '').strip()
                                course_name = (row.get('course') or '').strip()
                                sid = (row.get('student_id') or '').strip()
                                if not a_name or not course_name or not sid:
                                    continue
                                # Resolve course/university via course name (unambiguous per user)
                                course = Course.objects.filter(created_by=request.user, name=course_name).first()
                                assignment = Assignment.objects.filter(created_by=request.user, course=course, name=a_name).first() if course else None
                                student = Student.objects.filter(created_by=request.user, student_id=sid, course=course).first() if course else None
                                if not (assignment and student):
                                    continue
                                AssignmentSubmission.objects.update_or_create(
                                    created_by=request.user,
                                    assignment=assignment,
                                    student=student,
                                    defaults={'marks_obtained': float(row.get('marks_obtained') or 0)}
                                )
                            except Exception as e:
                                logger.info('Assignment submission import issue: %s', e)

                # Import exam submissions
                if e_submissions_csv_path:
                    with zf.open(e_submissions_csv_path, 'r') as f_es:
                        es_reader = csv.DictReader(io.TextIOWrapper(f_es, encoding='utf-8'))
                        for row in es_reader:
                            try:
                                e_name = (row.get('exam') or '').strip()
                                course_name = (row.get('course') or '').strip()
                                sid = (row.get('student_id') or '').strip()
                                if not e_name or not course_name or not sid:
                                    continue
                                course = Course.objects.filter(created_by=request.user, name=course_name).first()
                                exam = Exam.objects.filter(created_by=request.user, course=course, name=e_name).first() if course else None
                                student = Student.objects.filter(created_by=request.user, student_id=sid, course=course).first() if course else None
                                if not (exam and student):
                                    continue
                                ExamSubmission.objects.update_or_create(
                                    created_by=request.user,
                                    exam=exam,
                                    student=student,
                                    defaults={'marks_obtained': float(row.get('marks_obtained') or 0)}
                                )
                            except Exception as e:
                                logger.info('Exam submission import issue: %s', e)

                # Import bonus submissions
                if b_submissions_csv_path:
                    with zf.open(b_submissions_csv_path, 'r') as f_bs:
                        bs_reader = csv.DictReader(io.TextIOWrapper(f_bs, encoding='utf-8'))
                        for row in bs_reader:
                            try:
                                b_name = (row.get('bonus') or '').strip()
                                course_name = (row.get('course') or '').strip()
                                sid = (row.get('student_id') or '').strip()
                                if not b_name or not course_name or not sid:
                                    continue
                                course = Course.objects.filter(created_by=request.user, name=course_name).first()
                                bonus = Bonus.objects.filter(created_by=request.user, course=course, name=b_name).first() if course else None
                                student = Student.objects.filter(created_by=request.user, student_id=sid, course=course).first() if course else None
                                if not (bonus and student):
                                    continue
                                BonusSubmission.objects.update_or_create(
                                    created_by=request.user,
                                    bonus=bonus,
                                    student=student,
                                    defaults={'points': float(row.get('points') or 0)}
                                )
                            except Exception as e:
                                logger.info('Bonus submission import issue: %s', e)

    except zipfile.BadZipFile:
        messages.error(request, 'Invalid ZIP file. Please upload a valid backup ZIP.')
        return redirect('import_backup_zip')
    except Exception as e:
        messages.error(request, 'Failed to import backup. Please verify the file and try again.')
        logger.exception('ZIP import failed: %s', e)
        return redirect('import_backup_zip')

    if 'students_csv_path' in locals():
        if created:
            messages.success(request, f'Created {created} students.')
        if updated:
            messages.info(request, f'Updated {updated} students.')
        if errors:
            messages.warning(request, f'{errors} rows had errors and were skipped.')

    return render(request, 'core/import_backup_zip.html', {
        'created': locals().get('created', 0),
        'updated': locals().get('updated', 0),
        'errors': locals().get('errors', 0),
        'error_rows': locals().get('error_rows', [])[:20],
    })

@login_required
@safe_view
def finalize_course(request):
    """Finalize a course for an academic year by exporting per-student final grades CSV.
    Weights: assignments 30%, mid 30%, final 40%, bonus is added and final capped at 100.
    """
    user = request.user
    universities = University.objects.filter(created_by=user)
    courses = Course.objects.filter(created_by=user)

    if request.method == 'GET':
        # Optional pre-filtering for cascading selects
        uni_id = request.GET.get('university')
        if uni_id:
            try:
                courses = courses.filter(university_id=int(uni_id))
            except (TypeError, ValueError):
                pass
        course_id = request.GET.get('course')
        academic_year = request.GET.get('academic_year')
        # Build academic years list from students in selected course
        academic_years = []
        if course_id:
            academic_years = (Student.objects.filter(created_by=user, course_id=course_id)
                              .values_list('academic_year', flat=True).distinct())
        return render(request, 'core/finalize_course.html', {
            'universities': universities,
            'courses': courses,
            'academic_years': academic_years,
            'selected_university': int(uni_id) if uni_id and uni_id.isdigit() else None,
            'selected_course': int(course_id) if course_id and course_id.isdigit() else None,
            'selected_academic_year': academic_year or '',
        })

    # POST -> generate CSV
    uni_id = request.POST.get('university')
    course_id = request.POST.get('course')
    academic_year = request.POST.get('academic_year')
    try:
        course = Course.objects.get(pk=int(course_id), created_by=user)
    except (Course.DoesNotExist, TypeError, ValueError):
        messages.error(request, 'Invalid course selection.')
        return redirect('finalize_course')
    if not academic_year:
        messages.error(request, 'Please select an academic year.')
        return redirect('finalize_course')

    # Weights
    w_assign = 0.30
    w_mid = 0.30
    w_final = 0.40

    # Students in course/year
    students = Student.objects.filter(created_by=user, course=course, academic_year=academic_year).order_by('full_name')

    # Assignments for course/year
    assignments = Assignment.objects.filter(created_by=user, course=course, academic_year=academic_year)
    assign_total_marks = assignments.aggregate(total=models.Sum('total_marks'))['total'] or 0

    # Mid and Final exams for course/year
    exams = Exam.objects.filter(created_by=user, course=course, academic_year=academic_year)
    mid_exams = exams.filter(exam_type='mid')
    final_exams = exams.filter(exam_type='final')
    mid_total_marks = mid_exams.aggregate(total=models.Sum('total_marks'))['total'] or 0
    final_total_marks = final_exams.aggregate(total=models.Sum('total_marks'))['total'] or 0

    # Build per-student rows
    s = io.StringIO()
    headers = ['student_id', 'full_name', 'assignments', 'mid_exam', 'final_exam', 'bonus', 'total']
    writer = csv.DictWriter(s, fieldnames=headers)
    writer.writeheader()

    for st in students:
        # Assignments obtained
        assign_obtained = 0
        if assign_total_marks > 0:
            sub_qs = AssignmentSubmission.objects.filter(assignment__in=assignments, student=st)
            # sum obtained per submission
            assign_obtained = sub_qs.aggregate(total=models.Sum('marks_obtained'))['total'] or 0
            assign_pct = (assign_obtained / assign_total_marks) * 100
        else:
            assign_pct = 0

        # Mid exams obtained
        if mid_total_marks > 0:
            mid_obtained = (ExamSubmission.objects
                            .filter(exam__in=mid_exams, student=st)
                            .aggregate(total=models.Sum('marks_obtained'))['total'] or 0)
            mid_pct = (mid_obtained / mid_total_marks) * 100
        else:
            mid_pct = 0

        # Final exams obtained
        if final_total_marks > 0:
            final_obtained = (ExamSubmission.objects
                              .filter(exam__in=final_exams, student=st)
                              .aggregate(total=models.Sum('marks_obtained'))['total'] or 0)
            final_pct = (final_obtained / final_total_marks) * 100
        else:
            final_pct = 0

        # Bonus points (sum for course/year)
        bonus_points = (BonusSubmission.objects
                        .filter(bonus__course=course, bonus__academic_year=academic_year, student=st)
                        .aggregate(total=models.Sum('points'))['total'] or 0)

        # Weighted total
        total_score = (assign_pct * w_assign) + (mid_pct * w_mid) + (final_pct * w_final) + bonus_points
        if total_score > 100:
            total_score = 100

        writer.writerow({
            'student_id': st.student_id,
            'full_name': st.full_name,
            'assignments': round(assign_pct * w_assign, 2),
            'mid_exam': round(mid_pct * w_mid, 2),
            'final_exam': round(final_pct * w_final, 2),
            'bonus': round(bonus_points, 2),
            'total': round(total_score, 2),
        })

    content = s.getvalue()
    filename = f"final_{course.name}_{academic_year}_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
    resp = HttpResponse(content, content_type='text/csv')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp
@login_required
@safe_view
def backup_students(request):
    """Download a simple CSV of students for quick sharing/backup."""
    qs = (
        Student.objects
        .filter(created_by=request.user)
        .select_related('course', 'course__university')
        .order_by('full_name')
    )

    headers = [
        'student_id', 'full_name', 'class_name', 'shift', 'type',
        'university', 'course', 'academic_year'
    ]
    s = io.StringIO()
    w = csv.DictWriter(s, fieldnames=headers)
    w.writeheader()
    for st in qs:
        w.writerow({
            'student_id': st.student_id,
            'full_name': st.full_name,
            'class_name': st.class_name or '',
            'shift': st.shift or '',
            'type': st.type or '',
            'university': st.course.university.name if st.course and st.course.university else '',
            'course': st.course.name if st.course else '',
            'academic_year': st.academic_year or '',
        })

    content = s.getvalue()
    filename = f"students_{timezone.now().strftime('%Y%m%d_%H%M%S')}.csv"
    resp = HttpResponse(content, content_type='text/csv')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp
@login_required
def transcript_lookup(request):
    """Step 1: Enter Student ID -> list ALL matching student records so user can pick the exact one"""
    context = {}
    student_id = request.GET.get('student_id') or request.POST.get('student_id')
    student_records = []
    if student_id:
        student_records = (
            Student.objects
            .filter(student_id__iexact=student_id.strip(), created_by=request.user)
            .select_related('course', 'university')
            .order_by('-academic_year', 'course__name', 'class_name')
        )
        if not student_records:
            messages.error(request, 'No student records found for your account with that ID.')
    context.update({
        'student_id': student_id or '',
        'student_records': student_records,
    })
    return render(request, 'core/transcript_lookup.html', context)

@login_required
def transcript_course_detail(request):
    """Step 2: Pick a specific record -> show detailed per-item breakdown and allow sending via email

    Supports two modes for backward-compatibility:
    - New: student_pk (preferred)
    - Legacy: student_id + course_id
    """
    student_pk = request.GET.get('student_pk') or request.POST.get('student_pk')
    student_id = request.GET.get('student_id') or request.POST.get('student_id')
    course_id = request.GET.get('course_id') or request.POST.get('course_id')

    if student_pk:
        student = get_object_or_404(Student, pk=student_pk, created_by=request.user)
        course = student.course
    else:
        if not student_id or not course_id:
            messages.error(request, 'Please select a specific student record.')
            return redirect('transcript_lookup')
        student = get_object_or_404(Student, student_id__iexact=student_id.strip(), created_by=request.user)
        course = get_object_or_404(Course, pk=course_id, created_by=request.user)

    # Gather all assignments and submissions
    assignments = Assignment.objects.filter(course=course, created_by=request.user).order_by('submission_date', 'name')
    a_subs = AssignmentSubmission.objects.filter(assignment__in=assignments, student=student)
    a_map = {sub.assignment_id: sub for sub in a_subs}
    assignment_rows = []
    for a in assignments:
        sub = a_map.get(a.id)
        assignment_rows.append({
            'name': a.name,
            'date': a.submission_date,
            'total': a.total_marks,
            'score': sub.marks_obtained if sub else None,
        })

    # Gather all exams and submissions
    exams = Exam.objects.filter(course=course, created_by=request.user).order_by('exam_date', 'name')
    e_subs = ExamSubmission.objects.filter(exam__in=exams, student=student).select_related('exam')
    e_map = {sub.exam_id: sub for sub in e_subs}
    exam_rows = []
    for e in exams:
        sub = e_map.get(e.id)
        exam_rows.append({
            'name': e.name,
            'type': e.exam_type,
            'date': e.exam_date,
            'total': e.total_marks,
            'score': sub.marks_obtained if sub else None,
        })

    # Handle send via Email or WhatsApp
    if request.method == 'POST' and (request.POST.get('send_email') or request.POST.get('send_transcript')):
        method = (request.POST.get('method') or 'email').lower()
        context_for_body = {
            'student': student,
            'course': course,
            'assignment_rows': assignment_rows,
            'exam_rows': exam_rows,
        }
        text_body = render_to_string('core/email/transcript_course_email.txt', context_for_body)
        html_body = render_to_string('core/email/transcript_course_email.html', context_for_body)

        if method == 'whatsapp':
            phone = (request.POST.get('phone') or '').strip()
            sender_phone = ''
            if hasattr(request.user, 'profile') and getattr(request.user.profile, 'phone_number', None):
                sender_phone = (request.user.profile.phone_number or '').strip()
            if not phone:
                messages.error(request, 'Please enter a valid WhatsApp number (international format).')
                return render(request, 'core/transcript_course_detail.html', {
                    'student': student,
                    'course': course,
                    'assignment_rows': assignment_rows,
                    'exam_rows': exam_rows,
                    'whatsapp_url': None,
                })
            if not sender_phone:
                messages.error(request, 'Please add your phone number in your Profile to send via WhatsApp.')
                return render(request, 'core/transcript_course_detail.html', {
                    'student': student,
                    'course': course,
                    'assignment_rows': assignment_rows,
                    'exam_rows': exam_rows,
                    'whatsapp_url': None,
                })
            # Build WhatsApp deeplink for manual send (no API required)
            normalized_recipient = ''.join(ch for ch in phone if ch.isdigit())
            body_with_from = f"From: {sender_phone}\n\n" + text_body
            wa_url = f"https://wa.me/{normalized_recipient}?text={quote(body_with_from)}"
            messages.success(request, 'Click the button below to send via WhatsApp.')
            return render(request, 'core/transcript_course_detail.html', {
                'student': student,
                'course': course,
                'assignment_rows': assignment_rows,
                'exam_rows': exam_rows,
                'whatsapp_url': wa_url,
            })
        else:
            target_email = (request.POST.get('email') or '').strip()
            if not target_email:
                messages.error(request, 'Please enter a valid email address.')
                return render(request, 'core/transcript_course_detail.html', {
                    'student': student,
                    'course': course,
                    'assignment_rows': assignment_rows,
                    'exam_rows': exam_rows,
                })
            subject = f"Transcript for {student.full_name} - {course.name}"
            profile_gmail = getattr(request.user, 'profile', None) and getattr(request.user.profile, 'gmail', '') or ''
            profile_app_pw = getattr(request.user, 'profile', None) and getattr(request.user.profile, 'app_password', '') or ''
            from_email = settings.DEFAULT_FROM_EMAIL
            try:
                reply_to_list = [profile_gmail] if profile_gmail else None
                if profile_gmail and profile_app_pw:
                    host = getattr(settings, 'EMAIL_HOST', 'smtp.gmail.com')
                    port = int(getattr(settings, 'EMAIL_PORT', 587))
                    use_tls = getattr(settings, 'EMAIL_USE_TLS', True)
                    connection = get_connection(
                        backend='django.core.mail.backends.smtp.EmailBackend',
                        host=host,
                        port=port,
                        username=profile_gmail,
                        password=profile_app_pw,
                        use_tls=use_tls,
                    )
                    effective_from = profile_gmail
                else:
                    connection = get_connection()
                    effective_from = from_email

                msg = EmailMultiAlternatives(subject, text_body, effective_from, [target_email], reply_to=reply_to_list, connection=connection)
                msg.attach_alternative(html_body, 'text/html')
                msg.send()
                messages.success(request, f'Sent successfully to {target_email}.')
            except Exception as e:
                logger.error(f"Email send failed: {e}")
                messages.error(request, f'Failed to send: {e}')
            return redirect(f"{reverse('transcript_course_detail')}?student_id={student_id}&course_id={course_id}")

    return render(request, 'core/transcript_course_detail.html', {
        'student': student,
        'course': course,
        'assignment_rows': assignment_rows,
        'exam_rows': exam_rows,
    })

@login_required
@safe_view
def generate_student_report(request):
    """Generate comprehensive student performance report with Excel export"""
    try:
        logger.info(f"generate_student_report called by user: {request.user.username}")
        
        # Get user's universities and courses
        user_universities = University.objects.filter(created_by=request.user)
        user_courses = Course.objects.filter(created_by=request.user)
        
        logger.info(f"User has {user_universities.count()} universities and {user_courses.count()} courses")
        
        # Get filter parameters
        university_id = request.GET.get('university')
        course_id = request.GET.get('course')
        class_name = request.GET.get('class_name')
        academic_year = request.GET.get('academic_year')
        student_id = request.GET.get('student_id')
        
        logger.info(f"Filters: university={university_id}, course={course_id}, class={class_name}, year={academic_year}, student={student_id}")
        
        # Get filtered students
        students = Student.objects.filter(created_by=request.user)
        
        if university_id:
            students = students.filter(university_id=university_id)
        if course_id:
            students = students.filter(course_id=course_id)
        if class_name:
            students = students.filter(class_name__iexact=class_name)
        if academic_year:
            students = students.filter(academic_year=academic_year)
        if student_id:
            students = students.filter(student_id__icontains=student_id)
        
        logger.info(f"Found {students.count()} students after filtering")
        
        # Server-side cascading filter logic (like assignment score registration)
        available_universities = user_universities
        available_courses = Course.objects.none()  # Start with empty
        available_class_names = []
        available_academic_years = []
        
        # Cascading logic: University -> Course -> Class -> Academic Year
        if university_id:
            # If university is selected, show courses for that university
            available_courses = user_courses.filter(university_id=university_id)
            
            if course_id:
                # If course is selected, show classes for that course
                class_names_qs = Student.objects.filter(
                    created_by=request.user,
                    course_id=course_id
                ).values_list('class_name', flat=True).distinct().exclude(
                    class_name__isnull=True
                ).exclude(class_name__exact='')
                available_class_names = list(class_names_qs)
                
                if class_name:
                    # If class is selected, show academic years for that class
                    academic_years_qs = Student.objects.filter(
                        created_by=request.user,
                        course_id=course_id,
                        class_name=class_name
                    ).values_list('academic_year', flat=True).distinct().exclude(
                        academic_year__isnull=True
                    ).exclude(academic_year__exact='')
                    available_academic_years = list(academic_years_qs)
        
        # Get all assignments, exams, and bonuses for the user
        assignments = Assignment.objects.filter(created_by=request.user)
        exams = Exam.objects.filter(created_by=request.user)
        bonuses = Bonus.objects.filter(created_by=request.user)
        
        # If filters are applied, get only relevant assignments/exams
        if university_id:
            assignments = assignments.filter(course__university_id=university_id)
            exams = exams.filter(course__university_id=university_id)
            bonuses = bonuses.filter(course__university_id=university_id)
        if course_id:
            assignments = assignments.filter(course_id=course_id)
            exams = exams.filter(course_id=course_id)
            bonuses = bonuses.filter(course_id=course_id)
        if academic_year:
            bonuses = bonuses.filter(academic_year=academic_year)
        
        logger.info(f"Found {assignments.count()} assignments, {exams.count()} exams, and {bonuses.count()} bonuses")
        
        # Calculate student performance data
        student_data = []
        for student in students.select_related('university', 'course'):
            # Get assignment submissions for this student
            assignment_submissions = AssignmentSubmission.objects.filter(
                student=student,
                assignment__in=assignments
            ).select_related('assignment')
            
            # Get exam submissions for this student, separated by type
            exam_submissions = ExamSubmission.objects.filter(
                student=student,
                exam__in=exams
            ).select_related('exam')
            
            # Separate mid and final exam submissions
            mid_exam_submissions = [sub for sub in exam_submissions if sub.exam.exam_type == 'mid']
            final_exam_submissions = [sub for sub in exam_submissions if sub.exam.exam_type == 'final']
            
            # Calculate assignment total
            assignment_total = sum(sub.marks_obtained for sub in assignment_submissions if sub.marks_obtained is not None)
            # Get assignment max from all assignments for this student's course, not just submissions
            student_assignments = assignments.filter(course=student.course)
            assignment_max = sum(assignment.total_marks for assignment in student_assignments)
            
            # Calculate mid-exam total
            mid_exam_total = sum(sub.marks_obtained for sub in mid_exam_submissions if sub.marks_obtained is not None)
            # Get mid exam max from all mid exams for this student's course, not just submissions
            student_mid_exams = exams.filter(course=student.course, exam_type='mid')
            mid_exam_max = sum(exam.total_marks for exam in student_mid_exams)
            
            # Calculate final exam total (separate from mid-exam)
            final_exam_total = sum(sub.marks_obtained for sub in final_exam_submissions if sub.marks_obtained is not None)
            # Get final exam max from all final exams for this student's course, not just submissions
            student_final_exams = exams.filter(course=student.course, exam_type='final')
            final_exam_max = sum(exam.total_marks for exam in student_final_exams)
            
            # Apply deficit-capped bonuses per bucket (assignments, mid, final)
            bonus_sums = BonusSubmission.objects.filter(
                student=student,
                bonus__in=bonuses
            ).values('bonus__applies_to').annotate(total=Sum('points'))

            bonus_map = {row['bonus__applies_to']: float(row['total'] or 0) for row in bonus_sums}

            # Assignments bucket
            if assignment_max > 0:
                gap = max(0.0, float(assignment_max) - float(assignment_total))
                applied = min(bonus_map.get('assignments', 0.0), gap)
                assignment_total += applied

            # Mid-exam bucket
            if mid_exam_max > 0:
                gap = max(0.0, float(mid_exam_max) - float(mid_exam_total))
                applied = min(bonus_map.get('mid', 0.0), gap)
                mid_exam_total += applied

            # Final-exam bucket
            if final_exam_max > 0:
                gap = max(0.0, float(final_exam_max) - float(final_exam_total))
                applied = min(bonus_map.get('final', 0.0), gap)
                final_exam_total += applied

            # Calculate grand total after bonuses
            grand_total = assignment_total + mid_exam_total + final_exam_total
            grand_max = assignment_max + mid_exam_max + final_exam_max
            
            # Calculate percentages
            assignment_percentage = (assignment_total / assignment_max * 100) if assignment_max > 0 else 0
            mid_exam_percentage = (mid_exam_total / mid_exam_max * 100) if mid_exam_max > 0 else 0
            final_exam_percentage = (final_exam_total / final_exam_max * 100) if final_exam_max > 0 else 0
            grand_percentage = (grand_total / grand_max * 100) if grand_max > 0 else 0
            
            student_data.append({
                'student': student,
                'assignment_total': assignment_total,
                'assignment_max': assignment_max,
                'assignment_percentage': round(assignment_percentage, 2),
                'mid_exam_total': mid_exam_total,
                'mid_exam_max': mid_exam_max,
                'mid_exam_percentage': round(mid_exam_percentage, 2),
                'final_exam_total': final_exam_total,
                'final_exam_max': final_exam_max,
                'final_exam_percentage': round(final_exam_percentage, 2),
                'grand_total': grand_total,
                'grand_max': grand_max,
                'grand_percentage': round(grand_percentage, 2),
            })
        
        logger.info(f"Processed {len(student_data)} students for report")
        
        # Handle Excel export
        if request.GET.get('export') == 'excel':
            logger.info("Exporting to Excel...")
            return export_student_report_excel(request, student_data)
        
        # Get selected objects for template
        selected_university_obj = None
        selected_course_obj = None
        
        if university_id:
            try:
                selected_university_obj = get_object_or_404(University, pk=university_id, created_by=request.user)
            except:
                pass
        if course_id:
            try:
                selected_course_obj = get_object_or_404(Course, pk=course_id, created_by=request.user)
            except:
                pass
        
        context = {
            'students': student_data,
            'universities': available_universities,
            'courses': available_courses,
            'class_names': available_class_names,
            'academic_years': available_academic_years,
            'selected_university': selected_university_obj,
            'selected_course': selected_course_obj,
            'selected_class_name': class_name,
            'selected_academic_year': academic_year,
            'selected_student_id': student_id,
            'user_name': f"{request.user.first_name} {request.user.last_name}".strip() or request.user.username,
        }
        
        logger.info("Rendering student report template...")
        return render(request, 'core/student_report.html', context)
        
    except Exception as e:
        logger.error(f"Error generating student report: {str(e)}")
        messages.error(request, f"❌ Error generating report: {str(e)}")
        return redirect('dashboard')


@login_required
def export_student_report_excel(request, student_data):
    """Export student report to Excel with custom headers and specific columns"""
    try:
        logger.info(f"export_student_report_excel called with {len(student_data)} students")
        
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
        from django.http import HttpResponse
        import io
        
        # Create workbook and worksheet
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Student Performance Report"
        
        # Get user profile information
        try:
            profile = request.user.profile
            user_full_name = f"{profile.first_name} {profile.last_name}".strip()
            if not user_full_name:
                user_full_name = request.user.username
        except:
            user_full_name = request.user.username
        
        logger.info(f"Creating Excel report for user: {user_full_name}")
        
        # Get filter information for headers
        university_name = ""
        course_name = ""
        class_name = ""
        
        if student_data:
            # Get info from first student (assuming filtered data is consistent)
            first_student = student_data[0]['student']
            university_name = first_student.university.name
            course_name = first_student.course.name
            class_name = first_student.class_name or ""
        
        # Define styles
        header_font = Font(bold=True, color="FFFFFF")
        header_fill = PatternFill(start_color="366092", end_color="366092", fill_type="solid")
        info_font = Font(bold=True, color="000000")
        info_fill = PatternFill(start_color="E3F2FD", end_color="E3F2FD", fill_type="solid")
        border = Border(
            left=Side(style='thin'),
            right=Side(style='thin'),
            top=Side(style='thin'),
            bottom=Side(style='thin')
        )
        
        # Add header information rows
        current_row = 1
        
        # University row
        ws.cell(row=current_row, column=1, value="University:").font = info_font
        ws.cell(row=current_row, column=1).fill = info_fill
        ws.cell(row=current_row, column=2, value=university_name).font = info_font
        ws.merge_cells(f'B{current_row}:F{current_row}')
        current_row += 1
        
        # Course row
        ws.cell(row=current_row, column=1, value="Course:").font = info_font
        ws.cell(row=current_row, column=1).fill = info_fill
        ws.cell(row=current_row, column=2, value=course_name).font = info_font
        ws.merge_cells(f'B{current_row}:F{current_row}')
        current_row += 1
        
        # Generated by row
        ws.cell(row=current_row, column=1, value="Generated by:").font = info_font
        ws.cell(row=current_row, column=1).fill = info_fill
        ws.cell(row=current_row, column=2, value=user_full_name).font = info_font
        ws.merge_cells(f'B{current_row}:F{current_row}')
        current_row += 1
        
        # Class name row
        ws.cell(row=current_row, column=1, value="Class Name:").font = info_font
        ws.cell(row=current_row, column=1).fill = info_fill
        ws.cell(row=current_row, column=2, value=class_name).font = info_font
        ws.merge_cells(f'B{current_row}:F{current_row}')
        current_row += 2  # Add extra space before data table
        
        # Calculate total marks for headers (get from first student data if available)
        assignment_max_total = 0
        mid_exam_max_total = 0
        final_exam_max_total = 0
        grand_max_total = 0
        
        if student_data:
            # Get maximum marks from first student (all students should have same max values)
            first_data = student_data[0]
            assignment_max_total = first_data['assignment_max']
            mid_exam_max_total = first_data['mid_exam_max']
            final_exam_max_total = first_data['final_exam_max']
            grand_max_total = first_data['grand_max']
        
        # Set up column headers with total marks included
        headers = [
            'Student ID', 'Full Name', 
            f'Assignments & Quizzes ({assignment_max_total})', 
            f'Mid Exam ({mid_exam_max_total})', 
            f'Final Exam ({final_exam_max_total})', 
            f'Total ({grand_max_total})'
        ]
        
        # Write column headers
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=current_row, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = border
            cell.alignment = Alignment(horizontal='center', vertical='center')
        
        current_row += 1
        
        # Sort and group student data: Regular students first (A-Z), then recourse students (A-Z)
        regular_students = []
        recourse_students = []
        
        for data in student_data:
            student = data['student']
            if student.type == 'regular':
                regular_students.append(data)
            elif student.type == 'recourse':
                recourse_students.append(data)
            else:
                # Handle other types (upgrade, etc.) - put with regular students
                regular_students.append(data)
        
        # Sort both groups alphabetically by full name
        regular_students.sort(key=lambda x: x['student'].full_name.lower())
        recourse_students.sort(key=lambda x: x['student'].full_name.lower())
        
        # Write regular students first
        if regular_students:
            for data in regular_students:
                student = data['student']
                
                # Student ID
                ws.cell(row=current_row, column=1, value=student.student_id).border = border
                
                # Full Name
                ws.cell(row=current_row, column=2, value=student.full_name).border = border
                
                # Assignments & Quizzes (Only student's score)
                ws.cell(row=current_row, column=3, value=f"{data['assignment_total']:.1f}").border = border
                
                # Mid Exam (Only student's score)
                ws.cell(row=current_row, column=4, value=f"{data['mid_exam_total']:.1f}").border = border
                
                # Final Exam (Only student's score)
                ws.cell(row=current_row, column=5, value=f"{data['final_exam_total']:.1f}").border = border
                
                # Total (Only student's score)
                ws.cell(row=current_row, column=6, value=f"{data['grand_total']:.1f}").border = border
                
                current_row += 1
        
        # Add blank row separator if both groups exist
        if regular_students and recourse_students:
            current_row += 1  # Skip a row
        
        # Write recourse students
        if recourse_students:
            for data in recourse_students:
                student = data['student']
                
                # Student ID
                ws.cell(row=current_row, column=1, value=student.student_id).border = border
                
                # Full Name
                ws.cell(row=current_row, column=2, value=student.full_name).border = border
                
                # Assignments & Quizzes (Only student's score)
                ws.cell(row=current_row, column=3, value=f"{data['assignment_total']:.1f}").border = border
                
                # Mid Exam (Only student's score)
                ws.cell(row=current_row, column=4, value=f"{data['mid_exam_total']:.1f}").border = border
                
                # Final Exam (Only student's score)
                ws.cell(row=current_row, column=5, value=f"{data['final_exam_total']:.1f}").border = border
                
                # Total (Only student's score)
                ws.cell(row=current_row, column=6, value=f"{data['grand_total']:.1f}").border = border
                
                current_row += 1
        
        # Auto-adjust column widths
        for column in ws.columns:
            max_length = 0
            column_letter = get_column_letter(column[0].column)
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width
        
        # Create response
        response = HttpResponse(
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename="student_filtered_report_{user_full_name.replace(" ", "_")}.xlsx"'
        
        logger.info("Saving Excel file to response...")
        
        # Save to response
        wb.save(response)
        
        logger.info("Excel export completed successfully")
        return response
        
    except Exception as e:
        logger.error(f"Error exporting Excel report: {str(e)}")
        messages.error(request, f"❌ Error exporting Excel file: {str(e)}")
        return redirect('generate_student_report')


@login_required
@safe_view
def create_bonus(request):
    user_universities = University.objects.filter(created_by=request.user)
    if request.method == 'POST':
        # Copy POST to safely inject defaults
        post_data = request.POST.copy()
        if not post_data.get('academic_year'):
            from datetime import date
            today = date.today()
            start_year = today.year if today.month >= 9 else today.year - 1
            post_data['academic_year'] = f"{start_year}-{start_year+1}"
        form = BonusForm(post_data)
        # Limit university choices to user's
        form.fields['university'].queryset = user_universities
        # Ensure course queryset matches posted university if provided
        uni_val = request.POST.get('university')
        if uni_val:
            try:
                form.fields['course'].queryset = Course.objects.filter(university_id=int(uni_val)).order_by('name')
            except (TypeError, ValueError):
                pass
        if form.is_valid():
            # Debug values
            try:
                logger.info(f"create_bonus POST academic_year raw: {post_data.get('academic_year')}")
            except Exception:
                pass
            cleaned_year = (form.cleaned_data.get('academic_year') or '').strip()
            if not cleaned_year:
                # compute default again as fallback
                from datetime import date
                today = date.today()
                start_year = today.year if today.month >= 9 else today.year - 1
                cleaned_year = f"{start_year}-{start_year+1}"

            bonus = form.save(commit=False)
            # Force non-null, non-empty year
            bonus.academic_year = cleaned_year
            bonus.created_by = request.user
            bonus.save()
            messages.success(request, 'Bonus created successfully!')
            return redirect('list_bonuses')
        else:
            # Show detailed field errors to the user
            for field, errs in form.errors.items():
                for err in errs:
                    messages.error(request, f"{field}: {err}")
            messages.error(request, 'Please correct the errors below.')
    else:
        # Bind GET so selecting a university repopulates courses
        form = BonusForm(request.GET or None)
        form.fields['university'].queryset = user_universities
    return render(request, 'core/create_bonus.html', {'form': form})


@login_required
def list_bonuses(request):
    bonuses = Bonus.objects.filter(created_by=request.user).select_related('course')
    # Optional filters
    university_id = request.GET.get('university')
    course_id = request.GET.get('course')
    academic_year = request.GET.get('academic_year')

    if university_id:
        bonuses = bonuses.filter(course__university_id=university_id)
    if course_id:
        bonuses = bonuses.filter(course_id=course_id)
    if academic_year:
        bonuses = bonuses.filter(academic_year=academic_year)

    bonuses = bonuses.order_by('-bonus_date')
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)
    # Cascade: limit courses to selected university if provided
    if university_id:
        user_courses = user_courses.filter(university_id=university_id)

    # Build available academic years from already-filtered bonuses
    available_years = bonuses.values_list('academic_year', flat=True).distinct()
    available_years = sorted([y for y in available_years if y])

    # Coerce selected values for template comparisons
    try:
        selected_university_int = int(university_id) if university_id else None
    except (TypeError, ValueError):
        selected_university_int = None
    try:
        selected_course_int = int(course_id) if course_id else None
    except (TypeError, ValueError):
        selected_course_int = None
    return render(request, 'core/list_bonuses.html', {
        'bonuses': bonuses,
        'universities': user_universities,
        'courses': user_courses,
        'available_years': available_years,
        'selected_university': selected_university_int,
        'selected_course': selected_course_int,
        'academic_year': academic_year or '',
    })

@login_required
@safe_view
def register_bonus_scores(request):
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)

    university_id = request.GET.get('university') or request.POST.get('university')
    course_id = request.GET.get('course') or request.POST.get('course')
    class_name = request.GET.get('class_name') or request.POST.get('class_name')
    student_id_query = request.GET.get('student_id') or request.POST.get('student_id')
    academic_year = request.GET.get('academic_year') or request.POST.get('academic_year')
    bonus_id = request.GET.get('bonus') or request.POST.get('bonus')

    students = Student.objects.filter(created_by=request.user)
    bonuses = Bonus.objects.filter(created_by=request.user)

    if university_id:
        user_courses = user_courses.filter(university_id=university_id)
        students = students.filter(university_id=university_id)
        bonuses = bonuses.filter(course__university_id=university_id)
    if course_id:
        students = students.filter(course_id=course_id)
        bonuses = bonuses.filter(course_id=course_id)
    if class_name:
        students = students.filter(class_name=class_name)
    # Optional student_id filter (icontains)
    if student_id_query:
        students = students.filter(student_id__icontains=student_id_query)
    if academic_year:
        students = students.filter(academic_year=academic_year)
        bonuses = bonuses.filter(academic_year=academic_year)

    students = students.order_by('full_name')

    selected_bonus = None
    if bonus_id:
        try:
            selected_bonus = bonuses.get(pk=int(bonus_id))
        except (Bonus.DoesNotExist, TypeError, ValueError):
            selected_bonus = None

    # If a bonus is selected but no academic_year chosen, default to the bonus's academic year
    if selected_bonus and not academic_year:
        academic_year = selected_bonus.academic_year
        if academic_year:
            students = students.filter(academic_year=academic_year)
            bonuses = bonuses.filter(academic_year=academic_year)

    if request.method == 'POST' and selected_bonus:
        updated = 0
        for student in students:
            key = f"points_{student.id}"
            if key in request.POST:
                raw = request.POST.get(key)
                if raw is None or raw == "":
                    continue
                try:
                    pts = float(raw)
                except ValueError:
                    continue
                if pts < 0:
                    pts = 0
                if pts > selected_bonus.max_bonus:
                    pts = selected_bonus.max_bonus
                BonusSubmission.objects.update_or_create(
                    bonus=selected_bonus,
                    student=student,
                    defaults={'points': pts, 'created_by': request.user}
                )
                updated += 1
        messages.success(request, f"Saved scores for {updated} students.")
        return HttpResponseRedirect(request.get_full_path())

    # Prefill existing scores for selected bonus
    scores = {}
    if selected_bonus:
        existing = BonusSubmission.objects.filter(
            bonus=selected_bonus,
            student__in=students
        ).values('student_id', 'points')
        for row in existing:
            scores[row['student_id']] = row['points']

    # Build class names list for selected course (cascading behavior)
    class_names = []
    if course_id:
        class_names_qs = Student.objects.filter(
            created_by=request.user,
            course_id=course_id
        ).values_list('class_name', flat=True).distinct().exclude(
            class_name__isnull=True
        ).exclude(class_name__exact='')
        class_names = list(class_names_qs)

    # Safely convert selected IDs for template comparisons
    try:
        sel_uni = int(university_id) if university_id else None
    except (TypeError, ValueError):
        sel_uni = None
    try:
        sel_course = int(course_id) if course_id else None
    except (TypeError, ValueError):
        sel_course = None

    # Build available academic years from the filtered bonuses
    available_years = bonuses.values_list('academic_year', flat=True).distinct()
    available_years = sorted([y for y in available_years if y])

    context = {
        'universities': user_universities,
        'courses': user_courses,
        'students': students,
        'bonuses': bonuses.order_by('-bonus_date'),
        'available_years': available_years,
        'class_names': class_names,
        'scores': scores,
        'selected_university': sel_uni,
        'selected_course': sel_course,
        'selected_class_name': class_name or '',
        'selected_academic_year': academic_year or '',
        'student_id': student_id_query or '',
        'selected_bonus': selected_bonus,
    }
    return render(request, 'core/register_bonus_scores.html', context)


@login_required
def view_bonus(request, bonus_id):
    bonus = get_object_or_404(Bonus, pk=bonus_id, created_by=request.user)
    return render(request, 'core/view_bonus.html', {'bonus': bonus})


@login_required
def edit_bonus(request, bonus_id):
    bonus = get_object_or_404(Bonus, pk=bonus_id, created_by=request.user)
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)

    if request.method == 'POST':
        old_max = bonus.max_bonus
        form = BonusForm(request.POST, instance=bonus)
        form.fields['university'].queryset = user_universities
        # Cascade: set course queryset to chosen university
        uni_val = request.POST.get('university')
        if uni_val:
            try:
                form.fields['course'].queryset = Course.objects.filter(university_id=int(uni_val)).order_by('name')
            except (TypeError, ValueError):
                pass
        if form.is_valid():
            obj = form.save(commit=False)
            # ensure academic_year not blank
            cleaned_year = (form.cleaned_data.get('academic_year') or '').strip()
            if not cleaned_year:
                from datetime import date
                today = date.today()
                start_year = today.year if today.month >= 9 else today.year - 1
                cleaned_year = f"{start_year}-{start_year+1}"
            obj.academic_year = cleaned_year
            obj.created_by = request.user
            obj.save()
            # Rescale existing submissions if max_bonus changed, using helper (always, like exams)
            new_max = obj.max_bonus
            if old_max and new_max and new_max != old_max:
                updated = scale_bonus_scores(obj, old_max, new_max)
                if updated:
                    messages.info(request, f"Rescaled {updated} existing bonus submissions to new max {new_max}.")
            messages.success(request, 'Bonus updated successfully!')
            return redirect('list_bonuses')
        else:
            for field, errs in form.errors.items():
                for err in errs:
                    messages.error(request, f"{field}: {err}")
    else:
        form = BonusForm(instance=bonus)
        form.fields['university'].queryset = user_universities
        # pre-populate cascading course list
        form.fields['course'].queryset = user_courses.filter(university=bonus.course.university)
        form.initial['university'] = bonus.course.university.id
    return render(request, 'core/edit_bonus.html', {'form': form, 'bonus': bonus})


@login_required
def delete_bonus(request, bonus_id):
    bonus = get_object_or_404(Bonus, pk=bonus_id, created_by=request.user)
    if request.method == 'POST':
        bonus.delete()
        messages.success(request, 'Bonus deleted successfully!')
        return redirect('list_bonuses')
    return render(request, 'core/delete_bonus_confirm.html', {'bonus': bonus})


@login_required
@safe_view
def review_courses(request):
    """Review courses page: filter students and analyze marks for exams, assignments, and quizzes.

    Filters: university, course, class_name, academic_year, exam/assignment/quiz
    Analytics: highest and lowest scoring students, interval filtering, overall stats (count, mean, min, max)
    """
    # Base querysets scoped to user
    user_universities = University.objects.filter(created_by=request.user)
    user_courses = Course.objects.filter(created_by=request.user)

    # Read filters (GET only)
    university_id = request.GET.get('university')
    course_id = request.GET.get('course')
    class_name = request.GET.get('class_name')
    academic_year = request.GET.get('academic_year')
    exam_id = request.GET.get('exam')
    assignment_id = request.GET.get('assignment')
    analysis_type = request.GET.get('analysis_type', 'exam')  # exam, assignments_quizzes, overall

    # Optional analytics parameters
    try:
        top_n = int(request.GET.get('top_n') or 10)
    except (TypeError, ValueError):
        top_n = 10
    try:
        bottom_n = int(request.GET.get('bottom_n') or 10)
    except (TypeError, ValueError):
        bottom_n = 10
    min_score_raw = request.GET.get('min_score')
    max_score_raw = request.GET.get('max_score')
    try:
        min_score = float(min_score_raw) if min_score_raw not in (None, '') else None
    except ValueError:
        min_score = None
    try:
        max_score = float(max_score_raw) if max_score_raw not in (None, '') else None
    except ValueError:
        max_score = None

    # Students base (for auxiliary lists)
    students = Student.objects.filter(created_by=request.user)
    if university_id:
        students = students.filter(university_id=university_id)
        user_courses = user_courses.filter(university_id=university_id)
    if course_id:
        students = students.filter(course_id=course_id)
    if class_name:
        students = students.filter(class_name=class_name)
    if academic_year:
        students = students.filter(academic_year=academic_year)

    # Exams list (filtered by selections)
    exams = Exam.objects.filter(created_by=request.user)
    if university_id:
        exams = exams.filter(course__university_id=university_id)
    if course_id:
        exams = exams.filter(course_id=course_id)
    if academic_year:
        exams = exams.filter(academic_year=academic_year)
    exams = exams.order_by('-exam_date')

    # Assignments list (filtered by selections) - used for both assignments and quizzes
    assignments = Assignment.objects.filter(created_by=request.user)
    if university_id:
        assignments = assignments.filter(course__university_id=university_id)
    if course_id:
        assignments = assignments.filter(course_id=course_id)
    if academic_year:
        assignments = assignments.filter(academic_year=academic_year)
    assignments = assignments.order_by('-submission_date')

    # Available years list derived from students in scope
    available_years = students.values_list('academic_year', flat=True).distinct()
    available_years = sorted([y for y in available_years if y])

    # Distinct classes for selected course
    class_names = []
    if course_id:
        class_names_qs = Student.objects.filter(
            created_by=request.user,
            course_id=course_id,
        ).values_list('class_name', flat=True).distinct().exclude(
            class_name__isnull=True
        ).exclude(class_name__exact='')
        class_names = list(class_names_qs)

    # Selected exam/assignment and its submissions
    selected_exam = None
    selected_assignment = None
    exam_subs = ExamSubmission.objects.none()
    assignment_subs = AssignmentSubmission.objects.none()
    
    if analysis_type == 'exam' and exam_id:
        try:
            selected_exam = exams.get(pk=int(exam_id))
        except (Exam.DoesNotExist, TypeError, ValueError):
            selected_exam = None
    if selected_exam:
        exam_subs = ExamSubmission.objects.filter(
            exam=selected_exam,
            student__in=students
        ).select_related('student').order_by('-marks_obtained')
    
    elif analysis_type == 'assignments_quizzes' and assignment_id:
        try:
            selected_assignment = assignments.get(pk=int(assignment_id))
        except (Assignment.DoesNotExist, TypeError, ValueError):
            selected_assignment = None
        if selected_assignment:
            assignment_subs = AssignmentSubmission.objects.filter(
                assignment=selected_assignment,
                student__in=students
            ).select_related('student').order_by('-marks_obtained')

    # Analytics
    top_students = []
    bottom_students = []
    interval_students = []
    stats = {
        'count': 0,
        'mean': None,
        'min': None,
        'max': None,
    }
    
    # Overall course analysis
    overall_stats = {
        'total_students': students.count(),
        'total_assignments': 0,
        'total_exams': 0,
        'avg_assignment_score': None,
        'avg_exam_score': None,
        'overall_avg': None,
    }
    
    if analysis_type == 'overall' and course_id:
        # Calculate overall course statistics
        course_assignments = assignments.filter(course_id=course_id)
        course_exams = exams.filter(course_id=course_id)
        
        overall_stats['total_assignments'] = course_assignments.count()
        overall_stats['total_exams'] = course_exams.count()
        
        # Calculate average scores per student, then average those student averages
        from django.db.models import Avg, Count, Min, Max
        
        # Get all assignment submissions
        all_assignment_subs = AssignmentSubmission.objects.filter(
            assignment__in=course_assignments,
            student__in=students
        ).select_related('student')
        
        # Get all exam submissions  
        all_exam_subs = ExamSubmission.objects.filter(
            exam__in=course_exams,
            student__in=students
        ).select_related('student')
        
        # Calculate student-wise averages for assignments
        student_assignment_averages = {}
        for sub in all_assignment_subs:
            student_id = sub.student.id
            if student_id not in student_assignment_averages:
                student_assignment_averages[student_id] = {'total': 0, 'count': 0}
            student_assignment_averages[student_id]['total'] += sub.marks_obtained
            student_assignment_averages[student_id]['count'] += 1
        
        # Calculate student-wise averages for exams
        student_exam_averages = {}
        for sub in all_exam_subs:
            student_id = sub.student.id
            if student_id not in student_exam_averages:
                student_exam_averages[student_id] = {'total': 0, 'count': 0}
            student_exam_averages[student_id]['total'] += sub.marks_obtained
            student_exam_averages[student_id]['count'] += 1
        
        # Calculate average assignment score per student
        assignment_student_averages = []
        for student_id, data in student_assignment_averages.items():
            if data['count'] > 0:
                avg = data['total'] / data['count']
                assignment_student_averages.append(avg)
        
        # Calculate average exam score per student
        exam_student_averages = []
        for student_id, data in student_exam_averages.items():
            if data['count'] > 0:
                avg = data['total'] / data['count']
                exam_student_averages.append(avg)
        
        # Calculate overall averages
        assignment_avg = sum(assignment_student_averages) / len(assignment_student_averages) if assignment_student_averages else None
        exam_avg = sum(exam_student_averages) / len(exam_student_averages) if exam_student_averages else None
        
        overall_stats['avg_assignment_score'] = assignment_avg
        overall_stats['avg_exam_score'] = exam_avg
        
        # Calculate weighted overall average
        if assignment_avg is not None and exam_avg is not None:
            # Simple average of the two student averages
            overall_stats['overall_avg'] = (assignment_avg + exam_avg) / 2
        elif assignment_avg is not None:
            overall_stats['overall_avg'] = assignment_avg
        elif exam_avg is not None:
            overall_stats['overall_avg'] = exam_avg
        else:
            overall_stats['overall_avg'] = None
        
        # Calculate overall course student performance
        # Get all submissions for the course
        all_assignment_subs = AssignmentSubmission.objects.filter(
            assignment__in=course_assignments,
            student__in=students
        ).select_related('student')
        
        all_exam_subs = ExamSubmission.objects.filter(
            exam__in=course_exams,
            student__in=students
        ).select_related('student')
        
        # Calculate student-wise overall performance first
        student_performance = {}
        
        # Process assignment submissions
        for sub in all_assignment_subs:
            student_id = sub.student.id
            if student_id not in student_performance:
                student_performance[student_id] = {
                    'student': sub.student,
                    'assignment_total': 0,
                    'exam_total': 0,
                    'total_marks': 0,
                    'assignment_count': 0,
                    'exam_count': 0,
                    'total_count': 0,
                    'scores': []
                }
            student_performance[student_id]['assignment_total'] += sub.marks_obtained
            student_performance[student_id]['assignment_count'] += 1
            student_performance[student_id]['total_marks'] += sub.marks_obtained
            student_performance[student_id]['total_count'] += 1
            student_performance[student_id]['scores'].append(sub.marks_obtained)
        
        # Process exam submissions
        for sub in all_exam_subs:
            student_id = sub.student.id
            if student_id not in student_performance:
                student_performance[student_id] = {
                    'student': sub.student,
                    'assignment_total': 0,
                    'exam_total': 0,
                    'total_marks': 0,
                    'assignment_count': 0,
                    'exam_count': 0,
                    'total_count': 0,
                    'scores': []
                }
            student_performance[student_id]['exam_total'] += sub.marks_obtained
            student_performance[student_id]['exam_count'] += 1
            student_performance[student_id]['total_marks'] += sub.marks_obtained
            student_performance[student_id]['total_count'] += 1
            student_performance[student_id]['scores'].append(sub.marks_obtained)
        
        if student_performance:
            # Calculate overall statistics from student total marks (assignments + exams)
            student_totals = []
            for student_id, data in student_performance.items():
                student_totals.append(data['total_marks'])
            
            if student_totals:
                from django.db.models import Avg, Min, Max, Count
                overall_mean = sum(student_totals) / len(student_totals)
                overall_min = min(student_totals)
                overall_max = max(student_totals)
                
                stats.update({
                    'count': len(student_totals),
                    'mean': overall_mean,
                    'min': overall_min,
                    'max': overall_max,
                })
            
            # Calculate total marks and averages for each student
            student_averages = []
            for student_id, data in student_performance.items():
                avg_score = data['total_marks'] / data['total_count'] if data['total_count'] > 0 else 0
                student_averages.append({
                    'student': data['student'],
                    'average_score': avg_score,
                    'total_marks': data['total_marks'],
                    'assignment_total': data['assignment_total'],
                    'exam_total': data['exam_total'],
                    'assignment_count': data['assignment_count'],
                    'exam_count': data['exam_count'],
                    'submission_count': data['total_count']
                })
            
            # Sort by average score
            student_averages.sort(key=lambda x: x['average_score'], reverse=True)
            
            # Top and bottom students
            top_students = student_averages[:max(top_n, 0)]
            bottom_students = student_averages[-max(bottom_n, 0):] if bottom_n > 0 else []
            bottom_students.reverse()  # Show lowest first
            
            # Interval students
            interval_students = []
            if min_score is not None or max_score is not None:
                for student_data in student_averages:
                    avg_score = student_data['average_score']
                    if min_score is not None and avg_score < min_score:
                        continue
                    if max_score is not None and avg_score > max_score:
                        continue
                    interval_students.append(student_data)
            else:
                interval_students = student_averages
    
    if selected_exam and analysis_type == 'exam':
        from django.db.models import Avg, Min, Max, Count
        agg = exam_subs.aggregate(
            count=Count('id'),
            mean=Avg('marks_obtained'),
            min=Min('marks_obtained'),
            max=Max('marks_obtained'),
        )
        stats.update(agg)
        # Top/Bottom
        top_students = list(exam_subs[:max(top_n, 0)])
        bottom_students = list(exam_subs.order_by('marks_obtained')[:max(bottom_n, 0)])
        # Interval
        interval_qs = exam_subs
        if min_score is not None:
            interval_qs = interval_qs.filter(marks_obtained__gte=min_score)
        if max_score is not None:
            interval_qs = interval_qs.filter(marks_obtained__lte=max_score)
        interval_students = list(interval_qs)
    
    elif selected_assignment and analysis_type == 'assignments_quizzes':
        from django.db.models import Avg, Min, Max, Count
        agg = assignment_subs.aggregate(
            count=Count('id'),
            mean=Avg('marks_obtained'),
            min=Min('marks_obtained'),
            max=Max('marks_obtained'),
        )
        stats.update(agg)
        # Top/Bottom
        top_students = list(assignment_subs[:max(top_n, 0)])
        bottom_students = list(assignment_subs.order_by('marks_obtained')[:max(bottom_n, 0)])
        # Interval
        interval_qs = assignment_subs
        if min_score is not None:
            interval_qs = interval_qs.filter(marks_obtained__gte=min_score)
        if max_score is not None:
            interval_qs = interval_qs.filter(marks_obtained__lte=max_score)
        interval_students = list(interval_qs)

    # Selected IDs for template comparisons
    try:
        sel_uni = int(university_id) if university_id else None
    except (TypeError, ValueError):
        sel_uni = None
    try:
        sel_course = int(course_id) if course_id else None
    except (TypeError, ValueError):
        sel_course = None
    try:
        sel_exam = int(exam_id) if exam_id else None
    except (TypeError, ValueError):
        sel_exam = None
    try:
        sel_assignment = int(assignment_id) if assignment_id else None
    except (TypeError, ValueError):
        sel_assignment = None

    context = {
        'universities': user_universities,
        'courses': user_courses,
        'class_names': class_names,
        'available_years': available_years,
        'exams': exams,
        'assignments': assignments,
        'analysis_type': analysis_type,
        'selected_university': sel_uni,
        'selected_course': sel_course,
        'selected_class_name': class_name or '',
        'selected_academic_year': academic_year or '',
        'selected_exam': sel_exam,
        'selected_assignment': sel_assignment,
        'students_count': students.count(),
        'top_students': top_students,
        'bottom_students': bottom_students,
        'interval_students': interval_students,
        'stats': stats,
        'overall_stats': overall_stats,
        'top_n': top_n,
        'bottom_n': bottom_n,
        'min_score': min_score_raw or '',
        'max_score': max_score_raw or '',
        'selected_exam_obj': selected_exam,
        'selected_assignment_obj': selected_assignment,
    }
    return render(request, 'core/review_courses.html', context)
