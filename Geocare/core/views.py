from django.shortcuts import render, redirect, get_object_or_404
import math
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User
from django.contrib import messages
from django.contrib.auth.decorators import login_required
import random
import string
from datetime import date
from .models import Patient, Doctor, Symptom, Appointment, Specialization, Hospital, Bill
from django.http import HttpResponse
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.units import inch, cm
from reportlab.lib.enums import TA_CENTER, TA_LEFT
import qrcode
import io
from PIL import Image as PILImage
from reportlab.platypus import Image as RLImage
import requests as http_requests

def home(request):
    specializations = Specialization.objects.all()
    hospitals = Hospital.objects.all()
    doctors_count = Doctor.objects.filter(available=True).count()
    return render(request, 'core/home.html', {
        'specializations': specializations,
        'hospitals': hospitals,
        'doctors_count': doctors_count,
    })

def register(request):
    if request.method == 'POST':
        first_name = request.POST['first_name']
        last_name = request.POST['last_name']
        username = request.POST['username']
        email = request.POST['email']
        phone = request.POST['phone']
        password = request.POST['password']
        confirm_password = request.POST['confirm_password']

        if password != confirm_password:
            messages.error(request, 'Passwords do not match!')
            return redirect('register')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already taken!')
            return redirect('register')

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name
        )
        Patient.objects.create(user=user, phone=phone)
        login(request, user)
        messages.success(request, 'Account created successfully!')
        return redirect('home')

    return render(request, 'core/register.html')

def login_view(request):
    if request.method == 'POST':
        username = request.POST['username']
        password = request.POST['password']
        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            if user.is_superuser:
                messages.success(request, 'Welcome Admin!')
                return redirect('/admin/')
            try:
                doctor = Doctor.objects.get(user=user)
                messages.success(request, f'Welcome Dr. {user.first_name}!')
                return redirect('doctor_dashboard')
            except Doctor.DoesNotExist:
                pass
            try:
                patient = Patient.objects.get(user=user)
                messages.success(request, f'Welcome {user.first_name}!')
                return redirect('home')
            except Patient.DoesNotExist:
                messages.error(request, 'Account not found!')
                return redirect('register')
        else:
            messages.error(request, 'Invalid username or password!')
    return render(request, 'core/login.html')

def logout_view(request):
    logout(request)
    messages.success(request, 'Logged out successfully!')
    return redirect('home')

def calculate_distance(lat1, lon1, lat2, lon2):
    # Haversine formula — calculates distance in km
    R = 6371
    lat1, lon1, lat2, lon2 = map(math.radians, 
        [float(lat1), float(lon1), float(lat2), float(lon2)])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
    c = 2 * math.asin(math.sqrt(a))
    return round(R * c, 1)

def search(request):
    doctors = None
    query = ''
    location = ''
    cities = Hospital.objects.values_list(
        'city', flat=True
    ).distinct()
    popular_symptoms = Symptom.objects.all()[:8]
    
    # Auto detect city from IP
    auto_city = ''
    try:
        x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded:
            ip = x_forwarded.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        if ip and ip != '127.0.0.1':
            ip_response = http_requests.get(
                f'http://ip-api.com/json/{ip}',
                timeout=3
            )
            ip_data = ip_response.json()
            if ip_data.get('status') == 'success':
                auto_city = ip_data.get('city', '')
    except:
        auto_city = ''

    if request.method == 'POST':
        query = request.POST.get('symptom', '').strip()
        location = request.POST.get('location', '').strip()
        user_lat = request.POST.get('lat', '').strip()
        user_lng = request.POST.get('lng', '').strip()

        doctors = Doctor.objects.filter(available=True)

        # Filter by symptom
        if query:
            matched = Symptom.objects.filter(name__icontains=query)
            specializations = [s.specialization for s in matched]
            if specializations:
                doctors = doctors.filter(
                    specialization__in=specializations
                )
            else:
                doctors = Doctor.objects.none()

        # Filter by typed location
        if location:
            doctors = doctors.filter(
                hospital__city__icontains=location
            )

        # If user shared live location — calculate distances
        if user_lat and user_lng:
            for doctor in doctors:
                hospital = doctor.hospital
                if hospital.latitude and hospital.longitude:
                    distance = calculate_distance(
                        user_lat, user_lng,
                        hospital.latitude, hospital.longitude
                    )
                else:
                    distance = None
                doctors_with_distance.append({
                    'doctor': doctor,
                    'distance': distance
                })
            # Sort by distance
            doctors_with_distance.sort(
                key=lambda x: x['distance'] if x['distance'] else 9999
            )

    return render(request, 'core/search.html', {
        'doctors': doctors,
        'doctors_with_distance': [],
        'query': query,
        'location': location,
        'cities': cities,
        'popular_symptoms': popular_symptoms,
    })

