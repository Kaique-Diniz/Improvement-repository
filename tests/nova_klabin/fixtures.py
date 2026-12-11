"""Nattur Nova Klabin: documentos inteiramente fictícios (layout OMA + cadastro de 21 colunas)."""
from datetime import datetime
from io import BytesIO

from openpyxl import Workbook

from conversor.readers.nova_klabin_cadastro import CABECALHO
from tests.oma.fixtures import REF, financeiro as financeiro_oma, recibo

NOME = 'PESSOA FICTICIA KLABIN'
CPF = '11144477735'
OUTRO_CPF = '52998224725'


def financeiro(grupos=None, **kw):
    """grupos: (bloco 'A'/'B', unidade 'B00011', responsável, [recibos])."""
    grupos = grupos if grupos is not None else [('A', 'B00011', NOME, [recibo('12345678', dias=45)])]
    return financeiro_oma(grupos, nome='NATTUR NOVA KLABIN', **kw)


def pessoa(bloco='PRAÇA', unidade='B00011', nome=NOME, funcao='Proprietário', documento=CPF,
           email='titular@example.invalid', movel='(11) 99999-0001'):
    linha = dict.fromkeys(CABECALHO)
    linha.update({'Tipo*': 'Residencial', 'Bloco*': bloco, 'Unidade*': unidade, 'Fração ideal': 0.0021,
                  'Função': funcao, 'Cpf/Cnpj*': documento, 'Nome*': nome, 'E-mail de acesso': email,
                  'Telefone Móvel': movel, 'CEP': '00000000', 'Rua/Logradouro': 'RUA FICTICIA', 'Número': 1,
                  'Bairro': 'BAIRRO FICTICIO', 'Município': 'Cidade Ficticia', 'Estado': 'SP'})
    return [linha[c] for c in CABECALHO]


def cadastro(registros=None, *, cabecalho=CABECALHO):
    b = Workbook(); s = b.active; s.title = 'Worksheet'
    b.properties.created = b.properties.modified = datetime(2000, 1, 1)
    s.append(list(cabecalho))
    for r in registros if registros is not None else [pessoa()]:
        s.append(r)
    out = BytesIO()
    try:
        b.save(out)
        return out.getvalue()
    finally:
        b.close()
