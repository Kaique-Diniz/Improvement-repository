"""Nattur Nova Klabin (OMA): codificação documental e equivalência de blocos.

Template de novembro/2026: "Bloco A - Unidade B00011" -> BLA-UNIB011 (letra da unidade +
três últimos dígitos; somente com "00" comprovado). Equivalência de blocos com o cadastro
confirmada pelo responsável em 11/12/2026: A = PRAÇA, B = AQUÁRIO.
"""
import re

BLOCOS_CADASTRO = {'A': 'PRAÇA', 'B': 'AQUÁRIO'}


def complemento_unidade(bloco, unidade):
    if bloco not in BLOCOS_CADASTRO or not re.fullmatch(r'[AB]00[0-9]{3}', unidade):
        raise ValueError('NOVA_KLABIN_UNIDADE_NAO_DOCUMENTADA')
    return f'BL{bloco}-UNI{unidade[0]}{unidade[3:]}'
