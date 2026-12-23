"""Codificação documental do Vila Nova Leopoldina I (Adcip, relatórios BBZ 948).

Template de novembro/2026: COMPLEMENTO ``Blo{bloco}-Uni{unidade}`` e CEDENTE
``{unidade}{último dígito do bloco}{unidade}156`` (164 de 168 linhas; as 4 restantes são
digitação manual). Bloco e unidade permanecem textuais; somente os blocos 01 e 02 do
template são aceitos, sem equivalência presumida.
"""
import re

BLOCOS = ('01', '02')


def codigos(bloco, unidade):
    if bloco not in BLOCOS or not re.fullmatch(r'[AV][0-9]{4}', unidade or ''):
        raise ValueError('VILA_NOVA_LEOPOLDINA_UNIDADE_FORA_DO_PADRAO')
    return f'{unidade}{bloco[-1]}{unidade}156', f'Blo{bloco}-Uni{unidade}'
