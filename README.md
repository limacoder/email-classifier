# 📧 MailSense — Classificador Inteligente de Emails

Aplicação web que classifica emails em **Produtivo** (exige uma ação ou resposta específica) ou **Improdutivo** (não exige ação imediata, como felicitações e agradecimentos) usando **Processamento de Linguagem Natural (PLN)** e **Machine Learning**, e sugere automaticamente uma resposta adequada ao assunto do email.

> Desenvolvido por **Mateus de Lima Ribeiro** — mateus.lr@outlook.com

---

## Sumário

1. [Funcionalidades](#funcionalidades)
2. [Tecnologias](#tecnologias)
3. [Como executar](#como-executar)
4. [Arquitetura](#arquitetura)
5. [Pipeline de classificação](#pipeline-de-classificação)
6. [Geração de respostas](#geração-de-respostas)
7. [API](#api)
8. [Testes](#testes)
9. [Avaliação do modelo](#avaliação-do-modelo)
10. [Estrutura de pastas](#estrutura-de-pastas)
11. [Limitações e trabalhos futuros](#limitações-e-trabalhos-futuros)

---

## Funcionalidades

- **Integração com o Gmail:** conecte sua conta Google e os emails da caixa de entrada são classificados automaticamente, com atualização a cada minuto (acesso somente leitura). Inclui um **modo demonstração** que funciona sem conta. Veja [docs/GMAIL.md](docs/GMAIL.md).
- **Entrada flexível:** colar o texto do email ou enviar um arquivo `.txt` / `.pdf` (arrastar e soltar ou selecionar).
- **Classificação com ML:** TF-IDF + Regressão Logística treinados com uma base rotulada em português.
- **Explicabilidade:** exibe os termos do email que mais pesaram na decisão do modelo.
- **Nível de confiança:** probabilidade estimada pelo modelo, mostrada em barra de progresso.
- **Resposta sugerida por assunto:** suporte técnico, financeiro, status, reunião, documentos, felicitações, agradecimentos.
- **Resposta editável**, com botões para copiar e baixar o resultado em `.txt`.
- **Exemplos prontos** para demonstração com um clique.
- **Histórico** das últimas análises, salvo no navegador, com estatísticas (total / produtivos / improdutivos).
- **Tema claro e escuro**, layout responsivo (desktop e celular) e atalho `Ctrl + Enter`.

## Tecnologias

| Camada | Tecnologia | Uso |
|---|---|---|
| Back-end | Python 3.10+ e Flask 3 | Servidor web e API |
| PLN | NLTK | Stopwords e *stemming* (SnowballStemmer) em português |
| Machine Learning | scikit-learn | Vetorização TF-IDF e Regressão Logística |
| Arquivos | pdfplumber | Extração de texto de PDFs |
| Integração | Gmail API, OAuth 2.0 (google-api-python-client, google-auth-oauthlib) | Leitura da caixa de entrada |
| Front-end | HTML, CSS, JavaScript, Bootstrap 5, Font Awesome | Interface |
| Testes | pytest | Testes automatizados do modelo e da API |

## Como executar

**Pré-requisito:** Python 3.10 ou superior.

```bash
# 1. Entre na pasta do projeto
cd email-classifier-main

# 2. Crie e ative um ambiente virtual
python -m venv venv
venv\Scripts\activate          # Windows
source venv/bin/activate       # Linux / macOS

# 3. Instale as dependências
pip install -r requirements.txt

# 4. Execute a aplicação
python app.py
```

Acesse **http://localhost:5000** no navegador.

> Na primeira execução o NLTK baixa a lista de stopwords (requer internet). Sem conexão, a aplicação usa uma lista interna e continua funcionando.

**Variáveis de ambiente opcionais** (podem ser colocadas em um arquivo `.env`, veja `.env.example`):

| Variável | Padrão | Descrição |
|---|---|---|
| `PORT` | `5000` | Porta do servidor |
| `FLASK_DEBUG` | `0` | `1` ativa o modo de depuração (recarregamento automático) |
| `SECRET_KEY` | chave de desenvolvimento | Chave secreta do Flask (defina em produção) |
| `GOOGLE_CLIENT_SECRETS` | `credentials.json` | Arquivo de credenciais OAuth do Google |

**Integração com o Gmail (opcional):** requer um `credentials.json` criado no Google Cloud Console. O passo a passo está em [docs/GMAIL.md](docs/GMAIL.md). Sem ele, o restante do sistema e o modo demonstração funcionam normalmente.

**Produção (Linux):** `gunicorn app:app`

## Arquitetura

```
┌──────────────────────┐    POST /classify     ┌────────────────────────────────────┐
│ Navegador            │ ───────────────────▶ │ Flask (app/routes/main.py)          │
│ index.html           │  texto ou arquivo     │  ├─ validação da entrada            │
│ script.js / style.css│                       │  ├─ file_handlers: extrai .txt/.pdf │
│                      │ ◀─────────────────── │  ├─ classifier: classifica          │
│ histórico (local)    │   JSON com resultado  │  └─ classifier: gera resposta       │
│                      │                       │                                     │
│ Caixa de entrada     │  GET /gmail/messages  │ Flask (app/routes/gmail.py)         │
│ (a cada 60 s)        │ ───────────────────▶ │  ├─ OAuth 2.0 com o Google          │
│                      │ ◀─────────────────── │  ├─ gmail_client: lê a Gmail API ───┼──▶ Gmail
└──────────────────────┘  emails classificados │  └─ mesmo classificador acima       │
                                               └────────────────────────────────────┘
```

O modelo é treinado **uma única vez, na inicialização do servidor**, a partir de `app/data/training_emails.json` (60 emails rotulados, 30 de cada classe). O treino leva milissegundos, então não é necessário salvar o modelo em disco.

## Pipeline de classificação

Implementado em [`app/models/classifier.py`](app/models/classifier.py).

1. **Normalização** — texto em minúsculas; números e pontuação são removidos.
2. **Remoção de stopwords** — palavras sem valor semântico (`de`, `que`, `para`…) da lista em português do NLTK.
3. **Stemming** — `SnowballStemmer('portuguese')` reduz as palavras ao radical (`solicitação`, `solicito` → `solicit`), agrupando variações.
4. **Vetorização TF-IDF** — unigramas e bigramas, com `sublinear_tf`; termos frequentes no email e raros na base recebem mais peso.
5. **Regressão Logística** — `class_weight='balanced'`; `predict_proba` fornece a confiança.
6. **Explicação** — para cada termo presente, calcula-se `peso TF-IDF × coeficiente do modelo`. Os termos com maior contribuição a favor da classe escolhida são exibidos (convertidos de volta à palavra original do email).

**Fallback por palavras-chave:** se nenhum termo do email existe no vocabulário do modelo (ex.: texto em outro idioma), a classificação usa listas de palavras-chave com suavização de Laplace na confiança. Na ausência total de evidências, o email é considerado produtivo com 50% de confiança — é preferível revisar um email a mais do que ignorar uma demanda real. A interface informa qual método foi usado.

## Geração de respostas

As respostas são *templates* organizados por assunto. O assunto é escolhido pela quantidade de termos encontrados no email:

| Categoria | Assuntos reconhecidos |
|---|---|
| Produtivo | Suporte técnico · Financeiro · Status/andamento · Reunião · Documentos · Genérica |
| Improdutivo | Festividades · Felicitações · Agradecimento · Genérica |

A resposta aparece em um campo editável para que o usuário a ajuste antes de enviar.

## API

### `POST /classify`

Corpo `multipart/form-data` com **um** dos campos:

| Campo | Tipo | Descrição |
|---|---|---|
| `email_text` | texto | Conteúdo do email (até 20.000 caracteres) |
| `email_file` | arquivo | `.txt` ou `.pdf`, até 5 MB |

**Resposta `200`:**

```json
{
  "category": "Produtivo",
  "confidence": 0.8412,
  "method": "ml",
  "keywords": ["sistema", "erro", "acessar"],
  "response": "Olá! Obrigado por relatar o problema...",
  "text": "Bom dia, desde ontem não consigo acessar o sistema...",
  "processing_ms": 3.1
}
```

**Erros:** `400` (entrada vazia, extensão inválida, PDF sem texto, texto longo demais), `413` (arquivo maior que 5 MB), `500` (erro interno). Todos retornam `{"error": "mensagem"}`.

Exemplo com `curl`:

```bash
curl -X POST http://localhost:5000/classify -F "email_text=Preciso de ajuda, o sistema está com erro"
curl -X POST http://localhost:5000/classify -F "email_file=@email.pdf"
```

### Rotas do Gmail

| Rota | Descrição |
|---|---|
| `GET /gmail/status` | `{configured, connected, email}` |
| `GET /gmail/login` | Redireciona para o login do Google |
| `GET /gmail/callback` | Retorno do Google após a autorização |
| `GET /gmail/messages?max=20&filter=primary` | Emails da caixa de entrada já classificados. `filter`: `primary`, `unread` ou `all`; `max`: 1–50 |
| `POST /gmail/logout` | Revoga o token e desconecta |
| `GET /gmail/demo` | Caixa de entrada fictícia, classificada pelo modelo real |

Cada email retornado tem `id`, `subject`, `from_name`, `from_email`, `date`, `snippet`, `text` e os mesmos campos de classificação de `/classify`.

### `GET /health`

Retorna `{"status": "ok"}` — útil para verificar se o servidor está no ar.

## Testes

```bash
pytest
```

27 testes cobrem:

- a classificação de exemplos de cada categoria, o fallback por palavras-chave, a explicação dos termos e a escolha de resposta;
- a acurácia mínima de 80% do modelo em validação cruzada;
- a API: texto, arquivo `.TXT` em Latin-1, extensão inválida, entrada vazia e arquivo acima do limite;
- a integração com o Gmail, com a API do Google simulada: leitura de emails em texto e HTML, login sem credenciais, acesso sem login, desconexão com revogação do token, demonstração e cache.

## Avaliação do modelo

```bash
python avaliar_modelo.py
```

Executa a validação cruzada estratificada (5 partições × 10 repetições, semente 42) sobre a base de treino e imprime as métricas, a matriz de confusão e os tempos de treino e de classificação. Resultado atual:

| Métrica | Média | Desvio padrão |
|---|---|---|
| Acurácia | 0,855 | 0,085 |
| Precisão | 0,839 | 0,103 |
| Revocação | 0,897 | 0,115 |
| F1 | 0,860 | 0,084 |

Os parâmetros podem ser alterados: `python avaliar_modelo.py --folds 10 --repeticoes 5 --semente 0`.

## Estrutura de pastas

```
email-classifier-main/
├── app.py                      # Ponto de entrada
├── avaliar_modelo.py           # Validação cruzada e métricas do modelo
├── config.py                   # Configurações (limites, extensões, chave)
├── requirements.txt
├── pytest.ini
├── app/
│   ├── __init__.py             # Fábrica da aplicação Flask
│   ├── data/
│   │   ├── training_emails.json  # Base de treino rotulada
│   │   └── demo_inbox.json     # Caixa de entrada do modo demonstração
│   ├── models/
│   │   └── classifier.py       # Pipeline de PLN, modelo e respostas
│   ├── routes/
│   │   ├── main.py             # Rotas / , /classify e /health
│   │   └── gmail.py            # Login com Google e caixa de entrada
│   ├── utils/
│   │   ├── file_handlers.py    # Leitura de .txt e .pdf
│   │   └── gmail_client.py     # Acesso à Gmail API e leitura das mensagens
│   ├── templates/
│   │   └── index.html          # Interface
│   └── static/
│       ├── css/style.css
│       └── js/script.js
├── tests/
│   └── test_app.py
└── docs/
    ├── GMAIL.md                # Configuração da integração com o Gmail
    └── MELHORIAS.md            # Bugs corrigidos e melhorias realizadas
```

## Limitações e trabalhos futuros

- **Base de treino pequena (60 exemplos):** o modelo generaliza bem para os casos comuns, mas pode errar em emails ambíguos e às vezes destaca termos genéricos (ex.: "podem", "desde"). Ampliar a base é a melhoria de maior impacto.
- **PDFs escaneados** (imagem) não têm texto extraível; seria necessário OCR (ex.: Tesseract).
- **Respostas por template:** poderiam ser geradas por um modelo de linguagem (LLM) para ficarem personalizadas.
- **Comparação de modelos:** avaliar Naive Bayes, SVM e modelos baseados em *transformers* (ex.: BERTimbau) com o mesmo `avaliar_modelo.py`.
- **Gmail em tempo real:** trocar a consulta periódica por notificações *push* (Pub/Sub) e permitir responder ou aplicar marcadores direto no Gmail.
- **Retroalimentação:** permitir que o usuário corrija a classificação e usar as correções para re-treinar o modelo.
