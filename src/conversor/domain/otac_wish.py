"""Codificação documental Wish Passeio Castanheiras (OTAC); não altera identidades originais.

Evidência: template de novembro/2026 (aba Dados). Apartamento "0001 A" -> BLA-UNI0001;
unidade avulsa (vaga, armário, escaninho) -> BL00- e o código original sem espaços.
"""
import re

AVULSA = re.compile(r'VS [0-9]{4}|VD [0-9]{3} [A-Z]|ARM [0-9]{3}|ESC [0-9]{3}|V [0-9]{1,3}PCD')
BLOCOS = ('A', 'B')


def complemento_unidade(bloco, unidade):
    if bloco in BLOCOS and re.fullmatch(r'[0-9]{4}', unidade):
        return f'BL{bloco}-UNI{unidade}'
    if bloco == '' and AVULSA.fullmatch(unidade):
        return 'BL00-' + unidade.replace(' ', '')
    raise ValueError('WISH_UNIDADE_NAO_DOCUMENTADA')
