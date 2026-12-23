"""Carta da LOGO (Residencial Solar dos Mares, Condomínio21) e cadastro por unidade, inteiramente fictícios."""
from datetime import date
from decimal import Decimal

from conversor.readers.condominio21_pdf import CABECALHO
from conversor.web.demo import pdf
from .fixtures import RODAPE, brl, componente

ADM_LOGO = 'Logo Gestão Condominial'
NOME_SM = 'Residencial Solar dos Mares'
BASE_SM = date(2026, 10, 15)
X_CAB_LOGO = (107, 223, 260, 322, 371, 416, 453, 503)
X_VAL = (338, 387, 431, 475, 526)
SACADO_SM = 'PESSOA FICTICIA PROPRIETARIA'
CPF_PROP = '111.444.777-35'
CPF_LOC = '529.982.247-25'


def _v(c):
    return [(x, brl(c[k])) for x, k in zip(X_VAL, ('valor', 'juros', 'multa', 'correcao', 'projetado'))]


def financeiro(unidades, *, por_pagina=60, mutar=None):
    """unidades: [(cabecalho, [(sacado, [componente])])]."""
    linhas, geral, naturezas = [], {k: Decimal(0) for k in ('valor', 'juros', 'multa', 'correcao', 'projetado')}, {}
    for cabecalho, sacados in unidades:
        linhas.append([(27, cabecalho)])
        total_u = dict.fromkeys(geral, Decimal(0))
        for nome, comps in sacados:
            linhas.append([(30, nome)])
            for c in comps:
                linhas.append([(30, c['natureza']), (224, c['mes']), (262, c['venc'])] + _v(c))
                for k in geral:
                    total_u[k] += c[k]; geral[k] += c[k]
                t = naturezas.setdefault(c['natureza'], [Decimal(0), Decimal(0)])
                t[0] += c['valor']; t[1] += c['projetado']
        linhas.append([(254, f"Total '{cabecalho}':")] + _v(total_u))
    linhas.append([(283, 'Total:')] + _v(geral))
    linhas.append([(110, 'Natureza'), (270, 'Total Lançado'), (352, 'Total Projetado')])
    for nome, (valor, proj) in naturezas.items():
        linhas.append([(27, nome), (312, brl(valor)), (396, brl(proj))])
    linhas.append([(312, brl(geral['valor'])), (396, brl(geral['projetado']))])
    linhas.append([(30, 'Total de Unidades Inadimplentes'), (273, str(len(unidades)))])
    blocos = [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]
    paginas = []
    for pi, bloco in enumerate(blocos, 1):
        conteudo = [(24, 803, ADM_LOGO), (24, 785.8, 'UNIDADES INADIMPLENTES'), (24, 770.8, NOME_SM),
                    (408, 786.4, BASE_SM.strftime('%d/%m/%Y')), (509, 787.3, f'Pág: {pi}/{len(blocos)}'),
                    (24.8, 758.1, f'Inadimplência até {BASE_SM:%d/%m/%Y} para contas emitidas e sub judice²'),
                    (24, 18.8, RODAPE)]
        conteudo += [(x, 687, t) for x, t in zip(X_CAB_LOGO, CABECALHO)]
        y = 670
        for linha in bloco:
            conteudo += [(x, y, t) for x, t in linha]
            y -= 10
        if mutar:
            conteudo = mutar(pi, conteudo)
        paginas.append(conteudo)
    return pdf(paginas)


def pessoa(papel, nome, documento, telefone='(71)99999-0001', email='pessoa@example.invalid'):
    return dict(papel=papel, nome=nome, documento=documento, telefone=telefone, email=email)


def unidade_cadastro(codigo, proprietario=None, locatario=None):
    return codigo, [locatario or pessoa('Locatário:', 'PESSOA FICTICIA LOCATARIA', CPF_LOC, email='loc@example.invalid'),
                    proprietario or pessoa('Proprietário:', SACADO_SM, CPF_PROP)]


def _linhas_pessoa(p):
    x = 86.8 if p['papel'] == 'Locatário:' else 92.8
    return [[(44.8, p['papel']), (x, p['nome']), (351.1, 'CPF/CNPJ:'), (393.1, p['documento']), (489.9, 'RG:')],
            [(45.1, 'Endereço:'), (x, 'RUA FICTICIA, Nº 1'), (351.1, 'Bairro:'), (393.1, 'Centro')],
            [(45.1, 'Cidade:'), (x, 'Cidade Ficticia'), (351.1, 'UF:'), (393.1, 'BA'), (489.9, 'CEP:'), (509.4, '00000-000')],
            [(45.1, 'Telefone:'), (x, p['telefone']), (351.1, 'WhatsApp:'), (489.9, 'Cel:')],
            [(45.1, 'E-Mail:'), (x, p['email'])],
            [(45.1, 'E-Mails adicionais:')],
            [(45.9, 'Observações:')]]


def cadastro(unidades=None, *, por_pagina=40, mutar=None):
    """unidades: [(codigo 'BB-AAAA', [pessoas])]; paginação recomeça em cada bloco."""
    unidades = unidades if unidades is not None else [unidade_cadastro('01-0101')]
    por_bloco = {}
    for codigo, pessoas in unidades:
        linhas = por_bloco.setdefault(codigo[:2], [])
        linhas.append([(65.8, codigo), (120.9, 'Tipo:'), (144.8, 'Apto')])
        linhas.append([(45.9, 'Observações:')])
        for p in pessoas:
            linhas += _linhas_pessoa(p)
    paginas = []
    for bloco, linhas in por_bloco.items():
        partes = [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]
        for n, parte in enumerate(partes, 1):
            conteudo = [(259.6, 794.2, ADM_LOGO), (528.5, 777, f'Pág: {n}/{len(partes)}'), (48.9, 776.4, '15/10/2026'),
                        (224.6, 776.2, 'UNIDADES POR PROPRIETÁRIOS/LOCATÁRIOS'), (255.7, 758.2, NOME_SM),
                        (42.9, 746.2, 'Bloco:'), (72.9, 746.2, bloco), (42.9, 18.8, RODAPE)]
            y = 735
            for linha in parte:
                conteudo += [(x, y, t) for x, t in linha]
                y -= 12
            if mutar:
                conteudo = mutar(len(paginas) + 1, conteudo)
            paginas.append(conteudo)
    return pdf(paginas)


__all__ = ['NOME_SM', 'BASE_SM', 'SACADO_SM', 'CPF_PROP', 'CPF_LOC', 'componente', 'financeiro', 'pessoa',
           'unidade_cadastro', 'cadastro']
