"""Relatório "INADIMPLENTES" e "Lista de unidades e pessoas" (Meta Contabilidade), inteiramente fictícios.

As coordenadas seguem o conteúdo das páginas giradas: x é a linha impressa e y, a coluna.
"""
from decimal import Decimal

from conversor.web.demo import pdf
from conversor.web.service import PERFIS

PERFIL = 'alto_do_morumbi'
NOME = 'CONDOMINIO EDIFÍCIO ALTO DO MORUMBI'


def cnpj_impresso(digitos=None):
    d = digitos or PERFIS[PERFIL]['cnpj_impresso']
    return f'{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}'


def brl(v):
    inteiro, dec = f'{Decimal(v):.2f}'.split('.')
    return f'{int(inteiro):,}'.replace(',', '.') + ',' + dec


CAB = ((22, 'Bloco'), (88, 'Und.'), (143, 'Devedor'), (277, 'Doc.'), (348, 'Boleto'), (441, 'Situação'),
       (507, 'Comp.'), (556, 'Vencimento'), (642, 'Valor'), (694, 'Juro'), (739, 'Multa'), (801, 'Total'))
NOTA = ('*Os valores de encargos financeiros e suas metodologias de cálculo podem sofrer alteração durante o '
        'processo de renegociação de dívida.')


def cota(doc, comp, venc, valor, juro='10.00', multa='2.00', situacao='Em aberto', boleto=None):
    return dict(doc=doc, comp=comp, venc=venc, valor=Decimal(valor), juro=Decimal(juro), multa=Decimal(multa),
                situacao=situacao, boleto=boleto)


def _vals(valor, juro, multa):
    return [(631, brl(valor)), (691, brl(juro)), (740, brl(multa)), (789, brl(valor + juro + multa))]


def relatorio(paginas, *, nome=NOME, cnpj=None, posicao='26/10/2026', final=None, mutar=None):
    """paginas: [[(bloco, unidade, devedor, [cotas], partes_do_nome?)...]] (cada página com as suas unidades).

    devedor pode ser (linha1, linha2) para nome longo (continuação 9 pontos abaixo) ou
    (linha1, None, resto_na_pagina_seguinte) para nome partido na quebra de página (última cota da página).
    Unidade com bloco None continua a unidade anterior (cotas na página seguinte, sem bloco/unidade).
    """
    todas, unidades, conteudos = [], 0, []
    total_paginas = len(paginas)
    pendente = None
    for pi, unidades_pagina in enumerate(paginas, 1):
        c = [(72.4, 75, 'INADIMPLENTES'), (72.4, 653, nome), (81.5, 75, f'Situação de inadimplência até {posicao}'),
             (81.5, 759, cnpj_impresso(cnpj))]
        x = 107.4
        if pi == 1:
            c.append((x, 20, NOTA))
            x = 117.4
        c += [(x, y, t) for y, t in CAB]
        x += 18
        if pendente:
            c.append((x - 9, 143, pendente))
            pendente = None
        for bloco, numero, devedor, cotas, *fechar in unidades_pagina:
            partes = devedor if isinstance(devedor, tuple) else (devedor,)
            for i, k in enumerate(cotas):
                linha = [(x, 143, partes[0]), (x, 439, k['situacao']), (x, 505, k['comp']), (x, 554, k['venc'])]
                if i == 0 and bloco is not None:
                    linha += [(x, 22, bloco), (x, 86, numero)]
                if k['boleto']:
                    linha.append((x, 346, k['boleto']))
                c += linha + [(x, y, t) for y, t in _vals(k['valor'], k['juro'], k['multa'])]
                c.append((x + 3.9, 277, k['doc']))
                if len(partes) == 2:
                    c.append((x + 9, 143, partes[1]))
                    x += 9
                elif len(partes) == 3 and i == len(cotas) - 1:
                    pendente = partes[2]
                x += 16
            todas += cotas
            if bloco is not None:
                unidades += 1
            if (fechar[0] if fechar else len(cotas) > 1):
                soma = lambda k: sum((q[k] for q in cotas_unidade), Decimal(0))  # noqa: E731
                cotas_unidade = fechar[1] if len(fechar) > 1 else cotas
                c += [(x, y, t) for y, t in _vals(soma('valor'), soma('juro'), soma('multa'))]
                x += 16
        if pi == total_paginas:
            v = lambda k: sum((q[k] for q in todas), Decimal(0))  # noqa: E731
            n, vals = final or (unidades, _vals(v('valor'), v('juro'), v('multa')))
            c += [(x + 4, 22, f'{n} und. (1%)')] + [(x + 4, y - 9, t) for y, t in vals]
        c += [(573.6, 698.5, '26/10/2026 14:11:35'), (573.6, 781, str(pi)), (573.6, 784, f'/{total_paginas}')]
        conteudos.append(mutar(pi, c) if mutar else c)
    return pdf(conteudos)


