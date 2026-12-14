"""Union Data: associação do "Relatório de Condôminos Simples" ao relatório de débito.

Mesma política do CIPA (``cipa_cadastro.associar``): na MESMA unidade (bloco + unidade pela
chave normalizada), só a ficha com o MESMO nome do condômino do financeiro (sem acentos, caixa
e espaços repetidos) fornece CPF/CNPJ, telefones e e-mails; sem ficha correspondente, alerta por
título sem alterar elegibilidade; o nome financeiro é sempre mantido. Contatos só da ficha
(templates de novembro e dezembro/2026 do Vila Borghese: telefones na ordem "Telefone" e depois
"Cel.:", e-mails na ordem impressa, no máximo três); "A/c.", endereços e telefones do financeiro
ficam só na auditoria.
"""
from .cipa_cadastro import associar as associar_por_nome_e_unidade

POLITICA = 'union_nome_e_unidade_comprovados@1'


def associar(lote, cadastro=None):
    return associar_por_nome_e_unidade(lote, cadastro, prefixo='UNION', politica=POLITICA)
