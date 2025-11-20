# Telemedicine & Chronic Care Management System
# Full-Stack Web Application

from flask import Flask, render_template_string, request, jsonify, session, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from datetime import datetime, timedelta
from functools import wraps
import secrets

app = Flask(__name__)
app.config['SECRET_KEY'] = secrets.token_hex(16)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///telemedicine.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

# ==================== MODELS ====================

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    user_type = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    patient_profile = db.relationship('Patient', backref='user', uselist=False, cascade='all, delete-orphan')
    doctor_profile = db.relationship('Doctor', backref='user', uselist=False, cascade='all, delete-orphan')

class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20))
    date_of_birth = db.Column(db.Date)
    is_chronic = db.Column(db.Boolean, default=False)
    chronic_conditions = db.Column(db.Text)
    
    consultations = db.relationship('Consultation', backref='patient', lazy=True)
    measurements = db.relationship('DailyMeasurement', backref='patient', lazy=True)

class Doctor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    full_name = db.Column(db.String(100), nullable=False)
    specialization = db.Column(db.String(100))
    license_number = db.Column(db.String(50))
    phone = db.Column(db.String(20))
    consultation_fee = db.Column(db.Float, default=50.0)
    rating = db.Column(db.Float, default=4.5)
    is_available = db.Column(db.Boolean, default=True)
    
    consultations = db.relationship('Consultation', backref='doctor', lazy=True)

class Consultation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey('doctor.id'), nullable=False)
    scheduled_time = db.Column(db.DateTime, nullable=False)
    status = db.Column(db.String(20), default='pending')
    consultation_type = db.Column(db.String(20))
    notes = db.Column(db.Text)
    diagnosis = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    prescription = db.relationship('Prescription', backref='consultation', uselist=False)

