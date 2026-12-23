"""Codificação documental do Solar das Dunas (template GRUPO SOLUÇÃO & CIA_2, outubro/2026).

Bloco "01".."05" -> BL1..BL5; unidade "NNN" -> UNI0NNN; unidade "NNN-R" -> UNINNNR.
Somente os formatos comprovados no template; qualquer outro não é codificado.
"""
import re

BLOCOS = ('01', '02', '03', '04', '05')


def complemento_unidade(bloco, unidade):
    if bloco not in BLOCOS:
        raise ValueError('SOLAR_BLOCO_NAO_DOCUMENTADO')
    if re.fullmatch(r'[0-9]{3}', unidade):
        return f'BL{int(bloco)}-UNI{unidade.zfill(4)}'
    if re.fullmatch(r'[0-9]{3}-R', unidade):
        return f'BL{int(bloco)}-UNI{unidade.replace("-", "")}'
    raise ValueError('SOLAR_UNIDADE_NAO_DOCUMENTADA')
