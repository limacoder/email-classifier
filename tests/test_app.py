import io

import pytest

from app import create_app
from app.models.classifier import EmailClassifier, generate_response


@pytest.fixture
def client():
    app = create_app()
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client


@pytest.fixture(scope='module')
def trained_classifier():
    classifier = EmailClassifier()
    classifier.train_from_file()
    return classifier


@pytest.mark.parametrize('text', [
    'O sistema está com erro e não consigo acessar minha conta, preciso de suporte.',
    'Qual o status do chamado que abri na semana passada?',
    'A fatura veio com cobrança duplicada, solicito o estorno.',
])
def test_classifica_emails_produtivos(trained_classifier, text):
    result = trained_classifier.predict(text)
    assert result.is_productive
    assert result.method == 'ml'


@pytest.mark.parametrize('text', [
    'Feliz Natal e um próspero ano novo para toda a equipe!',
    'Muito obrigado pelo carinho, vocês são incríveis.',
    'Parabéns pelo aniversário, muitas felicidades!',
])
def test_classifica_emails_improdutivos(trained_classifier, text):
    result = trained_classifier.predict(text)
    assert not result.is_productive
    assert result.method == 'ml'


def test_confianca_entre_0_e_1(trained_classifier):
    result = trained_classifier.predict('Preciso de ajuda com o sistema')
    assert 0.5 <= result.confidence <= 1.0


def test_texto_sem_vocabulario_usa_palavras_chave(trained_classifier):
    result = trained_classifier.predict('xyzzy qwerty')
    assert result.method == 'keywords'
    assert result.confidence == 0.5


def test_modelo_nao_treinado_usa_palavras_chave():
    result = EmailClassifier().predict('Feliz natal, obrigado!')
    assert result.method == 'keywords'
    assert not result.is_productive
    assert result.confidence < 1.0


def test_explicacao_retorna_palavras_do_texto(trained_classifier):
    result = trained_classifier.predict('Estou com um problema no sistema')
    assert result.keywords
    assert any(word in 'Estou com um problema no sistema'.lower() for word in result.keywords)


def test_validacao_cruzada_atinge_acuracia_minima():
    from avaliar_modelo import carregar_base, validacao_cruzada
    textos, rotulos = carregar_base()
    por_particao, matriz = validacao_cruzada(textos, rotulos, folds=5, repeticoes=10, semente=42)
    assert sum(por_particao['Acurácia']) / len(por_particao['Acurácia']) >= 0.80
    assert matriz.sum() == 10 * len(textos)


def test_resposta_de_acordo_com_o_assunto():
    assert 'financeira' in generate_response('Minha fatura veio errada', True)
    assert 'técnica' in generate_response('Deu erro no sistema', True)
    assert 'festas' in generate_response('Feliz Natal!', False)


def test_pagina_inicial(client):
    response = client.get('/')
    assert response.status_code == 200
    assert 'Classificador'.encode() in response.data


def test_classifica_texto(client):
    response = client.post('/classify', data={'email_text': 'Preciso de suporte, o sistema está com erro.'})
    data = response.get_json()
    assert response.status_code == 200
    assert data['category'] == 'Produtivo'
    assert set(data) >= {'confidence', 'response', 'method', 'keywords', 'processing_ms'}


def test_classifica_arquivo_txt_maiusculo_e_latin1(client):
    content = 'Feliz Natal e obrigado por tudo!'.encode('latin-1')
    response = client.post('/classify', data={'email_file': (io.BytesIO(content), 'EMAIL.TXT')},
                           content_type='multipart/form-data')
    data = response.get_json()
    assert response.status_code == 200
    assert data['category'] == 'Improdutivo'
    assert data['text'] == 'Feliz Natal e obrigado por tudo!'


def test_rejeita_extensao_invalida(client):
    response = client.post('/classify', data={'email_file': (io.BytesIO(b'abc'), 'email.docx')},
                           content_type='multipart/form-data')
    assert response.status_code == 400
    assert 'error' in response.get_json()


def test_rejeita_requisicao_vazia(client):
    response = client.post('/classify', data={'email_text': '   '})
    assert response.status_code == 400


def test_arquivo_grande_retorna_json(client):
    big = io.BytesIO(b'a' * (6 * 1024 * 1024))
    response = client.post('/classify', data={'email_file': (big, 'grande.txt')},
                           content_type='multipart/form-data')
    assert response.status_code == 413
    assert 'error' in response.get_json()


import base64

from app.routes import gmail as gmail_routes
from app.utils import gmail_client


def _b64(text):
    return base64.urlsafe_b64encode(text.encode('utf-8')).decode().rstrip('=')