class Prescription(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    consultation_id = db.Column(db.Integer, db.ForeignKey('consultation.id'), nullable=False)
    medications = db.Column(db.Text, nullable=False)
    instructions = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class DailyMeasurement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    blood_pressure_systolic = db.Column(db.Integer)
    blood_pressure_diastolic = db.Column(db.Integer)
    blood_sugar = db.Column(db.Float)
    temperature = db.Column(db.Float)
    weight = db.Column(db.Float)
    symptoms = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class WeeklyReport(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    week_start = db.Column(db.Date, nullable=False)
    week_end = db.Column(db.Date, nullable=False)
    summary = db.Column(db.Text)
    avg_blood_pressure = db.Column(db.String(20))
    avg_blood_sugar = db.Column(db.Float)
    avg_temperature = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ==================== DECORATORS ====================

def patient_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.user_type != 'patient':
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def doctor_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.user_type != 'doctor':
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

# ==================== HELPER FUNCTIONS ====================

def generate_weekly_report_if_needed(patient_id):
    """Generate weekly report if 7 days of measurements are complete"""
    today = datetime.now().date()
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)
    
    measurements = DailyMeasurement.query.filter(
        DailyMeasurement.patient_id == patient_id,
        DailyMeasurement.date >= week_start,
        DailyMeasurement.date <= week_end
    ).all()
    
    if len(measurements) >= 7:
        existing_report = WeeklyReport.query.filter_by(
            patient_id=patient_id,
            week_start=week_start
        ).first()
        
        if not existing_report:
            avg_bp_sys = sum([m.blood_pressure_systolic for m in measurements if m.blood_pressure_systolic]) / len([m for m in measurements if m.blood_pressure_systolic]) if any(m.blood_pressure_systolic for m in measurements) else 0
            avg_bp_dia = sum([m.blood_pressure_diastolic for m in measurements if m.blood_pressure_diastolic]) / len([m for m in measurements if m.blood_pressure_diastolic]) if any(m.blood_pressure_diastolic for m in measurements) else 0
            avg_sugar = sum([m.blood_sugar for m in measurements if m.blood_sugar]) / len([m for m in measurements if m.blood_sugar]) if any(m.blood_sugar for m in measurements) else 0
            avg_temp = sum([m.temperature for m in measurements if m.temperature]) / len([m for m in measurements if m.temperature]) if any(m.temperature for m in measurements) else 0
            
            report = WeeklyReport(
                patient_id=patient_id,
                week_start=week_start,
                week_end=week_end,
                avg_blood_pressure=f"{avg_bp_sys:.0f}/{avg_bp_dia:.0f}",
                avg_blood_sugar=avg_sugar,
                avg_temperature=avg_temp,
                summary=f"Weekly health report for {week_start} to {week_end}"
            )
            db.session.add(report)
            db.session.commit()

# ==================== HTML TEMPLATES ====================

BASE_TEMPLATE = '''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0, user-scalable=yes">
    <meta name="mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <title>{% block title %}Telemedicine System{% endblock %}</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            color: #333;
            -webkit-font-smoothing: antialiased;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            padding: 15px;
        }
        .navbar {
            background: rgba(255, 255, 255, 0.95);
            padding: 12px 15px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 20px;
            flex-wrap: wrap;
        }
        .navbar h1 { 
            color: #667eea; 
            font-size: 20px;
            margin-bottom: 5px;
        }
        .navbar nav {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
        }
        .navbar nav a {
            color: #333;
            text-decoration: none;
            padding: 8px 12px;
            border-radius: 5px;
            transition: background 0.3s;
            font-size: 14px;
            white-space: nowrap;
        }
        .navbar nav a:hover { background: #f0f0f0; }
        .card {
            background: white;
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 15px;
            box-shadow: 0 5px 20px rgba(0,0,0,0.1);
        }
        .btn {
            background: #667eea;
            color: white;
            padding: 14px 20px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-size: 16px;
            transition: background 0.3s;
            text-decoration: none;
            display: inline-block;
            text-align: center;
            width: 100%;
            margin-bottom: 10px;
            touch-action: manipulation;
        }
        .btn:active { background: #4a5bc7; }
        .btn:hover { background: #5568d3; }
        .btn-secondary {
            background: #48bb78;
        }
        .btn-secondary:hover { background: #38a169; }
        .btn-secondary:active { background: #2f855a; }
        .form-group {
            margin-bottom: 18px;
        }
        .form-group label {
            display: block;
            margin-bottom: 8px;
            font-weight: 600;
            color: #555;
            font-size: 15px;
        }
        .form-group input,
        .form-group select,
        .form-group textarea {
            width: 100%;
            padding: 14px;
            border: 2px solid #e2e8f0;
            border-radius: 8px;
            font-size: 16px;
            -webkit-appearance: none;
            appearance: none;
        }
        .form-group input:focus,
        .form-group select:focus,
        .form-group textarea:focus {
            outline: none;
            border-color: #667eea;
        }
        .table-container {
            overflow-x: auto;
            -webkit-overflow-scrolling: touch;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
            min-width: 500px;
        }
        table th, table td {
            padding: 12px 8px;
            text-align: left;
            border-bottom: 1px solid #e2e8f0;
            font-size: 14px;
        }
        table th {
            background: #f7fafc;
            font-weight: 600;
            color: #2d3748;
            position: sticky;
            top: 0;
        }
        .badge {
            display: inline-block;
            padding: 4px 10px;
            border-radius: 12px;
            font-size: 12px;
            font-weight: 600;
            white-space: nowrap;
        }
        .badge-pending { background: #fef3c7; color: #92400e; }
        .badge-confirmed { background: #d1fae5; color: #065f46; }
        .badge-completed { background: #dbeafe; color: #1e40af; }
        .badge-cancelled { background: #fee2e2; color: #991b1b; }
        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 15px;
            margin: 15px 0;
        }
        .stat-card {
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 20px;
            border-radius: 12px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
        }
        .stat-card h3 { font-size: 32px; margin-bottom: 8px; }
        .stat-card p { opacity: 0.9; font-size: 14px; }
        
        /* Mobile Optimizations */
        @media (max-width: 768px) {
            .container { padding: 10px; }
            .navbar { padding: 10px; }
            .navbar h1 { font-size: 18px; }
            .navbar nav a { font-size: 13px; padding: 6px 10px; }
            .card { padding: 15px; border-radius: 10px; }
            .btn { padding: 12px 16px; font-size: 15px; }
            .stat-card h3 { font-size: 28px; }
            .grid { grid-template-columns: 1fr; gap: 12px; }
            table th, table td { padding: 10px 6px; font-size: 13px; }
            h2 { font-size: 22px; }
            h3 { font-size: 18px; }
        }
        
        @media (max-width: 480px) {
            .navbar h1 { font-size: 16px; }
            .navbar nav { width: 100%; margin-top: 8px; }
            .navbar nav a { flex: 1; text-align: center; }
            .card { padding: 12px; }
            .stat-card { padding: 15px; }
            .stat-card h3 { font-size: 24px; }
            table { font-size: 12px; min-width: 400px; }
            .btn { font-size: 14px; padding: 11px 14px; }
        }
        
        /* Touch-friendly spacing */
        .action-buttons {
            display: flex;
            flex-direction: column;
            gap: 10px;
        }
        
        @media (min-width: 768px) {
            .action-buttons {
                flex-direction: row;
                flex-wrap: wrap;
            }
            .action-buttons .btn {
                width: auto;
                margin-bottom: 0;
            }
        }
    </style>
</head>
<body>
    <div class="navbar">
        <h1>🏥 TeleMed Pro</h1>
        <nav>
            {% if current_user.is_authenticated %}
                <a href="{{ url_for('dashboard') }}">Dashboard</a>
                <a href="{{ url_for('logout') }}">Logout ({{ current_user.email }})</a>
            {% else %}
                <a href="{{ url_for('index') }}">Home</a>
                <a href="{{ url_for('login') }}">Login</a>
                <a href="{{ url_for('register') }}">Register</a>
            {% endif %}
        </nav>
    </div>
    <div class="container">
        {% block content %}{% endblock %}
    </div>
</body>
</html>
'''

# ==================== ROUTES ====================

@app.route('/')
def index():
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card" style="text-align: center; padding: 40px 20px;">
    <h1 style="font-size: 36px; color: #667eea; margin-bottom: 15px;">Welcome to TeleMed Pro</h1>
    <p style="font-size: 18px; color: #666; margin-bottom: 30px;">
        Your Complete Telemedicine & Chronic Care Management Solution
    </p>
    <div style="margin-top: 20px;" class="action-buttons">
        <a href="{{ url_for('register') }}" class="btn">Get Started</a>
        <a href="{{ url_for('login') }}" class="btn btn-secondary">Login</a>
    </div>
    <div class="grid" style="margin-top: 40px; text-align: left;">
        <div>
            <h3 style="color: #667eea;">📹 Video Consultations</h3>
            <p>Connect with doctors anytime, anywhere through secure video calls</p>
        </div>
        <div>
            <h3 style="color: #667eea;">📊 Health Tracking</h3>
            <p>Log daily measurements and get automated weekly health reports</p>
        </div>
        <div>
            <h3 style="color: #667eea;">💊 E-Prescriptions</h3>
            <p>Receive digital prescriptions directly from your doctor</p>
        </div>
    </div>
</div>
{% endblock %}
''')
    return render_template_string(template)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        data = request.form
        email = data.get('email')
        password = data.get('password')
        user_type = data.get('user_type')
        full_name = data.get('full_name')
        
        if User.query.filter_by(email=email).first():
            return jsonify({'error': 'Email already exists'}), 400
        
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        user = User(email=email, password=hashed_password, user_type=user_type)
        db.session.add(user)
        db.session.commit()
        
        if user_type == 'patient':
            patient = Patient(
                user_id=user.id,
                full_name=full_name,
                phone=data.get('phone', ''),
                is_chronic=data.get('is_chronic') == 'on'
            )
            db.session.add(patient)
        else:
            doctor = Doctor(
                user_id=user.id,
                full_name=full_name,
                specialization=data.get('specialization', ''),
                license_number=data.get('license_number', ''),
                phone=data.get('phone', '')
            )
            db.session.add(doctor)
        
        db.session.commit()
        login_user(user)
        return redirect(url_for('dashboard'))
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card" style="max-width: 600px; margin: 0 auto;">
    <h2 style="margin-bottom: 30px; color: #667eea;">Create Account</h2>
    <form method="POST">
        <div class="form-group">
            <label>Account Type</label>
            <select name="user_type" required onchange="toggleFields(this.value)">
                <option value="">Select Type</option>
                <option value="patient">Patient</option>
                <option value="doctor">Doctor</option>
            </select>
        </div>
        <div class="form-group">
            <label>Full Name</label>
            <input type="text" name="full_name" required>
        </div>
        <div class="form-group">
            <label>Email</label>
            <input type="email" name="email" required>
        </div>
        <div class="form-group">
            <label>Password</label>
            <input type="password" name="password" required minlength="6">
        </div>
        <div class="form-group">
            <label>Phone</label>
            <input type="tel" name="phone">
        </div>
        <div id="patient-fields" style="display: none;">
            <div class="form-group">
                <label>
                    <input type="checkbox" name="is_chronic"> I have chronic conditions
                </label>
            </div>
        </div>
        <div id="doctor-fields" style="display: none;">
            <div class="form-group">
                <label>Specialization</label>
                <input type="text" name="specialization">
            </div>
            <div class="form-group">
                <label>License Number</label>
                <input type="text" name="license_number">
            </div>
        </div>
        <button type="submit" class="btn" style="width: 100%;">Register</button>
    </form>
    <p style="margin-top: 20px; text-align: center;">
        Already have an account? <a href="{{ url_for('login') }}" style="color: #667eea;">Login</a>
    </p>
</div>
<script>
    function toggleFields(type) {
        document.getElementById('patient-fields').style.display = type === 'patient' ? 'block' : 'none';
        document.getElementById('doctor-fields').style.display = type === 'doctor' ? 'block' : 'none';
    }
</script>
{% endblock %}
''')
    return render_template_string(template)

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        if user and bcrypt.check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        else:
            error = 'Invalid credentials'
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card" style="max-width: 500px; margin: 0 auto;">
    <h2 style="margin-bottom: 30px; color: #667eea;">Login</h2>
    {% if error %}
    <div style="background: #fee2e2; color: #991b1b; padding: 12px; border-radius: 8px; margin-bottom: 20px;">
        {{ error }}
    </div>
    {% endif %}
    <form method="POST">
        <div class="form-group">
            <label>Email</label>
            <input type="email" name="email" required>
        </div>
        <div class="form-group">
            <label>Password</label>
            <input type="password" name="password" required>
        </div>
        <button type="submit" class="btn" style="width: 100%;">Login</button>
    </form>
    <p style="margin-top: 20px; text-align: center;">
        Don't have an account? <a href="{{ url_for('register') }}" style="color: #667eea;">Register</a>
    </p>
