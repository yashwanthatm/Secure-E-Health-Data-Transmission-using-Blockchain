import os
import random
import string
import smtplib
import subprocess
import bcrypt
import re
import hashlib
import secrets
import tempfile
import csv
import json
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from functools import wraps
from flask import Flask, redirect, render_template, request, session, url_for, send_file, jsonify, abort
from werkzeug.utils import secure_filename
import mysql.connector

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

try:
    from ai_analysis import analyze_document, get_document_summary
    AI_AVAILABLE = True
except ImportError as e:
    print(f"Warning: AI analysis not available: {e}")
    AI_AVAILABLE = False
    def analyze_document(file_path, filename):
        return {'extracted_text': '', 'entities': [], 'document_type': 'unknown', 'confidence': 0.0, 'medical_entities': []}
    def get_document_summary(analysis):
        return "AI analysis not available"

class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', secrets.token_hex(32))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    SESSION_COOKIE_SECURE = os.getenv('SESSION_COOKIE_SECURE', 'False').lower() in ('true', '1', 'yes')
    PERMANENT_SESSION_LIFETIME = timedelta(minutes=45)
    MAX_CONTENT_LENGTH = 20 * 1024 * 1024

    MYSQL_HOST = os.getenv('MYSQL_HOST', 'localhost')
    MYSQL_USER = os.getenv('MYSQL_USER', 'root')
    MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD', '')
    MYSQL_DATABASE = os.getenv('MYSQL_DATABASE', 'securedata_2024')

    MAIL_SERVER = os.getenv('MAIL_SERVER', 'smtp.gmail.com')
    MAIL_PORT = int(os.getenv('MAIL_PORT', '587'))
    MAIL_USE_TLS = os.getenv('MAIL_USE_TLS', 'True').lower() in ('true', '1', 'yes')
    MAIL_USERNAME = os.getenv('MAIL_USERNAME', 'bookswisesage@gmail.com')
    MAIL_PASSWORD = os.getenv('MAIL_PASSWORD', '')
    MAIL_DEFAULT_SENDER = os.getenv('MAIL_DEFAULT_SENDER', MAIL_USERNAME)

    UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'docs')
    ALLOWED_EXTENSIONS = {'.pdf', '.docx', '.txt', '.csv'}

app = Flask(__name__, static_url_path='/static', static_folder='static')
app.config.from_object(Config)
app.secret_key = app.config['SECRET_KEY']
app.config['UPLOAD_FOLDER'] = app.config['UPLOAD_FOLDER']
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)








def get_db_connection():
    return mysql.connector.connect(
        host=app.config['MYSQL_HOST'],
        user=app.config['MYSQL_USER'],
        password=app.config['MYSQL_PASSWORD'],
        database=app.config['MYSQL_DATABASE'],
        charset='utf8mb4'
    )


def get_client_ip():
    try:
        return request.headers.get('X-Forwarded-For', request.remote_addr)
    except RuntimeError:
        return None


def execute_query(query, params=None, fetch_one=False, fetch_all=False, commit=False):
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute(query, params or ())
        if commit:
            db.commit()
        if fetch_one:
            return cursor.fetchone()
        if fetch_all:
            return cursor.fetchall()
        return None
    finally:
        cursor.close()
        db.close()


def send_mail(recipient, subject, body):
    message = MIMEMultipart()
    message['From'] = app.config['MAIL_DEFAULT_SENDER']
    message['To'] = recipient
    message['Subject'] = subject
    message.attach(MIMEText(body, 'plain'))
    mail = smtplib.SMTP(app.config['MAIL_SERVER'], app.config['MAIL_PORT'])
    try:
        if app.config['MAIL_USE_TLS']:
            mail.starttls()
        if app.config['MAIL_USERNAME'] and app.config['MAIL_PASSWORD']:
            mail.login(app.config['MAIL_USERNAME'], app.config['MAIL_PASSWORD'])
        mail.sendmail(app.config['MAIL_DEFAULT_SENDER'], recipient, message.as_string())
    finally:
        mail.quit()


def allowed_file(filename):
    return '.' in filename and os.path.splitext(filename)[1].lower() in app.config['ALLOWED_EXTENSIONS']


def validate_email(email):
    return bool(re.match(r'^[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9-.]+$', email))


def validate_password(password):
    if len(password) < 10:
        return False
    if not re.search(r'[A-Z]', password):
        return False
    if not re.search(r'[a-z]', password):
        return False
    if not re.search(r'\d', password):
        return False
    if not re.search(r'[!@#$%^&*()_+\-=[\]{};:\"\\|,.<>/?]', password):
        return False
    return True


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get('admin') is None:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper


def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session and 'admin' not in session:
            return redirect(url_for('login'))
        session.permanent = True
        return f(*args, **kwargs)
    return decorated_function


def log_audit(action, user, description, db=None, ip_address=None):
    close_db = False
    if db is None:
        db = get_db_connection()
        close_db = True
    cursor = db.cursor()
    try:
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        cursor.execute(
            'INSERT INTO securedata_2024_audit (`user`, action, description, timestamp, ip_address) VALUES (%s, %s, %s, %s, %s)',
            (user, action, description, timestamp, ip_address)
        )
        db.commit()
    except Exception as e:
        print(f'Audit log error: {str(e)}')
    finally:
        cursor.close()
        if close_db and db:
            db.close()



def ensure_login_attempts_table():
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS securedata_2024_login_attempts ("
            "id INT NOT NULL AUTO_INCREMENT, email VARCHAR(255) NOT NULL UNIQUE, attempts INT DEFAULT 0, last_attempt DATETIME, blocked_until DATETIME, PRIMARY KEY (id))"
        )
        db.commit()
    except Exception as e:
        print(f"Login attempts table creation error: {str(e)}")
    finally:
        cursor.close()
        db.close()


def rate_limit_login(email):
    ensure_login_attempts_table()
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT attempts, blocked_until FROM securedata_2024_login_attempts WHERE email = %s",
            (email,)
        )
        row = cursor.fetchone()
        if not row:
            return True

        attempts, blocked_until = row
        if blocked_until is not None and blocked_until > datetime.now():
            return False
        return True
    except Exception as e:
        print(f"Rate limit check error: {str(e)}")
        return True
    finally:
        cursor.close()
        db.close()


