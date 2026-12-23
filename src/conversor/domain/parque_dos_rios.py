"""Residencial Parque dos Rios I (Administração Solaris, relatórios BRCondomínio).

Template de outubro/2026: unidade "T1302" -> BLT1-0302 (torre = 1º dígito, apartamento com
quatro dígitos), CEDENTE BLT1-0302-1073. Somente T + 4 dígitos é codificado.
"""
import re


def complemento_unidade(unidade):
    m = re.fullmatch(r'T([1-9])([0-9]{3})', unidade)
    if m is None:
        raise ValueError('PARQUE_DOS_RIOS_UNIDADE_NAO_DOCUMENTADA')
    return f'BLT{m[1]}-0{m[2]}'
