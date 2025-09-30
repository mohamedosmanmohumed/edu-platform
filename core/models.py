from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver

# Create your models here.

class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    profile_photo = models.ImageField(upload_to='profile_photos/', default='profile_photos/default.png', blank=True, null=True)
    address = models.TextField(blank=True)
    phone_number = models.CharField(max_length=20, blank=True)
    gmail = models.EmailField(blank=True, help_text="Gmail address to use as sender/reply-to for transcripts")
    app_password = models.CharField(max_length=128, blank=True, help_text="Gmail app password used for sending transcripts (stored as plain text)")
    terminated = models.BooleanField(default=False)
    
    def __str__(self):
        return f"{self.user.username}'s Profile"
    
    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}".strip()

@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.create(user=instance)

@receiver(post_save, sender=User)
def save_user_profile(sender, instance, **kwargs):
    instance.profile.save()

class University(models.Model):
    name = models.CharField(max_length=255)
    address = models.TextField(blank=True)
    description = models.TextField(blank=True)
    logo = models.ImageField(upload_to='university_logos/', blank=True, null=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='universities')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Course(models.Model):
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    university = models.ForeignKey(University, on_delete=models.CASCADE, related_name='courses')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='courses')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

class Student(models.Model):
    SHIFT_CHOICES = [
        ('morning', 'Morning'),
        ('noon', 'Noon'),
        ('afternoon', 'Afternoon'),
        ('evening', 'Evening'),
    ]
    TYPE_CHOICES = [
        ('regular', 'Regular'),
        ('upgrade', 'Upgrade'),
        ('recourse', 'Recourse'),
    ]
    student_id = models.CharField(max_length=50)
    full_name = models.CharField(max_length=255)
    class_name = models.CharField(max_length=100, blank=True)
    shift = models.CharField(max_length=20, choices=SHIFT_CHOICES)
    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    university = models.ForeignKey(University, on_delete=models.CASCADE, related_name='students')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='students')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='students')
    created_at = models.DateTimeField(auto_now_add=True)
    academic_year = models.CharField(max_length=20, default='2024-2025')

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=[
                    'student_id', 'full_name', 'class_name', 'shift', 'type',
                    'university', 'course', 'academic_year', 'created_by'
                ],
                name='uq_student_exact_duplicate_per_creator'
            )
        ]

    def __str__(self):
        return f"{self.full_name} ({self.student_id})"

class Assignment(models.Model):
    name = models.CharField(max_length=255)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='assignments')
    submission_date = models.DateField()
    total_marks = models.PositiveIntegerField()
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assignments')
    created_at = models.DateTimeField(auto_now_add=True)
    academic_year = models.CharField(max_length=20, default='2024-2025')

    def __str__(self):
        return f"{self.name} ({self.course.name})"

class AssignmentSubmission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='assignment_submissions')
    marks_obtained = models.FloatField()
    submission_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='assignment_submissions')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('assignment', 'student')

    def __str__(self):
        return f"{self.assignment.name} - {self.student.full_name}"

class Exam(models.Model):
    EXAM_TYPE_CHOICES = [
        ('mid', 'Mid Exam'),
        ('final', 'Final Exam'),
    ]
    name = models.CharField(max_length=255)
    exam_type = models.CharField(max_length=10, choices=EXAM_TYPE_CHOICES, default='mid')
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='exams')
    exam_date = models.DateField()
    total_marks = models.PositiveIntegerField()
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='exams')
    created_at = models.DateTimeField(auto_now_add=True)
    academic_year = models.CharField(max_length=20, default='2024-2025')

    def __str__(self):
        return f"{self.name} ({self.get_exam_type_display()}) - {self.course.name}"

class ExamSubmission(models.Model):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='exam_submissions')
    marks_obtained = models.FloatField()
    submission_date = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='exam_submissions')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('exam', 'student')

    def __str__(self):
        return f"{self.exam.name} - {self.student.full_name}"


class Announcement(models.Model):
    """Model to store announcements made by staff/administrators."""
    TARGET_AUDIENCE_CHOICES = [
        ('all', 'All Users'),
        ('students', 'Students Only'),
        ('staff', 'Staff Only'),
    ]
    
    title = models.CharField(max_length=200)
    content = models.TextField()
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='announcements')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_published = models.BooleanField(default=True)
    target_audience = models.CharField(
        max_length=20,
        choices=TARGET_AUDIENCE_CHOICES,
        default='all'
    )
    
    class Meta:
        ordering = ['-created_at']
        
    def __str__(self):
        return self.title

class Bonus(models.Model):
    """A bonus event that grants extra points to students.

    applies_to controls which bucket the bonus contributes to in totals:
    - 'assignments': added to Assignments & Quizzes total
    - 'mid': added to Mid Exam total
    - 'final': added to Final Exam total
    """
    APPLIES_TO_CHOICES = [
        ('assignments', 'Assignments & Quizzes'),
        ('mid', 'Mid Exam'),
        ('final', 'Final Exam'),
    ]

    name = models.CharField(max_length=255)
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='bonuses')
    applies_to = models.CharField(max_length=20, choices=APPLIES_TO_CHOICES, default='assignments')
    bonus_date = models.DateField()
    max_bonus = models.PositiveIntegerField(default=10, help_text='Maximum bonus points allowed per student for this bonus')
    description = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='bonuses')
    created_at = models.DateTimeField(auto_now_add=True)
    academic_year = models.CharField(max_length=20, default='2024-2025')

    def __str__(self):
        return f"{self.name} ({self.course.name})"

class BonusSubmission(models.Model):
    bonus = models.ForeignKey(Bonus, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='bonus_submissions')
    points = models.FloatField()
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='bonus_submissions')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('bonus', 'student')

    def __str__(self):
        return f"{self.bonus.name} - {self.student.full_name} (+{self.points})"
