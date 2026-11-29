import argparse
import json
import statistics
import time

import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import RepeatedStratifiedKFold

from app.models.classifier import TRAINING_DATA_PATH, EmailClassifier

METRICAS = {
    'Acurácia': accuracy_score,
    'Precisão': precision_score,
    'Revocação': recall_score,
    'F1': f1_score,
}


def carregar_base(path=TRAINING_DATA_PATH):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)
    textos = data['produtivo'] + data['improdutivo']
    rotulos = [1] * len(data['produtivo']) + [0] * len(data['improdutivo'])
    return textos, np.array(rotulos)


def validacao_cruzada(textos, rotulos, folds=5, repeticoes=10, semente=42):
    cv = RepeatedStratifiedKFold(n_splits=folds, n_repeats=repeticoes, random_state=semente)
    por_particao = {nome: [] for nome in METRICAS}
    matriz = np.zeros((2, 2), dtype=int)

    for treino, teste in cv.split(textos, rotulos):
        classificador = EmailClassifier()
        classificador.train([textos[i] for i in treino], rotulos[treino])
        previstos = [int(classificador.predict(textos[i]).is_productive) for i in teste]
        reais = rotulos[teste]

        for nome, funcao in METRICAS.items():
            por_particao[nome].append(funcao(reais, previstos))
        matriz += confusion_matrix(reais, previstos, labels=[1, 0])

    return por_particao, matriz


def acuracia_palavras_chave(textos, rotulos):
    classificador = EmailClassifier()
    previstos = [int(classificador._keyword_based_prediction(t).is_productive) for t in textos]
    return accuracy_score(rotulos, previstos)


def medir_tempos(textos, rotulos, execucoes=5):
    tempos_treino, tempos_predicao = [], []
    for _ in range(execucoes):
        classificador = EmailClassifier()
        inicio = time.perf_counter()
        classificador.train(textos, rotulos)
        tempos_treino.append(time.perf_counter() - inicio)

        inicio = time.perf_counter()
        for texto in textos:
            classificador.predict(texto)
        tempos_predicao.append((time.perf_counter() - inicio) / len(textos))
    return statistics.median(tempos_treino) * 1000, statistics.median(tempos_predicao) * 1000


def main():
    parser = argparse.ArgumentParser(description='Avalia o classificador por validação cruzada estratificada repetida.')
    parser.add_argument('--folds', type=int, default=5)
    parser.add_argument('--repeticoes', type=int, default=10)
    parser.add_argument('--semente', type=int, default=42)
    args = parser.parse_args()

    textos, rotulos = carregar_base()
    print(f'Base: {len(textos)} emails ({rotulos.sum()} produtivos, {len(rotulos) - rotulos.sum()} improdutivos)')
    print(f'Validação cruzada estratificada: {args.folds} partições x {args.repeticoes} repetições '
          f'(semente {args.semente})\n')

    por_particao, matriz = validacao_cruzada(textos, rotulos, args.folds, args.repeticoes, args.semente)

    print(f'{"Métrica":<12}{"Média":>8}{"Desvio":>9}')
    for nome, valores in por_particao.items():
        print(f'{nome:<12}{np.mean(valores):>8.3f}{np.std(valores):>9.3f}')

    print(f'\nMatriz de confusão ({matriz.sum()} predições)')
    print(f'{"":<14}{"Prev. Prod.":>12}{"Prev. Improd.":>15}')
    print(f'{"Produtivo":<14}{matriz[0, 0]:>12}{matriz[0, 1]:>15}')
    print(f'{"Improdutivo":<14}{matriz[1, 0]:>12}{matriz[1, 1]:>15}')

    print(f'\nHeurística de palavras-chave na base inteira: acurácia {acuracia_palavras_chave(textos, rotulos):.3f}')

    treino_ms, predicao_ms = medir_tempos(textos, rotulos)
    print(f'Tempo de treino (mediana de 5): {treino_ms:.1f} ms')
    print(f'Tempo de classificação por email: {predicao_ms:.2f} ms')


if __name__ == '__main__':
    main()
