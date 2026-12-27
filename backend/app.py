# ============================================
# NYAMBUNWA ACADEMY BACKEND
# app.py - Main Flask Application
# ============================================

import re

from flask import Flask, request, jsonify, render_template, session, redirect, url_for, make_response
from flask import send_file
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import datetime, timedelta
from io import BytesIO
from datetime import datetime
import os
import bleach
import logging
from logging.handlers import RotatingFileHandler

from config import Config
from database import (
    init_db, save_contact, save_admission, save_career, save_newsletter,
    save_reply, update_status, get_all_submissions, get_submission,
    get_replies_for_submission, get_stats, get_admin_by_username,
    update_admin_last_login, get_table_name, update_admin_password
)

app = Flask(__name__)
# Website URL for "View Site" link
app.config['WEBSITE_URL'] = os.environ.get('WEBSITE_URL', 'http://localhost:8000')
app.secret_key = Config.SECRET_KEY

# CORS
allowed_origins = os.environ.get('ALLOWED_ORIGINS', 'https://nyambunwa-academy-backend.onrender.com,https://nyambunwa-academy-backend.onrender.com,http://localhost:5500,http://127.0.0.1:5500,file://').split(',')
CORS(app, origins=allowed_origins)

# CSRF Protection
csrf = CSRFProtect(app)
# Allow public API routes to be accessed from any frontend (Localhost, Live Server, or your live domain)
CORS(app, resources={r"/api/*": {"origins": "*"}}, supports_credentials=True)
# Rate Limiting
limiter = Limiter(
    app=app,
    key_func=get_remote_address,
    default_limits=["200 per day", "50 per hour"],
    storage_uri="memory://"
)

# Initialize database
init_db()


# Session configuration
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(minutes=30)
app.config['SESSION_REFRESH_EACH_REQUEST'] = True

# Configure logging
log_dir = os.path.join(os.path.dirname(__file__), 'logs')
if not os.path.exists(log_dir):
    os.makedirs(log_dir)

file_handler = RotatingFileHandler(
    os.path.join(log_dir, 'nyambunwa.log'),
    maxBytes=1024 * 1024,
    backupCount=10
)
file_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s: %(message)s'))
file_handler.setLevel(logging.INFO)
app.logger.addHandler(file_handler)
app.logger.setLevel(logging.INFO)
app.logger.info('Nyambunwa Academy Backend started')

# ============================================
# HELPERS
# ============================================

ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx'}
MAX_FILE_SIZE = 5 * 1024 * 1024

def allowed_file(filename):
    """Check if file extension is allowed."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def validate_file_size(file_storage):
    """Check if file size is within limits."""
    file_storage.seek(0, os.SEEK_END)
    size = file_storage.tell()
    file_storage.seek(0)
    return size <= MAX_FILE_SIZE

def sanitize_input(text):
    """Remove dangerous HTML/scripts from user input."""
    if text is None:
        return None
    return bleach.clean(str(text), tags=[], strip=True)

def is_valid_email(email):
    """Strict email format validation."""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def is_valid_phone(phone):
    """Validates Kenyan and international phone formats."""
    if not phone:
        return True # Phone is optional for some forms
    # Allows +254..., 07..., 01..., with optional spaces/dashes
    pattern = r'^\+?[\d\s\-()]{9,15}$'
    return re.match(pattern, phone) is not None

def is_valid_past_date(date_str):
    """Ensures a date is in the past (for Date of Birth)."""
    if not date_str:
        return True # DOB is optional
    try:
        dob = datetime.strptime(date_str, '%Y-%m-%d')
        return dob < datetime.now()
    except ValueError:
        return False # Not a valid date format

def audit_log(action, details=''):
    """Log an admin action."""
    from database import log_audit
    username = session.get('admin_username', 'Unknown')
    ip = request.remote_addr
    log_audit(username, action, details, ip)

# ============================================
# DECORATORS
# ============================================

def login_required(f):
    """Decorator to protect admin routes with session timeout."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'admin_logged_in' not in session:
            return redirect(url_for('login_page'))
        
        if 'last_activity' in session:
            last_activity = datetime.fromisoformat(session['last_activity'])
            if datetime.now() - last_activity > timedelta(minutes=30):
                session.clear()
                return redirect(url_for('login_page'))
        
        session['last_activity'] = datetime.now().isoformat()
        return f(*args, **kwargs)
    return decorated_function

