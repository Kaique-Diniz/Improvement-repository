"""Condomínio Residencial Juliana III - 2ª Etapa (ADICON, relatórios BRCondomínio).

Template de outubro/2026: unidade impressa "101 BL D" -> BLD-UNI0101, CEDENTE
BLD-UNI0101-RESIDENCIAL JULIANA III. O cadastro lista os blocos D a L, cada um com os
apartamentos 101-104, 201-204 e 301-304; somente esse formato é codificado. A unidade
administrativa do cadastro não recebe código.
"""
import re

BLOCOS = 'DEFGHIJKL'


def complemento_unidade(unidade):
    m = re.fullmatch(r'([1-3]0[1-4]) BL ([A-Z])', unidade)
    if m is None or m[2] not in BLOCOS:
        raise ValueError('JULIANA_III_UNIDADE_NAO_DOCUMENTADA')
    return f'BL{m[2]}-UNI0{m[1]}'
