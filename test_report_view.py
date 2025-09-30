import os
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'edu_platform.settings')
django.setup()

from django.test import Client
from django.contrib.auth.models import User
from core.models import University, Course, Student

try:
    # Create a test user
    user, created = User.objects.get_or_create(
        username='testuser',
        defaults={'email': 'test@example.com', 'first_name': 'Test', 'last_name': 'User'}
    )
    
    # Create test data
    university, created = University.objects.get_or_create(
        name='Test University',
        defaults={'created_by': user}
    )
    
    course, created = Course.objects.get_or_create(
        name='Test Course',
        university=university,
        defaults={'created_by': user}
    )
    
    student, created = Student.objects.get_or_create(
        student_id='ST001',
        defaults={
            'full_name': 'Test Student',
            'university': university,
            'course': course,
            'created_by': user
        }
    )
    
    # Test the view
    client = Client()
    client.force_login(user)
    
    # Test basic report access
    response = client.get('/student-report/')
    print(f"✅ Report page status: {response.status_code}")
    
    if response.status_code == 200:
        print("✅ Report page loads successfully")
    else:
        print(f"❌ Report page failed with status: {response.status_code}")
        print(f"Response content: {response.content[:500]}")
    
    # Test export
    response = client.get('/student-report/?export=excel')
    print(f"✅ Export status: {response.status_code}")
    
    if response.status_code == 200:
        print("✅ Export works successfully")
        print(f"Content type: {response.get('Content-Type', 'Not set')}")
    else:
        print(f"❌ Export failed with status: {response.status_code}")
    
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc() 
 