def _gmail_message(message_id, subject, body, mime='text/plain'):
    return {
        'id': message_id,
        'internalDate': '1729850000000',
        'snippet': body[:50],
        'payload': {
            'mimeType': 'multipart/mixed',
            'headers': [
                {'name': 'Subject', 'value': subject},
                {'name': 'From', 'value': 'Maria Silva <maria@exemplo.com>'},
            ],
            'parts': [
                {'mimeType': mime, 'body': {'data': _b64(body)}},
                {'mimeType': 'application/pdf', 'filename': 'anexo.pdf', 'body': {'attachmentId': 'x'}},
            ],
        },
    }


def test_parse_message_texto_simples():
    parsed = gmail_client.parse_message(_gmail_message('1', 'Erro no sistema', 'Não consigo acessar.'))
    assert parsed['subject'] == 'Erro no sistema'
    assert parsed['from_name'] == 'Maria Silva'
    assert parsed['from_email'] == 'maria@exemplo.com'
    assert parsed['body'] == 'Não consigo acessar.'


def test_parse_message_html_vira_texto():
    html_body = '<html><style>p{color:red}</style><p>Feliz&nbsp;Natal!</p><br>Abraços</html>'
    parsed = gmail_client.parse_message(_gmail_message('2', 'Boas festas', html_body, 'text/html'))
    assert 'Feliz' in parsed['body'] and 'Natal' in parsed['body']
    assert 'color' not in parsed['body'] and '<' not in parsed['body']


def test_gmail_status_sem_credenciais(client, tmp_path):
    client.application.config['GOOGLE_CLIENT_SECRETS'] = str(tmp_path / 'inexistente.json')
    data = client.get('/gmail/status').get_json()
    assert data['configured'] is False
    assert data['connected'] is False
    assert data['email'] is None


def test_gmail_login_sem_bibliotecas_redireciona(client, monkeypatch):
    monkeypatch.setattr(gmail_routes, 'is_configured', lambda: True)
    monkeypatch.setattr(gmail_routes, 'dependencies_installed', lambda: False)
    response = client.get('/gmail/login')
    assert response.status_code == 302
    assert 'gmail_error=missing_dependencies' in response.headers['Location']


def test_gmail_login_sem_credenciais_redireciona(client, tmp_path):
    client.application.config['GOOGLE_CLIENT_SECRETS'] = str(tmp_path / 'inexistente.json')
    response = client.get('/gmail/login')
    assert response.status_code == 302
    assert 'gmail_error=not_configured' in response.headers['Location']


def test_gmail_logout_revoga_token_e_desconecta(client, monkeypatch):
    revogados = []
    monkeypatch.setattr('requests.post', lambda url, params, timeout: revogados.append(params['token']))
    gmail_routes._tokens['sessao-teste'] = '{"token": "abc123"}'
    with client.session_transaction() as sess:
        sess['gmail_sid'] = 'sessao-teste'
        sess['gmail_email'] = 'maria@exemplo.com'

    assert client.post('/gmail/logout').get_json() == {'connected': False}
    assert revogados == ['abc123']
    assert 'sessao-teste' not in gmail_routes._tokens
    assert client.get('/gmail/status').get_json()['connected'] is False


def test_gmail_messages_exige_login(client):
    assert client.get('/gmail/messages').status_code == 401


def test_gmail_demo_classifica_emails(client):
    data = client.get('/gmail/demo').get_json()
    assert data['demo'] is True
    categories = {m['category'] for m in data['messages']}
    assert categories == {'Produtivo', 'Improdutivo'}
    assert all('response' in m and 'body' not in m for m in data['messages'])


def test_gmail_messages_classifica_e_usa_cache(client, monkeypatch):
    raw = {
        'a': _gmail_message('a', 'Fatura com cobrança duplicada', 'Solicito o estorno do valor.'),
        'b': _gmail_message('b', 'Feliz Natal', 'Boas festas a toda a equipe, obrigado!'),
    }
    fetched = []

    def fake_fetch(service, ids):
        fetched.extend(ids)
        return [gmail_client.parse_message(raw[i]) for i in ids]

    monkeypatch.setattr(gmail_routes, '_load_credentials', lambda: object())
    monkeypatch.setattr(gmail_client, 'build_service', lambda credentials: None)
    monkeypatch.setattr(gmail_client, 'list_inbox_ids', lambda service, max_results, query: ['a', 'b'])
    monkeypatch.setattr(gmail_client, 'fetch_messages', fake_fetch)
    gmail_routes._analysis_cache.clear()

    data = client.get('/gmail/messages?max=10').get_json()
    assert [m['category'] for m in data['messages']] == ['Produtivo', 'Improdutivo']
    assert 'financeira' in data['messages'][0]['response']

    client.get('/gmail/messages?max=10')
    assert fetched == ['a', 'b']