# ============================================
# EMAIL HELPER
# ============================================

def send_email(to_email, subject, body):
    """Send an email using Gmail SMTP."""
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    try:
        msg = MIMEMultipart()
        msg['From'] = Config.MAIL_USERNAME
        msg['To'] = to_email
        msg['Subject'] = subject
        msg.attach(MIMEText(body, 'plain'))

        with smtplib.SMTP(Config.MAIL_SERVER, Config.MAIL_PORT) as server:
            server.starttls()
            server.login(Config.MAIL_USERNAME, Config.MAIL_PASSWORD)
            server.send_message(msg)

        print(f"Email sent to {to_email}")
        return True
    except Exception as e:
        print(f"Email failed: {e}")
        return False

def send_admin_notification(submission_type, data):
    """Send notification to admin when a new submission arrives."""
    subject = f"New {submission_type.capitalize()} Submission - {Config.SCHOOL_NAME}"
    body = f"A new {submission_type} form has been submitted.\n\n"
    for key, value in data.items():
        body += f"{key.replace('_', ' ').title()}: {value}\n"
    body += f"\nView in dashboard: https://nyambunwa-academy-backend.onrender.com/admin/dashboard"
    send_email(Config.SCHOOL_EMAIL, subject, body)

# ============================================
# SECURITY HEADERS
# ============================================

@app.after_request
def add_security_headers(response):
    """Add security headers to all responses."""
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    response.headers['Content-Security-Policy'] = "default-src 'self'; connect-src 'self' https://nyambunwa-academy-backend.onrender.com; script-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://fonts.googleapis.com https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com; img-src 'self' data: https:; frame-src https://www.google.com https://www.youtube.com;"
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'
    return response

@app.before_request
def enforce_https():
    """Redirect HTTP to HTTPS in production."""
    if not request.is_secure and os.environ.get('FLASK_ENV') == 'production':
        url = request.url.replace('http://', 'https://', 1)
        return redirect(url, code=301)

# ============================================
# PUBLIC API ENDPOINTS
# ============================================

@app.route('/api/v1/contact', methods=['POST'])
@csrf.exempt
@limiter.limit("5 per hour")
def api_contact():
    """Handle contact form submissions."""
    try:
        data = request.get_json()
        
        name = sanitize_input(data.get('name', '').strip())
        email = sanitize_input(data.get('email', '').strip())
        phone = sanitize_input(data.get('phone', '').strip())
        subject = sanitize_input(data.get('subject', '').strip())
        message = sanitize_input(data.get('message', '').strip())
        
          # Validation
        if not name or not email or not message:
            return jsonify({'success': False, 'error': 'Name, email, and message are required.'}), 400
        
        if not is_valid_email(email):
            return jsonify({'success': False, 'error': 'Please provide a valid email address.'}), 400
            
        if phone and not is_valid_phone(phone):
            return jsonify({'success': False, 'error': 'Please provide a valid phone number.'}), 400
        
        submission_id = save_contact(name, email, phone, subject, message)
        app.logger.info(f"New contact submission #{submission_id} from {email}")
        
        auto_reply_subject = f"Thank you for contacting {Config.SCHOOL_NAME}"
        auto_reply_body = f"""Dear {name},

Thank you for reaching out to {Config.SCHOOL_NAME}. We have received your message and will get back to you within 24 hours.

For urgent matters, please call us at {Config.SCHOOL_PHONE}.

Your message reference: #{submission_id}

Warm regards,
{Config.SCHOOL_NAME} Administration
"""
        send_email(email, auto_reply_subject, auto_reply_body)
        send_admin_notification('contact', {
            'Name': name, 'Email': email, 'Phone': phone,
            'Subject': subject, 'Message': message[:200] + '...' if len(message) > 200 else message
        })
        
        return jsonify({'success': True, 'message': 'Your message has been received. Check your email for a confirmation.', 'reference_id': submission_id})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/v1/admissions', methods=['POST'])