def generate_token():
    chars = string.ascii_uppercase + string.digits
    random_part = ''.join(random.choices(chars, k=4))
    return f'GC-{random_part}'

@login_required(login_url='/login/')
def book_appointment(request, doctor_id):
    doctor = get_object_or_404(Doctor, id=doctor_id)

    if request.method == 'POST':
        symptoms = request.POST['symptoms']
        date_str = request.POST['date']
        time_slot = request.POST['time_slot']

        token = generate_token()
        while Appointment.objects.filter(token=token).exists():
            token = generate_token()

        try:
            patient = Patient.objects.get(user=request.user)
        except Patient.DoesNotExist:
            messages.error(
                request,
                'Please login with your patient account!'
            )
            return redirect('login')

        appointment = Appointment.objects.create(
            token=token,
            patient=patient,
            doctor=doctor,
            date=date_str,
            time_slot=time_slot,
            symptoms=symptoms,
            status='confirmed'
        )

        # ---- SMS NOTIFICATION ----
        try:
            patient_phone = patient.phone
            if not patient_phone.startswith('+'):
                patient_phone_formatted = '+91' + patient_phone
            else:
                patient_phone_formatted = patient_phone

            sms_message = (
                f"Dear {appointment.patient.user.first_name}, "
                f"Your GeoCare appointment is confirmed! "
                f"Token: {token} | "
                f"Doctor: {appointment.doctor} | "
                f"Date: {appointment.date} | "
                f"Time: {appointment.time_slot} | "
                f"Hospital: {appointment.doctor.hospital}. "
                f"Please arrive 10 minutes early. - GeoCare"
            )
            sms_response = http_requests.post(
                "https://api.httpsms.com/v1/messages/send",
                headers={
                    "x-api-key": "uk_9y2vZzGCazixLZkFx9SYfBDEFdRZD9Twy86b-Lv5rTJpL31r-YkINrWG9uEmfYfO",
                    "Accept": "application/json",
                    "Content-Type": "application/json"
                },
                json={
                    "content": sms_message,
                    "from": "+917483250953",
                    "to": patient_phone_formatted,
                },
                timeout=10
            )
            print("httpSMS Response:", sms_response.json())
            print("Phone:", patient_phone_formatted)
        except Exception as e:
            print("SMS Error:", str(e))

        messages.success(
            request,
            f'Appointment booked! Your token is {token}'
        )
        return redirect('appointment_detail', token=token)
    today = date.today().strftime('%Y-%m-%d')
    return render(request, 'core/book_appointment.html', {
        'doctor': doctor,
        'today': today
    })

@login_required(login_url='/login/')
def appointment_detail(request, token):
    appointment = get_object_or_404(Appointment, token=token)
    queue_ahead = Appointment.objects.filter(
        doctor=appointment.doctor,
        date=appointment.date,
        status='confirmed',
        id__lt=appointment.id
    ).count()
    return render(request, 'core/appointment_detail.html', {
        'appointment': appointment,
        'queue_ahead': queue_ahead
    })

@login_required(login_url='/login/')
def my_appointments(request):
    try:
        patient = Patient.objects.get(user=request.user)
        appointments = Appointment.objects.filter(
            patient=patient
        ).order_by('-booked_at')
    except Patient.DoesNotExist:
        appointments = []
    return render(request, 'core/my_appointments.html', {
        'appointments': appointments
    })

