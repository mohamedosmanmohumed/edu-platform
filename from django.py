from django.db import models
from decimal import Decimal, ROUND_HALF_UP

class Assignment(models.Model):
    # ...existing fields...
    score = models.DecimalField(max_digits=5, decimal_places=2)
    # ...existing code...

    def save(self, *args, **kwargs):
        if self.score is not None:
            self.score = Decimal(self.score).quantize(Decimal('1.00'), rounding=ROUND_HALF_UP)
        super().save(*args, **kwargs)
# ...existing code...

class Exam(models.Model):
    # ...existing fields...
    score = models.DecimalField(max_digits=5, decimal_places=2)
    # ...existing code...

    def save(self, *args, **kwargs):
        if self.score is not None:
            self.score = Decimal(self.score).quantize(Decimal('1.00'), rounding=ROUND_HALF_UP)
        super().save(*args, **kwargs)
# ...existing code...