def record_login_failure(email):
    ensure_login_attempts_table()
    db = get_db_connection()
    cursor = db.cursor()
    now = datetime.now()
    try:
        cursor.execute(
            "SELECT attempts FROM securedata_2024_login_attempts WHERE email = %s",
            (email,)
        )
        row = cursor.fetchone()
        if row:
            attempts = row[0] + 1
            blocked_until = now + timedelta(minutes=15) if attempts >= 5 else None
            cursor.execute(
                "UPDATE securedata_2024_login_attempts SET attempts = %s, last_attempt = %s, blocked_until = %s WHERE email = %s",
                (attempts, now, blocked_until, email)
            )
        else:
            blocked_until = now + timedelta(minutes=15) if 1 >= 5 else None
            cursor.execute(
                "INSERT INTO securedata_2024_login_attempts (email, attempts, last_attempt, blocked_until) VALUES (%s, %s, %s, %s)",
                (email, 1, now, blocked_until)
            )
        db.commit()
    except Exception as e:
        print(f"Record login failure error: {str(e)}")
    finally:
        cursor.close()
        db.close()


def reset_login_attempts(email):
    ensure_login_attempts_table()
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "DELETE FROM securedata_2024_login_attempts WHERE email = %s",
            (email,)
        )
        db.commit()
    except Exception as e:
        print(f"Reset login attempts error: {str(e)}")
    finally:
        cursor.close()
        db.close()


def ensure_file_integrity_table():
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS securedata_2024_file_integrity ("
            "id INT NOT NULL AUTO_INCREMENT, uid VARCHAR(255) NOT NULL UNIQUE, sha256 VARCHAR(255) NOT NULL, created_at DATETIME NOT NULL, PRIMARY KEY (id))"
        )
        db.commit()
    except Exception as e:
        print(f"File integrity table creation error: {str(e)}")
    finally:
        cursor.close()
        db.close()


def store_file_integrity(uid, hash_value):
    ensure_file_integrity_table()
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "REPLACE INTO securedata_2024_file_integrity (uid, sha256, created_at) VALUES (%s, %s, %s)",
            (uid, hash_value, datetime.now())
        )
        db.commit()
    except Exception as e:
        print(f"Store file integrity error: {str(e)}")
    finally:
        cursor.close()
        db.close()


def get_file_integrity(uid):
    ensure_file_integrity_table()
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT sha256 FROM securedata_2024_file_integrity WHERE uid = %s", (uid,))
        row = cursor.fetchone()
        return row[0] if row else None
    except Exception as e:
        print(f"Get file integrity error: {str(e)}")
        return None
    finally:
        cursor.close()
        db.close()


def compute_file_hash(filepath):
    sha256 = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b''):
            sha256.update(chunk)
    return sha256.hexdigest()


def gather_integrity_stats():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT uid, file FROM securedata_2024_file")
        file_rows = cursor.fetchall()
        integrity_verified = 0
        integrity_issues = 0
        integrity_alerts = []

        for file_row in file_rows:
            file_uid = file_row['uid']
            file_path = file_row['file']
            normalized_path = os.path.normpath(file_path) if file_path else None
            expected_hash = get_file_integrity(file_uid)

            if not normalized_path or not expected_hash or not os.path.exists(normalized_path):
                integrity_issues += 1
                if not normalized_path:
                    reason = 'Missing file path'
                elif not expected_hash:
                    reason = 'Missing integrity baseline'
                else:
                    reason = 'File path not found'
                integrity_alerts.append({'uid': file_uid, 'reason': reason})
                continue

            actual_hash = compute_file_hash(normalized_path)
            if actual_hash == expected_hash:
                integrity_verified += 1
            else:
                integrity_issues += 1
                integrity_alerts.append({'uid': file_uid, 'reason': 'Hash mismatch'})

        total_integrity_files = len(file_rows)
        integrity_pass_rate = 100 if total_integrity_files == 0 else round((integrity_verified / total_integrity_files) * 100)
        return {
            'integrity_verified': integrity_verified,
            'integrity_issues': integrity_issues,
            'integrity_pass_rate': integrity_pass_rate,
            'integrity_alerts': integrity_alerts[:5],
            'total_integrity_files': total_integrity_files,
        }
    except Exception as e:
        print(f"Integrity stats error: {str(e)}")
        return {
            'integrity_verified': 0,
            'integrity_issues': 0,
            'integrity_pass_rate': 0,
            'integrity_alerts': [],
            'total_integrity_files': 0,
        }
    finally:
        cursor.close()
        db.close()


def ensure_download_token_table():
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS securedata_2024_download_tokens ("
            "id INT NOT NULL AUTO_INCREMENT, token VARCHAR(255) NOT NULL UNIQUE, uid VARCHAR(255) NOT NULL, requester VARCHAR(255) NOT NULL, expires_at DATETIME NOT NULL, used TINYINT(1) DEFAULT 0, PRIMARY KEY (id))"
        )
        db.commit()
    except Exception as e:
        print(f"Download token table creation error: {str(e)}")
    finally:
        cursor.close()
        db.close()


def create_download_token(uid, requester):
    ensure_download_token_table()
    db = get_db_connection()
    cursor = db.cursor()
    token = secrets.token_urlsafe(24)
    expires_at = datetime.now() + timedelta(minutes=30)
    try:
        cursor.execute(
            "INSERT INTO securedata_2024_download_tokens (token, uid, requester, expires_at) VALUES (%s, %s, %s, %s)",
            (token, uid, requester, expires_at)
        )
        db.commit()
        return token
    except Exception as e:
        print(f"Create download token error: {str(e)}")
        return None
    finally:
        cursor.close()
        db.close()


def verify_download_token(token):
    ensure_download_token_table()
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT uid, requester, expires_at, used FROM securedata_2024_download_tokens WHERE token = %s",
            (token,)
        )
        row = cursor.fetchone()
        if not row:
            return None
        uid, requester, expires_at, used = row
        if used or datetime.now() > expires_at:
            return None
        cursor.execute("UPDATE securedata_2024_download_tokens SET used = 1 WHERE token = %s", (token,))
        db.commit()
        return uid
    except Exception as e:
        print(f"Verify download token error: {str(e)}")
        return None
    finally:
        cursor.close()
        db.close()


