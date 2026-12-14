"""Condomínio Residencial Mediterrâneo (PROPSTARTER; "Relação Analítica de Pendentes" código 0020).

Templates de novembro e dezembro/2026: o relatório traz Bloco "1".."4" e unidade com a letra
da torre e cinco dígitos ("A00013"); o template usa BL1A-UNI0013 (bloco + letra, quatro dígitos
finais). Só os pares bloco/letra comprovados (1A, 2B, 3C, 4D) são codificados; qualquer outra
forma não tem codificação documentada.
"""
import re

TORRES = {'1': 'A', '2': 'B', '3': 'C', '4': 'D'}


def complemento_unidade(bloco, unidade):
    letra = TORRES.get(bloco)
    if letra is None:
        raise ValueError('MEDITERRANEO_BLOCO_NAO_DOCUMENTADO')
    m = re.fullmatch(r'([A-D])0([0-9]{4})', unidade)
    if m is None or m[1] != letra:
        raise ValueError('MEDITERRANEO_UNIDADE_NAO_DOCUMENTADA')
    return f'BL{bloco}{letra}-UNI{m[2]}'
