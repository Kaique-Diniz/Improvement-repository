"""Condomínio do Edifício Residencial Pablo Picasso (CONAC IMÓVEIS, código 1471).

Templates de outubro e dezembro/2026: o relatório "Relação Analítica de Pendentes" traz Bloco
"0" e unidade com quatro dígitos, andar + apartamento ("0207") -> blo00-uni0207; CEDENTE
blo00-uni0207-1358 (sufixo e caixa baixa como no template). A unidade textual "BAR" aparece
literal (blo00-uniBAR). Qualquer outra forma não tem codificação documentada.
"""
import re

LITERAIS = frozenset({'BAR'})


def complemento_unidade(bloco, unidade):
    if bloco != '0':
        raise ValueError('PABLO_PICASSO_BLOCO_NAO_DOCUMENTADO')
    if unidade in LITERAIS or re.fullmatch(r'(?:0[1-9]|10)(?:0[1-9]|10)', unidade):
        return f'blo00-uni{unidade}'
    raise ValueError('PABLO_PICASSO_UNIDADE_NAO_DOCUMENTADA')
