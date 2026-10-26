"""Classificação de emails em Produtivo / Improdutivo e geração de respostas.

Pipeline de NLP:
    1. Normalização (minúsculas, remoção de números e pontuação)
    2. Remoção de stopwords em português (NLTK)
    3. Stemming com o SnowballStemmer para português
    4. Vetorização TF-IDF (unigramas e bigramas)
    5. Regressão Logística treinada com a base em app/data/training_emails.json

Se o texto não tiver nenhum termo conhecido pelo modelo, a classificação
recorre a uma heurística de palavras-chave.
"""
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field

import nltk
import numpy as np
from nltk.stem.snowball import SnowballStemmer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

TRAINING_DATA_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), 'data', 'training_emails.json'
)

# Usada apenas se não for possível baixar as stopwords do NLTK (ex.: sem internet)
FALLBACK_STOPWORDS = {
    'a', 'ao', 'aos', 'as', 'com', 'como', 'da', 'das', 'de', 'do', 'dos', 'e',
    'é', 'em', 'entre', 'era', 'essa', 'esse', 'esta', 'este', 'eu', 'foi',
    'há', 'isso', 'isto', 'já', 'lhe', 'mais', 'mas', 'me', 'mesmo', 'meu',
    'minha', 'muito', 'na', 'nas', 'no', 'nos', 'nós', 'o', 'os', 'ou', 'para',
    'pela', 'pelo', 'por', 'qual', 'que', 'se', 'seu', 'sua', 'são', 'também',
    'te', 'tem', 'um', 'uma', 'você', 'vocês',
}


def _load_stopwords():
    try:
        nltk.data.find('corpora/stopwords')
    except LookupError:
        try:
            nltk.download('stopwords', quiet=True)
        except Exception:
            return FALLBACK_STOPWORDS
    try:
        from nltk.corpus import stopwords
        return set(stopwords.words('portuguese'))
    except (LookupError, OSError):
        return FALLBACK_STOPWORDS


def strip_accents(text):
    normalized = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in normalized if not unicodedata.combining(c))


@dataclass
class ClassificationResult:
    is_productive: bool
    confidence: float
    method: str  # 'ml' ou 'keywords'
    keywords: list = field(default_factory=list)

    @property
    def category(self):
        return 'Produtivo' if self.is_productive else 'Improdutivo'


class EmailClassifier:
    PRODUCTIVE_KEYWORDS = [
        'suporte', 'problema', 'erro', 'ajuda', 'solicitacao', 'solicito',
        'requisicao', 'atualizacao', 'status', 'urgente', 'sistema', 'tecnico',
        'cliente', 'contrato', 'proposta', 'pagamento', 'fatura', 'cobranca',
        'duvida', 'pergunta', 'prazo', 'acesso', 'senha', 'chamado', 'relatorio',
    ]
    UNPRODUCTIVE_KEYWORDS = [
        'obrigad', 'agradec', 'parabens', 'feliz', 'natal', 'ano novo',
        'comemora', 'festa', 'almoco', 'jantar', 'saudacoes', 'cumprimentos',
        'espero que esteja bem', 'aniversario', 'abraco', 'boas festas',
    ]

    def __init__(self):
        self.stopwords = _load_stopwords()
        self.stemmer = SnowballStemmer('portuguese')
        # As stopwords são removidas em preprocess_text, antes do stemming,
        # por isso o vetorizador não recebe a lista.
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self.model = LogisticRegression(C=10, class_weight='balanced', max_iter=1000)
        self.is_trained = False

    def _tokenize(self, text):
        """Retorna pares (radical, palavra original) já sem stopwords."""
        text = re.sub(r'[^a-záàâãéèêíïóôõöúüçñ\s]', ' ', text.lower())
        return [
            (self.stemmer.stem(word), word)
            for word in text.split()
            if len(word) > 2 and word not in self.stopwords
        ]

    def preprocess_text(self, text):
        return ' '.join(stem for stem, _ in self._tokenize(text))

    def train(self, texts, labels):
        processed_texts = [self.preprocess_text(text) for text in texts]
        X = self.vectorizer.fit_transform(processed_texts)
        self.model.fit(X, labels)
        self.is_trained = True

    def train_from_file(self, path=TRAINING_DATA_PATH):
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        texts = data['produtivo'] + data['improdutivo']
        labels = [1] * len(data['produtivo']) + [0] * len(data['improdutivo'])
        self.train(texts, labels)

    def predict(self, text):
        if not self.is_trained:
            return self._keyword_based_prediction(text)

        tokens = self._tokenize(text)
        X = self.vectorizer.transform([' '.join(stem for stem, _ in tokens)])

        # Nenhum termo do texto existe no vocabulário: o modelo só "chutaria"
        if X.nnz == 0:
            return self._keyword_based_prediction(text)

        probabilities = self.model.predict_proba(X)[0]
        predicted_class = int(self.model.classes_[np.argmax(probabilities)])
        keywords = self._explain(X, tokens, predicted_class)

        return ClassificationResult(
            is_productive=predicted_class == 1,
            confidence=float(np.max(probabilities)),
            method='ml',
            keywords=keywords,
        )

    def _explain(self, X, tokens, predicted_class, top_n=5):
        """Termos do email que mais pesaram a favor da classe prevista."""
        stem_to_word = {}
        for stem, word in tokens:
            stem_to_word.setdefault(stem, word)

        features = self.vectorizer.get_feature_names_out()
        sign = 1 if predicted_class == 1 else -1
        row = X.tocoo()
        contributions = [
            (features[col], value * self.model.coef_[0][col] * sign)
            for col, value in zip(row.col, row.data)
        ]
        contributions.sort(key=lambda item: item[1], reverse=True)

        keywords = []
        for feature, weight in contributions:
            if weight <= 0 or len(keywords) >= top_n:
                break
            readable = ' '.join(stem_to_word.get(stem, stem) for stem in feature.split())
            if readable not in keywords:
                keywords.append(readable)
        return keywords

    def _keyword_based_prediction(self, text):
        normalized = strip_accents(text.lower())

        productive = [w for w in self.PRODUCTIVE_KEYWORDS if re.search(r'\b' + w, normalized)]
        unproductive = [w for w in self.UNPRODUCTIVE_KEYWORDS if re.search(r'\b' + w, normalized)]

        total = len(productive) + len(unproductive)
        if total == 0:
            # Sem evidências: na dúvida o email é tratado como produtivo,
            # para não deixar uma possível demanda sem resposta.
            return ClassificationResult(True, 0.5, 'keywords', [])

        is_productive = len(productive) >= len(unproductive)
        # Proporção de evidências da classe vencedora, suavizada (Laplace)
        # para que uma única palavra não resulte em 100% de confiança.
        winning = len(productive) if is_productive else len(unproductive)
        confidence = (winning + 1) / (total + 2)

        return ClassificationResult(
            is_productive=is_productive,
            confidence=max(confidence, 0.5),
            method='keywords',
            keywords=productive if is_productive else unproductive,
        )


