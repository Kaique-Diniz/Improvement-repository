"""Carta OTAC do London Park (Condomínio21) inteiramente fictícia: relatório principal + seção ACORDOS."""
from datetime import date
from decimal import Decimal

from conversor.readers.condominio21_pdf import CABECALHO, CABECALHO_ACORDOS
from conversor.web.demo import pdf
from .fixtures import ADM, RODAPE, SACADO, X_CAB, _valores, brl, cadastro as cadastro_base, componente

NOME_LP = 'CONDOMINIO LONDON PARK'
BASE_LP = date(2026, 10, 28)
X_AC = (135, 266, 313, 360, 402, 453, 521)


def parcela(natureza='Taxa de Condomínio', acordo='7', parcela='03/05', mes='11/2026', venc='10/11/2026',
            cobranca='2', valor='50.00'):
    return dict(natureza=natureza, acordo=acordo, parcela=parcela, mes=mes, venc=venc, cobranca=cobranca,
                valor=Decimal(valor))


def financeiro(unidades, acordos=(), *, por_pagina=60, mutar=None, quantidade=None):
    """unidades: [(cabecalho, [(sacado, [componente])])]; acordos: [(cabecalho, sacado, [parcela])]."""
    linhas, geral, naturezas, n = [], {k: Decimal(0) for k in ('valor', 'juros', 'multa', 'correcao', 'projetado')}, {}, 0
    for cabecalho, sacados in unidades:
        linhas.append(('p', [(45, cabecalho)]))
        total_u = dict.fromkeys(geral, Decimal(0))
        for nome, comps in sacados:
            linhas.append(('p', [(48, nome)]))
            for c in comps:
                n += 1
                linhas.append(('p', [(48, c['natureza']), (240, c['mes']), (280, c['venc'])]
                               + [(x, v) for x, _, v in _valores(None, c)]))
                for k in geral:
                    total_u[k] += c[k]; geral[k] += c[k]
                t = naturezas.setdefault(c['natureza'], [Decimal(0), Decimal(0)])
                t[0] += c['valor']; t[1] += c['projetado']
        linhas.append(('p', [(150, f"Total '{cabecalho}':")] + [(x, v) for x, _, v in _valores(None, total_u)]))
    linhas.append(('p', [(150, 'Total:')] + [(x, v) for x, _, v in _valores(None, geral)]))
    linhas.append(('p', [(129, 'Natureza'), (289, 'Total Lançado'), (371, 'Total Projetado')]))
    for nome, (valor, proj) in naturezas.items():
        linhas.append(('p', [(45, nome), (340, brl(valor)), (530, brl(proj))]))
    linhas.append(('p', [(340, brl(geral['valor'])), (530, brl(geral['projetado']))]))
    if acordos:
        linhas.append(('p', [(286, 'ACORDOS')]))
        linhas.append(('p', list(zip(X_AC, CABECALHO_ACORDOS))))
        total_ac = Decimal(0)
        for cabecalho, sacado, parcelas in acordos:
            linhas.append(('a', [(45, cabecalho)]))
            linhas.append(('a', [(48, sacado)]))
            for p in parcelas:
                linhas.append(('a', [(48, p['natureza']), (274, p['acordo']), (316, p['parcela']), (360, p['mes']),
                                     (403, p['venc']), (467, p['cobranca']), (545, brl(p['valor']))]))
            soma = sum((p['valor'] for p in parcelas), Decimal(0)); total_ac += soma
            linhas.append(('a', [(452, f"Total '{cabecalho}':"), (545, brl(soma))]))
        linhas.append(('a', [(475, 'Total:'), (545, brl(total_ac))]))
    linhas.append(('f', [(48, 'Total de Unidades Inadimplentes'), (292, str(len(unidades)))]))
    linhas.append(('f', [(47, 'Quantidade de contas inadimplentes:'), (239, str(n if quantidade is None else quantidade))]))
    linhas.append(('f', [(46, '*')]))
    blocos = [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]
    paginas = []
    for pi, bloco in enumerate(blocos, 1):
        conteudo = [(40, 805, ADM), (40, 790, 'UNIDADES INADIMPLENTES'), (40, 775, NOME_LP),
                    (500, 790, BASE_LP.strftime('%d/%m/%Y')), (520, 778, f'Pág: {pi}/{len(blocos)}'),
                    (40, 740, 'Data Base: ' + BASE_LP.strftime('%d/%m/%Y')), (40, 2.9, RODAPE)]
        # Página que começa na seção de acordos repete o cabeçalho dela; as demais, o do relatório principal.
        conteudo += [(x, 688, t) for x, t in (zip(X_AC, CABECALHO_ACORDOS) if bloco[0][0] == 'a' else zip(X_CAB, CABECALHO))]
        y = 670
        for _, linha in bloco:
            conteudo += [(x, y, t) for x, t in linha]
            y -= 10
        if mutar:
            conteudo = mutar(pi, conteudo)
        paginas.append(conteudo)
    return pdf(paginas)


def cadastro(registros=None, **kw):
    return cadastro_base(registros, condominio=NOME_LP, **kw)


__all__ = ['NOME_LP', 'BASE_LP', 'SACADO', 'componente', 'parcela', 'financeiro', 'cadastro']
