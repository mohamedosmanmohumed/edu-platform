from django import forms
from django.contrib.auth.models import User
from django.utils import timezone
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm as BaseUserCreationForm
from django.contrib.auth import get_user_model
from django.core.validators import validate_email
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError
from .models import Profile, University, Course, Student, Assignment, Exam, Announcement, AssignmentSubmission, Bonus
import re

class ProfileForm(forms.ModelForm):
    first_name = forms.CharField(max_length=100, required=False, widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(max_length=100, required=False, widget=forms.TextInput(attrs={'class': 'form-control'}))
    address = forms.CharField(widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}), required=False)
    phone_number = forms.CharField(max_length=20, required=False, widget=forms.TextInput(attrs={'class': 'form-control'}))
    profile_photo = forms.ImageField(required=False, widget=forms.FileInput(attrs={'class': 'form-control'}))
    gmail = forms.EmailField(required=False, widget=forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'your_gmail@gmail.com'}), help_text='Used as sender/reply-to for transcripts')
    app_password = forms.CharField(required=False, widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Gmail app password'}), help_text='Only needed if you want to send from your own Gmail account')

    class Meta:
        model = Profile
        fields = ['first_name', 'last_name', 'profile_photo', 'address', 'phone_number', 'gmail', 'app_password']
    
    def clean_phone_number(self):
        phone = self.cleaned_data.get('phone_number')
        if phone:
            # Remove all non-digit characters
            phone_clean = re.sub(r'\D', '', phone)
            if len(phone_clean) < 10:
                raise ValidationError("Phone number must have at least 10 digits.")
            if len(phone_clean) > 15:
                raise ValidationError("Phone number is too long.")
        return phone
    
    def clean_profile_photo(self):
        photo = self.cleaned_data.get('profile_photo')
        if photo:
            # Check file size (5MB limit)
            if photo.size > 5 * 1024 * 1024:
                raise ValidationError("Image file size must be less than 5MB.")
            
            # Check file extension
            allowed_extensions = ['jpg', 'jpeg', 'png', 'gif']
            file_extension = photo.name.split('.')[-1].lower()
            if file_extension not in allowed_extensions:
                raise ValidationError(f"Only {', '.join(allowed_extensions)} files are allowed.")
        
        return photo

class UserCreationForm(BaseUserCreationForm):
    email = forms.EmailField(
        required=True,
        help_text='Required. Enter a valid email address.',
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your email address',
            'autocomplete': 'email'
        })
    )
    
    class Meta:
        model = get_user_model()
        fields = ('username', 'email', 'password1', 'password2')
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Choose a username',
            'autocomplete': 'username',
            'autofocus': True
        })
        self.fields['password1'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Create a password',
            'autocomplete': 'new-password'
        })
        self.fields['password2'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Confirm password',
            'autocomplete': 'new-password'
        })
    
    def clean_email(self):
        email = self.cleaned_data.get('email')
        if get_user_model().objects.filter(email=email).exists():
            raise forms.ValidationError('This email is already in use. Please use a different email.')
        return email
    
    def clean_username(self):
        username = self.cleaned_data.get('username')
        if get_user_model().objects.filter(username__iexact=username).exists():
            raise forms.ValidationError('A user with that username already exists.')
        return username

class CustomAuthenticationForm(AuthenticationForm):
    remember_me = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input me-2'}),
        label='Remember me'
    )
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({
            'class': 'form-control', 
            'placeholder': 'Enter your username or email',
            'autofocus': True
        })
        self.fields['password'].widget.attrs.update({
            'class': 'form-control', 
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password'
        })
    
    def clean_username(self):
        username = self.cleaned_data.get('username')
        if '@' in username:
            from django.contrib.auth import get_user_model
            User = get_user_model()
            try:
                username = User.objects.get(email=username).username
            except User.DoesNotExist:
                pass
        return username
        
    def confirm_login_allowed(self, user):
        if hasattr(user, 'profile') and user.profile.terminated:
            raise forms.ValidationError(
                _('Your account has been suspended due to unpaid dues. Please pay your bill to reactivate your account. For assistance, contact: 4008657'),
                code='terminated',
            )
        super().confirm_login_allowed(user)

class CustomPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['old_password'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Enter current password',
            'autocomplete': 'current-password'
        })
        self.fields['new_password1'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Enter new password',
            'autocomplete': 'new-password'
        })
        self.fields['new_password2'].widget.attrs.update({
            'class': 'form-control',
            'placeholder': 'Confirm new password',
            'autocomplete': 'new-password'
        })
    
    error_messages = {
        'password_incorrect': 'Your old password was entered incorrectly. Please enter it again.',
        'password_mismatch': 'The two password fields didn\'t match.',
        'password_too_common': 'This password is too common. Please choose a stronger password.',
        'password_entirely_numeric': 'Your password can\'t be entirely numeric.',
        'password_too_similar': 'Your password is too similar to your username or other personal information.',
        'password_too_short': 'This password is too short. It must contain at least 8 characters.',
    }


class UniversityForm(forms.ModelForm):
    class Meta:
        model = University
        fields = ['name', 'address', 'description', 'logo']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'location': forms.TextInput(attrs={'class': 'form-control'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
        }

class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ['name', 'description', 'university']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'university': forms.Select(attrs={'class': 'form-control'}),
        }

class StudentForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        # Accept created_by to scope duplicate checks to the current user
        self.created_by = kwargs.pop('created_by', None)
        super().__init__(*args, **kwargs)

    class Meta:
        model = Student
        fields = ['student_id', 'full_name', 'class_name', 'shift', 'type', 'university', 'course', 'academic_year']
        widgets = {
            'student_id': forms.TextInput(attrs={'class': 'form-control'}),
            'full_name': forms.TextInput(attrs={'class': 'form-control'}),
            'class_name': forms.TextInput(attrs={'class': 'form-control'}),
            'shift': forms.Select(attrs={'class': 'form-control'}),
            'type': forms.Select(attrs={'class': 'form-control'}),
            'university': forms.Select(attrs={'class': 'form-control'}),
            'course': forms.Select(attrs={'class': 'form-control'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-control'}),
        }
    
    def clean_student_id(self):
        student_id = self.cleaned_data.get('student_id')
        if student_id:
            # Allow duplicate student_id; duplicates are only blocked when ALL fields match
            return student_id.strip()
        return student_id
    
    def clean_full_name(self):
        full_name = self.cleaned_data.get('full_name')
        if full_name:
            # Check for valid characters (letters, spaces, hyphens, apostrophes)
            if not re.match(r'^[a-zA-Z\s\-\']+$', full_name):
                raise ValidationError("Name can only contain letters, spaces, hyphens, and apostrophes.")
            
            # Check minimum length
            if len(full_name.strip()) < 2:
                raise ValidationError("Name must be at least 2 characters long.")
        
        return full_name
    
    def clean_academic_year(self):
        academic_year = self.cleaned_data.get('academic_year')
        if academic_year:
            # Validate academic year format (e.g., 2024-2025)
            if not re.match(r'^\d{4}-\d{4}$', academic_year):
                raise ValidationError("Academic year must be in format YYYY-YYYY (e.g., 2024-2025).")
            
            # Check if years are consecutive
            try:
                start_year, end_year = academic_year.split('-')
                if int(end_year) - int(start_year) != 1:
                    raise ValidationError("End year must be one year after start year.")
            except ValueError:
                raise ValidationError("Invalid academic year format.")
        
        return academic_year

    def clean(self):
        cleaned = super().clean()
        # Prevent exact duplicates per creator
        created_by = self.created_by or (self.instance.created_by if self.instance and self.instance.pk else None)
        if created_by:
            filters = {
                'student_id': cleaned.get('student_id'),
                'full_name': cleaned.get('full_name'),
                'class_name': cleaned.get('class_name') or '',
                'shift': cleaned.get('shift'),
                'type': cleaned.get('type'),
                'university': cleaned.get('university'),
                'course': cleaned.get('course'),
                'academic_year': cleaned.get('academic_year'),
                'created_by': created_by,
            }
            if all(v is not None for k, v in filters.items() if k not in ['class_name']):
                qs = Student.objects.filter(**filters)
                if self.instance.pk:
                    qs = qs.exclude(pk=self.instance.pk)
                if qs.exists():
                    raise ValidationError("An identical student record already exists for you.")
        return cleaned

class StudentBulkUploadForm(forms.Form):
    file = forms.FileField(
        label='Excel File (.xlsx)', 
        widget=forms.FileInput(attrs={'class': 'form-control', 'accept': '.xlsx'}),
        help_text='Upload an Excel file (.xlsx) with student data'
    )
    
    def clean_file(self):
        file = self.cleaned_data.get('file')
        if file:
            # Check file extension
            if not file.name.endswith('.xlsx'):
                raise ValidationError("Please upload an Excel file (.xlsx)")
            
            # Check file size (max 20MB)
            if file.size > 20 * 1024 * 1024:
                raise ValidationError("File size must be less than 20MB")
            
            # Check if file is empty
            if file.size == 0:
                raise ValidationError("The uploaded file is empty")
        
        return file

class AssignmentForm(forms.ModelForm):
    university = forms.ModelChoiceField(queryset=University.objects.none(), required=True, widget=forms.Select(attrs={'class': 'form-control'}))
    class Meta:
        model = Assignment
        fields = ['university', 'course', 'name', 'description', 'submission_date', 'total_marks', 'academic_year']
        widgets = {
            'course': forms.Select(attrs={'class': 'form-control'}),
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'submission_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'total_marks': forms.NumberInput(attrs={'class': 'form-control'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-control'}),
        }
    
    def clean_total_marks(self):
        total_marks = self.cleaned_data.get('total_marks')
        if total_marks is not None:
            if total_marks <= 0:
                raise ValidationError("Total marks must be greater than 0.")
            if total_marks > 1000:
                raise ValidationError("Total marks cannot exceed 1000.")
        return total_marks
    
    def clean_submission_date(self):
        submission_date = self.cleaned_data.get('submission_date')
        if submission_date:
            from django.utils import timezone
            today = timezone.now().date()
            # Allow past date if it's the same as the existing instance value (editing other fields)
            if submission_date < today:
                if not self.instance or not self.instance.pk or submission_date != self.instance.submission_date:
                    raise ValidationError("Submission date cannot be in the past.")
        return submission_date
    
    def clean_academic_year(self):
        academic_year = self.cleaned_data.get('academic_year')
        if academic_year:
            # Validate academic year format (e.g., 2024-2025)
            if not re.match(r'^\d{4}-\d{4}$', academic_year):
                raise ValidationError("Academic year must be in format YYYY-YYYY (e.g., 2024-2025).")
            
            # Check if years are consecutive
            try:
                start_year, end_year = academic_year.split('-')
                if int(end_year) - int(start_year) != 1:
                    raise ValidationError("End year must be one year after start year.")
            except ValueError:
                raise ValidationError("Invalid academic year format.")
        
        return academic_year