@csrf.exempt
@limiter.limit("5 per hour")
def api_admissions():
    """Handle admissions inquiry form submissions."""
    try:
        data = request.get_json()
        
        parent_name = sanitize_input(data.get('parent_name', '').strip())
        email = sanitize_input(data.get('email', '').strip())
        phone = sanitize_input(data.get('phone', '').strip())
        child_name = sanitize_input(data.get('child_name', '').strip())
        child_dob = sanitize_input(data.get('child_dob', '').strip())
        grade_applying = sanitize_input(data.get('grade_applying', '').strip())
        current_school = sanitize_input(data.get('current_school', '').strip())
        message = sanitize_input(data.get('message', '').strip())
        
        # Validation
        if not parent_name or not email or not child_name or not grade_applying:
            return jsonify({'success': False, 'error': 'Parent name, email, child name, and grade are required.'}), 400
            
        if not is_valid_email(email):
            return jsonify({'success': False, 'error': 'Please provide a valid email address.'}), 400
            
        if phone and not is_valid_phone(phone):
            return jsonify({'success': False, 'error': 'Please provide a valid phone number.'}), 400
            
        if child_dob and not is_valid_past_date(child_dob):
            return jsonify({'success': False, 'error': 'Date of birth must be a valid date in the past.'}), 400
        
        submission_id = save_admission(parent_name, email, phone, child_name, child_dob, grade_applying, current_school, message)
        app.logger.info(f"New admission inquiry #{submission_id} from {email} for grade {grade_applying}")
        
        auto_reply_subject = f"Thank you for your interest in {Config.SCHOOL_NAME}"
        auto_reply_body = f"""Dear {parent_name},

Thank you for your interest in {Config.SCHOOL_NAME} for {child_name}.

We have received your admissions inquiry for {grade_applying}. Our admissions team will contact you within 24 hours to discuss the next steps.

Your inquiry reference: #{submission_id}

Warm regards,
Admissions Office
{Config.SCHOOL_NAME}
Phone: {Config.SCHOOL_PHONE}
"""
        send_email(email, auto_reply_subject, auto_reply_body)
        send_admin_notification('admission', {
            'Parent': parent_name, 'Email': email, 'Phone': phone,
            'Child': child_name, 'Grade': grade_applying, 'Current School': current_school or 'N/A'
        })
        
        return jsonify({'success': True, 'message': 'Your inquiry has been received. Check your email for a confirmation.', 'reference_id': submission_id})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/v1/careers', methods=['POST'])
@csrf.exempt
@limiter.limit("3 per hour")
def api_careers():
    """Handle career application submissions."""
    try:
        if request.files and 'cv' in request.files:
            data = request.form
            name = sanitize_input(data.get('name', '').strip())
            email = sanitize_input(data.get('email', '').strip())
            phone = sanitize_input(data.get('phone', '').strip())
            position_applying = sanitize_input(data.get('position_applying', '').strip())
            cover_letter = sanitize_input(data.get('cover_letter', '').strip())
            
            cv_file = request.files['cv']
            cv_filename = 'Not uploaded'
            
            if cv_file and cv_file.filename:
                if not allowed_file(cv_file.filename):
                    return jsonify({'success': False, 'error': 'Invalid file type. Only PDF and Word documents allowed.'}), 400
                if not validate_file_size(cv_file):
                    return jsonify({'success': False, 'error': 'File too large. Maximum size is 5MB.'}), 400
                cv_filename = cv_file.filename
        else:
            data = request.get_json()
            name = sanitize_input(data.get('name', '').strip())
            email = sanitize_input(data.get('email', '').strip())
            phone = sanitize_input(data.get('phone', '').strip())
            position_applying = sanitize_input(data.get('position_applying', '').strip())
            cover_letter = sanitize_input(data.get('cover_letter', '').strip())
            cv_filename = data.get('cv_filename', 'Not uploaded')
        
        if not name or not email or not phone or not cover_letter:
            return jsonify({'success': False, 'error': 'Name, email, phone, and cover letter are required.'}), 400
        
        if not is_valid_email(email):
            return jsonify({'success': False, 'error': 'Please provide a valid email address.'}), 400
        
        if phone and not is_valid_phone(phone):
            return jsonify({'success': False, 'error': 'Please provide a valid phone number.'}), 400
        
        submission_id = save_career(name, email, phone, position_applying, cover_letter, cv_filename)
        app.logger.info(f"New career application #{submission_id} from {email} for {position_applying}")
        
        auto_reply_subject = f"Application Received - {Config.SCHOOL_NAME}"
        auto_reply_body = f"""Dear {name},

Thank you for applying for the {position_applying or 'position'} at {Config.SCHOOL_NAME}.

Your application has been received and is being reviewed by our HR team. If your qualifications match our requirements, we will contact you within 7 working days.

Application reference: #{submission_id}

Warm regards,
Human Resources
{Config.SCHOOL_NAME}
"""
        send_email(email, auto_reply_subject, auto_reply_body)
        send_admin_notification('career', {
            'Applicant': name, 'Email': email, 'Phone': phone,
            'Position': position_applying or 'General Application'
        })
        
        return jsonify({'success': True, 'message': 'Your application has been received. Check your email for confirmation.', 'reference_id': submission_id})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/v1/newsletter', methods=['POST'])
