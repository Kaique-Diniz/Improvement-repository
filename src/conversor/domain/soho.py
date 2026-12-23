"""Condomínio Soho Residence (CIPA; segmentos Residence [2575] e Lojas [2584]).

Templates de outubro e dezembro/2026 ("CONDOMINIO SOHO RESIDENCE"): apartamento impresso
"APT 304 - 1A" -> BL1A-UNI0304 (torre/bloco do relatório + quatro dígitos); loja "Loja AB"
-> BL00-LJAB. Só os seis blocos e a forma de loja presentes nos templates são codificados.
Salas [2585] (sem dívida no prazo nos templates): "SL 101" -> BL00-SL0101, decisão do
responsável em 14/12/2026. Área Comum [2586] não tem codificação.
"""
import re

BLOCOS = ('1A', '1B', '1C', '2A', '2B', '2C')


def complemento_unidade(bloco, unidade):
    if bloco == '':
        if m := re.fullmatch(r'SL ([0-9]{1,4})', unidade):
            return f'BL00-SL{int(m[1]):04d}'
        m = re.fullmatch(r'Loja ([A-Z]{1,2})', unidade)
        if m is None:
            raise ValueError('SOHO_LOJA_NAO_DOCUMENTADA')
        return f'BL00-LJ{m[1]}'
    if bloco not in BLOCOS:
        raise ValueError('SOHO_BLOCO_NAO_DOCUMENTADO')
    m = re.fullmatch(r'APT ([0-9]{3,4})', unidade)
    if m is None or len(m[1].lstrip('0')) > 4:
        raise ValueError('SOHO_UNIDADE_NAO_DOCUMENTADA')
    return f'BL{bloco}-UNI{int(m[1]):04d}'
