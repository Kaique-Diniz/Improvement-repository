"""CRM Sila do Horizons (CONDOFY) paginado no sistema: uma impressão por página do CRM, inteiramente fictícia."""
from conversor.web.demo import pdf

CODIGO = 'HORIZONS'
URL = 'https://sila.condofy.com.br/people'
CPF_H = '111.444.777-35'


def pessoa(nome, numero, documento=CPF_H, tipo='Usuário', ocultos=0, email='pessoa@example.invalid'):
    return dict(nome=nome, numero=numero, documento=documento, tipo=tipo, ocultos=ocultos, email=email)


def _registro(p, y0, k):
    itens = [(k * 77.5, y0, p['nome']), (k * 77.5, y0 - 8.8, p['documento']), (k * 215.2, y0 + 2.2, p['email']),
             (k * 215.2, y0 - 8.8, '(11) 91234-5678'), (k * 337.9, y0 - 3.8, p['tipo']),
             (k * 395.0, y0 - 3.3, CODIGO), (k * 431.0, y0 - 3.3, p['numero']), (k * 455.0, y0 - 3.3, 'U'),
             (526.0, y0 - 4.4, str(1 + p['ocultos']))]
    if p['ocultos']:
        itens += [(k * 465.0, y0 - 3.3, '+'), (k * 470.0, y0 - 3.3, str(p['ocultos'])), (k * 476.0, y0 - 3.3, 'vincula'),
                  (k * 495.0, y0 - 3.3, 'ções')]
    return itens


def sila_parte(pessoas, *, inicio, total, pagina, paginas, escala=1.0, por_pagina_pdf=20, nome_cond='Horizons Alto da Lapa'):
    """Uma impressão da página `pagina` de `paginas` do CRM, com as pessoas `inicio`..`inicio+len-1` de `total`."""
    k = escala
    blocos = [pessoas[i:i + por_pagina_pdf] for i in range(0, len(pessoas), por_pagina_pdf)]
    folhas = []
    for pi, bloco in enumerate(blocos, 1):
        conteudo = [(24.0, 819.4, '15/10/2026, 10:0' + str(pagina)), (309.8, 819.4, 'CRM Sila | Condofy'),
                    (24.0, 16.2, URL), (560.1, 16.2, str(pi)), (564.5, 16.2, '/'), (566.7, 16.2, str(len(blocos)))]
        colunas_y = 554.6 if pi == 1 else 799.1
        conteudo += [(k * x, colunas_y, t) for x, t in ((51.1, 'PESSOA'), (205.2, 'CONTATO'), (331.9, 'TIPO'),
                                                        (380.0, 'VÍNCULOS'), (508.7, 'UNIDADES'))]
        if pi == 1:
            conteudo += [(68.7, 794.7, 'Dashboard'), (126.0, 794.7, 'Pessoas'), (41.7, 755.1, 'Pessoas'),
                         (363.8, 750.7, 'Importação'), (437.1, 750.7, str(total)), (446.8, 750.7, 'pessoa(s)'),
                         (514.5, 750.7, '2'), (519.1, 750.7, 'filtro(s)'),
                         (41.7, 741.8, 'Proprietários e usuários vinculados aos condomínios'),
                         (78.1, 696.7, 'Nome, documento ou email...'), (64.8, 666.4, f'{nome_cond} ({CODIGO})'),
                         (311.9, 666.4, 'Todos os tipos'), (62.6, 635.6, 'Ativo'), (55.5, 600.9, 'Filtros ativos:'),
                         (107.1, 600.9, CODIGO), (166.8, 600.9, 'Ativo'), (209.3, 600.9, 'Limpar todos')]
        y0 = 528.2 if pi == 1 else 772.7
        for p in bloco:
            conteudo += _registro(p, y0, k)
            y0 -= 34.7
        if pi == len(blocos):
            fim = y0 + 5
            conteudo += [(x, fim, t) for x, t in (
                (51.1, 'Exibindo'), (84.1, str(inicio)), (98.4, 'a'), (104.1, str(inicio + len(pessoas) - 1)),
                (120.2, 'de'), (131.4, str(total)), (146.4, 'registros'), (341.2, 'Linhas por página:'),
                (418.6, '100'), (458.8, 'Página'), (484.9, str(pagina)), (489.2, 'de'), (500.4, str(paginas)))]
        folhas.append(conteudo)
    return pdf(folhas)