@login_required(login_url='/login/')
def download_pdf(request, token):
    appointment = get_object_or_404(Appointment, token=token)

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="GeoCare-{token}.pdf"'

    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.utils import ImageReader
    import qrcode
    import io

    W, H = A4
    c = canvas.Canvas(response, pagesize=A4)

    # ======= HEADER BLUE BACKGROUND =======
    c.setFillColor(colors.HexColor('#0d47a1'))
    c.rect(0, H-120, W, 120, fill=1, stroke=0)

    # GeoCare Title
    c.setFillColor(colors.white)
    c.setFont('Helvetica-Bold', 34)
    c.drawCentredString(W/2, H-50, 'GeoCare')

    # Subtitle
    c.setFont('Helvetica', 11)
    c.setFillColor(colors.HexColor('#bbdefb'))
    c.drawCentredString(W/2, H-75, 'Smart Healthcare Appointment System')

    # Location
    c.setFont('Helvetica', 9)
    c.setFillColor(colors.HexColor('#90caf9'))
    c.drawCentredString(W/2, H-95, 'Mysuru, Karnataka  |  geocare.in')

    # ======= APPOINTMENT RECEIPT LABEL =======
    c.setFont('Helvetica-Bold', 13)
    c.setFillColor(colors.HexColor('#333333'))
    c.drawCentredString(W/2, H-145, 'APPOINTMENT RECEIPT')

    # ======= TOKEN BOX =======
    box_y = H-230
    box_h = 60
    # Box background
    c.setFillColor(colors.HexColor('#e8f0fe'))
    c.roundRect(60, box_y, W-120, box_h, 8, fill=1, stroke=0)
    # Box border
    c.setStrokeColor(colors.HexColor('#1a73e8'))
    c.setLineWidth(1.5)
    c.roundRect(60, box_y, W-120, box_h, 8, fill=0, stroke=1)
    # Token text centered inside box
    c.setFont('Helvetica-Bold', 34)
    c.setFillColor(colors.HexColor('#0d47a1'))
    c.drawCentredString(W/2, box_y + 17, str(token))

    # ======= CONFIRMED =======
    c.setFont('Helvetica-Bold', 12)
    c.setFillColor(colors.HexColor('#2e7d32'))
    c.drawCentredString(W/2, H-250, '✓   CONFIRMED')

    # ======= DIVIDER LINE =======
    c.setStrokeColor(colors.HexColor('#dddddd'))
    c.setLineWidth(0.5)
    c.line(40, H-268, W-40, H-268)

    # ======= TABLE HEADERS =======
    half = (W-80) / 2
    left_x = 40
    right_x = left_x + half + 5

    # Left header
    c.setFillColor(colors.HexColor('#0d47a1'))
    c.rect(left_x, H-292, half-3, 24, fill=1, stroke=0)
    c.setFont('Helvetica-Bold', 10)
    c.setFillColor(colors.white)
    c.drawCentredString(left_x + half/2 - 1, H-284, 'PATIENT DETAILS')

    # Right header
    c.setFillColor(colors.HexColor('#0d47a1'))
    c.rect(right_x, H-292, half-3, 24, fill=1, stroke=0)
    c.setFont('Helvetica-Bold', 10)
    c.setFillColor(colors.white)
    c.drawCentredString(right_x + half/2 - 1, H-284, 'APPOINTMENT DETAILS')

    # ======= TABLE ROWS =======
    row_h = 40
    start_y = H-292

    left_rows = [
        ('Patient Name', str(appointment.patient)),
        ('Hospital',     str(appointment.doctor.hospital)),
        ('Date',         str(appointment.date)),
        ('Symptoms',     str(appointment.symptoms)[:35] + ('...' if len(str(appointment.symptoms)) > 35 else '')),
    ]
    right_rows = [
        ('Doctor',          str(appointment.doctor)),
        ('Specialization',  str(appointment.doctor.specialization)),
        ('Time Slot',       str(appointment.time_slot)),
        ('Status',          'CONFIRMED'),
    ]

    for i, (label, value) in enumerate(left_rows):
        y = start_y - (i+1) * row_h
        # Row bg
        bg = '#f8f9fa' if i % 2 == 0 else '#ffffff'
        c.setFillColor(colors.HexColor(bg))
        c.rect(left_x, y, half-3, row_h, fill=1, stroke=0)
        # Border
        c.setStrokeColor(colors.HexColor('#dddddd'))
        c.setLineWidth(0.5)
        c.rect(left_x, y, half-3, row_h, fill=0, stroke=1)
        # Label
        c.setFont('Helvetica', 8)
        c.setFillColor(colors.HexColor('#888888'))
        c.drawString(left_x+10, y+row_h-13, label)
        # Value
        c.setFont('Helvetica-Bold', 10)
        c.setFillColor(colors.HexColor('#111111'))
        c.drawString(left_x+10, y+10, value)

    for i, (label, value) in enumerate(right_rows):
        y = start_y - (i+1) * row_h
        bg = '#f8f9fa' if i % 2 == 0 else '#ffffff'
        c.setFillColor(colors.HexColor(bg))
        c.rect(right_x, y, half-3, row_h, fill=1, stroke=0)
        c.setStrokeColor(colors.HexColor('#dddddd'))
        c.setLineWidth(0.5)
        c.rect(right_x, y, half-3, row_h, fill=0, stroke=1)
        # Label
        c.setFont('Helvetica', 8)
        c.setFillColor(colors.HexColor('#888888'))
        c.drawString(right_x+10, y+row_h-13, label)
        # Value
        c.setFont('Helvetica-Bold', 10)
        if label == 'Status':
            c.setFillColor(colors.HexColor('#2e7d32'))
        else:
            c.setFillColor(colors.HexColor('#111111'))
        c.drawString(right_x+10, y+10, value)

    # ======= ATTENTION BOX =======
    attn_y = start_y - 5*row_h - 22
    c.setFillColor(colors.HexColor('#fff8e1'))
    c.roundRect(40, attn_y, W-80, 34, 6, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor('#f9a825'))
    c.setLineWidth(1)
    c.roundRect(40, attn_y, W-80, 34, 6, fill=0, stroke=1)
    # Warning label
    c.setFont('Helvetica-Bold', 10)
    c.setFillColor(colors.HexColor('#e65100'))
    c.drawString(56, attn_y+12, 'Patient Attention:')
    # Message
    c.setFont('Helvetica', 10)
    c.setFillColor(colors.HexColor('#333333'))
    c.drawString(165, attn_y+12,
        'Please arrive 10 minutes early with this receipt and a valid ID.')

    # ======= DIVIDER =======
    c.setStrokeColor(colors.HexColor('#dddddd'))
    c.setLineWidth(0.5)
    qr_divider_y = attn_y - 18
    c.line(40, qr_divider_y, W-40, qr_divider_y)

    # ======= QR CODE =======
    qr_url = f"http://127.0.0.1:8000/appointment/{token}/"
    qr = qrcode.make(qr_url)
    qr_buffer = io.BytesIO()
    qr.save(qr_buffer, format='PNG')
    qr_buffer.seek(0)

    qr_size = 90
    qr_x = 60
    qr_y = qr_divider_y - qr_size - 12

    qr_reader = ImageReader(qr_buffer)
    c.drawImage(qr_reader, qr_x, qr_y,
                width=qr_size, height=qr_size,
                preserveAspectRatio=True)

    # QR text
    text_x = qr_x + qr_size + 20
    c.setFont('Helvetica-Bold', 11)
    c.setFillColor(colors.HexColor('#0d47a1'))
    c.drawString(text_x, qr_y+72, 'Scan QR Code at Hospital Reception')

    c.setFont('Helvetica', 10)
    c.setFillColor(colors.HexColor('#555555'))
    c.drawString(text_x, qr_y+52, 'Show this QR code to the receptionist')
    c.drawString(text_x, qr_y+36, 'for instant appointment verification.')

    c.setFont('Helvetica', 8)
    c.setFillColor(colors.HexColor('#aaaaaa'))
    c.drawString(text_x, qr_y+16, qr_url)

    # ======= FOOTER =======
    c.setFillColor(colors.HexColor('#0d47a1'))
    c.rect(0, 0, W, 48, fill=1, stroke=0)

    c.setFont('Helvetica-Bold', 10)
    c.setFillColor(colors.white)
    c.drawCentredString(W/2, 30,
        'GeoCare — Smart Healthcare System  |  Mysuru, Karnataka  |  geocare.in')

    c.setFont('Helvetica', 8)
    c.setFillColor(colors.HexColor('#90caf9'))
    c.drawCentredString(W/2, 14,
        'This is a computer generated receipt. No signature required.')

    c.save()
    return response