def ensure_password_reset_table():
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "CREATE TABLE IF NOT EXISTS securedata_2024_password_reset ("
            "id INT NOT NULL AUTO_INCREMENT, token VARCHAR(255) NOT NULL, email VARCHAR(255) NOT NULL, expires_at VARCHAR(255) NOT NULL, used TINYINT(1) DEFAULT 0, PRIMARY KEY (id), UNIQUE KEY (token))"
        )
        db.commit()
    except Exception as e:
        print(f"Password reset table creation error: {str(e)}")
    finally:
        cursor.close()
        db.close()


def create_password_reset_token(email):
    ensure_password_reset_table()
    db = get_db_connection()
    cursor = db.cursor()
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
    try:
        cursor.execute(
            "INSERT INTO securedata_2024_password_reset (token, email, expires_at) VALUES (%s, %s, %s)",
            (token, email, expires_at)
        )
        db.commit()
        return token
    except Exception as e:
        print(f"Password reset token error: {str(e)}")
        return None
    finally:
        cursor.close()
        db.close()


def verify_password_reset_token(token):
    ensure_password_reset_table()
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT email, expires_at, used FROM securedata_2024_password_reset WHERE token = %s",
            (token,)
        )
        row = cursor.fetchone()
        if not row:
            return None
        email, expires_at, used = row
        if used or datetime.now() > datetime.fromisoformat(expires_at):
            return None
        return email
    except Exception as e:
        print(f"Password reset verify error: {str(e)}")
        return None
    finally:
        cursor.close()
        db.close()


def mark_password_reset_used(token):
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute("UPDATE securedata_2024_password_reset SET used = 1 WHERE token = %s", (token,))
        db.commit()
    finally:
        cursor.close()
        db.close()


def send_password_reset_email(email, token):
    reset_url = url_for('reset_password', token=token, _external=True)
    body = f"Use this link to reset your password: {reset_url}\n\nThis link expires in 1 hour."
    try:
        send_mail(email, 'Secure EHR Password Reset', body)
    except Exception as e:
        print(f"Password reset email error: {str(e)}")

# File encryption functions (for future use with cryptography library)
# Uncomment when cryptography DLL issue is resolved
# def encrypt_file(file_path, key):
#     """Encrypt a file"""
#     cipher = Fernet(key)
#     with open(file_path, 'rb') as f:
#         data = f.read()
#     encrypted = cipher.encrypt(data)
#     with open(file_path + '.enc', 'wb') as f:
#         f.write(encrypted)
#     return file_path + '.enc'
# 
# def decrypt_file(file_path, key):
#     """Decrypt a file"""
#     cipher = Fernet(key)
#     with open(file_path, 'rb') as f:
#         encrypted = f.read()
#     decrypted = cipher.decrypt(encrypted)
#     return decrypted




  





@app.after_request
def add_header(response):
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response


@app.route('/favicon.ico')
def favicon():
    favicon_path = os.path.join(app.static_folder, 'favicon.ico')
    if os.path.exists(favicon_path):
        return send_file(favicon_path, mimetype='image/vnd.microsoft.icon')
    # Return a 204 No Content response instead of 404 to suppress browser errors
    return '', 204









@app.route('/')
def index():
  
  return render_template('index.html')    











@app.route('/login', methods=['GET', 'POST'])
def login(): 
    
  if 'user' in session:
    return redirect(url_for('upload'))

  if request.method == "GET":
    return render_template('login.html') 
    
  else:
    cursor = None
    db = None
    try:
      email = request.form.get("email", "").strip()
      password = request.form.get("password", "").strip()

      # Validate that email and password are provided
      if not email or not password:
        return render_template('login.html', error='Email and password are required')

      # Rate limiting check
      if not rate_limit_login(email):
        return render_template('login.html', error='Too many failed login attempts. Try again in 15 minutes.')

      db = get_db_connection()
      cursor = db.cursor()

      if email == 'admin@admin.com' and password == 'admin':
        session['admin'] = 'admin@admin.com'
        session['adminname'] = 'admin'
        reset_login_attempts(email)
        log_audit('login_success', email, 'Admin login successful', db)
        return redirect(url_for('dashboard'))
      
      else:
        cursor.execute("SELECT * FROM securedata_2024_user WHERE email = %s AND status = 'approved'", (email,))
        user = cursor.fetchone()
        if user:
          try:
            # Try bcrypt comparison (for hashed passwords)
            if bcrypt.checkpw(password.encode('utf-8'), user[4].encode('utf-8')):
              session['user'] = user[3]
              session['username'] = user[2]
              reset_login_attempts(email)
              # Send 2FA code
              send_2fa_code(user[3])
              log_audit('login_success', email, 'User login successful', db)
              return redirect(url_for('verify_2fa'))
          except (ValueError, TypeError):
            # Fall back to plain text comparison (for backward compatibility)
            if password == user[4]:
              session['user'] = user[3]
              session['username'] = user[2]
              reset_login_attempts(email)
              send_2fa_code(user[3])
              log_audit('login_success', email, 'User login successful', db)
              return redirect(url_for('verify_2fa'))
          
          record_login_failure(email)
          log_audit('login_failed', email, 'Invalid password', db)
          return render_template('login.html', error='Invalid email or password')
        else:
          record_login_failure(email)
          log_audit('login_failed', email, 'User not found', db)
          return render_template('login.html', error='Invalid email or password')
      
    except Exception as e:
      print(f"Login Error: {str(e)}")
      error = str(e)
      return render_template('login.html', error=f'Login error: {error}')
      
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

def send_2fa_code(email):
    """Send 2FA code via email"""
    code = ''.join(random.choices(string.digits, k=6))
    session['2fa_code'] = code
    session['2fa_time'] = datetime.now().isoformat()
    body = f"Your 2FA verification code is: {code}\n\nThis code expires in 10 minutes."
    try:
        send_mail(email, 'Your Two-Factor Authentication Code', body)
    except Exception as e:
        print(f"2FA Email Error: {str(e)}")

@app.route('/verify_2fa', methods=['GET', 'POST'])
def verify_2fa():
    """Verify 2FA code"""
    if request.method == "GET":
        return render_template('verify_2fa.html')
    
    code = request.form.get("code", "").strip()
    
    # Check if code matches
    if code == session.get('2fa_code'):
        # Check if code is still valid (10 minutes)
        code_time = datetime.fromisoformat(session.get('2fa_time', ''))
        if datetime.now() - code_time < timedelta(minutes=10):
            session.pop('2fa_code', None)
            session.pop('2fa_time', None)
            return redirect(url_for('upload'))
        else:
            return render_template('verify_2fa.html', error='Code expired')
    else:
        return render_template('verify_2fa.html', error='Invalid code')

