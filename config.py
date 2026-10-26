import os
from dotenv import load_dotenv

basedir = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(basedir, '.env'))


class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-chave-apenas-para-desenvolvimento'
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB por upload
    ALLOWED_EXTENSIONS = {'txt', 'pdf'}

    # Credenciais OAuth baixadas do Google Cloud Console (veja docs/GMAIL.md)
    GOOGLE_CLIENT_SECRETS = os.environ.get('GOOGLE_CLIENT_SECRETS') or os.path.join(basedir, 'credentials.json')
