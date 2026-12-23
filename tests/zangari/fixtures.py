"""Relação Analítica de Pendentes (ZANGARI) inteiramente fictícia: George V Residence – Itaim."""
from datetime import date, timedelta
from decimal import Decimal

from conversor.readers.zangari_pdf import RODAPE, TITULO
from conversor.web.demo import pdf

EMITIDO = date(2026, 12, 8)
CPF = '11144477735'
CNPJ = '11222333000181'
CONDOMINIO = 'Condomínio: 0634 - CONDOMÍNIO EDIFÍCIO GEORGE V - ITAIM'
LEGENDA = ('Legenda: (A) - Acordo (AE) - Acordo Extrajudicial (AJ) - Acordo Judicial (J) - Jurídico '
           '(D) - Depósito identificado (B) - Boleto bancário (P) - Protesto')


def brl(v):
    inteiro, dec = f'{Decimal(v):.2f}'.split('.')
    return f'{int(inteiro):,}'.replace(',', '.') + ',' + dec


def recibo(numero='1000001', dias=60, itens=(('1', 'COTA ORD. AGOSTO', '100.00'),), marca=None):
    return dict(numero=numero, venc=EMITIDO - timedelta(days=dias), marca=marca,
                itens=[(c, h, Decimal(v)) for c, h, v in itens])


def unidade(numero='000036', recibos=None, nome='PESSOA FICTICIA DEVEDORA', ac=None, tipo='CPF', doc='111.444.777-35',
            locatario=None, contatos=('Celular: (11) 99999-0001 - pessoal', 'E-mail: devedor@example.invalid'),
            bloco='0'):
    cab = f'Bloco: {bloco} Unidade: {numero} {nome}' + (f' - A/C: {ac}' if ac else '') + f' {tipo}: {doc}'
    if locatario:
        cab += f' - Locatário(a): {locatario}'
    return dict(cab=cab, recibos=recibos if recibos is not None else [recibo()], contatos=list(contatos))


def _linhas_unidade(u, quebrar_recibo=False):
    """Linhas de uma unidade; quebrar_recibo devolve o ponto de quebra após o 1º componente."""
    linhas, quebra = [u['cab'], 'Endereço: Rua Ficticia 1 - Bairro Ficticio - São Paulo - SP - CEP: 01000-000'], None
    total_unidade = sum(i[2] for r in u['recibos'] for i in r['itens'])
    for ri, r in enumerate(u['recibos']):
        total = sum(i[2] for i in r['itens'])
        for ii, (conta, hist, valor) in enumerate(r['itens']):
            fim = ii == len(r['itens']) - 1
            totais = ('   ' + brl(total) + ('   ' + brl(total_unidade) if ri == len(u['recibos']) - 1 else '')) if fim else ''
            if ii == 0:
                marca = f"{r['marca']}   " if r['marca'] else ''
                linhas.append(f"{r['numero']}   {marca}{r['venc']:%d/%m/%Y}   2   {conta}   {hist}      {brl(valor)}{totais}")
            else:
                linhas.append(f"                         {conta}   {hist}      {brl(valor)}{totais}")
            if quebrar_recibo and ri == 0 and ii == 0 and not fim:
                quebra = len(linhas)
    linhas += ['Contatos do condômino'] + u['contatos']
    return linhas, quebra


def relatorio(unidades=None, *, total=None, quantidade=None, tipos=None, quebrar_recibo=False):
    """quebrar_recibo: o 1º recibo da 1ª unidade continua na página seguinte (mesmo número, cabeçalho repetido)."""
    unidades = unidades if unidades is not None else [unidade()]
    corpo, paginas = [], []
    for ui, u in enumerate(unidades):
        linhas, quebra = _linhas_unidade(u, quebrar_recibo and ui == 0)
        if quebra:
            r = u['recibos'][0]
            corpo += linhas[:quebra]
            paginas.append(corpo)
            marca = f"{r['marca']}   " if r['marca'] else ''
            resto = linhas[quebra:]
            primeiro = resto[0].strip().split('   ', 1)
            corpo = [u['cab'], f"{r['numero']}   {marca}{r['venc']:%d/%m/%Y}   2   {primeiro[0]}   {primeiro[1]}"] + resto[1:]
        else:
            corpo += linhas
    todos = [r for u in unidades for r in u['recibos']]
    geral = sum(i[2] for r in todos for i in r['itens'])
    corpo += [f'Quantidade de Unidades inadimplentes do Condomínio: {quantidade or len(unidades)}      Total:   '
              f'{brl(total if total is not None else geral)}',
              'Tipo do processo      Qtde de unidades      Valor total']
    if tipos is None:
        tipos = {}
        for sigla, nome in (('J', 'Jurídico'), ('AE', 'Acordo ExtraJudicial')):
            com = [(u, r) for u in unidades for r in u['recibos'] if r['marca'] == sigla]
            if com:
                tipos[nome] = (len({id(u) for u, _ in com}), sum(i[2] for _, r in com for i in r['itens']))
    corpo += [f'{nome}      {qtd}      {brl(valor)}' for nome, (qtd, valor) in tipos.items()]
    paginas.append(corpo)
    saida = []
    for n, linhas in enumerate(paginas, 1):
        topo = [TITULO, f'Período de: 01/01/1901 até {EMITIDO:%d/%m/%Y} Posição em: {EMITIDO:%d/%m/%Y}',
                'Recibo      Vencimento      Emissão      Conta      Histórico      Valor      Total recibo      Total',
                CONDOMINIO]
        fim = [LEGENDA, f'- {RODAPE}      Emitido em {EMITIDO:%d/%m/%Y} 10:00:00 - Página {n} de {len(paginas)}']
        todas = topo + linhas + fim
        saida.append([(20, 820 - 10 * i, t) for i, t in enumerate(todas)])
    return pdf(saida)