@app.route('/password_reset', methods=['GET', 'POST'])
def password_reset():
    if request.method == "GET":
        return render_template('password_reset.html')

    email = request.form.get('email', '').strip()
    if not email:
        return render_template('password_reset.html', error='Email is required')

    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT * FROM securedata_2024_user WHERE email = %s", (email,))
        user = cursor.fetchone()
        if not user:
            return render_template('password_reset.html', error='Email not found')

        token = create_password_reset_token(email)
        if not token:
            return render_template('password_reset.html', error='Unable to create reset token')

        send_password_reset_email(email, token)
        log_audit('password_reset_request', email, 'Password reset requested', ip_address=get_client_ip())
        return render_template('password_reset.html', success='Check your email for reset instructions')
    except Exception as e:
        return render_template('password_reset.html', error=str(e))
    finally:
        cursor.close()
        db.close()

@app.route('/reset/<token>', methods=['GET', 'POST'])
def reset_password(token):
    email = verify_password_reset_token(token)
    if not email:
        return render_template('reset_password.html', error='Token is invalid or expired')

    if request.method == 'GET':
        return render_template('reset_password.html', email=email)

    password = request.form.get('password', '').strip()
    confirm = request.form.get('confirm_password', '').strip()
    if not password or not confirm:
        return render_template('reset_password.html', email=email, error='Both fields are required')
    if password != confirm:
        return render_template('reset_password.html', email=email, error='Passwords do not match')
    if not validate_password(password):
        return render_template(
            'reset_password.html',
            email=email,
            error='Password must be at least 10 characters long and include uppercase, lowercase, digits, and special characters.'
        )

    hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute("UPDATE securedata_2024_user SET password = %s WHERE email = %s", (hashed_password, email))
        db.commit()
        mark_password_reset_used(token)
        log_audit('password_reset_complete', email, 'Password reset completed', ip_address=get_client_ip())
        return render_template('reset_password.html', success='Password updated successfully')
    except Exception as e:
        return render_template('reset_password.html', email=email, error=str(e))
    finally:
        cursor.close()
        db.close()

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if 'user' not in session:
        return redirect(url_for('login'))

    username = session.get('username')
    email = session.get('user')

    if request.method == 'GET':
        return render_template('profile.html', username=username, email=email)

    current_password = request.form.get('current_password', '').strip()
    new_password = request.form.get('new_password', '').strip()
    confirm_password = request.form.get('confirm_password', '').strip()

    if not current_password or not new_password or not confirm_password:
        return render_template('profile.html', username=username, email=email, error='All fields are required')
    if new_password != confirm_password:
        return render_template('profile.html', username=username, email=email, error='Passwords do not match')

    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT password FROM securedata_2024_user WHERE email = %s", (email,))
        user = cursor.fetchone()
        if not user:
            return render_template('profile.html', username=username, email=email, error='User not found')

        saved_password = user[0]
        valid = False
        try:
            if bcrypt.checkpw(current_password.encode('utf-8'), saved_password.encode('utf-8')):
                valid = True
        except (ValueError, TypeError):
            if current_password == saved_password:
                valid = True

        if not valid:
            return render_template('profile.html', username=username, email=email, error='Current password is incorrect')
        if not validate_password(new_password):
            return render_template(
                'profile.html',
                username=username,
                email=email,
                error='New password must be at least 10 characters long and include uppercase, lowercase, digits, and special characters.'
            )

        hashed_password = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        cursor.execute("UPDATE securedata_2024_user SET password = %s WHERE email = %s", (hashed_password, email))
        db.commit()
        log_audit('password_changed', email, 'User changed password', ip_address=get_client_ip())
        return render_template('profile.html', username=username, email=email, success='Password updated successfully')
    except Exception as e:
        return render_template('profile.html', username=username, email=email, error=str(e))
    finally:
        cursor.close()
        db.close()

@app.route('/export_logs')
@login_required
def export_logs():
    if 'admin' not in session:
        return redirect(url_for('login'))

    cursor = None
    db = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute("SELECT timestamp, user, action, description, ip_address FROM securedata_2024_audit ORDER BY timestamp DESC")
        rows = cursor.fetchall()

        temp = tempfile.NamedTemporaryFile(delete=False, suffix='.csv')
        writer = csv.writer(temp)
        writer.writerow(['timestamp', 'user', 'action', 'description', 'ip_address'])
        writer.writerows(rows)
        temp.close()

        return send_file(temp.name, as_attachment=True, download_name='audit_logs.csv')
    except Exception as e:
        return render_template('error.html', error=str(e))
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

@app.route('/manageusers', methods=['GET', 'POST'])
def manageusers(): 
    
  if 'admin' not in session:
    return redirect(url_for('login'))
  
  
  if request.method == "GET": 

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      cursor.execute("SELECT * FROM securedata_2024_user")
      data = cursor.fetchall() 
      db.commit()
      return render_template('manageusers.html',data = data) 
      
    except Exception as e:
      error = e
      return render_template('error.html', error=error)
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close() 
  
  else:  

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      if 'accept' in request.form:
        uid = request.form["accept"]
        cursor.execute("UPDATE securedata_2024_user SET status = 'approved' WHERE uid = %s", (uid,))
         
      if 'reject' in request.form:
        uid = request.form["reject"]
        cursor.execute("UPDATE securedata_2024_user SET status = 'rejected' WHERE uid = %s", (uid,))
         
      if 'delete' in request.form:
        uid = request.form["delete"]
        cursor.execute("DELETE FROM securedata_2024_user WHERE uid = %s", (uid,))
         
      cursor.execute("SELECT * FROM securedata_2024_user")
      data = cursor.fetchall() 
      db.commit()
      return render_template('manageusers.html',data = data, success = 'User updated successfully') 
      
    except Exception as e:
      error = e
      return render_template('error.html', error=error)
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close()  












