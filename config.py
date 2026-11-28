import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # ===== SECURITY =====
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-change-in-production')

    # ===== DATABASE =====
    # Render-ல DATABASE_URL automatic-ஆ வரும்
    # postgres:// → postgresql:// (SQLAlchemy fix)
    _db_url = os.environ.get('DATABASE_URL', 'sqlite:///local.db')
    if _db_url and _db_url.startswith('postgres://'):
        _db_url = _db_url.replace('postgres://', 'postgresql://', 1)

    SQLALCHEMY_DATABASE_URI = _db_url
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,     # connection drop ஆனா auto-reconnect
        "pool_recycle": 300,       # 5 min-க்கு ஒரு முறை recycle
    }

    # ===== FILE UPLOAD =====
    UPLOAD_FOLDER = os.environ.get('UPLOAD_FOLDER', 'uploads')
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024   # 10 MB max upload
    ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'xlsx', 'docx'}

    # ===== COMPANY INFO (report header-க்கு) =====
    COMPANY_NAME = os.environ.get('COMPANY_NAME', 'GOMS ELECTRICALS PVT LTD')
    COMPANY_SHORT = os.environ.get('COMPANY_SHORT', 'GEPL')
    COMPANY_ADDRESS = os.environ.get('COMPANY_ADDRESS', 'Chennai, Tamil Nadu')

    # ===== SALARY STRUCTURE (default %) =====
    # Admin settings-லருந்து override ஆகும்
    DEFAULT_BASIC_PCT       = 40
    DEFAULT_HRA_PCT         = 20
    DEFAULT_CONVEYANCE_PCT  = 5
    DEFAULT_MEDICAL_PCT     = 5
    DEFAULT_SPECIAL_PCT     = 30

    # ===== STATUTORY =====
    PF_PCT          = 12      # EPF employee + employer
    ESI_PCT         = 0.75    # employee side
    ESI_WAGE_LIMIT  = 21000   # ESI eligibility
    PT_MONTHLY      = 200     # Professional Tax (Tamil Nadu)

    # ===== ATTENDANCE CODES =====
    ATTENDANCE_CODES = {
        'P':  {'label': 'Present',  'color': '#28a745'},
        'A':  {'label': 'Absent',   'color': '#dc3545'},
        'L':  {'label': 'Leave',    'color': '#ffc107'},
        'WO': {'label': 'Week Off', 'color': '#007bff'},
        'H':  {'label': 'Holiday',  'color': '#6f42c1'},
        'HD': {'label': 'Half Day', 'color': '#fd7e14'},
    }