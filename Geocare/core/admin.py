from django.contrib import admin
from .models import Hospital, Specialization, Symptom, Doctor, Patient, Appointment

admin.site.register(Hospital)
admin.site.register(Specialization)
admin.site.register(Symptom)
admin.site.register(Doctor)
admin.site.register(Patient)
admin.site.register(Appointment)