"""Relatórios Superlógica 003A/045A em XLSX inteiramente fictícios (Solar das Dunas)."""
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook

from conversor.readers.superlogica_xlsx import CABECALHO, CABECALHO_CONTATOS

BASE = date(2026, 10, 22)
NOME = 'PESSOA FICTICIA SOLAR'
CPF = '11144477735'


def brl(v):
    inteiro, dec = f'{Decimal(v):.2f}'.split('.')
    return f'{int(inteiro):,}'.replace(',', '.') + ',' + dec


def lancamento(venc='10/09/26', comp='09/2026', codigo=9000001, principal='300.00', juros='3.00', multa='6.00',
               atualizacao='0.50', honorarios='0.00', base=BASE):
    valores = [Decimal(v) for v in (principal, juros, multa, atualizacao, honorarios)]
    atraso = (base - datetime.strptime(venc, '%d/%m/%y').date()).days
    return [venc, comp, atraso, codigo] + [brl(v) for v in valores] + [brl(sum(valores))]


def _salvar(book):
    book.properties.created = book.properties.modified = datetime(2000, 1, 1)
    out = BytesIO()
    try:
        book.save(out)
        return out.getvalue()
    finally:
        book.close()


def inadimplentes(unidades=None, *, nome='Solar das Dunas', codigo='1062', base=BASE, fechamento=None, mutar=None):
    """unidades: lista de (cabecalho 'NNN BLOCO BB', nome, [lancamentos])."""
    unidades = unidades if unidades is not None else [('004 BLOCO 01', NOME, [lancamento()])]
    b = Workbook(); s = b.active; s.title = 'pasta1'
    s.append([f'003A {nome} ({codigo})']); s.append(['Inadimplentes'])
    s.append([f'Valores atualizados até {base:%d/%m/%Y}'])
    principal = total = Decimal(0)
    for cabecalho, pessoa, lancs in unidades:
        s.append([f'{cabecalho}  - {pessoa}']); s.append(list(CABECALHO))
        soma = [Decimal(0)] * 6
        for lanc in lancs:
            s.append(lanc)
            vals = [Decimal(v.replace('.', '').replace(',', '.')) for v in lanc[4:]]
            soma = [a + v for a, v in zip(soma, vals)]
        s.append([None, None, None, 'Total'] + [brl(v) for v in soma])
        principal += soma[0]; total += soma[5]
    s.append(fechamento or [f'{len(unidades)} unidades inadimplentes (10,00%)', None, brl(principal), None, None, None,
                            None, brl(total), None, None])
    if mutar:
        mutar(s)
    return _salvar(b)


def contato(unidade='004 BLOCO 01', nome=NOME, tipo='Proprietário', telefone='(71) 3333-4444',
            celular='55 (71) 99999-0001', documento=CPF, email='titular@example.invalid'):
    return [unidade, nome, tipo, telefone, celular, 'Rua Ficticia, 10', unidade, 'Centro', 'Cidade Ficticia', 'BA',
            '40000-000', documento, email, '1', 'Portaria']


def contatos(registros=None, *, nome='Solar das Dunas', codigo='1062', total=None):
    registros = registros if registros is not None else [contato()]
    b = Workbook(); s = b.active; s.title = 'pasta1'
    s.append([f'045A {nome} ({codigo})']); s.append(['Contatos das unidades']); s.append([])
    s.append(list(CABECALHO_CONTATOS))
    for r in registros:
        s.append(r)
    s.append([f'Total de Contatos: {len(registros) if total is None else total}'])
    return _salvar(b)
