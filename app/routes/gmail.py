"""Integração com o Gmail: login OAuth 2.0 e análise automática da caixa de entrada."""
import importlib.util
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, jsonify, redirect, request, session, url_for

from app.models.classifier import analyze
from app.routes.main import MAX_TEXT_LENGTH
from app.utils import gmail_client

bp = Blueprint('gmail', __name__, url_prefix='/gmail')

DEMO_INBOX_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'data', 'demo_inbox.json')
MAX_MESSAGES = 50
CACHE_LIMIT = 2000

# Tokens ficam apenas na memória do servidor; o cookie do navegador guarda só
# um identificador aleatório. Reiniciar o servidor exige conectar novamente.
_tokens = {}
# Emails já analisados: (conta, id) -> resultado. Evita baixar o mesmo email de novo.
_analysis_cache = {}


def dependencies_installed():
    return all(importlib.util.find_spec(name) for name in ('google_auth_oauthlib', 'googleapiclient'))


def is_configured():
    return os.path.exists(current_app.config['GOOGLE_CLIENT_SECRETS'])


def _allow_http_on_localhost():
    # O OAuth exige HTTPS; a exceção só é aberta para desenvolvimento local.
    if request.host.split(':')[0] in ('localhost', '127.0.0.1'):
        os.environ['OAUTHLIB_INSECURE_TRANSPORT'] = '1'


def _flow(state=None):
    from google_auth_oauthlib.flow import Flow
    return Flow.from_client_secrets_file(
        current_app.config['GOOGLE_CLIENT_SECRETS'],
        scopes=gmail_client.SCOPES,
        state=state,
        redirect_uri=url_for('gmail.callback', _external=True),
    )


def _back_to_inbox(error=None):
    target = url_for('main.index', gmail_error=error) if error else url_for('main.index')
    return redirect(target + '#caixa-de-entrada')


def _load_credentials():
    token = _tokens.get(session.get('gmail_sid'))
    if not token:
        return None

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    credentials = Credentials.from_authorized_user_info(json.loads(token), gmail_client.SCOPES)
    if not credentials.valid and credentials.refresh_token:
        credentials.refresh(Request())
        _tokens[session['gmail_sid']] = credentials.to_json()
    return credentials


def _disconnect():
    _tokens.pop(session.pop('gmail_sid', None), None)
    session.pop('gmail_email', None)


def _analyze_message(message):
    text = f"{message['subject']}\n\n{message['body'] or message['snippet']}".strip()
    text = text[:MAX_TEXT_LENGTH]
    item = {key: value for key, value in message.items() if key != 'body'}
    return {**item, **analyze(text), 'text': text}


def _remember(key, value):
    _analysis_cache[key] = value
    while len(_analysis_cache) > CACHE_LIMIT:
        _analysis_cache.pop(next(iter(_analysis_cache)))


@bp.route('/status')
def status():
    connected = session.get('gmail_sid') in _tokens
    return jsonify({
        'configured': is_configured(),
        'dependencies': dependencies_installed(),
        'connected': connected,
        'email': session.get('gmail_email') if connected else None,
    })


@bp.route('/login')
def login():
    if not is_configured():
        return _back_to_inbox('not_configured')
    if not dependencies_installed():
        return _back_to_inbox('missing_dependencies')

    _allow_http_on_localhost()
    try:
        flow = _flow()
    except ValueError:
        current_app.logger.exception('credentials.json inválido')
        return _back_to_inbox('invalid_credentials')
    # prompt=consent garante o refresh token, que mantém o acesso sem novo login
    authorization_url, state = flow.authorization_url(access_type='offline', prompt='consent')
    session['oauth_state'] = state
    session['oauth_code_verifier'] = flow.code_verifier
    return redirect(authorization_url)


@bp.route('/callback')
def callback():
    if request.args.get('error'):
        return _back_to_inbox('denied')

    state = session.pop('oauth_state', None)
    code_verifier = session.pop('oauth_code_verifier', None)
    if not state or state != request.args.get('state'):
        return _back_to_inbox('invalid_state')

    _allow_http_on_localhost()
    try:
        flow = _flow(state)
        flow.code_verifier = code_verifier
        flow.fetch_token(authorization_response=request.url)
        credentials = flow.credentials
        email = gmail_client.get_account_email(gmail_client.build_service(credentials))
    except Exception:
        current_app.logger.exception('Falha no login com o Google')
        return _back_to_inbox('auth_failed')

    _disconnect()
    session['gmail_sid'] = secrets.token_urlsafe(32)
    session['gmail_email'] = email
    _tokens[session['gmail_sid']] = credentials.to_json()
    return _back_to_inbox()


@bp.route('/logout', methods=['POST'])
def logout():
    token = _tokens.get(session.get('gmail_sid'))
    if token:
        try:
            import requests
            requests.post('https://oauth2.googleapis.com/revoke',
                          params={'token': json.loads(token).get('token')}, timeout=5)
        except Exception:
            current_app.logger.warning('Não foi possível revogar o token do Google')
    _disconnect()
    return jsonify({'connected': False})


@bp.route('/messages')
def messages():
    from google.auth.exceptions import RefreshError
    from googleapiclient.errors import HttpError

    try:
        credentials = _load_credentials()
    except (RefreshError, ValueError):
        credentials = None
        _disconnect()
    if credentials is None:
        return jsonify({'error': 'Conecte sua conta Google para ler a caixa de entrada.'}), 401

    max_results = min(max(request.args.get('max', 20, type=int), 1), MAX_MESSAGES)
    query = gmail_client.QUERIES.get(request.args.get('filter', 'primary'))
    account = session.get('gmail_email')

    try:
        service = gmail_client.build_service(credentials)
        ids = gmail_client.list_inbox_ids(service, max_results, query)
        missing = [i for i in ids if (account, i) not in _analysis_cache]
        for message in gmail_client.fetch_messages(service, missing):
            _remember((account, message['id']), _analyze_message(message))
    except RefreshError:
        _disconnect()
        return jsonify({'error': 'Sua sessão do Google expirou. Conecte novamente.'}), 401
    except HttpError as e:
        if e.resp.status in (401, 403):
            _disconnect()
            return jsonify({'error': 'O Google recusou o acesso. Conecte novamente.'}), 401
        current_app.logger.exception('Erro na Gmail API')
        return jsonify({'error': 'Não foi possível consultar o Gmail. Tente novamente.'}), 502

    results = [_analysis_cache[(account, i)] for i in ids if (account, i) in _analysis_cache]
    return jsonify({'email': account, 'demo': False, 'messages': results})


@bp.route('/demo')
def demo():
    """Caixa de entrada fictícia para demonstrar o recurso sem uma conta Google."""
    with open(DEMO_INBOX_PATH, encoding='utf-8') as f:
        samples = json.load(f)

    now = datetime.now(timezone.utc)
    results = []
    for index, sample in enumerate(samples):
        message = {
            'id': f'demo-{index}',
            'subject': sample['subject'],
            'from_name': sample['from_name'],
            'from_email': sample['from_email'],
            'date': (now - timedelta(minutes=sample['minutes_ago'])).isoformat(),
            'snippet': sample['body'][:140],
            'body': sample['body'],
        }
        results.append(_analyze_message(message))
    return jsonify({'email': None, 'demo': True, 'messages': results})
