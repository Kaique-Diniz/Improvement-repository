"""Condomínio Residencial Flamboyant (BBZ 2, código 530).

Templates BBZ2 de 2022-2026 (54 arquivos): CEDENTE e COMPLEMENTO iguais, "Uni{quatro dígitos} Bloco {bloco}",
com o bloco de dois dígitos como impresso no relatório (01 a 26). Unidade de seis dígitos da fonte -> quatro
dígitos. Outro bloco ou unidade fora da largura não é codificado.
"""
import re

BLOCOS = tuple(f'{n:02d}' for n in range(1, 27))


def complemento_unidade(bloco, unidade):
    if bloco not in BLOCOS:
        raise ValueError('FLAMBOYANT_BLOCO_NAO_DOCUMENTADO')
    if not re.fullmatch(r'[0-9]{1,6}', unidade) or len(unidade.lstrip('0') or '0') > 4:
        raise ValueError('FLAMBOYANT_UNIDADE_NAO_DOCUMENTADA')
    return f'Uni{int(unidade):04d} Bloco {bloco}'
