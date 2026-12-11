"""Relatórios BRCondomínio inteiramente fictícios (Residencial Parque dos Rios I)."""
from datetime import date, timedelta
from decimal import Decimal

from conversor.readers.brcondominio_pdf import CABECALHO, RODAPE
from conversor.web.demo import pdf

NOME_COND = 'CONDOMINIO RESIDENCIAL PARQUE DOS RIOS 1'
GERADO = date(2026, 12, 9)
CPF = '11144477735'
OUTRO_CPF = '52998224725'
X_CAB = (18, 108, 224, 278, 342, 425, 459, 564, 609, 686, 761, 827)


def brl(v):
    inteiro, dec = f'{Decimal(v):.2f}'.split('.')
    return f'{int(inteiro):,}'.replace(',', '.') + ',' + dec


def titulo(numero='10000001', unidade='T1302', descricao=('Rateio Extra',), dias=90, valor='100.00', multa='2.00',
           juros='3.00', devido=None, pagamento='', pago='0', devido_pagamento='0'):
    venc = GERADO - timedelta(days=dias)
    valor, multa, juros, pago, devido_pagamento = map(Decimal, (valor, multa, juros, pago, devido_pagamento))
    base = devido_pagamento - pago if pago else valor
    return dict(numero=numero, unidade=unidade, descricao=list(descricao), venc=venc, dias=dias, valor=valor,
                multa=multa, juros=juros, devido=Decimal(devido) if devido else base + multa + juros, pagamento=pagamento,
                pago=pago, devido_pagamento=devido_pagamento)


def _moldura(registros, n, total, subtitulo):
    topo = [(161, 800, NOME_COND), (18, 770, subtitulo)]
    return topo + registros + [(18, 16, RODAPE), (694, 16, f'{GERADO:%d/%m/%Y} 10:00, Página {n} de'), (842, 16, str(total))]


def debitos(paginas=None, *, total_unidade=None, total_geral=None):
    """paginas: lista de listas de títulos; o total da unidade é emitido ao trocar de unidade e no fim."""
    paginas = paginas if paginas is not None else [[titulo()]]
    saida, todos, grupo = [], [], []

    def totais(y, rotulo, itens, forcado):
        qtd = len(itens)
        valor, multa, juros, devido, pago, dev_pg = (sum((i[k] for i in itens), Decimal(0)) for k in (
            'valor', 'multa', 'juros', 'devido', 'pago', 'devido_pagamento'))
        if forcado:
            valor = Decimal(forcado)
        return [(18, y, rotulo), (192, y, 'Qtd.:'), (226, y, str(qtd)), (399, y, brl(valor)), (540, y, brl(dev_pg)),
                (679, y, brl(multa)), (813, y, brl(devido)), (477, y - 18, brl(pago)), (737, y - 18, brl(juros))]

    for pi, itens in enumerate(paginas, 1):
        regs, y = [(x, 740, nome) for x, (nome, _) in zip(X_CAB, CABECALHO)], 720
        for t in itens:
            if grupo and grupo[-1]['unidade'] != t['unidade']:
                regs += totais(y, 'Totais da Unidade:', grupo, total_unidade); y -= 40; grupo = []
            regs += [(17, y, t['unidade']), (108, y, t['descricao'][0]), (227, y, t['numero']),
                     (340, y, f"{t['venc']:%d/%m/%Y}"), (418, y + 0.8, brl(t['valor'])), (576, y, '3'),
                     (614, y + 1, str(t['dias'])), (689, y + 0.8, brl(t['multa'])), (757, y + 0.8, brl(t['juros'])),
                     (833, y + 0.8, brl(t['devido']))]
            if t['pagamento']:
                regs.append((278, y, t['pagamento']))
            if t['pago']:
                regs += [(467, y, brl(t['pago'])), (529, y, brl(t['devido_pagamento']))]
            for extra in t['descricao'][1:]:
                y -= 12; regs.append((108, y, extra))
            y -= 14; grupo.append(t); todos.append(t)
        if pi == len(paginas):
            regs += totais(y, 'Totais da Unidade:', grupo, total_unidade); y -= 40
            regs += totais(y, 'Totais:', todos, total_geral)
        saida.append(regs)
    return pdf([_moldura(r, n, len(saida), 'Lista de Débitos') for n, r in enumerate(saida, 1)])


def pessoa(nome='PESSOA FICTICIA PROPRIETARIA', tipo='Proprietário', documento='111.444.777-35', contato='92999990001',
           celular='', email='titular@example.invalid'):
    return [f'Pessoa: {nome} F Tp.Pessoa: {tipo}', f'Dt.Aniv./Fundação: Dt.Aquisição: Contato:{contato} RG:',
            f'Telefone: Comercial: Celular: {celular} Whats:', f'CPF/CNPJ: {documento} End. Abaixo Email: {email}']


def unidades(blocos=None):
    blocos = blocos if blocos is not None else [('T1302', [pessoa()])]
    linhas = ['Critérios: Pessoas Ativas']
    for u, pessoas in blocos:
        linhas += [f'Unidade: {u} Local: Agregada à Unidade:',
                   'Tipo de Endereço: End. do Condomínio + [Nome da Unidade] Telefone: Whats:']
        for p in pessoas:
            linhas += p
    regs = [(18, 740 - 12 * i, l) for i, l in enumerate(linhas)]
    return pdf([_moldura(regs, 1, 1, 'Lista de Unidades Expandidas')])
