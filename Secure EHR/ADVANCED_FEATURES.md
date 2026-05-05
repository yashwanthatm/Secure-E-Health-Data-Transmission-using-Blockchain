# 🔐 Secure EHR - Advanced Edition

A production-ready Electronic Health Records system with enterprise-level security features.

## 🚀 Advanced Features Added

### 1. **Two-Factor Authentication (2FA)**
- Email-based OTP verification
- 10-minute code expiration
- Automatic code generation and sending
- Enhanced login security

**How it works:**
1. User logs in with email and password
2. System sends 6-digit code to registered email
3. User enters code on verification page
4. Code is validated and session is created

### 2. **Audit Logging & Compliance**
- Complete activity tracking
- Automatic logging of:
  - User login attempts (success/failed)
  - File uploads
  - File downloads
  - User approvals/rejections
  - File requests
  - Search queries
- Timestamps and user identification
- Searchable audit trail

**Access:** Admin > Activity Logs

### 3. **Rate Limiting**
- Prevents brute force attacks
- Maximum 5 failed login attempts per 15 minutes
- Automatic lockout with informative message
- Automatically resets after 15 minutes

### 4. **Advanced Admin Dashboard**
- Real-time statistics:
  - Total users and approved users
  - Total files count
  - Pending requests
  - Recent activities (last 24 hours)
- Quick access to management functions
- System status indicators
- One-click navigation to key features

**Access:** Login as Admin > Dashboard

### 5. **Advanced Search**
- Full-text search across files
- Filter by:
  - Filename
  - Document name
  - Author
- User-specific search (non-admins only see their files)
- Search history logging

**Access:** Search menu > Advanced Search

### 6. **Password Security**
- Bcrypt hashing (industry standard)
- Salt-based encryption
- Backward compatibility with existing plain-text passwords
- Automatic hashing on new registrations

### 7. **SQL Injection Prevention**
- Parameterized queries (prepared statements)
- Input validation
- Email format validation
- XSS protection

### 8. **Session Management**
- Secure session handling
- Decorator-based access control (@login_required)
- Role-based routing (admin/user)
- Automatic session cleanup

## 📋 Installation & Setup

### Prerequisites
- Python 3.10+
- MySQL 8.0+
- WAMP/XAMPP or standalone MySQL

### Step 1: Install Dependencies
```bash
cd "c:/Secure EHR/Secure EHR"
venv/Scripts/pip install -r requirements.txt
```

Or manually:
```bash
pip install flask mysql-connector-python bcrypt cryptography
```

### Step 2: Create Audit Table
Import the migrations file in phpMyAdmin or MySQL:
```bash
mysql -u root securedata_2024 < migrations_advanced.sql
```

### Step 3: Run the Application
```bash
venv/Scripts/python.exe app.py
```

## 🔐 Security Best Practices

### For Administrators
1. Change default admin password (currently: admin@admin.com / admin)
2. Regular audit log reviews
3. Monitor failed login attempts
4. Review user access logs
5. Implement IP-based access control (future feature)

### For Users
1. Use strong passwords (8+ characters, mixed case, numbers, symbols)
2. Never share your 2FA code
3. Log out after sessions
4. Don't store sensitive data in filenames

### For Deployment
1. Enable HTTPS/SSL
2. Use environment variables for credentials
3. Regular database backups
4. Implement rate limiting at server level
5. Set up intrusion detection

## 📊 Database Schema Additions

### New Table: `securedata_2024_audit`
```sql
- id (Primary Key)
- user (email or username)
- action (login_success, file_upload, etc.)
- description (detailed info)
- timestamp (when action occurred)
- ip_address (source IP)
```

### New Indexes Added
- File searches optimized with filename_idx
- User lookups with user_idx and email_idx
- Request status filtering with status_idx

## 🛠️ API Endpoints

### Admin APIs
- `GET /api/users` - Get all users (JSON format)
- `GET /dashboard` - Admin dashboard
- `GET /activity_logs` - View audit logs

### User APIs
- `POST /search` - Advanced file search
- `GET /verify_2fa` - 2FA verification

## 📈 Performance Improvements

- Database indexes on frequently queried columns
- Optimized queries with WHERE clauses
- Connection pooling
- Efficient password verification

## 🔮 Future Advanced Features

1. **File Encryption at Rest** - AES-256 encryption for stored files
2. **HIPAA Compliance** - Full HIPAA audit requirements
3. **Advanced Notifications** - Real-time alerts for admins
4. **Machine Learning** - Anomaly detection in access patterns
5. **Blockchain Integration** - Immutable transaction records
6. **Docker Deployment** - Containerized production setup
7. **API Rate Limiting** - Per-user API quotas
8. **Backup/Restore** - Automated backup system
9. **OAuth Integration** - Google, Microsoft login
10. **Multi-factor Authentication (Phone, Authenticator App)**

## 🐛 Troubleshooting

### "ModuleNotFoundError: No module named 'bcrypt'"
Run: `venv/Scripts/python.exe app.py`

### "Audit table doesn't exist"
Import migrations_advanced.sql to your database

### "2FA code not arriving"
Check spam folder and email credentials in app.py

### Login Rate Limiting Issue
Wait 15 minutes or clear session cookies

## 📞 Support

For issues or feature requests, contact the development team.

## 📄 License

Confidential - Secure EHR System
