"""Osório Franco (CONDOFY): relatório em várias páginas e tela "Pessoas" do CRM Sila, inteiramente fictícios."""
from datetime import date

from conversor.web.demo import pdf
from .fixtures import CABECALHO, NEGOCIACAO, NORMAIS, X_CAB, _soma, _valores, cota

BASE_OF = date(2026, 10, 15)
CNPJ_OF = '18472129000168'
NOME_OF = 'PESSOA FICTICIA CASA'
CPF_OF = '111.444.777-35'
URL = 'https://sila.condofy.com.br/people'

__all__ = ['BASE_OF', 'NOME_OF', 'CPF_OF', 'cota', 'relatorio_paginado', 'pessoa', 'sila', 'NORMAIS', 'NEGOCIACAO']


def relatorio_paginado(secoes, *, por_pagina=12, mutar=None):
    """Como o relatório do Osório Franco: topo só na 1ª página e "Casa NN" / "Total" em duas linhas."""
    linhas = []
    for titulo, unidades in secoes:
        linhas += [[(25, titulo)], list(zip(X_CAB, CABECALHO))]
        todas = []
        for numero, cliente, cotas in unidades:
            partes = cliente if isinstance(cliente, tuple) else (cliente,)
            for i, c in enumerate(cotas):
                inicio = [(27, f'-{numero}'), (71, partes[0])] if i == 0 else []
                linhas.append(inicio + [(167.7, c['status']), (211.6, c['venc'])] + _valores(c))
                if i == 0 and len(partes) > 1:
                    linhas.append([(71, partes[1])])
            linhas.append([(27, numero)] + _valores(_soma(cotas)))
            linhas.append([(27, 'Total')])
            todas += cotas
        linhas.append([(27, 'Total geral')] + _valores(_soma(todas)))
    paginas = []
    for k in range(0, len(linhas), por_pagina):
        conteudo, y = [], 790.0
        if k == 0:
            conteudo = [(27, 709.5, 'Relatório de Devedores com Reajuste'), (27, 698.5, 'Osório Franco'),
                        (390.3, 697.5, f'Data da atualização: {BASE_OF:%d/%m/%Y}'), (27, 685.5, 'Rua Ficticia, 1'),
                        (390.3, 685.5, 'Parâmetros: Multa 2,00% + Juros 1,00% am'), (27, 673.5, 'Bairro, Cidade-SP'),
                        (27, 661.5, f'CNPJ: {CNPJ_OF}'), (390.3, 661.5, 'Correção: IGPM')]
            y = 628.0
        for linha in linhas[k:k + por_pagina]:
            conteudo += [(x, y, t) for x, t in linha]
            y -= 10.5
        paginas.append(mutar(len(paginas) + 1, conteudo) if mutar else conteudo)
    return pdf(paginas)


def pessoa(nome, unidade, documento=CPF_OF, email='pessoa@example.invalid', telefone='(11) 91234-5678',
           tipo='Usuário', nome_truncado=False, email_truncado=False):
    return dict(nome=nome, unidade=unidade, documento=documento, email=email, telefone=telefone, tipo=tipo,
                nome_truncado=nome_truncado, email_truncado=email_truncado)


def _registro(p, y0):
    numero = p['unidade'].split()[1]
    itens = [(215.2, y0 + 2.2, p['email']), (413.9, y0 + 1.1, 'OFRANCO'), (449.2, y0 + 1.1, 'Casa'),
             (77.5, y0, p['nome']), (481.1, y0 - 3.3, 'U'), (525.5, y0 - 4.4, '1'), (413.9, y0 - 7.7, numero),
             (77.5, y0 - 8.8, p['documento']), (215.2, y0 - 8.8, p['telefone'])]
    if p['tipo'] == 'Proprietário e Usuário':
        itens += [(337.9, y0 + 1.1, 'Proprietário'), (337.9, y0 - 7.7, 'e Usuário')]
    else:
        itens.append((337.9, y0 - 3.8, p['tipo']))
    if p['nome_truncado']:
        itens.append((180.0, y0, '…'))
    if p['email_truncado']:
        itens.append((308.0, y0 + 2.2, '…'))
    return itens


def sila(pessoas, *, por_pagina=20, contagem=None, paginas_crm=(1, 1)):
    n = len(pessoas) if contagem is None else contagem
    blocos = [pessoas[i:i + por_pagina] for i in range(0, len(pessoas), por_pagina)]
    paginas = []
    for pi, bloco in enumerate(blocos, 1):
        conteudo = [(24.0, 819.4, '15/10/2026, 10:00'), (309.8, 819.4, 'CRM Sila | Condofy'), (24.0, 16.2, URL),
                    (560.1, 16.2, str(pi)), (564.5, 16.2, '/'), (566.7, 16.2, str(len(blocos)))]
        colunas_y = 554.6 if pi == 1 else 799.1
        conteudo += [(x, colunas_y, t) for x, t in ((51.1, 'PESSOA'), (205.2, 'CONTATO'), (331.9, 'TIPO'),
                                                    (399.9, 'VÍNCULOS'), (508.7, 'UNIDADES'))]
        if pi == 1:
            conteudo += [(68.7, 794.7, 'Dashboard'), (126.0, 794.7, 'Pessoas'), (41.7, 755.1, 'Pessoas'),
                         (363.8, 750.7, 'Importação'), (437.1, 750.7, str(n)), (446.8, 750.7, 'pessoa(s)'),
                         (514.5, 750.7, '2'), (519.1, 750.7, 'filtro(s)'),
                         (41.7, 741.8, 'Proprietários e usuários vinculados aos condomínios'),
                         (78.1, 696.7, 'Nome, documento ou email...'), (64.8, 666.4, 'Osório Franco (OFRANCO)'),
                         (311.9, 666.4, 'Todos os tipos'), (62.6, 635.6, 'Ativo'), (55.5, 600.9, 'Filtros ativos:'),
                         (107.1, 600.9, 'OFRANCO'), (166.8, 600.9, 'Ativo'), (209.3, 600.9, 'Limpar todos')]
        y0 = 528.2 if pi == 1 else 772.7
        for p in bloco:
            conteudo += _registro(p, y0)
            y0 -= 34.7
        if pi == len(blocos):
            fim = y0 + 5
            conteudo += [(x, fim, t) for x, t in ((51.1, 'Exibindo'), (84.1, '1'), (88.4, 'a'), (94.1, str(n)),
                (105.2, 'de'), (116.4, str(n)), (127.4, 'registros'), (341.2, 'Linhas por página:'), (418.6, '100'),
                (458.8, 'Página'), (484.9, str(paginas_crm[0])), (489.2, 'de'), (500.4, str(paginas_crm[1])))]
        paginas.append(conteudo)
    return pdf(paginas)