</div>
{% endblock %}
''')
    return render_template_string(template, error=error)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.user_type == 'patient':
        return redirect(url_for('patient_dashboard'))
    else:
        return redirect(url_for('doctor_dashboard'))

@app.route('/patient/dashboard')
@login_required
@patient_required
def patient_dashboard():
    patient = current_user.patient_profile
    recent_consultations = Consultation.query.filter_by(patient_id=patient.id).order_by(Consultation.scheduled_time.desc()).limit(5).all()
    recent_measurements = DailyMeasurement.query.filter_by(patient_id=patient.id).order_by(DailyMeasurement.date.desc()).limit(7).all()
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<h2 style="color: white; margin-bottom: 30px;">Welcome, {{ patient.full_name }}</h2>

<div class="grid">
    <div class="stat-card">
        <h3>{{ consultations|length }}</h3>
        <p>Total Consultations</p>
    </div>
    <div class="stat-card">
        <h3>{{ measurements|length }}</h3>
        <p>Recent Measurements</p>
    </div>
    {% if patient.is_chronic %}
    <div class="stat-card">
        <h3>✓</h3>
        <p>Chronic Care Active</p>
    </div>
    {% endif %}
</div>

<div class="card">
    <h3 style="margin-bottom: 20px;">Quick Actions</h3>
    <div class="action-buttons">
        <a href="{{ url_for('doctors_list') }}" class="btn">Find a Doctor</a>
        {% if patient.is_chronic %}
        <a href="{{ url_for('log_measurement') }}" class="btn btn-secondary">Log Daily Measurements</a>
        <a href="{{ url_for('weekly_reports') }}" class="btn btn-secondary">View Weekly Reports</a>
        {% endif %}
    </div>
</div>

<div class="card">
    <h3>Recent Consultations</h3>
    <div class="table-container">
    <table>
        <thead>
            <tr>
                <th>Doctor</th>
                <th>Date & Time</th>
                <th>Type</th>
                <th>Status</th>
                <th>Action</th>
            </tr>
        </thead>
        <tbody>
            {% for consultation in consultations %}
            <tr>
                <td>{{ consultation.doctor.full_name }}</td>
                <td>{{ consultation.scheduled_time.strftime('%Y-%m-%d %H:%M') }}</td>
                <td>{{ consultation.consultation_type }}</td>
                <td><span class="badge badge-{{ consultation.status }}">{{ consultation.status }}</span></td>
                <td>
                    {% if consultation.status == 'confirmed' %}
                    <a href="{{ url_for('consultation_room', consultation_id=consultation.id) }}" class="btn" style="padding: 6px 12px; font-size: 14px;">Join</a>
                    {% endif %}
                </td>
            </tr>
            {% else %}
            <tr><td colspan="5" style="text-align: center;">No consultations yet</td></tr>
            {% endfor %}
        </tbody>
    </table>
    </div>
</div>

{% if patient.is_chronic and measurements %}
<div class="card">
    <h3>Recent Measurements</h3>
    <div class="table-container">
    <table>
        <thead>
            <tr>
                <th>Date</th>
                <th>Blood Pressure</th>
                <th>Blood Sugar</th>
                <th>Temperature</th>
                <th>Weight</th>
            </tr>
        </thead>
        <tbody>
            {% for m in measurements %}
            <tr>
                <td>{{ m.date }}</td>
                <td>{% if m.blood_pressure_systolic %}{{ m.blood_pressure_systolic }}/{{ m.blood_pressure_diastolic }}{% else %}-{% endif %}</td>
                <td>{% if m.blood_sugar %}{{ m.blood_sugar }} mg/dL{% else %}-{% endif %}</td>
                <td>{% if m.temperature %}{{ m.temperature }}°C{% else %}-{% endif %}</td>
                <td>{% if m.weight %}{{ m.weight }} kg{% else %}-{% endif %}</td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
    </div>
</div>
{% endif %}
{% endblock %}
''')
    return render_template_string(template, patient=patient, consultations=recent_consultations, measurements=recent_measurements)

