"""Residencial Eliza Miranda – Condomínio Pernambuco (Administração Solaris).

Template de novembro/2026: "BB AP201" -> BLB-UNIAP201; o bloco "B" (térreo, AP001..AP007)
também vira BLB (ex.: "B AP003" -> BLB-UNIAP003). Como dois blocos originais compartilham o
código BLB, toda codificação confere colisões no lote inteiro antes de ser usada.
"""
import re

BLOCOS = ('B',) + tuple('B' + letra for letra in 'ABCDEFGHIJ')


def complemento_unidade(bloco, unidade):
    if bloco not in BLOCOS or not re.fullmatch(r'AP[0-9]{3}', unidade):
        raise ValueError('ELIZA_MIRANDA_UNIDADE_NAO_DOCUMENTADA')
    return f'BL{bloco[1:] or "B"}-UNI{unidade}'


def verificar_colisoes(unidades):
    """Unidades originais distintas nunca podem receber o mesmo código."""
    vistos = {}
    for u in unidades:
        try:
            codigo = complemento_unidade(u.bloco_original, u.unidade_original)
        except ValueError:
            continue
        anterior = vistos.setdefault(codigo, (u.bloco_original, u.unidade_original))
        if anterior != (u.bloco_original, u.unidade_original):
            raise ValueError('ELIZA_MIRANDA_COLISAO_DE_CODIFICACAO')
