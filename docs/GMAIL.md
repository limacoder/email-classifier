# Integração com o Gmail

A seção **Caixa de entrada** conecta o sistema a uma conta Gmail e classifica automaticamente os emails recebidos, sugerindo uma resposta para cada um.

## Como funciona

```
Navegador ──"Conectar com Google"──▶ /gmail/login ──▶ Tela de login do Google
                                                            │ usuário autoriza
Navegador ◀── redireciona ── /gmail/callback ◀── código ────┘
    │                              └─ troca o código por um token de acesso (OAuth 2.0 + PKCE)
    │
    └─ a cada 60 s ──▶ /gmail/messages ──▶ Gmail API (somente leitura)
                            ├─ lista os emails da caixa de entrada
                            ├─ baixa apenas os emails ainda não analisados (cache)
                            └─ classifica cada um e gera a resposta sugerida
```

- **Permissão mínima:** escopo `gmail.readonly`. O sistema **não consegue** apagar, mover, marcar como lido ou enviar emails.
- **Sem senha:** o login é feito na própria página do Google; o sistema recebe apenas um token, que pode ser revogado a qualquer momento.
- **Token guardado só na memória do servidor:** o navegador recebe apenas um identificador aleatório. Ao clicar em *Desconectar*, o token é revogado no Google.
- **Cache:** emails já analisados não são baixados de novo, o que economiza a cota da API e deixa a atualização rápida.
- **Filtros:** *Principal* (aba principal do Gmail, sem promoções e redes sociais), *Não lidos* ou *Toda a caixa*; 10, 20 ou 50 emails.
- **Atualização automática:** com a opção *Auto* ligada, a caixa é consultada a cada minuto e os emails novos aparecem destacados.

## Configuração (uma única vez, cerca de 10 minutos)

### 1. Criar um projeto no Google Cloud

1. Acesse <https://console.cloud.google.com/> com sua conta Google.
2. No seletor de projetos (canto superior esquerdo), clique em **Novo projeto**, dê um nome (ex.: `MailSense`) e crie.

### 2. Ativar a Gmail API

1. Menu ☰ → **APIs e serviços** → **Biblioteca**.
2. Pesquise **Gmail API** e clique em **Ativar**.

### 3. Configurar a tela de consentimento

1. Menu ☰ → **APIs e serviços** → **Tela de permissão OAuth** (ou **Google Auth Platform**) → **Começar**.
2. Preencha o **nome do app** (`MailSense`) e o **email de suporte**.
3. Em **Público-alvo**, escolha **Externo**.
4. Informe um email de contato, aceite os termos e conclua.
5. Em **Público-alvo → Usuários de teste**, clique em **Adicionar usuários** e inclua **o seu endereço Gmail** (e o de quem mais for testar).

### 4. Criar as credenciais OAuth

1. Vá em **Clientes** (ou **APIs e serviços → Credenciais → Criar credenciais → ID do cliente OAuth**).
2. Tipo de aplicativo: **Aplicativo da Web**.
3. Em **URIs de redirecionamento autorizados**, adicione exatamente:
   ```
   http://localhost:5000/gmail/callback
   ```
4. Clique em **Criar** e depois em **Baixar JSON**.
5. Renomeie o arquivo baixado para **`credentials.json`** e coloque-o na raiz do projeto (ao lado de `app.py`).

> ⚠️ **Nunca publique o `credentials.json`** (ele já está no `.gitignore`).

### 5. Conectar

1. Execute `python app.py`.
2. Acesse **http://localhost:5000** (use `localhost`, e não `127.0.0.1`, pois o endereço precisa ser idêntico ao cadastrado).
3. Na seção **Caixa de entrada**, clique em **Conectar com Google** e escolha sua conta.
4. O Google exibirá o aviso *"O Google não verificou este app"*. Isso é esperado para apps em modo de teste: clique em **Continuar**.
5. Marque a permissão de leitura dos emails e confirme.

Pronto: os emails da caixa de entrada aparecem classificados. Clique em um deles para ver o texto completo, os termos que influenciaram a decisão e a resposta sugerida.

## Solução de problemas

| Mensagem / sintoma | Causa provável | Solução |
|---|---|---|
| *Integração ainda não configurada* | `credentials.json` ausente | Siga o passo 4 e coloque o arquivo na raiz do projeto |
| Google mostra `redirect_uri_mismatch` | Endereço diferente do cadastrado | Acesse por `http://localhost:5000` ou cadastre a URI exata (incluindo a porta) |
| Google mostra `access_denied` / *app em teste* | Sua conta não é usuária de teste | Adicione seu email no passo 3.5 |
| *Sua sessão do Google expirou* | Servidor reiniciado ou token expirado | Clique em **Conectar com Google** novamente |
| Precisa reconectar toda semana | Apps em modo de teste têm tokens válidos por 7 dias | Comportamento normal do Google para apps não publicados |

## Limitações

- **Modo de teste:** só as contas cadastradas como usuárias de teste (até 100) conseguem se conectar. Publicar o app para qualquer pessoa exige a verificação do Google, que, para o escopo `gmail.readonly`, inclui uma auditoria de segurança. Isso não faz sentido para um projeto acadêmico.
- **Consulta periódica (polling):** os emails novos aparecem em até 1 minuto. A alternativa em tempo real seria a Gmail API com notificações *push* via Google Cloud Pub/Sub, que exige um servidor com endereço público.
- **Tokens em memória:** reiniciar o servidor exige conectar de novo. Para vários usuários ou vários processos (ex.: gunicorn com vários *workers*), os tokens deveriam ir para um banco de dados, criptografados.
- **Newsletters e promoções** não fazem parte da base de treino. Por isso o filtro padrão é a aba *Principal*.
