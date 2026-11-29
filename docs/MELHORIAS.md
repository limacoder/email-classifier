# Relatório de revisão: bugs corrigidos e melhorias

Este documento registra a revisão feita no código original do projeto: os problemas encontrados, o impacto de cada um e como foram resolvidos.

## 1. Bugs corrigidos

| # | Problema | Impacto | Correção |
|---|---|---|---|
| 1 | O modelo de ML (`LogisticRegression`) **nunca era treinado**: `is_trained` ficava sempre `False`. | Toda classificação caía na regra de palavras-chave; o "Machine Learning" era código morto. | Criada a base `app/data/training_emails.json` e o modelo é treinado ao iniciar o servidor. |
| 2 | **Upload de PDF nunca era enviado ao servidor.** O front-end preenchia a caixa de texto com a frase "[Arquivo PDF…] Em uma implementação completa…" e enviava essa frase. | O servidor classificava a frase de aviso, e não o conteúdo do PDF. | O front-end envia o arquivo de fato; o back-end extrai o texto com `pdfplumber`. |
| 3 | `PorterStemmer` é um *stemmer* para **inglês**. | Radicais incorretos para palavras em português. | Substituído por `SnowballStemmer('portuguese')`. |
| 4 | Stopwords passadas ao `TfidfVectorizer` **depois** do stemming. | As stopwords (sem stemming) não coincidiam com os tokens (com stemming) e não eram removidas. | Stopwords removidas antes do stemming, no pré-processamento. |
| 5 | Extensão verificada sem diferenciar maiúsculas em `allowed_file`, mas com diferenciação em `extract_text_from_file`. | Arquivo `EMAIL.TXT` era aceito e depois falhava com erro 500. | Extensão normalizada em um único lugar (`get_extension`). |
| 6 | `.txt` decodificado apenas como UTF-8. | Arquivos salvos em ANSI/Latin-1 (comum no Windows) causavam erro 500. | Tentativa em UTF-8, CP1252 e Latin-1. |
| 7 | Arquivo acima do limite retornava página HTML (erro 413 do Flask). | O front-end tentava ler JSON e exibia "Erro de conexão: Unexpected token". | Handler para `RequestEntityTooLarge` retornando JSON; front-end também trata respostas não-JSON. |
| 8 | **XSS no histórico:** o texto do email era inserido com `innerHTML`. | Um email contendo `<img onerror=...>` executava JavaScript na página. | Histórico montado com `textContent` (testado com Playwright). |
| 9 | `decodeURIComponent` aplicado a um valor já decodificado por `URLSearchParams`. | `/?text=100%25` lançava `URIError` e quebrava o script. | Removida a decodificação dupla. |
| 10 | Validação de arquivo pelo MIME type no navegador. | Em alguns sistemas `.txt` vem com tipo vazio e era rejeitado. | Validação pela extensão. |
| 11 | Confiança das palavras-chave calculada como `|p − i| / total`. | Uma única palavra resultava em 100% de confiança; empate resultava em 0%. | Suavização de Laplace, com mínimo de 50%. |
| 12 | Busca de palavras-chave por substring (`'erro' in texto`). | "terror" contava como "erro". | Busca com limite de palavra (`\b`) e sem acentos. |
| 13 | PDF escaneado (sem texto) era classificado como texto vazio. | Resultado sem sentido. | Retorna erro 400 com mensagem explicativa. |
| 14 | `requirements.txt` com versões fixas antigas (numpy 1.24, torch 2.0, scikit-learn 1.3). | Instalação falha em Python 3.12+. | Versões atualizadas com faixas compatíveis. |
| 15 | `.gitignore` estava dentro da pasta `__pycache__/`. | Não tinha efeito. | Movido para a raiz; caches removidos. |
| 16 | Botão "Salvar Resultado" apenas exibia "será implementada em breve". | Funcionalidade inexistente. | Agora baixa um `.txt` com o email, a classificação e a resposta. |
| 17 | `navigator.clipboard` não existe fora de HTTPS/localhost. | Copiar falhava silenciosamente ao acessar pela rede. | Fallback com `document.execCommand('copy')`. |
| 18 | CSS sobrescrevia `.text-muted` com cinza claro (`#bdc3c7`) e zerava margens/paddings globais (`* { margin: 0 }`). | Textos com contraste ruim sobre fundo branco; listas do Bootstrap desalinhadas. | CSS reescrito sobre as variáveis do Bootstrap. |

## 2. Limpeza de código

- Removidos imports não usados ou duplicados (`joblib`, `os`, `nltk` duas vezes) e o bloco de download de stopwords repetido.
- Removidas dependências não utilizadas e pesadas: **`torch`** (~2 GB), `transformers` e `pandas`.
- Removidas configurações não usadas (`UPLOAD_FOLDER`, que criava uma pasta vazia, `MODEL_PATH`, `USE_GPU`).
- `import random` dentro de função eliminado; respostas agora são determinísticas por assunto.
- Erros internos são registrados no log do servidor em vez de exibir a exceção crua ao usuário.

## 3. Melhorias funcionais

- **Explicabilidade:** a API retorna os termos que mais influenciaram a decisão (`keywords`) e o método usado (`method`).
- **Respostas por assunto** (suporte, financeiro, status, reunião, documentos, festividades, felicitações, agradecimento) em vez de uma frase aleatória.
- Limite de tamanho do texto (20.000 caracteres) e do arquivo (5 MB), com mensagens claras.
- Rota `GET /health`.
- `FLASK_DEBUG` configurável por variável de ambiente.
- **17 testes automatizados** com pytest.

## 4. Integração com o Gmail

- Login com Google (OAuth 2.0 com PKCE e verificação de `state`) e escopo **somente leitura**.
- Classificação automática da caixa de entrada, com filtros (Principal / Não lidos / Toda a caixa), atualização a cada minuto e destaque dos emails novos.
- Cache das análises: cada email é baixado e classificado uma única vez.
- Tokens guardados apenas na memória do servidor e revogados ao desconectar.
- **Modo demonstração** com uma caixa de entrada fictícia, útil para apresentar sem depender de internet ou de conta Google.
- 7 testes novos, com a API do Google simulada.
- Passo a passo de configuração em [GMAIL.md](GMAIL.md).

## 4.1. Avaliação reproduzível

- Script `avaliar_modelo.py` com a validação cruzada estratificada (5 × 10, semente 42) usada nos resultados da documentação: métricas, matriz de confusão e tempos.
- Testes do requisito de acurácia média mínima de 80% e da desconexão do Gmail com revogação do token, totalizando **27 testes**.

## 5. Interface

- Novo visual (identidade "MailSense"), com tema claro/escuro e layout responsivo.
- Abas **Texto / Arquivo**, área de upload clicável inteira e com suporte a teclado.
- **Exemplos prontos** para demonstração.
- Painel de resultado com categoria, barra de confiança, método, tempo de processamento e termos relevantes.
- Resposta sugerida **editável**, com copiar e baixar.
- **Histórico persistente** (localStorage) com estatísticas e reabertura de resultados.
- Notificações (*toasts*) no lugar de `alert()`.
- Seção "Como funciona" explicando o pipeline.
- Ano do rodapé dinâmico (antes fixo em 2023).
