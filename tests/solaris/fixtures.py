"""Administração Solaris: relatórios inteiramente fictícios (sem nomes, documentos ou contatos reais)."""
from datetime import date, datetime, timedelta
from io import BytesIO

from openpyxl import Workbook

from conversor.readers.solaris_xlsx import CABECALHO, CABECALHO_CADASTRO

REF = date(2026, 12, 9)
NOME = 'PESSOA FICTICIA SOLARIS'
CPF = '52998224725'


def cobranca(unidade='BB AP201', nome=NOME, descricao='Taxa de Condomínio', dias=45, valor=100.0,
             juros=1.5, multa=2.0, correcao=0.5, honorarios=0.0, atual=None):
    venc = REF - timedelta(days=dias)
    total = atual if atual is not None else round(valor + juros + multa + correcao + honorarios, 2)
    return [unidade, nome, descricao, f'{venc:%d/%m/%Y}', str(dias), valor, juros, multa, correcao, honorarios, total]


def unidade_cadastro(unidade='BB AP201', nome=NOME, documento='529.982.247-25', email='titular@example.invalid',
                     fone='(92) 99999-0001'):
    linha = dict.fromkeys(CABECALHO_CADASTRO)
    linha.update({'UNIDADE': unidade, 'RESPONSAVEL': nome, 'EMAIL': email, 'CPF/CNPJ': documento, 'FRACAO': 1,
                  'FONE': fone, 'HABILITADO': 'NAO', 'ALUGADO': 'NAO', 'PETS': 'NAO', 'DESDE': '01/01/2020',
                  'ENDERECO': 'RUA FICTICIA, S/N, BAIRRO FICTICIO, 00000000, CIDADE, AM'})
    return [linha[c] for c in CABECALHO_CADASTRO]


def _xlsx(cabecalho, linhas, itens=None, gerado=REF):
    b = Workbook(); s = b.active; s.title = 'Sheet1'
    b.properties.created = b.properties.modified = datetime(2000, 1, 1)
    s.append(list(cabecalho))
    for r in linhas:
        s.append(r)
    s.append([None] * len(cabecalho))
    s.append([f'{len(linhas) if itens is None else itens} Item(ns)'])
    s.append([f'Gerado em {gerado:%d/%m/%Y} 09:51'])
    out = BytesIO()
    try:
        b.save(out)
        return out.getvalue()
    finally:
        b.close()


def inadimplencia(linhas=None, **kw):
    return _xlsx(CABECALHO, linhas if linhas is not None else [cobranca()], **kw)


def cadastro(linhas=None, **kw):
    return _xlsx(CABECALHO_CADASTRO, linhas if linhas is not None else [unidade_cadastro()], **kw)