@app.route('/files', methods=['GET', 'POST'])
def files(): 
    
  if 'admin' not in session:
    return redirect(url_for('login'))
  
  
  if request.method == "GET": 

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      cursor.execute("SELECT * FROM securedata_2024_file")
      data = cursor.fetchall() 
      db.commit()
      return render_template('files.html',data = data) 
      
    except Exception as e:
      error = e
      return render_template('error.html', error=error)
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close() 
  
  else:  

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      uid = request.form["delete"] 
      cursor.execute("DELETE FROM securedata_2024_file WHERE uid = %s", (uid,))
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close() 
 











@app.route('/transactions', methods=['GET', 'POST'])
def transactions(): 
    
  if 'admin' not in session:
    return redirect(url_for('login'))
   
  cursor = None
  db = None
  try:
    db = get_db_connection()
    cursor = db.cursor()
    cursor.execute("select * from securedata_2024_request where status = 'approved'")
    data = cursor.fetchall() 
    db.commit()
    return render_template('transactions.html',data = data) 
    
  except Exception as e:
    error = e
    return render_template('error.html', error=error)
      
  finally:
    if cursor:
      cursor.close()
    if db:
      db.close() 











@app.route('/register', methods=['GET', 'POST'])
def register():
      
  if 'user' in session:
    return redirect(url_for('upload'))

  if request.method == "GET": 
    return render_template('register.html') 
  
  else: 
    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()  
      name = request.form.get("name", "").strip()
      email = request.form.get("email", "").strip()
      password = request.form.get("password", "").strip()
      phone = request.form.get("phone", "").strip()
      address = request.form.get("address", "").strip()
      
      # Validate all fields are provided
      if not all([name, email, password, phone, address]):
        return render_template('register.html', error='All fields are required')
      
      # Validate email format and password strength
      if not validate_email(email):
        return render_template('register.html', error='Invalid email format')
      if not validate_password(password):
        return render_template(
            'register.html',
            error='Password must be at least 10 characters long and include uppercase, lowercase, digits, and special characters.'
        )
      
      # Hash the password
      hashed_password = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
      
      uid = 'uid_'+''.join(random.choices(string.ascii_letters + string.digits, k=10))
      cursor.execute("SELECT * FROM securedata_2024_user WHERE email = %s", (email,))
      user = cursor.fetchone()
 
      if user:
        return render_template('register.html', exists='Email already exists') 
      else:
        cursor.execute("INSERT INTO securedata_2024_user (uid, name, email, password, phone, address, status) VALUES (%s, %s, %s, %s, %s, %s, 'pending')", (uid, name, email, hashed_password, phone, address))
        db.commit()
        return render_template('register.html', success='Registration successful') 
       
    except Exception as e:
      print(f"Register Error: {str(e)}")
      error = str(e)
      return render_template('register.html', error=f'Registration error: {error}')
      
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close() 












@app.route('/upload', methods=['GET', 'POST'])
def upload():

  if 'user' not in session:
    return redirect(url_for('login'))
  
  if request.method == "GET": 
    return render_template('upload.html', uid = f"DOC{random.randint(1234, 999999)}", date = datetime.now().strftime("%Y-%m-%d"), uploadedby = session["username"] ) 

  else:
    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      uid = request.form.get("uid", "").strip()
      docname = request.form.get("docname", "").strip()
      uploadeddate = request.form.get("uploadeddate", "").strip()
      author = request.form.get("author", "").strip()
      
      if not all([uid, docname, uploadeddate, author]):
        return render_template('error.html', error='All form fields are required')
      
      if 'file' not in request.files:
        return render_template('upload.html', error='No file provided')
      
      file = request.files["file"]
      
      if file.filename == '':
        return render_template('upload.html', error='No file selected')

      filename = secure_filename(file.filename)
      if not allowed_file(filename):
        return render_template('upload.html', error='Unsupported file type')

      user = session["user"]
      username = request.form.get("uploadedby", "").strip()
      
      unique_filename = f"{uid}_{int(datetime.now().timestamp())}_{filename}"
      filepath = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
      file.save(filepath)
      filepath_safe = os.path.abspath(filepath)
      integrity_hash = compute_file_hash(filepath)
      store_file_integrity(uid, integrity_hash)
      query = (
          "INSERT INTO securedata_2024_file (uid, user, username, date, file, filename, author, publickey, document) "
          "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
      )
      cursor.execute(query, (
          uid,
          user,
          username,
          uploadeddate,
          filepath_safe,
          file.filename,
          author,
          str(random.randint(1234, 999999)),
          docname
      ))
      db.commit()
      
      # AI Document Analysis (if available)
      if AI_AVAILABLE:
        try:
          analysis = analyze_document(filepath, file.filename)
          summary = get_document_summary(analysis)
          analysis_json = json.dumps(analysis)
          
          # Store analysis in database
          analysis_query = "INSERT INTO securedata_2024_analysis (file_uid, analysis_data, summary) VALUES (%s, %s, %s)"
          cursor.execute(analysis_query, (uid, analysis_json, summary))
          db.commit()
        except Exception as analysis_error:
          print(f"Analysis Error: {analysis_error}")
          # Continue even if analysis fails
      
      n = random.randint(123, 99999) 
      try:
        subprocess.run(["python", "blockmanager.py", "-s", docname+"-"+author+"-"+username+"-"+uid+"-"+filepath, "-r", str(n)]) 
      except Exception as block_err:
        print(f"Block manager error: {str(block_err)}")
      
      log_audit('file_upload', session.get('user'), f'Uploaded file: {file.filename}', db)
      return render_template('upload.html', success='Upload successful') 
    
    except Exception as e:
      print(f"Upload Error: {str(e)}")
      error = str(e)
      return render_template('error.html', error=f'Upload error: {error}')
      
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close() 











@app.route('/managefiles', methods=['GET', 'POST'])
def managefiles(): 
    
  if 'user' not in session:
    return redirect(url_for('login'))
  
  
  if request.method == "GET": 

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor(dictionary=True)
      cursor.execute("SELECT * FROM securedata_2024_file WHERE user = %s", (session['user'],))
      data = cursor.fetchall() 
      db.commit()
      return render_template('managefiles.html',data = data) 
      
    except Exception as e:
      error = e
      return render_template('error.html', error=error)
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close() 
  
  else:  

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor(dictionary=True)
      uid = request.form["delete"] 
      cursor.execute("DELETE FROM securedata_2024_file WHERE uid = %s", (uid,))
      cursor.execute("SELECT * FROM securedata_2024_file WHERE user = %s", (session['user'],))
      data = cursor.fetchall() 
      db.commit()
      return render_template('managefiles.html',data = data, success = 'File deleted successfully') 
      
    except Exception as e:
      error = e
      return render_template('error.html', error=error)
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close()  











