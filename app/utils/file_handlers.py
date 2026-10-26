import pdfplumber
from flask import current_app


def get_extension(filename):
    return filename.rsplit('.', 1)[1].lower() if '.' in filename else ''


def allowed_file(filename):
    return get_extension(filename) in current_app.config['ALLOWED_EXTENSIONS']


def extract_text_from_file(file):
    extension = get_extension(file.filename)

    if extension == 'txt':
        raw = file.read()
        # Arquivos salvos no Bloco de Notas antigo costumam vir em Latin-1
        for encoding in ('utf-8-sig', 'cp1252', 'latin-1'):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue

    if extension == 'pdf':
        try:
            with pdfplumber.open(file) as pdf:
                return '\n'.join(page.extract_text() or '' for page in pdf.pages)
        except Exception as e:
            raise ValueError(f'Não foi possível ler o PDF: {e}') from e

    raise ValueError('Tipo de arquivo não suportado')