CAB_CAD = ((52, 'Bloco'), (97, 'Unidade'), (137, 'Fração ideal'), (197, 'Nome'), (389, 'Função'), (464, 'Cpf/Cnpj'),
           (549, 'Email'), (734, 'Telefone'))


def pessoa(bloco, unidade, nome, funcao='Proprietário', doc='', emails=(), telefones=()):
    return dict(bloco=bloco, unidade=unidade, nome=nome, funcao=funcao, doc=doc, emails=list(emails),
                telefones=list(telefones))


def cadastro(paginas, *, nome=NOME, cnpj=None, resumos=None, continuar=None):
    """paginas: [[pessoa | ('resumo', bloco)]]; resumo impresso conta nomes distintos por função (ou ``resumos``).

    continuar: {página: [contatos]} contatos da última pessoa da página anterior no alto da página (bloco repetido).
    """
    conteudos, total = [], len(paginas)
    todas = [p for pagina in paginas for p in pagina if isinstance(p, dict)]
    for pi, itens in enumerate(paginas, 1):
        c = [(37.4, 105, 'LISTA DE UNIDADES E PESSOAS DO CONDOMÍNIO'), (37.4, 653, nome), (46.5, 759, cnpj_impresso(cnpj))]
        c += [(73.4, y, t) for y, t in CAB_CAD]
        x = 93.4
        if continuar and pi in continuar:
            anterior = [p for p in todas if p in paginas[pi - 2]][-1]
            for i, t in enumerate(continuar[pi]):
                c += ([(x, 52, anterior['bloco'])] if i == 0 else []) + [(x + 0.1, 734, t)]
                x += 11.7
        for item in itens:
            if isinstance(item, tuple):
                bloco = item[1]
                do_bloco = [p for p in todas if p['bloco'] == bloco]
                contagem = (resumos or {}).get(bloco) or {f: len({p['nome'] for p in do_bloco if p['funcao'] == f})
                                                         for f in ('Proprietário', 'Inquilino', 'Dependente', 'Imobiliária')}
                c += [(x, 548, 'Número de pessoas únicas no bloco')]
                x += 10
                c += [(x, 452, 'Função'), (x, 604, 'Genero'), (x, 704, 'Pessoas na função')]
                for f, q in contagem.items():
                    if q:
                        x += 10
                        c += [(x, 452, f), (x, 602, 'Não informado'), (x, 702, str(q))]
                x += 10
                c += [(x, 602, 'Total'), (x, 702, str(sum(contagem.values())))]
                x += 21
                if item is not itens[-1]:
                    c += [(x, y, t) for y, t in CAB_CAD]
                    x += 20
                continue
            p = item
            c += [(x, 52, p['bloco']), (x, 95, p['unidade']), (x, 145, '0,00284091'), (x, 195, p['nome']),
                  (x, 387, p['funcao'])] + ([(x, 462, p['doc'])] if p['doc'] else [])
            altura = max(len(p['emails']), len(p['telefones']), 1)
            c += [(x - 1 + 10 * i, 547, e) for i, e in enumerate(p['emails'])]
            c += [(x + 1 + 12 * i, 734, t) for i, t in enumerate(p['telefones'])]
            x += 12 * altura
        c += [(573.6, 50, 'ADMINISTRADORA FICTICIA'), (573.6, 698.5, '02/10/2026 16:10:46'), (573.6, 781, str(pi)),
              (573.6, 784, f'/{total}')]
        conteudos.append(c)
    return pdf(conteudos)
