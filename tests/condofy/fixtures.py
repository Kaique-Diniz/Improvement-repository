"""Relatório de Devedores com Reajuste (CONDOFY) e planilha de proprietários, inteiramente fictícios."""
from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook

from conversor.web.demo import pdf

BASE = date(2026, 10, 14)
CNPJ = '29205536000125'
X_CAB = (30, 74, 170.7, 214.6, 280.5, 346.4, 403.6, 460.7, 517.9)
CABECALHO = ('Unidade', 'Nome Cliente', 'Status', 'Vencimento', 'Valor Base', 'Multa', 'Juros', 'Correção', 'Total')
X_VAL = (277.5, 343.4, 400.6, 457.7, 514.9)
NORMAIS, NEGOCIACAO = 'Cotas normais', 'Cotas em negociação e/ou em processo judicial'
NOME_A = 'PESSOA FICTICIA UM'
CPF_A = '111.444.777-35'


def brl(v):
    v = Decimal(v)
    inteiro, dec = f'{abs(v):.2f}'.split('.')
    return ('-' if v < 0 else '') + 'R$ ' + f'{int(inteiro):,}'.replace(',', '.') + ',' + dec


def cota(status, venc, valor='500.00', multa='10.00', juros='4.00', correcao='-0.20'):
    return dict(status=status, venc=venc, **{k: Decimal(v) for k, v in
                (('valor', valor), ('multa', multa), ('juros', juros), ('correcao', correcao))})


def _valores(c):
    tot = c['valor'] + c['multa'] + c['juros'] + c['correcao']
    return [(x, brl(v)) for x, v in zip(X_VAL, (c['valor'], c['multa'], c['juros'], c['correcao'], tot))]


def _soma(cotas):
    return {k: sum((c[k] for c in cotas), Decimal(0)) for k in ('valor', 'multa', 'juros', 'correcao')}


def relatorio(secoes, *, nome='Imigrantes', cnpj=CNPJ, mutar=None):
    """secoes: [(titulo, [(unidade, nome, [cotas])])]; nome longo pode vir como (linha1, linha2)."""
    linhas = []
    for titulo, unidades in secoes:
        linhas += [[(25, titulo)], list(zip(X_CAB, CABECALHO))]
        todas = []
        for numero, cliente, cotas in unidades:
            partes = cliente if isinstance(cliente, tuple) else (cliente,)
            for i, c in enumerate(cotas):
                # "11" -> "-11" (bloco vazio); "Bloco 1-102" já traz o bloco.
                inicio = [(27, numero if '-' in numero else f'-{numero}'), (71, partes[0])] if i == 0 else []
                linhas.append(inicio + [(167.7, c['status']), (211.6, c['venc'])] + _valores(c))
                if i == 0 and len(partes) > 1:
                    linhas.append([(71, partes[1])])
            linhas.append([(27, f"{numero.split('-')[-1]} Total")] + _valores(_soma(cotas)))
            todas += cotas
        linhas.append([(27, 'Total geral')] + _valores(_soma(todas)))
    conteudo = [(27, 709.5, 'Relatório de Devedores com Reajuste'), (27, 698.5, nome),
                (390.3, 697.5, f'Data da atualização: {BASE:%d/%m/%Y}'), (27, 685.5, 'Rua Ficticia, 1'),
                (390.3, 685.5, 'Parâmetros: Multa 2,00% + Juros 1,00% am'), (27, 673.5, 'Bairro, Cidade-SP'),
                (27, 661.5, f'CNPJ: {cnpj}'), (390.3, 661.5, 'Correção: IGPM')]
    y = 628
    for linha in linhas:
        conteudo += [(x, y, t) for x, t in linha]
        y -= 10.5
    if mutar:
        conteudo = mutar(conteudo)
    return pdf([conteudo])


def cenario():
    return relatorio([(NORMAIS, [('11', NOME_A, [cota('Normal', '08-08-2026'), cota('Normal', '08-09-2026')]),
                                 ('24', ('PESSOA FICTICIA', 'DOIS'), [cota('Normal', '08-10-2026')])]),
                      (NEGOCIACAO, [('11', NOME_A, [cota('Jurídico', '08-05-2026', correcao='1.10')]),
                                    ('33', 'PESSOA FICTICIA TRES', [cota('Em Acordo', '08-03-2026'),
                                                                    cota('Em Acordo', '14-08-2026')])])])


def planilha(linhas=None, cabecalho=None):
    w = Workbook()
    ws = w.active
    ws.append(cabecalho or ['Unidade', 'Nome / Razão social proprietário', 'email principal', 'email secundário',
                            'CPF / CNPJ'])
    for linha in linhas if linhas is not None else [
            (11.0, NOME_A, 'um@example.invalid', 'um2@example.invalid', CPF_A),
            (24.0, 'PESSOA FICTICIA DOIS', 'dois@example.invalid', None, '11.222.333/0001-81'),
            (33.0, 'OUTRO NOME FICTICIO', 'tres@example.invalid', None, '123'),
            (42.0, 'PESSOA SEM DIVIDA', None, None, '529.982.247-25')]:
        ws.append(list(linha))
    b = BytesIO()
    w.save(b)
    return b.getvalue()