@app.route('/doctor/dashboard')
@login_required
@doctor_required
def doctor_dashboard():
    doctor = current_user.doctor_profile
    today_consultations = Consultation.query.filter_by(doctor_id=doctor.id).filter(
        Consultation.scheduled_time >= datetime.now().date()
    ).order_by(Consultation.scheduled_time).all()
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<h2 style="color: white; margin-bottom: 30px;">Dr. {{ doctor.full_name }}</h2>

<div class="grid">
    <div class="stat-card">
        <h3>{{ consultations|length }}</h3>
        <p>Today's Consultations</p>
    </div>
    <div class="stat-card">
        <h3>{{ doctor.rating }}/5.0</h3>
        <p>Rating</p>
    </div>
    <div class="stat-card">
        <h3>${{ doctor.consultation_fee }}</h3>
        <p>Consultation Fee</p>
    </div>
</div>

<div class="card">
    <h3 style="margin-bottom: 20px;">Quick Actions</h3>
    <div class="action-buttons">
        <a href="{{ url_for('doctor_patients') }}" class="btn">View My Patients</a>
    </div>
</div>

<div class="card">
    <h3>Today's Consultations</h3>
    <div class="table-container">
    <table>
        <thead>
            <tr>
                <th>Patient</th>
                <th>Time</th>
                <th>Type</th>
                <th>Status</th>
                <th>Actions</th>
            </tr>
        </thead>
        <tbody>
            {% for consultation in consultations %}
            <tr>
                <td>{{ consultation.patient.full_name }}</td>
                <td>{{ consultation.scheduled_time.strftime('%H:%M') }}</td>
                <td>{{ consultation.consultation_type }}</td>
                <td><span class="badge badge-{{ consultation.status }}">{{ consultation.status }}</span></td>
                <td>
                    {% if consultation.status == 'pending' %}
                    <form method="POST" action="{{ url_for('confirm_consultation', consultation_id=consultation.id) }}" style="display: inline;">
                        <button type="submit" class="btn" style="padding: 6px 12px; font-size: 14px;">Confirm</button>
                    </form>
                    {% elif consultation.status == 'confirmed' %}
                    <a href="{{ url_for('consultation_room', consultation_id=consultation.id) }}" class="btn" style="padding: 6px 12px; font-size: 14px;">Join</a>
                    {% endif %}
                </td>
            </tr>
            {% else %}
            <tr><td colspan="5" style="text-align: center;">No consultations scheduled for today</td></tr>
            {% endfor %}
        </tbody>
    </table>
    </div>