classifier = EmailClassifier()
try:
    classifier.train_from_file()
except (OSError, ValueError, KeyError) as e:
    print(f'[classifier] Não foi possível treinar o modelo ({e}); usando palavras-chave.')


def classify_email(text):
    return classifier.predict(text)


# Respostas por assunto: (palavras-chave sem acento, resposta).
# Vence o assunto com mais termos encontrados no email; em caso de empate,
# o que aparece primeiro na lista.
PRODUCTIVE_RESPONSES = [
    (('erro', 'problema', 'falha', 'nao consigo', 'defeito', 'lentidao', 'parou', 'senha', 'acesso'),
     'Olá! Obrigado por relatar o problema. Nossa equipe técnica já está analisando o caso '
     'e entrará em contato assim que houver uma solução. Se possível, envie capturas de tela '
     'ou mais detalhes para agilizar o atendimento.'),
    (('fatura', 'pagamento', 'cobranca', 'boleto', 'reembolso', 'estorno', 'nota fiscal', 'orcamento'),
     'Olá! Recebemos sua mensagem sobre a questão financeira e já a encaminhamos ao setor responsável. '
     'Verificaremos os valores e retornaremos em até 2 dias úteis com a posição atualizada.'),
    (('status', 'andamento', 'prazo', 'protocolo', 'chamado', 'previsao'),
     'Olá! Consultamos sua solicitação e ela está em andamento. Enviaremos uma atualização '
     'sobre o status assim que houver novidades, em até 24 horas.'),
    (('reuniao', 'agendar', 'agenda'),
     'Olá! Obrigado pelo contato. Vamos verificar a disponibilidade da equipe e retornaremos '
     'em breve com sugestões de data e horário para a reunião.'),
    (('documento', 'anexo', 'proposta', 'contrato', 'relatorio', 'cronograma'),
     'Olá! Confirmamos o recebimento da sua mensagem. Os documentos serão analisados pela equipe '
     'responsável e retornaremos com um parecer o quanto antes.'),
]
PRODUCTIVE_DEFAULT = (
    'Olá! Agradecemos seu contato. Sua solicitação foi registrada e já está sendo analisada '
    'pela nossa equipe. Retornaremos em breve com mais informações.'
)

UNPRODUCTIVE_RESPONSES = [
    (('natal', 'ano novo', 'pascoa', 'boas festas', 'feriado', 'feliz dia'),
     'Olá! Muito obrigado pela mensagem. Retribuímos os votos e desejamos a você '
     'e à sua família ótimas festas!'),
    (('parabens', 'parabeniz', 'aniversario', 'promocao', 'casamento', 'premio'),
     'Olá! Muito obrigado pela mensagem tão gentil. Ficamos felizes em compartilhar '
     'este momento com você!'),
    (('obrigad', 'agradec', 'valeu'),
     'Olá! Nós é que agradecemos pela mensagem. É sempre um prazer ajudar. '
     'Conte conosco sempre que precisar!'),
]
UNPRODUCTIVE_DEFAULT = (
    'Olá! Agradecemos sua mensagem e desejamos um ótimo dia. '
    'Estamos à disposição para o que precisar.'
)


def generate_response(text, is_productive):
    normalized = strip_accents(text.lower())
    rules, default = (
        (PRODUCTIVE_RESPONSES, PRODUCTIVE_DEFAULT) if is_productive
        else (UNPRODUCTIVE_RESPONSES, UNPRODUCTIVE_DEFAULT)
    )
    best_response, best_score = default, 0
    for terms, response in rules:
        score = sum(1 for term in terms if re.search(r'\b' + term, normalized))
        if score > best_score:
            best_response, best_score = response, score
    return best_response


def analyze(text):
    """Classifica o texto e monta a resposta, no formato devolvido pela API."""
    result = classify_email(text)
    return {
        'category': result.category,
        'confidence': round(result.confidence, 4),
        'method': result.method,
        'keywords': result.keywords,
        'response': generate_response(text, result.is_productive),
    }