@login_required(login_url='/login/')
def doctor_dashboard(request):
    try:
        doctor = Doctor.objects.get(user=request.user)
    except Doctor.DoesNotExist:
        messages.error(request, 'You are not registered as a doctor!')
        return redirect('home')

    today = date.today()

    if request.method == 'POST':
        appointment_id = request.POST.get('appointment_id')
        new_status = request.POST.get('new_status')
        apt = get_object_or_404(Appointment, id=appointment_id)
        apt.status = new_status
        apt.save()

        # Auto-generate bill when appointment is marked completed
        if new_status == 'completed':
            try:
                apt.bill  # bill already exists
            except Bill.DoesNotExist:
                bill_number = f"BILL-{apt.token}-{apt.id}"
                Bill.objects.create(
                    appointment=apt,
                    consultation_fee=apt.doctor.fee,
                    bill_number=bill_number,
                )
            messages.success(request, f'Patient {apt.token} marked as completed! Bill generated.')
        else:
            messages.success(request, f'Patient {apt.token} marked as {new_status}!')
        return redirect('doctor_dashboard')

    todays_appointments = Appointment.objects.filter(
        doctor=doctor,
        date=today
    ).order_by('time_slot')

    confirmed_count = todays_appointments.filter(status='confirmed').count()
    ongoing_count = todays_appointments.filter(status='ongoing').count()
    completed_count = todays_appointments.filter(status='completed').count()
    pending_count = todays_appointments.filter(status='pending').count()

    return render(request, 'core/doctor_dashboard.html', {
        'doctor': doctor,
        'todays_appointments': todays_appointments,
        'confirmed_count': confirmed_count,
        'ongoing_count': ongoing_count,
        'completed_count': completed_count,
        'pending_count': pending_count,
        'today': today,
    })