</div>
{% endblock %}
''')
    return render_template_string(template, doctor=doctor, consultations=today_consultations)

@app.route('/doctors')
@login_required
@patient_required
def doctors_list():
    specialization = request.args.get('specialization', '')
    query = Doctor.query.filter_by(is_available=True)
    
    if specialization:
        query = query.filter(Doctor.specialization.contains(specialization))
    
    doctors = query.all()
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card">
    <h2 style="margin-bottom: 30px;">Find a Doctor</h2>
    <form method="GET" style="margin-bottom: 30px;">
        <div class="form-group">
            <input type="text" name="specialization" placeholder="Search by specialization..." value="{{ request.args.get('specialization', '') }}">
        </div>
        <button type="submit" class="btn">Search</button>
    </form>
    
    <div class="grid">
        {% for doctor in doctors %}
        <div class="card" style="margin: 0;">
            <h3 style="color: #667eea;">{{ doctor.full_name }}</h3>
            <p><strong>Specialization:</strong> {{ doctor.specialization or 'General Practitioner' }}</p>
            <p><strong>Fee:</strong> ${{ doctor.consultation_fee }}</p>
            <p><strong>Rating:</strong> ⭐ {{ doctor.rating }}/5.0</p>
            <p><strong>Status:</strong> 
                {% if doctor.is_available %}
                    <span style="color: #48bb78;">● Available</span>
                {% else %}
                    <span style="color: #f56565;">● Unavailable</span>
                {% endif %}
            </p>
            {% if doctor.is_available %}
            <a href="{{ url_for('book_consultation', doctor_id=doctor.id) }}" class="btn" style="margin-top: 15px;">Book Consultation</a>
            {% endif %}
        </div>
        {% else %}
        <p>No doctors found matching your criteria.</p>
        {% endfor %}
    </div>
</div>
{% endblock %}
''')
    return render_template_string(template, doctors=doctors)

