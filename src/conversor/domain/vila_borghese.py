"""Condomínio Edifício Vila Borghese (Concisa Adm. e Neg. Imobiliários; sistema Union Data).

Templates de novembro e dezembro/2026: "Bloco: 1/2/3" do financeiro (e "01/02/03" do cadastro)
-> BLA/BLB/BLC, em todas as unidades dos dois templates; a unidade ("Condômino: 0104") com
quatro dígitos: BLA-UNI0104. Exceção documentada e confirmada pelo usuário em 14/12/2026: os
contratos já existentes de quatro unidades usam cinco dígitos nos dois templates
(BLA-UNI00203, BLB-UNI00407, BLC-UNI00910, BLC-UNI01111) e são reproduzidos por lista fechada;
qualquer outra unidade usa quatro dígitos. Outros blocos ou unidades não numéricas (gerência,
síndico, vagas do cadastro) não têm código.
"""
import re

BLOCOS = {'1': 'A', '2': 'B', '3': 'C'}
CINCO_DIGITOS = frozenset({('A', '0203'), ('B', '0407'), ('C', '0910'), ('C', '1111')})


def complemento_unidade(bloco, unidade):
    if not re.fullmatch(r'0?[1-3]', bloco):
        raise ValueError('VILA_BORGHESE_BLOCO_NAO_DOCUMENTADO')
    if not re.fullmatch(r'[0-9]{4}', unidade) or int(unidade) == 0:
        raise ValueError('VILA_BORGHESE_UNIDADE_NAO_DOCUMENTADA')
    letra = BLOCOS[str(int(bloco))]
    return f'BL{letra}-UNI{"0" if (letra, unidade) in CINCO_DIGITOS else ""}{unidade}'
