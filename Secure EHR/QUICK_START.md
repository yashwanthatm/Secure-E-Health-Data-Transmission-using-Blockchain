# Quick Start Guide - Secure EHR

## ✅ Favicon Error - FIXED

The `localhost:5000/favicon.ico 404 (NOT FOUND)` error has been resolved.

---

## 🚀 How to Run Your Application

### Prerequisites
- Python 3.7+
- MySQL Server running
- Database `securedata_2024` created

### Step 1: Navigate to Project
```bash
cd "C:\Secure EHR\Secure EHR"
```

### Step 2: Activate Virtual Environment
```bash
venv\Scripts\activate
```

### Step 3: Install Dependencies (if needed)
```bash
pip install flask mysql-connector-python
```

### Step 4: Run the Application
```bash
python app.py
```

### Step 5: Access in Browser
```
http://localhost:5000
```

---

## 🧪 Verify Favicon Fix

1. Open Browser DevTools: **F12**
2. Go to **Console** tab
3. ✅ Should NOT see: "Failed to load resource: /favicon.ico"
4. ✅ Browser tab icon should display

---

## 🔐 Login Credentials

**Admin Access:**
- Email: `admin@admin.com`
- Password: `admin`

**User Access:**
- Register new account or use existing approved user

---

## 📁 Project Structure
```
Secure EHR/
├── app.py                    # Main Flask application
├── blockmanager.py          # Block management logic
├── check.py                 # Utility checks
├── create_favicon.py        # Favicon generator (already run)
├── FAVICON_FIX_GUIDE.md     # Detailed fix documentation
├── static/
│   ├── favicon.ico          # ✅ NEW - Browser icon
│   ├── css/
│   ├── js/
│   └── images/
├── templates/               # All HTML files (13 total)
└── blocks/                  # Hash block storage
```

---

## ⚙️ Configuration

**Current Settings:**
- Host: `localhost`
- Port: `5000`
- Database: `securedata_2024`
- User: `root`
- Password: (empty)

### To Change Configuration:
Edit `app.py` lines 15-20:
```python
link = mysql.connector.connect(
    host = 'localhost',
    user = 'root',
    password = 'your_password',  # Add your password
    database = 'securedata_2024'
)
```

---

## 🐛 Troubleshooting

| Issue | Solution |
|-------|----------|
| Port 5000 already in use | Change port in app.py: `app.run(port=5001)` |
| Database connection failed | Verify MySQL is running, check credentials |
| Templates not found | Ensure you're running from correct directory |
| Favicon still not showing | Hard refresh (Ctrl+F5) in browser |

---

## 📊 Application Routes

| Route | Method | Purpose |
|-------|--------|---------|
| `/` | GET | Home page |
| `/login` | GET, POST | User login |
| `/register` | GET, POST | New user registration |
| `/upload` | GET, POST | Upload files |
| `/manageusers` | GET, POST | Admin user management |
| `/managefiles` | GET, POST | Admin file management |
| `/transactions` | GET | View approved transactions |
| `/requests` | GET, POST | View file access requests |
| `/files` | GET, POST | View files |
| `/favicon.ico` | GET | Browser icon ✅ FIXED |

---

## 💡 Tips

- Keep virtual environment activated while working
- Always check MySQL is running before starting app
- Use `Ctrl+C` to stop the Flask server
- Check `static/favicon.ico` exists before running

---

**All systems go! Your favicon error is fixed. Ready to run? Just execute: `python app.py`**