@app.route('/book-consultation/<int:doctor_id>', methods=['GET', 'POST'])
@login_required
@patient_required
def book_consultation(doctor_id):
    doctor = Doctor.query.get_or_404(doctor_id)
    
    if request.method == 'POST':
        scheduled_time = datetime.strptime(request.form.get('scheduled_time'), '%Y-%m-%dT%H:%M')
        consultation_type = request.form.get('consultation_type')
        
        consultation = Consultation(
            patient_id=current_user.patient_profile.id,
            doctor_id=doctor_id,
            scheduled_time=scheduled_time,
            consultation_type=consultation_type,
            status='pending'
        )
        db.session.add(consultation)
        db.session.commit()
        
        return redirect(url_for('patient_dashboard'))
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card" style="max-width: 600px; margin: 0 auto;">
    <h2 style="margin-bottom: 30px;">Book Consultation with Dr. {{ doctor.full_name }}</h2>
    <div style="background: #f7fafc; padding: 20px; border-radius: 8px; margin-bottom: 30px;">
        <p><strong>Specialization:</strong> {{ doctor.specialization or 'General Practitioner' }}</p>
        <p><strong>Consultation Fee:</strong> ${{ doctor.consultation_fee }}</p>
        <p><strong>Rating:</strong> ⭐ {{ doctor.rating }}/5.0</p>
    </div>
    
    <form method="POST">
        <div class="form-group">
            <label>Select Date & Time</label>
            <input type="datetime-local" name="scheduled_time" required>
        </div>
        <div class="form-group">
            <label>Consultation Type</label>
            <select name="consultation_type" required>
                <option value="video">Video Call</option>
                <option value="audio">Audio Call</option>
            </select>
        </div>
        <button type="submit" class="btn" style="width: 100%;">Book Appointment</button>
    </form>
</div>
{% endblock %}
''')
    return render_template_string(template, doctor=doctor)

@app.route('/log-measurement', methods=['GET', 'POST'])
@login_required
@patient_required
def log_measurement():
    if request.method == 'POST':
        measurement = DailyMeasurement(
            patient_id=current_user.patient_profile.id,
            date=datetime.now().date(),
            blood_pressure_systolic=request.form.get('bp_systolic') or None,
            blood_pressure_diastolic=request.form.get('bp_diastolic') or None,
            blood_sugar=request.form.get('blood_sugar') or None,
            temperature=request.form.get('temperature') or None,
            weight=request.form.get('weight') or None,
            symptoms=request.form.get('symptoms')
        )
        db.session.add(measurement)
        db.session.commit()
        
        generate_weekly_report_if_needed(current_user.patient_profile.id)
        
        return redirect(url_for('patient_dashboard'))
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card" style="max-width: 600px; margin: 0 auto;">
    <h2 style="margin-bottom: 30px;">Log Daily Measurements</h2>
    <p style="color: #666; margin-bottom: 30px;">
        Record your daily health measurements. Complete 7 days to generate an automated weekly report for your doctor.
    </p>
    
    <form method="POST">
        <div class="form-group">
            <label>Blood Pressure (Systolic)</label>
            <input type="number" name="bp_systolic" placeholder="e.g., 120" min="0" max="300">
        </div>
        <div class="form-group">
            <label>Blood Pressure (Diastolic)</label>
            <input type="number" name="bp_diastolic" placeholder="e.g., 80" min="0" max="200">
        </div>
        <div class="form-group">
            <label>Blood Sugar (mg/dL)</label>
            <input type="number" step="0.1" name="blood_sugar" placeholder="e.g., 110">
        </div>
        <div class="form-group">
            <label>Temperature (°C)</label>
            <input type="number" step="0.1" name="temperature" placeholder="e.g., 36.5">
        </div>
        <div class="form-group">
            <label>Weight (kg)</label>
            <input type="number" step="0.1" name="weight" placeholder="e.g., 70.5">
        </div>
        <div class="form-group">
            <label>Symptoms (optional)</label>
            <textarea name="symptoms" rows="4" placeholder="Describe any symptoms you're experiencing..."></textarea>
        </div>
        <button type="submit" class="btn" style="width: 100%;">Save Measurements</button>
    </form>
</div>
{% endblock %}
''')
    return render_template_string(template)

@app.route('/weekly-reports')
@login_required
@patient_required
def weekly_reports():
    reports = WeeklyReport.query.filter_by(patient_id=current_user.patient_profile.id).order_by(WeeklyReport.week_start.desc()).all()
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card">
    <h2 style="margin-bottom: 30px;">Weekly Health Reports</h2>
    
    {% for report in reports %}
    <div class="card" style="background: #f7fafc; margin-bottom: 20px;">
        <h3 style="color: #667eea;">Week: {{ report.week_start }} to {{ report.week_end }}</h3>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 20px; margin-top: 20px;">
            <div>
                <p style="color: #666; font-size: 14px;">Average Blood Pressure</p>
                <p style="font-size: 24px; font-weight: bold;">{{ report.avg_blood_pressure or 'N/A' }}</p>
            </div>
            <div>
                <p style="color: #666; font-size: 14px;">Average Blood Sugar</p>
                <p style="font-size: 24px; font-weight: bold;">{{ "%.1f"|format(report.avg_blood_sugar) if report.avg_blood_sugar else 'N/A' }} mg/dL</p>
            </div>
            <div>
                <p style="color: #666; font-size: 14px;">Average Temperature</p>
                <p style="font-size: 24px; font-weight: bold;">{{ "%.1f"|format(report.avg_temperature) if report.avg_temperature else 'N/A' }}°C</p>
            </div>
        </div>
        <p style="margin-top: 20px; color: #666;">{{ report.summary }}</p>
    </div>
    {% else %}
    <p>No weekly reports generated yet. Complete 7 days of measurements to see your first report.</p>
    {% endfor %}