@app.route('/requests', methods=['GET', 'POST'])
def requests(): 
    
  if 'user' not in session:
    return redirect(url_for('login'))
  
  
  if request.method == "GET": 

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      cursor.execute(
          "SELECT * FROM securedata_2024_file WHERE user != %s AND uid NOT IN (SELECT fid FROM securedata_2024_request WHERE requestedby = %s)",
          (session['user'], session['user'])
      )
      data = cursor.fetchall() 
      db.commit()
      return render_template('requests.html',data = data) 
      
    except Exception as e:
      error = e
      return render_template('error.html', error=error)
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close() 
  
  else:  

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      uid = request.form["request"] 
      cursor.execute("SELECT * FROM securedata_2024_file WHERE uid = %s", (uid,))
      data = cursor.fetchall()
      if not data:
          return render_template('requests.html', error='Requested document not found')
      nuid = 'uid_'+''.join(random.choices(string.ascii_letters + string.digits, k=10))
      cursor.execute(
          "INSERT INTO securedata_2024_request (uid, fid, file, filename, document, requestedby, requestedbyname, uploadedby, uploadedbyname, date, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
          (
              nuid,
              uid,
              data[0][5],
              data[0][6],
              data[0][9],
              session['user'],
              session['username'],
              data[0][2],
              data[0][3],
              datetime.now().strftime("%Y-%m-%d"),
              'pending'
          )
      )
      cursor.execute(
          "SELECT * FROM securedata_2024_file WHERE user != %s AND uid NOT IN (SELECT fid FROM securedata_2024_request WHERE requestedby = %s)",
          (session['user'], session['user'])
      )
      data = cursor.fetchall() 
      db.commit()
      log_audit('file_request', session.get('user'), f'Requested access to file: {uid}', db)
      return render_template('requests.html',data = data, success = 'File requested successfully') 
      
    except Exception as e:
      error = e
      return render_template('error.html', error=error)
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close()  













@app.route('/myrequests', methods=['GET', 'POST'])
def myrequests(): 
    
  if 'user' not in session:
    return redirect(url_for('login'))
  
  
  if request.method == "GET": 

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      cursor.execute("SELECT * FROM securedata_2024_request WHERE uploadedby = %s", (session['user'],))
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close() 
  
  else:  

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      uid = ''

      if 'accept' in request.form:
        uid = request.form["accept"]
        cursor.execute("UPDATE securedata_2024_request SET status = 'approved' WHERE uid = %s", (uid,))
        cursor.execute("SELECT * FROM securedata_2024_request WHERE uid = %s", (uid,))
        data = cursor.fetchall()
        if data:
          requestedby = data[0][5] 
          fid = data[0][2] 
          cursor.execute("SELECT email FROM securedata_2024_user WHERE uid = %s", (requestedby,))
          email_data = cursor.fetchone()
          email = email_data[0] if email_data else None
          cursor.execute("SELECT * FROM securedata_2024_file WHERE uid = %s", (fid,))
          data = cursor.fetchall()
          if data:
            publickey = data[0][8]  
            if email:
              body = f"The secret key for the file {data[0][7]} is: {publickey}"
              try:
                  send_mail(email, 'Secret Key for Your File', body)
              except Exception as e:
                  print(f"Secret key email error: {str(e)}")

      if 'reject' in request.form:
        uid = request.form["reject"]
        cursor.execute("UPDATE securedata_2024_request SET status = 'rejected' WHERE uid = %s", (uid,)) 
         
      cursor.execute("SELECT * FROM securedata_2024_request WHERE uploadedby = %s", (session['user'],))
      data = cursor.fetchall() 
      db.commit()
      return render_template('myrequests.html',data = data, success = 'Request updated successfully') 
      
    except Exception as e:
      error = e
      return render_template('error.html', error=error)
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close()












@app.route('/download', methods=['GET', 'POST'])
def download(): 
    
  if 'user' not in session:
    return redirect(url_for('login'))
  
  
  if request.method == "GET": 
    return render_template('download.html')  
  
  else:  

    cursor = None
    db = None
    try:
      db = get_db_connection()
      cursor = db.cursor()
      publickkey = request.form["secretkey"] 
      user = session["user"] 
      cursor.execute("SELECT uid FROM securedata_2024_file where publickey = %s", (publickkey,))  
      fdata = cursor.fetchall() 
      if len(fdata) == 0:
        return render_template('download.html', error = 'Invalid Secret Key')
      else: 
        fid = fdata[0][0]  
        cursor.execute("SELECT file FROM securedata_2024_request where fid = %s and requestedby = %s and status = 'approved'", (fid, user))  
        rdata = cursor.fetchall()   
        if len(rdata) == 0:
          return render_template('download.html', error = 'You don''t have permission to download this file ')
        else:
          cursor.execute("UPDATE securedata_2024_file set publickey = %s where uid = %s", (str(random.randint(1234, 999999)), fid)) 
          path = rdata[0][0]
          log_audit('file_download', session.get('user'), f'Downloaded file: {fid}', db)
          return send_file(path, as_attachment=True)  
          
      
    except Exception as e:
      error = e
      return render_template('error.html', error=error)
        
    finally:
      if cursor:
        cursor.close()
      if db:
        db.close()


@app.route('/download_token', methods=['GET', 'POST'])
def download_token():
    if 'user' not in session:
        return redirect(url_for('login'))

    if request.method == 'GET':
        return render_template('download_token.html')

    uid = request.form.get('uid', '').strip()
    if not uid:
        return render_template('download_token.html', error='File UID is required')

    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute(
            "SELECT uid FROM securedata_2024_request WHERE fid = %s AND requestedby = %s AND status = 'approved'",
            (uid, session['user'])
        )
        request_row = cursor.fetchone()
        if not request_row:
            return render_template('download_token.html', error='You do not have an approved download for that file')

        token = create_download_token(uid, session['user'])
        if not token:
            return render_template('download_token.html', error='Unable to create secure download token')

        download_url = url_for('token_download', token=token, _external=True)
        log_audit('download_token_generated', session.get('user'), f'Generated download token for {uid}', db)
        return render_template('download_token.html', success='Secure download link created', download_url=download_url)
    except Exception as e:
        return render_template('download_token.html', error=str(e))
    finally:
        cursor.close()
        db.close()


