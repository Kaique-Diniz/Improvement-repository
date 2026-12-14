"""Grupamento Residencial Via Alto Mapendi 2 (BCF Consultoria Imobiliária).

Templates de novembro e dezembro/2026 ("VIA ALTO MAPENDI 2"): unidade 101 do "BLOCO 1" ->
BL01-UNI0101 (bloco com dois dígitos, unidade com quatro). O financeiro grava a unidade como
número (os zeros à esquerda não existem na fonte); o cadastro imprime quatro dígitos. Só os
blocos 1 a 4 dos templates são codificados; a unidade da construtora (bloco 0) não tem código.
"""
import re

BLOCOS = ('1', '2', '3', '4')


def complemento_unidade(bloco, unidade):
    if bloco not in BLOCOS:
        raise ValueError('VIA_ALTO_BLOCO_NAO_DOCUMENTADO')
    if not re.fullmatch(r'[0-9]{3,4}', unidade) or int(unidade) == 0:
        raise ValueError('VIA_ALTO_UNIDADE_NAO_DOCUMENTADA')
    return f'BL{int(bloco):02d}-UNI{int(unidade):04d}'