@login_required(login_url='/login/')
def download_bill_pdf(request, token):
    appointment = get_object_or_404(Appointment, token=token)
    try:
        bill = appointment.bill
    except Bill.DoesNotExist:
        if appointment.status == 'completed':
            bill_number = f'BILL-{appointment.token}-{appointment.id}'
            bill = Bill.objects.create(
                appointment=appointment,
                consultation_fee=appointment.doctor.fee,
                bill_number=bill_number,
            )
        else:
            messages.error(request, 'Bill is only available for completed appointments.')
            return redirect('my_appointments')

    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.utils import ImageReader
    import io, qrcode

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="GeoCare-Bill-{token}.pdf"'

    W, H = A4
    c = canvas.Canvas(response, pagesize=A4)

    # ===== HEADER =====
    c.setFillColor(colors.HexColor('#1b5e20'))
    c.rect(0, H - 120, W, 120, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont('Helvetica-Bold', 32)
    c.drawCentredString(W / 2, H - 50, 'GeoCare')
    c.setFont('Helvetica', 11)
    c.setFillColor(colors.HexColor('#a5d6a7'))
    c.drawCentredString(W / 2, H - 72, 'Smart Healthcare System')
    c.setFont('Helvetica', 9)
    c.setFillColor(colors.HexColor('#81c784'))
    c.drawCentredString(W / 2, H - 92, 'Mysuru, Karnataka  |  geocare.in')

    # ===== TITLE =====
    c.setFont('Helvetica-Bold', 14)
    c.setFillColor(colors.HexColor('#1b5e20'))
    c.drawCentredString(W / 2, H - 148, 'CONSULTATION BILL')

    # ===== BILL NUMBER BOX =====
    bx_y = H - 235
    c.setFillColor(colors.HexColor('#e8f5e9'))
    c.roundRect(60, bx_y, W - 120, 58, 8, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor('#2e7d32'))
    c.setLineWidth(1.5)
    c.roundRect(60, bx_y, W - 120, 58, 8, fill=0, stroke=1)
    c.setFont('Helvetica-Bold', 11)
    c.setFillColor(colors.HexColor('#555'))
    c.drawCentredString(W / 2, bx_y + 40, 'Bill Number')
    c.setFont('Helvetica-Bold', 22)
    c.setFillColor(colors.HexColor('#1b5e20'))
    c.drawCentredString(W / 2, bx_y + 15, bill.bill_number)

    # ===== DIVIDER =====
    c.setStrokeColor(colors.HexColor('#ddd'))
    c.setLineWidth(0.5)
    c.line(40, H - 252, W - 40, H - 252)

    # ===== INFO ROWS =====
    half = (W - 80) / 2
    lx = 40
    rx = lx + half + 5
    row_h = 40
    start_y = H - 276

    def draw_header(x, w, title, y):
        c.setFillColor(colors.HexColor('#1b5e20'))
        c.rect(x, y, w - 3, 24, fill=1, stroke=0)
        c.setFont('Helvetica-Bold', 10)
        c.setFillColor(colors.white)
        c.drawCentredString(x + (w - 3) / 2, y + 7, title)

    draw_header(lx, half, 'PATIENT & APPOINTMENT', start_y)
    draw_header(rx, half, 'BILLING DETAILS', start_y)

    left_rows = [
        ('Patient', str(appointment.patient)),
        ('Doctor', str(appointment.doctor)),
        ('Date', str(appointment.date)),
        ('Time Slot', str(appointment.time_slot)),
    ]
    right_rows = [
        ('Hospital', str(appointment.doctor.hospital)),
        ('Specialization', str(appointment.doctor.specialization)),
        ('Appointment Token', appointment.token),
        ('Bill Generated', bill.generated_at.strftime('%d %b %Y, %I:%M %p')),
    ]

    for i, (label, value) in enumerate(left_rows):
        y = start_y - (i + 1) * row_h
        bg = '#f8f9fa' if i % 2 == 0 else '#ffffff'
        c.setFillColor(colors.HexColor(bg))
        c.rect(lx, y, half - 3, row_h, fill=1, stroke=0)
        c.setStrokeColor(colors.HexColor('#ddd'))
        c.setLineWidth(0.5)
        c.rect(lx, y, half - 3, row_h, fill=0, stroke=1)
        c.setFont('Helvetica', 8)
        c.setFillColor(colors.HexColor('#888'))
        c.drawString(lx + 10, y + row_h - 13, label)
        c.setFont('Helvetica-Bold', 10)
        c.setFillColor(colors.HexColor('#111'))
        c.drawString(lx + 10, y + 10, value)

    for i, (label, value) in enumerate(right_rows):
        y = start_y - (i + 1) * row_h
        bg = '#f8f9fa' if i % 2 == 0 else '#ffffff'
        c.setFillColor(colors.HexColor(bg))
        c.rect(rx, y, half - 3, row_h, fill=1, stroke=0)
        c.setStrokeColor(colors.HexColor('#ddd'))
        c.setLineWidth(0.5)
        c.rect(rx, y, half - 3, row_h, fill=0, stroke=1)
        c.setFont('Helvetica', 8)
        c.setFillColor(colors.HexColor('#888'))
        c.drawString(rx + 10, y + row_h - 13, label)
        c.setFont('Helvetica-Bold', 10)
        c.setFillColor(colors.HexColor('#111'))
        c.drawString(rx + 10, y + 10, value)

    # ===== TOTAL FEE BOX =====
    fee_y = start_y - 5 * row_h - 25
    c.setFillColor(colors.HexColor('#1b5e20'))
    c.roundRect(40, fee_y, W - 80, 50, 8, fill=1, stroke=0)
    c.setFont('Helvetica-Bold', 13)
    c.setFillColor(colors.HexColor('#a5d6a7'))
    c.drawString(60, fee_y + 28, 'Consultation Fee')
    c.setFont('Helvetica-Bold', 20)
    c.setFillColor(colors.white)
    fee_text = f"Rs. {bill.consultation_fee}"
    c.drawRightString(W - 60, fee_y + 22, fee_text)
    c.setFont('Helvetica', 9)
    c.setFillColor(colors.HexColor('#a5d6a7'))
    c.drawString(60, fee_y + 10, 'Amount payable at hospital')

    # ===== STATUS BADGE =====
    badge_y = fee_y - 40
    c.setFillColor(colors.HexColor('#e8f5e9'))
    c.roundRect(40, badge_y, W - 80, 30, 6, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor('#2e7d32'))
    c.setLineWidth(1)
    c.roundRect(40, badge_y, W - 80, 30, 6, fill=0, stroke=1)
    c.setFont('Helvetica-Bold', 11)
    c.setFillColor(colors.HexColor('#1b5e20'))
    c.drawCentredString(W / 2, badge_y + 10, '✓  CONSULTATION COMPLETED')

    # ===== FOOTER =====
    c.setFillColor(colors.HexColor('#1b5e20'))
    c.rect(0, 0, W, 48, fill=1, stroke=0)
    c.setFont('Helvetica-Bold', 10)
    c.setFillColor(colors.white)
    c.drawCentredString(W / 2, 30,
        'GeoCare — Smart Healthcare System  |  Mysuru, Karnataka  |  geocare.in')
    c.setFont('Helvetica', 8)
    c.setFillColor(colors.HexColor('#a5d6a7'))
    c.drawCentredString(W / 2, 14,
        'This is a computer generated bill. No signature required.')

    c.save()
    return response
