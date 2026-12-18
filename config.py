import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    GEMINI_API_KEY = os.getenv('GEMINI_API_KEY')
    DEBUG = os.getenv('FLASK_DEBUG', 'True').lower() in ('1', 'true', 'yes')
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
    # Public address for canonical and Open Graph URLs, e.g. https://scoremate.example
    # (no trailing slash). Empty: use the address of the request.
    SITE_URL = os.getenv('SITE_URL', '').rstrip('/')
    
    # Database
    BASEDIR = os.path.abspath(os.path.dirname(__file__))
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL', f"sqlite:///{os.path.join(BASEDIR, 'scoremate.db')}")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
