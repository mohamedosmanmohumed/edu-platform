from django.urls import path, include
from . import views
from django.contrib.auth import views as auth_views
from .forms import CustomAuthenticationForm, CustomPasswordChangeForm
from .views import CustomLoginView

urlpatterns = [
    path('', views.home_redirect, name='home'),
    path('signup/', views.signup, name='signup'),
]

urlpatterns += [
    # Authentication URLs
    path('login/', CustomLoginView.as_view(), name='login'),
    path('logout/', views.logout_view, name='logout'),
    
    # Password change URLs
    path('password_change/', auth_views.PasswordChangeView.as_view(
        template_name='core/password_change.html',
        form_class=CustomPasswordChangeForm
    ), name='password_change'),
    path('password_change/done/', auth_views.PasswordChangeDoneView.as_view(
        template_name='core/password_change_done.html'
    ), name='password_change_done'),
    
    # Password reset URLs
    path('password_reset/', auth_views.PasswordResetView.as_view(
        template_name='core/password_reset.html',
        email_template_name='core/password_reset_email.html',
        subject_template_name='core/password_reset_subject.txt'
    ), name='password_reset'),
    path('password_reset/done/', auth_views.PasswordResetDoneView.as_view(
        template_name='core/password_reset_done.html'
    ), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(
        template_name='core/password_reset_confirm.html'
    ), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(
        template_name='core/password_reset_complete.html'
    ), name='password_reset_complete'),
    path('profile/', views.profile, name='profile'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('admin-dashboard/track/<int:user_id>/', views.user_tracking, name='user_tracking'),
    path('admin-dashboard/edit/<int:user_id>/', views.edit_user, name='edit_user'),
    path('admin-dashboard/delete/<int:user_id>/', views.delete_user, name='delete_user'),
    path('admin-dashboard/terminate/<int:user_id>/', views.terminate_user, name='terminate_user'),
    path('admin-dashboard/reactivate/<int:user_id>/', views.reactivate_user, name='reactivate_user'),
    path('redirect-after-login/', views.redirect_after_login, name='redirect_after_login'),
    path('register-university/', views.register_university, name='register_university'),
    path('universities/', views.list_universities, name='list_universities'),
    path('register-course/', views.register_course, name='register_course'),
    path('courses/', views.list_courses, name='list_courses'),
    path('register-student/', views.register_student, name='register_student'),
    path('students/', views.list_students, name='list_students'),
    path('bulk-upload/', views.bulk_upload_students, name='bulk_upload'),
    path('bulk-upload-students/', views.bulk_upload_students, name='bulk_upload_students'),
    path('download-student-template/', views.download_student_template, name='download_student_template'),
    path('student-report/', views.generate_student_report, name='generate_student_report'),
    path('ajax/get-courses/', views.get_courses_for_university, name='get_courses_for_university'),
    path('ajax/get-classes/', views.get_classes_for_course, name='get_classes_for_course'),
    path('ajax/get-academic-years/', views.get_academic_years_for_class, name='get_academic_years_for_class'),
    path('edit-student/<int:student_id>/', views.edit_student, name='edit_student'),
    path('delete-student/<int:student_id>/', views.delete_student, name='delete_student'),
    path('export-students-excel/', views.export_students_excel, name='export_students_excel'),
    path('create-assignment/', views.create_assignment, name='create_assignment'),
    path('assignments/', views.list_assignments, name='list_assignments'),
    path('assignment/<int:assignment_id>/', views.view_assignment, name='view_assignment'),
    path('assignment/<int:assignment_id>/edit/', views.edit_assignment, name='edit_assignment'),
    path('assignment/<int:assignment_id>/delete/', views.delete_assignment, name='delete_assignment'),
    path('register-assignment-scores/', views.register_assignment_scores, name='register_assignment_scores'),
    path('assignment/<int:assignment_id>/scores/', views.assignment_scores_list, name='assignment_scores_list'),
    path('demo-messages/', views.demo_messages, name='demo_messages'),
    # Exam URLs
    path('create-exam/', views.create_exam, name='create_exam'),
    path('exams/', views.list_exams, name='list_exams'),
    path('exam/<int:exam_id>/', views.view_exam, name='view_exam'),
    path('exam/<int:exam_id>/edit/', views.edit_exam, name='edit_exam'),
    path('exam/<int:exam_id>/delete/', views.delete_exam, name='delete_exam'),
    path('register-exam-scores/', views.register_exam_scores, name='register_exam_scores'),
    path('exam/<int:exam_id>/scores/', views.exam_scores_list, name='exam_scores_list'),
    # Transcript URLs
    path('transcript/', views.transcript_lookup, name='transcript_lookup'),
    path('transcript/course/', views.transcript_course_detail, name='transcript_course_detail'),
    # Review Courses (exam analytics)
    path('review-courses/', views.review_courses, name='review_courses'),
    # Bonus URLs
    path('create-bonus/', views.create_bonus, name='create_bonus'),
    path('bonuses/', views.list_bonuses, name='list_bonuses'),
    path('register-bonus-scores/', views.register_bonus_scores, name='register_bonus_scores'),
    path('bonus/<int:bonus_id>/', views.view_bonus, name='view_bonus'),
    path('bonus/<int:bonus_id>/edit/', views.edit_bonus, name='edit_bonus'),
    path('bonus/<int:bonus_id>/delete/', views.delete_bonus, name='delete_bonus'),
    # Backup URL
    path('backup/', views.backup_data, name='backup_data'),
    path('backup/students/', views.backup_students, name='backup_students'),
    path('backup/students/import/', views.import_students_csv, name='import_students_csv'),
    path('backup/import-zip/', views.import_backup_zip, name='import_backup_zip'),
    path('finalize-course/', views.finalize_course, name='finalize_course'),
    
]