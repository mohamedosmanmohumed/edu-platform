import os
import django

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'edu_platform.settings')
django.setup()

from django.urls import reverse, resolve
from django.test import RequestFactory
from django.contrib.auth.models import User
from core.models import Assignment, Course, University

# Test URL resolution
try:
    # Test if view_assignment URL can be resolved
    url = reverse('view_assignment', kwargs={'assignment_id': 1})
    print(f"✅ view_assignment URL resolved successfully: {url}")
    
    # Test if assignment_scores_list URL can be resolved
    url = reverse('assignment_scores_list', kwargs={'assignment_id': 1})
    print(f"✅ assignment_scores_list URL resolved successfully: {url}")
    
    # Test if the view function can be resolved
    resolved = resolve('/assignment/1/')
    print(f"✅ URL resolves to view: {resolved.func.__name__}")
    
    # Test if the scores list URL resolves
    resolved = resolve('/assignment/1/scores/')
    print(f"✅ Scores list URL resolves to view: {resolved.func.__name__}")
    
except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc() 