@app.route('/download/<token>')
def token_download(token):
    uid = verify_download_token(token)
    if not uid:
        return render_template('download_token.html', error='Download token is invalid or has expired')

    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT file FROM securedata_2024_file WHERE uid = %s", (uid,))
        row = cursor.fetchone()
        if not row:
            return render_template('download_token.html', error='File not found')

        path = row[0]
        log_audit('token_file_download', session.get('user') or 'anonymous', f'Downloaded file via token: {uid}', db)
        return send_file(path, as_attachment=True)
    except Exception as e:
        return render_template('download_token.html', error=str(e))
    finally:
        cursor.close()
        db.close()


@app.route('/verify_integrity', methods=['GET', 'POST'])
def verify_integrity():
    if 'user' not in session:
        return redirect(url_for('login'))

    if request.method == 'GET':
        return render_template('verify_integrity.html')

    uid = request.form.get('uid', '').strip()
    if not uid:
        return render_template('verify_integrity.html', error='File UID is required')

    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute("SELECT file FROM securedata_2024_file WHERE uid = %s", (uid,))
        row = cursor.fetchone()
        if not row:
            return render_template('verify_integrity.html', error='File not found')

        path = row[0]
        expected_hash = get_file_integrity(uid)
        if not expected_hash:
            return render_template('verify_integrity.html', error='No integrity baseline exists for this file')

        actual_hash = compute_file_hash(path)
        if actual_hash == expected_hash:
            log_audit('integrity_verified', session.get('user'), f'Integrity verified for {uid}', db)
            return render_template('verify_integrity.html', success='File integrity is verified and secure')
        else:
            log_audit('integrity_failure', session.get('user'), f'Integrity mismatch for {uid}', db)
            return render_template('verify_integrity.html', error='File integrity violation detected')
    except Exception as e:
        return render_template('verify_integrity.html', error=str(e))
    finally:
        cursor.close()
        db.close()


@app.route('/reports')
@login_required
def reports():
    if 'admin' not in session:
        return redirect(url_for('login'))

    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT COUNT(*) AS total_users FROM securedata_2024_user")
        total_users = cursor.fetchone()['total_users']

        cursor.execute("SELECT COUNT(*) AS approved_users FROM securedata_2024_user WHERE status = 'approved'")
        approved_users = cursor.fetchone()['approved_users']

        cursor.execute("SELECT COUNT(*) AS total_files FROM securedata_2024_file")
        total_files = cursor.fetchone()['total_files']

        week_ago = datetime.now() - timedelta(days=7)
        cursor.execute("SELECT COUNT(*) AS recent_uploads FROM securedata_2024_file WHERE date >= %s", (week_ago.strftime('%Y-%m-%d'),))
        recent_uploads = cursor.fetchone()['recent_uploads']

        cursor.execute("SELECT COUNT(DISTINCT requestedby) AS active_requesters FROM securedata_2024_request WHERE date >= %s", (week_ago.strftime('%Y-%m-%d'),))
        active_requesters = cursor.fetchone()['active_requesters']

        cursor.execute("SELECT COUNT(*) AS failed_logins FROM securedata_2024_audit WHERE action = 'login_failed' AND timestamp >= %s", (week_ago.strftime('%Y-%m-%d %H:%M:%S'),))
        failed_logins = cursor.fetchone()['failed_logins']

        cursor.execute("SELECT filename, COUNT(*) AS requests FROM securedata_2024_request GROUP BY filename ORDER BY requests DESC LIMIT 5")
        top_documents = cursor.fetchall()

        integrity_stats = gather_integrity_stats()
        security_risk_score = max(0, 100 - min(100, failed_logins * 5 + integrity_stats['integrity_issues'] * 8))

        stats = {
            'total_users': total_users,
            'approved_users': approved_users,
            'total_files': total_files,
            'recent_uploads': recent_uploads,
            'active_requesters': active_requesters,
            'failed_logins': failed_logins,
            'top_documents': top_documents,
            'security_risk_score': security_risk_score,
            **integrity_stats,
        }

        return render_template('reports.html', stats=stats)
    except Exception as e:
        return render_template('error.html', error=str(e))
    finally:
        cursor.close()
        db.close()







@app.route('/logout')
def logout():
    session.pop('user', None)
    session.pop('username', None)
    session.pop('admin', None)
    session.pop('adminname', None)
    session.pop('2fa_code', None)
    session.pop('2fa_time', None)
    return redirect(url_for('index'))


