"""Leitura da caixa de entrada do Gmail (somente leitura) pela Gmail API."""
import base64
import html
import re
from datetime import datetime, timezone
from email.utils import parseaddr

# Permissão mínima: apenas leitura. O sistema nunca altera, apaga ou envia emails.
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

# Filtros oferecidos na interface -> consulta de busca do Gmail
QUERIES = {
    'primary': 'category:primary',
    'unread': 'is:unread',
    'all': None,
}


def build_service(credentials):
    from googleapiclient.discovery import build
    return build('gmail', 'v1', credentials=credentials, cache_discovery=False)


def get_account_email(service):
    return service.users().getProfile(userId='me').execute()['emailAddress']


def list_inbox_ids(service, max_results=20, query=None):
    response = service.users().messages().list(
        userId='me', labelIds=['INBOX'], maxResults=max_results, q=query
    ).execute()
    return [m['id'] for m in response.get('messages', [])]


def fetch_messages(service, ids):
    """Busca vários emails em uma única requisição HTTP (batch)."""
    if not ids:
        return []

    raw = {}

    def on_response(request_id, response, exception):
        if exception is None:
            raw[request_id] = response

    batch = service.new_batch_http_request(callback=on_response)
    for message_id in ids:
        batch.add(
            service.users().messages().get(userId='me', id=message_id, format='full'),
            request_id=message_id,
        )
    batch.execute()
    return [parse_message(raw[i]) for i in ids if i in raw]


def _decode(data):
    return base64.urlsafe_b64decode(data + '=' * (-len(data) % 4)).decode('utf-8', errors='replace')


def html_to_text(raw):
    raw = re.sub(r'(?is)<(script|style|head)\b.*?</\1>', ' ', raw)
    raw = re.sub(r'(?i)<br\s*/?>|</(p|div|li|tr|h\d)>', '\n', raw)
    text = html.unescape(re.sub(r'<[^>]+>', ' ', raw))
    text = re.sub(r'[ \t\r\f\v]+', ' ', text)
    return re.sub(r'\s*\n\s*(\n\s*)*', '\n', text).strip()


def extract_body(payload):
    """Texto do email; prefere a parte text/plain e ignora anexos."""
    plain, html_parts = [], []

    def walk(part):
        if part.get('filename'):
            return
        data = part.get('body', {}).get('data')
        mime = part.get('mimeType', '')
        if data and mime == 'text/plain':
            plain.append(_decode(data))
        elif data and mime == 'text/html':
            html_parts.append(_decode(data))
        for sub in part.get('parts') or []:
            walk(sub)

    walk(payload)
    if plain:
        return '\n'.join(plain).strip()
    if html_parts:
        return html_to_text('\n'.join(html_parts))
    return ''


def parse_message(message):
    payload = message.get('payload', {})
    headers = {h['name'].lower(): h['value'] for h in payload.get('headers', [])}
    name, address = parseaddr(headers.get('from', ''))
    received = datetime.fromtimestamp(int(message.get('internalDate', 0)) / 1000, tz=timezone.utc)

    return {
        'id': message['id'],
        'subject': headers.get('subject', '').strip() or '(sem assunto)',
        'from_name': name or address,
        'from_email': address,
        'date': received.isoformat(),
        'snippet': html.unescape(message.get('snippet', '')),
        'body': extract_body(payload),
    }
