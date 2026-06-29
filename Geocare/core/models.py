from django.db import models
from django.contrib.auth.models import User

class Hospital(models.Model):
    name = models.CharField(max_length=200)
    address = models.TextField()
    city = models.CharField(max_length=100, default='Mysuru')
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True, blank=True
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        null=True, blank=True
    )
    map_link = models.URLField(blank=True, null=True)
    phone = models.CharField(max_length=15)
    email = models.EmailField()
    image = models.ImageField(
        upload_to='hospitals/', blank=True
    )

    def __str__(self):
        return self.name

    def get_map_embed(self):
        if self.latitude and self.longitude:
            return (
                f"https://maps.google.com/maps?q="
                f"{self.latitude},{self.longitude}"
                f"&z=15&output=embed"
            )
        return None
    
class Specialization(models.Model):
    name = models.CharField(max_length=100)
    
    def __str__(self):
        return self.name

class Symptom(models.Model):
    name = models.CharField(max_length=100)
    specialization = models.ForeignKey(
        Specialization, 
        on_delete=models.CASCADE
    )
    
    def __str__(self):
        return self.name

class Doctor(models.Model):
    user = models.OneToOneField(
        User, 
        on_delete=models.CASCADE
    )
    hospital = models.ForeignKey(
        Hospital, 
        on_delete=models.CASCADE
    )
    specialization = models.ForeignKey(
        Specialization, 
        on_delete=models.CASCADE
    )
    phone = models.CharField(max_length=15)
    experience = models.IntegerField(default=0)
    fee = models.DecimalField(max_digits=8, decimal_places=2)
    available = models.BooleanField(default=True)
    image = models.ImageField(upload_to='doctors/', blank=True)
    
    def __str__(self):
        return f"Dr. {self.user.get_full_name()}"

class Patient(models.Model):
    user = models.OneToOneField(
        User, 
        on_delete=models.CASCADE
    )
    phone = models.CharField(max_length=15)
    blood_group = models.CharField(max_length=5, blank=True)
    address = models.TextField(blank=True)
    
    def __str__(self):
        return self.user.get_full_name()

class Appointment(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('ongoing', 'Ongoing'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
    ]
    token = models.CharField(max_length=20, unique=True)
    patient = models.ForeignKey(
        Patient, 
        on_delete=models.CASCADE
    )
    doctor = models.ForeignKey(
        Doctor, 
        on_delete=models.CASCADE
    )
    date = models.DateField()
    time_slot = models.TimeField()
    status = models.CharField(
        max_length=20, 
        choices=STATUS_CHOICES, 
        default='pending'
    )
    symptoms = models.TextField()
    booked_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.token} - {self.patient}"

class Bill(models.Model):
    appointment = models.OneToOneField(
        Appointment,
        on_delete=models.CASCADE,
        related_name='bill'
    )
    consultation_fee = models.DecimalField(max_digits=8, decimal_places=2)
    generated_at = models.DateTimeField(auto_now_add=True)
    bill_number = models.CharField(max_length=30, unique=True)

    def __str__(self):
        return f"Bill-{self.bill_number} for {self.appointment.token}"
