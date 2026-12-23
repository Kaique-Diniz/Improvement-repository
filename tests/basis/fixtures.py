"""Cálculo de Débitos Atualizados (Basis) inteiramente fictício: uma unidade por arquivo."""
from datetime import date
from decimal import Decimal

from conversor.web.demo import pdf

TITULO = 'CONDOMÍNIO CONJ. RESID. BUENA VISTA'
NOME = 'CONDOMÍNIO CONJ. RESIDENCIAL BUENA VISTA'
EMISSAO = date(2026, 9, 21)
RESPONSAVEL = 'PESSOA FICTICIA TITULAR'
CABECALHO = ((44, 'Recibo'), (75, 'Vencimento'), (140, 'Principal'), (211, 'Multa'), (273, 'C.M.'), (330, 'Juros'),
             (374, 'Sub-Total'), (430, 'Honorários'), (516, 'Total'), (542, 'Meses'))
X_VAL = (147, 211, 266, 325, 378, 453, 503)


def brl(v):
    inteiro, dec = f'{Decimal(v):.2f}'.split('.')
    return f'{int(inteiro):,}'.replace(',', '.') + ',' + dec


def recibo(numero='123456-1-M', venc='07/08/2026', principal='500.00', multa='10.00', correcao='5.00', juros='7.50',
           honorarios='0.00', meses='1'):
    p, m, c, j, h = map(Decimal, (principal, multa, correcao, juros, honorarios))
    return dict(numero=numero, venc=venc, valores=(p, m, c, j, p + m + c + j, h, p + m + c + j + h), meses=meses)


def calculo(recibos=None, *, bloco='SERRA NEGRA', unidade='033', nome=RESPONSAVEL, titulo=TITULO, por_pagina=60,
            contagem=None, total=None, mutar=None):
    recibos = recibos if recibos is not None else [recibo()]
    linhas = []
    for r in recibos:
        linhas.append([(26, 0, r['numero']), (77, -0.8, r['venc'])] + [(x, 0, brl(v)) for x, v in zip(X_VAL, r['valores'])]
                      + [(556, 0, r['meses'])])
    soma = [sum((r['valores'][k] for r in recibos), Decimal(0)) for k in range(7)]
    linhas.append([(38, 0, str(len(recibos) if contagem is None else contagem)), (55, 0, 'Tt.'), (65, 0, 'Unidade')]
                  + [(x, 0, brl(v)) for x, v in zip((136, 206, 259, 318, 375, 453, 498), total or soma)]
                  + [(21, -0.2, '('), (50, -0.2, ')')])
    blocos = [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]
    paginas = []
    for pi, bloco_linhas in enumerate(blocos, 1):
        conteudo = [(245, 817.4, titulo), (536, 805.2, f'Pagina: {pi}'), (126, 796.7, '10:59'),
                    (297, 796.7, 'Cálculo de Débitos Atualizados'), (126, 787.6, EMISSAO.strftime('%d/%m/%Y')),
                    (284, 787.6, 'Período de 01/01/2004 até ' + EMISSAO.strftime('%d/%m/%Y')),
                    (107, 42.3, 'ENDERECO FICTICIO, 1 - BAIRRO - CIDADE - SP'), (243, 33.0, 'rodape_sintetico')]
        conteudo += [(x, 777.1, t) for x, t in CABECALHO]
        y = 757.3
        if pi == 1:
            conteudo += [(21, 765.2, NOME), (21, 754.8, bloco), (22, 742.0, unidade), (37, 742.0, nome)]
            y = 732.3
        for linha in bloco_linhas:
            conteudo += [(x, y + dy, t) for x, dy, t in linha]
            y -= 10
        if mutar:
            conteudo = mutar(pi, conteudo)
        paginas.append(conteudo)
    return pdf(paginas)
