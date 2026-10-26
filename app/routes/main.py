import time

from flask import Blueprint, current_app, jsonify, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from app.models.classifier import analyze
from app.utils.file_handlers import allowed_file, extract_text_from_file

bp = Blueprint('main', __name__)

MAX_TEXT_LENGTH = 20000


@bp.route('/')
def index():
    return render_template('index.html')


@bp.route('/health')
def health():
    return jsonify({'status': 'ok'})


@bp.route('/classify', methods=['POST'])
def classify():
    started = time.perf_counter()

    email_text = request.form.get('email_text', '').strip()
    file = request.files.get('email_file')

    if not email_text and file is not None:
        if file.filename == '':
            return jsonify({'error': 'Nenhum arquivo selecionado.'}), 400
        if not allowed_file(file.filename):
            return jsonify({'error': 'Tipo de arquivo não permitido. Use .txt ou .pdf.'}), 400
        try:
            email_text = extract_text_from_file(file).strip()
        except ValueError as e:
            return jsonify({'error': str(e)}), 400
        if not email_text:
            return jsonify({'error': 'Não foi encontrado texto no arquivo. '
                                     'PDFs escaneados (imagem) não são suportados.'}), 400

    if not email_text:
        return jsonify({'error': 'Nenhum conteúdo de email fornecido.'}), 400

    if len(email_text) > MAX_TEXT_LENGTH:
        return jsonify({'error': f'O email excede o limite de {MAX_TEXT_LENGTH} caracteres.'}), 400

    try:
        result = analyze(email_text)
    except Exception:
        current_app.logger.exception('Falha ao classificar email')
        return jsonify({'error': 'Erro interno ao processar o email.'}), 500

    return jsonify({
        **result,
        'text': email_text,
        'processing_ms': round((time.perf_counter() - started) * 1000, 1),
    })


@bp.app_errorhandler(RequestEntityTooLarge)
def file_too_large(_error):
    limit_mb = current_app.config['MAX_CONTENT_LENGTH'] // (1024 * 1024)
    return jsonify({'error': f'Arquivo muito grande. O limite é {limit_mb} MB.'}), 413