</div>
{% endblock %}
''')
    return render_template_string(template, reports=reports)

@app.route('/doctor/patients')
@login_required
@doctor_required
def doctor_patients():
    doctor = current_user.doctor_profile
    consultations = Consultation.query.filter_by(doctor_id=doctor.id).all()
    patient_ids = list(set([c.patient_id for c in consultations]))
    patients = Patient.query.filter(Patient.id.in_(patient_ids)).all() if patient_ids else []
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card">
    <h2 style="margin-bottom: 30px;">My Patients</h2>
    
    <div class="grid">
        {% for patient in patients %}
        <div class="card" style="margin: 0;">
            <h3 style="color: #667eea;">{{ patient.full_name }}</h3>
            <p><strong>Phone:</strong> {{ patient.phone or 'Not provided' }}</p>
            <p><strong>Chronic Patient:</strong> {{ 'Yes' if patient.is_chronic else 'No' }}</p>
            {% if patient.is_chronic %}
            <p><strong>Conditions:</strong> {{ patient.chronic_conditions or 'Not specified' }}</p>
            <a href="{{ url_for('patient_reports', patient_id=patient.id) }}" class="btn" style="margin-top: 15px;">View Health Reports</a>
            {% endif %}
        </div>
        {% else %}
        <p>No patients yet.</p>
        {% endfor %}
    </div>
</div>
{% endblock %}
''')
    return render_template_string(template, patients=patients)

@app.route('/doctor/patient-reports/<int:patient_id>')
@login_required
@doctor_required
def patient_reports(patient_id):
    patient = Patient.query.get_or_404(patient_id)
    reports = WeeklyReport.query.filter_by(patient_id=patient_id).order_by(WeeklyReport.week_start.desc()).all()
    measurements = DailyMeasurement.query.filter_by(patient_id=patient_id).order_by(DailyMeasurement.date.desc()).limit(14).all()
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card">
    <h2 style="margin-bottom: 10px;">{{ patient.full_name }}'s Health Records</h2>
    <p style="color: #666; margin-bottom: 30px;">
        Phone: {{ patient.phone }} | Chronic: {{ 'Yes' if patient.is_chronic else 'No' }}
    </p>
    
    <h3 style="margin-top: 30px;">Weekly Reports</h3>
    {% for report in reports %}
    <div class="card" style="background: #f7fafc; margin: 15px 0;">
        <h4 style="color: #667eea;">{{ report.week_start }} to {{ report.week_end }}</h4>
        <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 15px; margin-top: 15px;">
            <div>
                <p style="font-size: 12px; color: #666;">Avg BP</p>
                <p style="font-size: 20px; font-weight: bold;">{{ report.avg_blood_pressure or 'N/A' }}</p>
            </div>
            <div>
                <p style="font-size: 12px; color: #666;">Avg Sugar</p>
                <p style="font-size: 20px; font-weight: bold;">{{ "%.1f"|format(report.avg_blood_sugar) if report.avg_blood_sugar else 'N/A' }}</p>
            </div>
            <div>
                <p style="font-size: 12px; color: #666;">Avg Temp</p>
                <p style="font-size: 20px; font-weight: bold;">{{ "%.1f"|format(report.avg_temperature) if report.avg_temperature else 'N/A' }}°C</p>
            </div>
        </div>
    </div>
    {% endfor %}
    
    <h3 style="margin-top: 30px;">Recent Daily Measurements</h3>
    <table>
        <thead>
            <tr>
                <th>Date</th>
                <th>BP</th>
                <th>Sugar</th>
                <th>Temp</th>
                <th>Weight</th>
                <th>Symptoms</th>
            </tr>
        </thead>
        <tbody>
            {% for m in measurements %}
            <tr>
                <td>{{ m.date }}</td>
                <td>{% if m.blood_pressure_systolic %}{{ m.blood_pressure_systolic }}/{{ m.blood_pressure_diastolic }}{% else %}-{% endif %}</td>
                <td>{% if m.blood_sugar %}{{ m.blood_sugar }}{% else %}-{% endif %}</td>
                <td>{% if m.temperature %}{{ m.temperature }}°C{% else %}-{% endif %}</td>
                <td>{% if m.weight %}{{ m.weight }} kg{% else %}-{% endif %}</td>
                <td>{{ m.symptoms or '-' }}</td>
            </tr>
            {% endfor %}
        </tbody>
    </table>