class ExamForm(forms.ModelForm):
    university = forms.ModelChoiceField(queryset=University.objects.none(), required=True, 
                                      widget=forms.Select(attrs={'class': 'form-control'}))
    
    class Meta:
        model = Exam
        fields = ['name', 'course', 'description', 'exam_type', 'total_marks', 'exam_date', 'academic_year']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'course': forms.Select(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'exam_type': forms.Select(attrs={'class': 'form-control'}),
            'total_marks': forms.NumberInput(attrs={'class': 'form-control'}),
            'exam_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 2024-2025'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['course'].queryset = Course.objects.none()
        
        if 'university' in self.data:
            try:
                university_id = int(self.data.get('university'))
                self.fields['course'].queryset = Course.objects.filter(university_id=university_id).order_by('name')
            except (ValueError, TypeError):
                pass
        elif self.instance.pk and getattr(self.instance, 'course', None):
            self.fields['course'].queryset = Course.objects.filter(university=self.instance.course.university).order_by('name')
            self.fields['university'].initial = self.instance.course.university


class AssignmentSubmissionForm(forms.ModelForm):
    class Meta:
        model = AssignmentSubmission
        fields = ['marks_obtained']
        widgets = {
            'marks_obtained': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': '0.01',
                'min': '0',
            })
        }
    
    def __init__(self, *args, **kwargs):
        self.assignment = kwargs.pop('assignment', None)
        self.student = kwargs.pop('student', None)
        super().__init__(*args, **kwargs)
        if self.assignment:
            self.fields['marks_obtained'].widget.attrs['max'] = str(self.assignment.total_marks)
    
    def clean_marks_obtained(self):
        marks = self.cleaned_data.get('marks_obtained')
        if marks is not None and self.assignment:
            if marks < 0 or marks > self.assignment.total_marks:
                raise forms.ValidationError(
                    f'Score must be between 0 and {self.assignment.total_marks}.'
                )
        return marks