@csrf.exempt
@limiter.limit("10 per hour")
def api_newsletter():
    """Handle newsletter subscription."""
    try:
        data = request.get_json()
        email = sanitize_input(data.get('email', '').strip())
        
        if not email:
            return jsonify({'success': False, 'error': 'Email is required.'}), 400
        
        is_new = save_newsletter(email)
        
        if is_new:
            app.logger.info(f"New newsletter subscription: {email}")
            subject = f"Welcome to {Config.SCHOOL_NAME} Newsletter"
            body = f"""Dear Subscriber,

Thank you for subscribing to the {Config.SCHOOL_NAME} newsletter!

You will now receive updates about school events, achievements, and important announcements.

Warm regards,
{Config.SCHOOL_NAME}
"""
            send_email(email, subject, body)
            return jsonify({'success': True, 'message': 'Successfully subscribed!'})
        else:
            return jsonify({'success': True, 'message': 'You are already subscribed.'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

# ============================================
# ADMIN ROUTES
# ============================================

@app.route('/admin')
def admin_redirect():
    """Redirect to login or dashboard."""
    if 'admin_logged_in' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login_page'))

@app.route('/admin/login', methods=['GET', 'POST'])
@limiter.limit("10 per minute")
def login_page():
    """Admin login page."""
    if request.method == 'POST':
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        
        admin = get_admin_by_username(username)
        
        if admin and check_password_hash(admin['password_hash'], password):
            app.logger.info(f"Successful login: {username} from {request.remote_addr}")
            audit_log('login', 'Admin logged in successfully')
            
            session.permanent = True
            session['admin_logged_in'] = True
            session['admin_username'] = username
            session['admin_full_name'] = admin['full_name']
            session['admin_role'] = admin['role']
            session['last_activity'] = datetime.now().isoformat()
            
            update_admin_last_login(admin['id'])
            
            return redirect(url_for('dashboard'))
        else:
            app.logger.warning(f"Failed login attempt for username: {username} from {request.remote_addr}")
            audit_log('login_failed', f'Failed login attempt for: {username}')
            return render_template('login.html', error='Invalid username or password.')
    
    return render_template('login.html')

@app.route('/admin/logout')
def logout():
    """Admin logout."""
    audit_log('logout', 'Admin logged out')
    app.logger.info(f"Admin logout: {session.get('admin_username', 'Unknown')}")
    session.clear()
    return redirect(url_for('login_page'))

@app.route('/admin/dashboard')
@login_required
def dashboard():
    """Admin dashboard overview."""
    from database import get_all_submissions
    
    stats = get_stats()
    
    # Get recent submissions across all types
    recent = []
    for stype in ['contacts', 'admissions', 'careers']:
        items = get_all_submissions(stype)[:3]
        for item in items:
            item['_type'] = stype
            recent.append(item)
    recent.sort(key=lambda x: x.get('created_at', ''), reverse=True)
    recent = recent[:6]
    
    return render_template('admin/dashboard.html',
                          stats=stats,
                          recent=recent)

@app.route('/admin/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    """Allow the logged-in admin to change their own password."""
    if request.method == 'POST':
        current_password = request.form.get('current_password', '')
        new_password = request.form.get('new_password', '')
        confirm_password = request.form.get('confirm_password', '')

        admin = get_admin_by_username(session.get('admin_username'))
        if not admin:
            session.clear()
            return redirect(url_for('login_page'))

        if not check_password_hash(admin['password_hash'], current_password):
            return render_template('admin/change_password.html',
                                   error='Current password is incorrect.')

        if len(new_password) < 8:
            return render_template('admin/change_password.html',
                                   error='New password must be at least 8 characters.')

        if new_password != confirm_password:
            return render_template('admin/change_password.html',
                                   error='New passwords do not match.')

        if new_password == current_password:
            return render_template('admin/change_password.html',
                                   error='New password must be different from current.')

        update_admin_password(
            admin['id'],
            generate_password_hash(new_password, method='pbkdf2:sha256')
        )

        audit_log('password_changed', 'Admin changed their own password')
        app.logger.info(f"Admin {admin['username']} changed password")

        return render_template('admin/change_password.html',
                               success='Password changed successfully.')

    return render_template('admin/change_password.html')

@app.route('/admin/<submission_type>')
@login_required
def view_submissions(submission_type):
    """View submissions by type."""
    if submission_type not in ['contacts', 'admissions', 'careers']:
        return redirect(url_for('dashboard'))
    
    status_filter = request.args.get('status', 'All')
    submissions = get_all_submissions(submission_type, status_filter)
    stats = get_stats()
    
    type_labels = {
        'contacts': 'Contact Messages',
        'admissions': 'Admissions',
        'careers': 'Job Applications'
    }
    
    return render_template('admin/inbox.html',
                         stats=stats,
                         submissions=submissions,
                         submission_type=submission_type,
                         type_label=type_labels[submission_type],
                         current_filter=status_filter)

@app.route('/admin/<submission_type>/<int:submission_id>')
@login_required
def view_message(submission_type, submission_id):
    """View a single submission and its replies."""
    if submission_type not in ['contacts', 'admissions', 'careers']:
        return redirect(url_for('dashboard'))
    
    submission = get_submission(submission_type, submission_id)
    replies = get_replies_for_submission(submission_type, submission_id)
    
    if not submission:
        return redirect(url_for('dashboard'))
    
    stats = get_stats()
    
    return render_template('admin/message.html',
                         stats=stats,
                         submission=submission,
                         submission_type=submission_type,
                         replies=replies)

@app.route('/admin/<submission_type>/<int:submission_id>/reply', methods=['POST'])
@login_required
def send_reply(submission_type, submission_id):
    """Send a reply to a submission."""
    if submission_type not in ['contacts', 'admissions', 'careers']:
        return jsonify({'success': False, 'error': 'Invalid submission type.'}), 400
    
    submission = get_submission(submission_type, submission_id)
    if not submission:
        return jsonify({'success': False, 'error': 'Submission not found.'}), 404
    
    reply_body = request.form.get('reply_body', '').strip()
    if not reply_body:
        return jsonify({'success': False, 'error': 'Reply cannot be empty.'}), 400
    
    recipient_email = submission.get('email')
    subject = f"Re: Your inquiry to {Config.SCHOOL_NAME} (Ref: #{submission_id})"
    full_body = f"{reply_body}\n\n---\n{Config.SCHOOL_NAME}\n{Config.SCHOOL_PHONE}\n{Config.SCHOOL_EMAIL}"
    
    send_email(recipient_email, subject, full_body)
    save_reply(submission_type, submission_id, recipient_email, subject, reply_body)
    update_status(submission_type, submission_id, 'Replied')
    
    app.logger.info(f"Admin {session.get('admin_username')} replied to {submission_type} #{submission_id} - sent to {recipient_email}")
    audit_log('reply_sent', f'Replied to {submission_type} #{submission_id}')
    
    return jsonify({'success': True, 'message': 'Reply sent successfully.'})

@app.route('/admin/<submission_type>/<int:submission_id>/status', methods=['POST'])
@login_required
def update_submission_status(submission_type, submission_id):
    """Update submission status."""
    if submission_type not in ['contacts', 'admissions', 'careers']:
        return jsonify({'success': False, 'error': 'Invalid submission type.'}), 400
    
    new_status = request.form.get('status', '').strip()
    notes = request.form.get('notes', '').strip()
    
    if not new_status:
        return jsonify({'success': False, 'error': 'Status is required.'}), 400
    
    update_status(submission_type, submission_id, new_status, notes if notes else None)
    
    app.logger.info(f"Admin {session.get('admin_username')} changed {submission_type} #{submission_id} status to '{new_status}'")
    audit_log('status_updated', f'Changed {submission_type} #{submission_id} to {new_status}')
    
    return jsonify({'success': True, 'message': 'Status updated.'})

@app.route('/admin/<submission_type>/bulk-action', methods=['POST'])
@login_required
def bulk_action(submission_type):
    """Perform bulk actions on submissions."""
    if submission_type not in ['contacts', 'admissions', 'careers']:
        return jsonify({'success': False, 'error': 'Invalid submission type.'}), 400
    
    data = request.get_json()
    action = data.get('action', '')
    submission_ids = data.get('ids', [])
    
    if not submission_ids:
        return jsonify({'success': False, 'error': 'No submissions selected.'}), 400
    
    if action == 'mark_replied':
        for sid in submission_ids:
            update_status(submission_type, sid, 'Replied')
    elif action == 'mark_closed':
        for sid in submission_ids:
            update_status(submission_type, sid, 'Closed')
    elif action == 'delete':
        from database import get_db
        conn = get_db()
        cursor = conn.cursor()
        table = get_table_name(submission_type)
        for sid in submission_ids:
            cursor.execute(f'DELETE FROM {table} WHERE id = ?', (sid,))
            cursor.execute('DELETE FROM replies WHERE submission_type = ? AND submission_id = ?', (submission_type, sid))
        conn.commit()
        conn.close()
    
    app.logger.info(f"Admin {session.get('admin_username')} bulk {action} on {len(submission_ids)} {submission_type}")
    audit_log('bulk_action', f'{action} on {len(submission_ids)} {submission_type}')
    
    return jsonify({'success': True, 'message': f'{action} applied to {len(submission_ids)} submissions.'})

@app.route('/admin/<submission_type>/export')
@login_required
def export_submissions(submission_type):
    """Export submissions to CSV."""
    if submission_type not in ['contacts', 'admissions', 'careers']:
        return redirect(url_for('dashboard'))
    
    import csv
    from io import StringIO
    
    submissions = get_all_submissions(submission_type)
    if not submissions:
        return redirect(url_for('view_submissions', submission_type=submission_type))
    
    si = StringIO()
    writer = csv.writer(si)
    
    if submission_type == 'contacts':
        writer.writerow(['ID', 'Name', 'Email', 'Phone', 'Subject', 'Message', 'Status', 'Notes', 'Date'])
        for s in submissions:
            writer.writerow([s['id'], s['name'], s['email'], s['phone'], s['subject'], s['message'], s['status'], s.get('notes', ''), s['created_at']])
    elif submission_type == 'admissions':
        writer.writerow(['ID', 'Parent Name', 'Email', 'Phone', 'Child Name', 'DOB', 'Grade', 'Current School', 'Message', 'Status', 'Notes', 'Date'])
        for s in submissions:
            writer.writerow([s['id'], s['parent_name'], s['email'], s['phone'], s['child_name'], s['child_dob'], s['grade_applying'], s['current_school'], s['message'], s['status'], s.get('notes', ''), s['created_at']])
    elif submission_type == 'careers':
        writer.writerow(['ID', 'Name', 'Email', 'Phone', 'Position', 'Cover Letter', 'CV', 'Status', 'Notes', 'Date'])
        for s in submissions:
            writer.writerow([s['id'], s['name'], s['email'], s['phone'], s['position_applying'], s['cover_letter'][:200], s['cv_filename'], s['status'], s.get('notes', ''), s['created_at']])
    
    output = si.getvalue()
    si.close()
    
    response = make_response(output)
    response.headers['Content-Type'] = 'text/csv'
    response.headers['Content-Disposition'] = f'attachment; filename=nyambunwa-{submission_type}-export.csv'
    
    audit_log('export', f'Exported {submission_type} data')
    app.logger.info(f"Admin {session.get('admin_username')} exported {submission_type}")
    
    return response


@app.route('/admin/<submission_type>/export/word')
@login_required
def export_submissions_word(submission_type):
    """Export submissions to Word (.docx)."""
    if submission_type not in ['contacts', 'admissions', 'careers']:
        return redirect(url_for('dashboard'))
    
    from docx import Document
    
    submissions = get_all_submissions(submission_type)
    if not submissions:
        return redirect(url_for('view_submissions', submission_type=submission_type))
    
    doc = Document()
    doc.add_heading(f'Nyambunwa Academy - {submission_type.capitalize()} Export', 0)
    doc.add_paragraph(f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M")}')
    
    for s in submissions:
        doc.add_heading(f'Submission #{s["id"]} - {s["created_at"]}', level=1)
        doc.add_paragraph(f'Status: {s["status"]}')
        
        if submission_type == 'contacts':
            doc.add_paragraph(f'Name: {s["name"]}\nEmail: {s["email"]}\nPhone: {s["phone"]}\nSubject: {s["subject"]}\n\nMessage:\n{s["message"]}')
        elif submission_type == 'admissions':
            doc.add_paragraph(f'Parent: {s["parent_name"]}\nEmail: {s["email"]}\nPhone: {s["phone"]}\nChild: {s["child_name"]}\nDOB: {s["child_dob"]}\nGrade: {s["grade_applying"]}\nCurrent School: {s["current_school"]}\n\nMessage:\n{s["message"]}')
        elif submission_type == 'careers':
            doc.add_paragraph(f'Name: {s["name"]}\nEmail: {s["email"]}\nPhone: {s["phone"]}\nPosition: {s["position_applying"]}\n\nCover Letter:\n{s["cover_letter"]}')
        
        doc.add_paragraph('-' * 50)
    
    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    
    audit_log('export', f'Exported {submission_type} data to Word')
    return send_file(buffer, as_attachment=True, download_name=f'nyambunwa-{submission_type}-export.docx', mimetype='application/vnd.openxmlformats-officedocument.wordprocessingml.document')


@app.route('/admin/<submission_type>/export/pdf')
@login_required
def export_submissions_pdf(submission_type):
    """Export submissions to PDF."""
    if submission_type not in ['contacts', 'admissions', 'careers']:
        return redirect(url_for('dashboard'))
    
    from fpdf import FPDF
    
    submissions = get_all_submissions(submission_type)
    if not submissions:
        return redirect(url_for('view_submissions', submission_type=submission_type))
    
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, f'Nyambunwa Academy - {submission_type.capitalize()} Export', new_x="LMARGIN", new_y="NEXT", align='C')
    pdf.set_font("Helvetica", "I", 10)
    pdf.cell(0, 10, f'Generated on: {datetime.now().strftime("%Y-%m-%d %H:%M")}', new_x="LMARGIN", new_y="NEXT", align='C')
    pdf.ln(10)
    
    for s in submissions:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 10, f'Submission #{s["id"]} - {s["created_at"]} (Status: {s["status"]})', new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        
        if submission_type == 'contacts':
            text = f'Name: {s["name"]}\nEmail: {s["email"]}\nPhone: {s["phone"]}\nSubject: {s["subject"]}\n\nMessage:\n{s["message"]}'
        elif submission_type == 'admissions':
            text = f'Parent: {s["parent_name"]}\nEmail: {s["email"]}\nPhone: {s["phone"]}\nChild: {s["child_name"]}\nDOB: {s["child_dob"]}\nGrade: {s["grade_applying"]}\nCurrent School: {s["current_school"]}\n\nMessage:\n{s["message"]}'
        elif submission_type == 'careers':
            text = f'Name: {s["name"]}\nEmail: {s["email"]}\nPhone: {s["phone"]}\nPosition: {s["position_applying"]}\n\nCover Letter:\n{s["cover_letter"]}'
        
        # Clean text to avoid PDF encoding errors with special characters
        clean_text = text.encode('latin-1', 'replace').decode('latin-1')
        pdf.multi_cell(0, 6, clean_text)
        pdf.ln(5)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(5)
    
    buffer = BytesIO()
    pdf.output(buffer)
    buffer.seek(0)
    
    audit_log('export', f'Exported {submission_type} data to PDF')
    return send_file(buffer, as_attachment=True, download_name=f'nyambunwa-{submission_type}-export.pdf', mimetype='application/pdf')

@app.route('/admin/audit-log')
@login_required
def view_audit_log():
    """View audit log."""
    from database import get_audit_logs
    logs = get_audit_logs(200)
    stats = get_stats()
    return render_template('admin/audit.html', logs=logs, stats=stats)

@app.route('/admin/stats')
@login_required
def admin_stats():
    """API endpoint for dashboard statistics."""
    stats = get_stats()
    return jsonify(stats)

# ============================================
# ERROR HANDLERS
# ============================================

@app.errorhandler(404)
def not_found_error(error):
    """Custom 404 page."""
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    """Custom 500 page."""
    app.logger.error(f"Server error: {error}")
    return render_template('500.html'), 500

# ============================================
# RUN THE APPLICATION
# ============================================

if __name__ == '__main__':
    debug_mode = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    
    print(f"\n{'='*50}")
    print(f"  {Config.SCHOOL_NAME} BACKEND")
    print(f"  Running at: https://nyambunwa-academy-backend.onrender.com")
    print(f"  Admin Panel: https://nyambunwa-academy-backend.onrender.com/admin")
    print(f"  Debug Mode: {debug_mode}")
    print(f"{'='*50}\n")
    app.run(debug=debug_mode, port=5000, host='0.0.0.0')