</div>
{% endblock %}
''')
    return render_template_string(template, patient=patient, reports=reports, measurements=measurements)

@app.route('/consultation/<int:consultation_id>')
@login_required
def consultation_room(consultation_id):
    consultation = Consultation.query.get_or_404(consultation_id)
    
    if current_user.user_type == 'patient':
        if consultation.patient_id != current_user.patient_profile.id:
            return "Unauthorized", 403
    elif current_user.user_type == 'doctor':
        if consultation.doctor_id != current_user.doctor_profile.id:
            return "Unauthorized", 403
    
    template = BASE_TEMPLATE.replace('{% block content %}{% endblock %}', '''
{% block content %}
<div class="card">
    <h2 style="margin-bottom: 30px;">Consultation Room</h2>
    
    <div style="background: #667eea; color: white; padding: 30px; border-radius: 12px; text-align: center; margin-bottom: 30px;">
        <h3 style="margin-bottom: 15px;">🎥 Video Consultation Active</h3>
        <p>Patient: {{ consultation.patient.full_name }}</p>
        <p>Doctor: Dr. {{ consultation.doctor.full_name }}</p>
        <p>Type: {{ consultation.consultation_type }}</p>
        <p style="margin-top: 20px; font-size: 14px; opacity: 0.9;">
            Video integration would use Twilio/Agora API here
        </p>
    </div>
    
    {% if current_user.user_type == 'doctor' %}
    <div class="card" style="background: #f7fafc;">
        <h3 style="margin-bottom: 20px;">Complete Consultation</h3>
        <form method="POST" action="{{ url_for('complete_consultation', consultation_id=consultation.id) }}">
            <div class="form-group">
                <label>Diagnosis</label>
                <textarea name="diagnosis" rows="3" required></textarea>
            </div>
            <div class="form-group">
                <label>Consultation Notes</label>
                <textarea name="notes" rows="3"></textarea>
            </div>
            <div class="form-group">
                <label>Prescription (Medications)</label>
                <textarea name="medications" rows="3" placeholder="List medications and dosages..."></textarea>
            </div>
            <div class="form-group">
                <label>Instructions</label>
                <textarea name="instructions" rows="2" placeholder="Patient instructions..."></textarea>
            </div>
            <button type="submit" class="btn" style="width: 100%;">Complete & Save</button>
        </form>
    </div>
    {% endif %}
</div>
{% endblock %}
''')
    return render_template_string(template, consultation=consultation, current_user=current_user)

@app.route('/doctor/consultation/<int:consultation_id>/complete', methods=['POST'])
@login_required
@doctor_required
def complete_consultation(consultation_id):
    consultation = Consultation.query.get_or_404(consultation_id)
    
    if consultation.doctor_id != current_user.doctor_profile.id:
        return "Unauthorized", 403
    
    consultation.status = 'completed'
    consultation.diagnosis = request.form.get('diagnosis')
    consultation.notes = request.form.get('notes')
    
    medications = request.form.get('medications')
    if medications:
        prescription = Prescription(
            consultation_id=consultation_id,
            medications=medications,
            instructions=request.form.get('instructions')
        )
        db.session.add(prescription)
    
    db.session.commit()
    return redirect(url_for('doctor_dashboard'))

@app.route('/doctor/consultation/<int:consultation_id>/confirm', methods=['POST'])
@login_required
@doctor_required
def confirm_consultation(consultation_id):
    consultation = Consultation.query.get_or_404(consultation_id)
    
    if consultation.doctor_id != current_user.doctor_profile.id:
        return "Unauthorized", 403
    
    consultation.status = 'confirmed'
    db.session.commit()
    return redirect(url_for('doctor_dashboard'))

# ==================== MAIN ====================

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        import socket
        hostname = socket.gethostname()
        local_ip = socket.gethostbyname(hostname)
        
        print("=" * 60)
        print("🏥 TELEMEDICINE SYSTEM - Database Initialized!")
        print("=" * 60)
        print("\n📍 Access the application at:")
        print(f"   Local:    http://127.0.0.1:8080")
        print(f"   Network:  http://192.168.1.14:8080")
        print("\n✅ System ready to accept connections...")
        print("\n💡 Register as a patient or doctor to get started!")
        print("=" * 60 + "\n")
    
    # host='0.0.0.0' allows external connections
    # Changed to port 8080 to avoid conflicts
    app.run(host="0.0.0.0", port=5000, debug=True)
