# 🩸 UM Blood Bank Management System

**A Flask-based Blood Bank Management Platform with AI-Assisted Donor Recommendations**

A comprehensive web application designed to manage blood donors, blood inventory, hospital requests, donations, blood issuing, and emergency blood requirements through separate portals.

## 🚀 Key Features

### 👨‍💼 Admin Portal
- Manage users and roles
- Approve hospital and blood-bank registrations
- Verify, suspend, and reactivate hospitals
- Manage blood inventory and donations
- Monitor requests, reports, and audit logs

### 🏥 Blood Bank Portal
- Manage donors and donations
- Track blood stock and expiry dates
- Approve or reject blood requests
- Issue blood using FIFO inventory management
- View reports and notifications

### 🏨 Hospital Portal
- Hospital registration and verification
- Submit emergency blood requests
- Track request status and progress
- Check blood availability by group and component
- View received blood history
- Export hospital requests to CSV

### 🩸 Donor Portal
- Donor registration and profile management
- Update donor availability
- View donation history
- Receive donation-related notifications

### 👤 Patient Portal
- Submit blood requests
- Track request status
- View request history

### 🤖 AI-Assisted Donor Recommendation
- Identify compatible potential donors
- Suggest donors when blood stock is insufficient
- Support emergency blood request handling

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Language | Python 3.10+ |
| Backend | Flask 3.x |
| Database | SQLite |
| ORM | Flask-SQLAlchemy |
| Frontend | HTML5, CSS3, JavaScript |
| UI Framework | Bootstrap |
| Templates | Jinja2 |
| Production Server | Waitress |
| Testing | Python unittest |

## 📂 Project Structure

```text
UM-Blood-Bank-Management-System/
│
├── app/
│   ├── routes/
│   ├── services/
│   ├── templates/
│   └── static/
│
├── database/
├── migrations/
│   └── versions/
│
├── scripts/
│   └── backup_db.py
│
├── tests/
│
├── run.py
├── wsgi.py
├── config.py
├── requirements.txt
├── .env.example
├── .gitignore
├── setup.bat
├── run.bat
├── run_dev.bat
├── backup.bat
└── README.md
```

## ⚙️ Installation and Setup

### Requirements
- Python 3.10 or newer
- Git
- Windows / Linux / macOS

### 1. Clone Repository

```bash
git clone https://github.com/utsavmodi665/UM-Blood-Bank-Management-Emergency-Donor-Finder.git
```

### 2. Navigate to Project

```bash
cd UM-Blood-Bank-Management-System
```

### 3. Create Virtual Environment

```bash
python -m venv venv
```

### 4. Activate Environment

Windows:

```bash
venv\Scripts\activate
```

Linux/macOS:

```bash
source venv/bin/activate
```

### 5. Install Dependencies

```bash
pip install -r requirements.txt
```

### 6. Configure Environment

Copy `.env.example` to `.env` and configure your application settings, especially the SECRET_KEY.

### 7. Initialize Database

```bash
flask --app run:app init-db
```

### 8. Create Admin Account

```bash
flask --app run:app create-admin
```

### 9. Run Application

```bash
waitress-serve --listen=127.0.0.1:8000 wsgi:app
```

Open:

```text
http://127.0.0.1:8000
```

## 🧪 Testing

Run the automated test suite:

```bash
python -m unittest discover -s tests -t .
```

Testing covers:

- Authentication and access control
- Login lockout
- CSRF and XSS protection
- Hospital data isolation
- Blood request lifecycle
- Stock FIFO and expiry handling
- Donation management
- CSV export safety
- Database migrations

## 🔐 Security Features

- Role-based access control
- Password hashing
- CSRF protection
- Login throttling and account lockout
- Hospital data isolation
- Audit logging
- Environment-based secret configuration
- Secure request validation

## ⚠️ Production Disclaimer

This project has automated tests but has not undergone independent security review or load testing.

Before real-world deployment, configure HTTPS, regular database backups, production security settings, and independent security testing. Medical eligibility, blood compatibility, expiry and privacy rules require qualified review.

## 👨‍💻 Developer

**Utsav Modi**

Python Developer | Aspiring AI/ML Engineer

- GitHub: https://github.com/utsavmodi665
- LinkedIn: https://www.linkedin.com/in/utsav-modi-75226b370

## 🎯 Project Purpose

To provide a centralized digital platform for improving blood donation coordination, blood inventory management, and emergency blood request handling.

---

⭐ If you find this project useful, consider giving it a star!

**Built with Python, Flask and ❤️ for a meaningful cause.**