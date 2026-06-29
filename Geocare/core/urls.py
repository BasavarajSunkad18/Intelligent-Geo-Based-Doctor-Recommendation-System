from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('search/', views.search, name='search'),
    path('book/<int:doctor_id>/', views.book_appointment, name='book_appointment'),
    path('appointment/<str:token>/', views.appointment_detail, name='appointment_detail'),
    path('appointment/<str:token>/pdf/', views.download_pdf, name='download_pdf'),
    path('appointment/<str:token>/bill/', views.download_bill_pdf, name='download_bill_pdf'),
    path('my-appointments/', views.my_appointments, name='my_appointments'),
    path('doctor/', views.doctor_dashboard, name='doctor_dashboard'),
]