class AnnouncementForm(forms.ModelForm):
    title = forms.CharField(
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter announcement title',
        }),
        help_text='A clear and concise title for your announcement'
    )
    content = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 8,
            'placeholder': 'Write your announcement here...',
        }),
        help_text='You can use markdown to format your announcement'
    )
    target_audience = forms.ChoiceField(
        choices=Announcement.TARGET_AUDIENCE_CHOICES,
        widget=forms.RadioSelect(attrs={'class': 'form-radio h-4 w-4 text-accent focus:ring-accent border-gray-300'}),
        initial='all',
        help_text='Select who should see this announcement'
    )
    is_published = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'form-checkbox h-4 w-4 text-accent focus:ring-accent border-gray-300 rounded'})
    )
    
    class Meta:
        model = Announcement
        fields = ['title', 'content', 'target_audience', 'is_published']
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields['is_published'].initial = self.instance.is_published
    
    def clean_title(self):
        title = self.cleaned_data.get('title', '').strip()
        if not title:
            raise forms.ValidationError('Title is required')
        if len(title) < 5:
            raise forms.ValidationError('Title is too short (minimum 5 characters)')
        if len(title) > 200:
            raise forms.ValidationError('Title is too long (maximum 200 characters)')
        return title
    
    def clean_content(self):
        content = self.cleaned_data.get('content', '').strip()
        if not content:
            raise forms.ValidationError('Content is required')
        if len(content) < 10:
            raise forms.ValidationError('Content is too short (minimum 10 characters)')
        if len(content) > 10000:
            raise forms.ValidationError('Content is too long (maximum 10,000 characters)')
        return content

class BonusForm(forms.ModelForm):
    university = forms.ModelChoiceField(queryset=University.objects.none(), required=True,
                                      widget=forms.Select(attrs={'class': 'form-control'}))

    class Meta:
        model = Bonus
        fields = ['name', 'course', 'description', 'applies_to', 'max_bonus', 'bonus_date', 'academic_year']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'course': forms.Select(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'applies_to': forms.Select(attrs={'class': 'form-control'}),
            'max_bonus': forms.NumberInput(attrs={'class': 'form-control'}),
            'bonus_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
            'academic_year': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., 2024-2025'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['course'].queryset = Course.objects.none()
        # Academic year should be required at the form level
        self.fields['academic_year'].required = True
        if 'university' in self.data:
            try:
                university_id = int(self.data.get('university'))
                self.fields['course'].queryset = Course.objects.filter(university_id=university_id).order_by('name')
            except (ValueError, TypeError):
                pass
        elif self.instance.pk and getattr(self.instance, 'course', None):
            self.fields['course'].queryset = Course.objects.filter(university=self.instance.course.university).order_by('name')
            self.fields['university'].initial = self.instance.course.university

        # Prefill academic_year with a default if not provided
        if not self.data.get('academic_year') and not self.initial.get('academic_year') and not (self.instance and getattr(self.instance, 'academic_year', None)):
            from datetime import date
            today = date.today()
            start_year = today.year if today.month >= 9 else today.year - 1
            end_year = start_year + 1
            self.fields['academic_year'].initial = f"{start_year}-{end_year}"

    def clean_max_bonus(self):
        val = self.cleaned_data.get('max_bonus')
        if val is not None:
            if val < 0:
                raise ValidationError('Max bonus cannot be negative')
            if val > 1000:
                raise ValidationError('Max bonus cannot exceed 1000')
        return val

    def clean_academic_year(self):
        academic_year = (self.cleaned_data.get('academic_year') or '').strip()
        # If user left it blank or whitespace, set to sensible default
        if not academic_year:
            from datetime import date
            today = date.today()
            start_year = today.year if today.month >= 9 else today.year - 1
            academic_year = f"{start_year}-{start_year+1}"

        if academic_year:
            if not re.match(r'^\d{4}-\d{4}$', academic_year):
                raise ValidationError("Academic year must be in format YYYY-YYYY (e.g., 2024-2025).")
            try:
                start_year, end_year = academic_year.split('-')
                if int(end_year) - int(start_year) != 1:
                    raise ValidationError("End year must be one year after start year.")
            except ValueError:
                raise ValidationError("Invalid academic year format.")
        return academic_year