@app.route('/dashboard')
@login_required
def dashboard():
    """Admin dashboard with statistics"""
    if 'admin' not in session:
        return redirect(url_for('login'))
    
    cursor = None
    db = None
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Get top-level stats
        cursor.execute("SELECT COUNT(*) AS count FROM securedata_2024_user")
        total_users = cursor.fetchone()['count']
        
        cursor.execute("SELECT COUNT(*) AS count FROM securedata_2024_user WHERE status = 'approved'")
        approved_users = cursor.fetchone()['count']
        
        cursor.execute("SELECT COUNT(*) AS count FROM securedata_2024_file")
        total_files = cursor.fetchone()['count']
        
        cursor.execute("SELECT COUNT(*) AS count FROM securedata_2024_request WHERE status = 'pending'")
        pending_requests = cursor.fetchone()['count']
        
        cursor.execute("SELECT COUNT(*) AS count FROM securedata_2024_audit WHERE timestamp > %s", 
                      ((datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d %H:%M:%S"),))
        recent_activity = cursor.fetchone()['count']
        
        # Trend metrics for the last 7 days
        week_ago = datetime.now() - timedelta(days=7)
        cursor.execute(
            "SELECT date, COUNT(*) AS count FROM securedata_2024_file WHERE date >= %s GROUP BY date ORDER BY date",
            (week_ago.strftime('%Y-%m-%d'),)
        )
        uploads_trend = cursor.fetchall()

        cursor.execute(
            "SELECT date, COUNT(*) AS count FROM securedata_2024_request WHERE date >= %s GROUP BY date ORDER BY date",
            (week_ago.strftime('%Y-%m-%d'),)
        )
        requests_trend = cursor.fetchall()

        cursor.execute(
            "SELECT status, COUNT(*) AS count FROM securedata_2024_request GROUP BY status"
        )
        request_status = cursor.fetchall()

        cursor.execute(
            "SELECT COUNT(*) AS failed_logins FROM securedata_2024_audit WHERE action = 'login_failed' AND timestamp >= %s",
            (week_ago.strftime('%Y-%m-%d %H:%M:%S'),)
        )
        failed_logins = cursor.fetchone()['failed_logins']

        cursor.execute(
            "SELECT filename, COUNT(*) AS requests FROM securedata_2024_request GROUP BY filename ORDER BY requests DESC LIMIT 5"
        )
        top_documents = cursor.fetchall()

        cursor.execute("SELECT uid, file FROM securedata_2024_file")
        file_rows = cursor.fetchall()
        integrity_verified = 0
        integrity_issues = 0
        integrity_alerts = []
        for file_row in file_rows:
            file_uid = file_row['uid']
            file_path = file_row['file']
            normalized_path = os.path.normpath(file_path) if file_path else None
            expected_hash = get_file_integrity(file_uid)

            if not normalized_path or not expected_hash or not os.path.exists(normalized_path):
                integrity_issues += 1
                reason = 'Missing file path' if not normalized_path else 'Missing integrity baseline' if not expected_hash else 'File path not found'
                integrity_alerts.append({'uid': file_uid, 'reason': reason})
                continue

            actual_hash = compute_file_hash(normalized_path)
            if actual_hash == expected_hash:
                integrity_verified += 1
            else:
                integrity_issues += 1
                integrity_alerts.append({'uid': file_uid, 'reason': 'Hash mismatch'})

        total_integrity_files = len(file_rows)
        integrity_pass_rate = 100 if total_integrity_files == 0 else round((integrity_verified / total_integrity_files) * 100)
        integrity_alerts = integrity_alerts[:5]

        cursor.execute(
            "SELECT action, COUNT(*) AS count FROM securedata_2024_audit WHERE timestamp >= %s GROUP BY action",
            (week_ago.strftime('%Y-%m-%d %H:%M:%S'),)
        )
        audit_activity = cursor.fetchall()

        cursor.execute(
            "SELECT timestamp, user, action, description FROM securedata_2024_audit ORDER BY timestamp DESC LIMIT 5"
        )
        recent_logs = cursor.fetchall()

        security_risk_score = max(0, 100 - min(100, pending_requests * 6 + failed_logins * 4 + integrity_issues * 5))

        stats = {
            'total_users': total_users,
            'approved_users': approved_users,
            'total_files': total_files,
            'pending_requests': pending_requests,
            'recent_activity': recent_activity,
            'uploads_trend': uploads_trend,
            'requests_trend': requests_trend,
            'request_status': request_status,
            'top_documents': top_documents,
            'audit_activity': audit_activity,
            'recent_logs': recent_logs,
            'integrity_verified': integrity_verified,
            'integrity_issues': integrity_issues,
            'integrity_pass_rate': integrity_pass_rate,
            'security_risk_score': security_risk_score,
            'integrity_alerts': integrity_alerts,
        }
        
        return render_template('dashboard.html', stats=stats)
    except Exception as e:
        return render_template('error.html', error=str(e))
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route('/activity_logs')
@login_required
def activity_logs():
    """View audit logs"""
    if 'admin' not in session:
        return redirect(url_for('login'))
    
    cursor = None
    db = None
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)
        
        # Get filter parameters
        action = request.args.get('action', '')
        user = request.args.get('user', '')
        days = int(request.args.get('days', 7))
        
        query = "SELECT * FROM securedata_2024_audit WHERE timestamp > %s"
        params = [(datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")]
        
        if action:
            query += " AND action = %s"
            params.append(action)
        if user:
            query += " AND user LIKE %s"
            params.append(f"%{user}%")
        
        query += " ORDER BY timestamp DESC LIMIT 500"
        
        cursor.execute(query, params)
        logs = cursor.fetchall()
        
        return render_template('activity_logs.html', logs=logs, action=action, user=user, days=days)
    except Exception as e:
        return render_template('error.html', error=str(e))
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


@app.route('/search', methods=['GET', 'POST'])
@login_required
def search():
    """Advanced search for files"""
    cursor = None
    db = None
    results = []
    
    try:
        if request.method == "POST":
            query_term = request.form.get("query", "").strip()
            search_type = request.form.get("type", "filename")  # filename, document, author
            allowed_fields = {'filename', 'document', 'author'}
            if search_type not in allowed_fields:
                search_type = 'filename'
            
            db = get_db_connection()
            cursor = db.cursor(dictionary=True)
            
            if 'admin' in session:
                # Admin can search all files
                search_query = f"SELECT uid, filename, document, author, date, username FROM securedata_2024_file WHERE {search_type} LIKE %s"
                cursor.execute(search_query, (f"%{query_term}%",))
            else:
                # Users can only search their own files
                search_query = f"SELECT uid, filename, document, author, date, username FROM securedata_2024_file WHERE user = %s AND {search_type} LIKE %s"
                cursor.execute(search_query, (session.get('user'), f"%{query_term}%"))
            
            results = cursor.fetchall()
            log_audit('search', session.get('user') or session.get('admin'), f'Searched for: {query_term}', db)
        
        return render_template('search.html', results=results)
    except Exception as e:
        return render_template('error.html', error=str(e))
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()









@app.route('/analysis/<uid>')
@login_required
def analysis(uid):
    """View AI analysis for a document"""
    cursor = None
    db = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        
        # Check if user owns the file or is admin
        if 'admin' not in session:
            cursor.execute("SELECT user FROM securedata_2024_file WHERE uid = %s", (uid,))
            file_data = cursor.fetchone()
            if not file_data or file_data[0] != session['user']:
                return render_template('error.html', error='Access denied')
        
        # Get analysis data
        cursor.execute("SELECT analysis_data, summary FROM securedata_2024_analysis WHERE file_uid = %s", (uid,))
        analysis_data = cursor.fetchone()
        
        if not analysis_data:
            return render_template('error.html', error='Analysis not available for this file')
        
        analysis = json.loads(analysis_data[0])
        summary = analysis_data[1]
        
        return render_template('analysis.html', uid=uid, analysis=analysis, summary=summary)
    
    except Exception as e:
        return render_template('error.html', error=str(e))
    
    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


if __name__ == '__main__':
    app.run(debug=True)
