"""Carta da DOMO (Condomínio de Lotes Recanto do Sabiá, Condomínio21) e cadastro por lote, inteiramente fictícios.

Mesma carta da LOGO com administradora, condomínio e rodapé da DOMO (rodapé a ~1 pt) e unidade só com o número
do lote. O cadastro "Unidades por Proprietários/Locatários" não tem linha "Bloco:" e a paginação é única.
"""
from datetime import date

from conversor.web.demo import pdf
from . import fixtures_logo
from .fixtures import RODAPE, componente
from .fixtures_logo import CPF_LOC, CPF_PROP, SACADO_SM, _linhas_pessoa, pessoa

ADM_DOMO = 'DOMO GESTÃO DE CONDOMÍNIOS'
NOME_SABIA = 'CONDOMÍNIO DE LOTES RECANTO DO SABIÁ'
BASE_SABIA = date(2026, 10, 23)


def financeiro(unidades, *, por_pagina=60, mutar=None, nome=NOME_SABIA, base=BASE_SABIA):
    """unidades: [(lote, [(sacado, [componente])])]."""
    def domo(pi, conteudo):
        conteudo = [(x, 1.0 if t == fixtures_logo.RODAPE else y,
                     {fixtures_logo.ADM_LOGO: ADM_DOMO, fixtures_logo.NOME_SM: nome}.get(t, t))
                    for x, y, t in conteudo]
        conteudo = [(x, y, t.replace(f'{fixtures_logo.BASE_SM:%d/%m/%Y}', f'{base:%d/%m/%Y}'))
                    for x, y, t in conteudo]
        return mutar(pi, conteudo) if mutar else conteudo
    return fixtures_logo.financeiro(unidades, por_pagina=por_pagina, mutar=domo)


def unidade_cadastro(lote, proprietario=None, locatario=None):
    return lote, [locatario or pessoa('Locatário:', 'PESSOA FICTICIA LOCATARIA', CPF_LOC, email='loc@example.invalid'),
                  proprietario or pessoa('Proprietário:', SACADO_SM, CPF_PROP)]


def cadastro(unidades=None, *, por_pagina=40, mutar=None, nome=NOME_SABIA):
    """unidades: [(lote, [pessoas])]; paginação única do documento, sem linha "Bloco:"."""
    unidades = unidades if unidades is not None else [unidade_cadastro('214')]
    linhas = []
    for lote, pessoas in unidades:
        linhas.append([(54.1, lote), (102.0, 'Tipo:'), (126.0, 'Lote')])
        linhas.append([(27.0, 'Observações:')])
        for p in pessoas:
            linhas += _linhas_pessoa(p)
    partes = [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]
    paginas = []
    for n, parte in enumerate(partes, 1):
        conteudo = [(225.1, 804.6, ADM_DOMO), (509.7, 787.3, f'Pág: {n}/{len(partes)}'), (30.0, 786.8, '23/10/2026'),
                    (205.7, 786.6, 'UNIDADES POR PROPRIETÁRIOS/LOCATÁRIOS'), (205.7, 768.6, nome),
                    (24.0, 1.0, RODAPE)]
        y = 754.6
        for linha in parte:
            conteudo += [(x, y, t) for x, t in linha]
            y -= 12
        if mutar:
            conteudo = mutar(n, conteudo)
        paginas.append(conteudo)
    return pdf(paginas)


NOME_ECO = 'ECO RESIDENCE JARDIM GIBERTONI'

__all__ = ['ADM_DOMO', 'NOME_SABIA', 'NOME_ECO', 'BASE_SABIA', 'SACADO_SM', 'CPF_PROP', 'CPF_LOC', 'componente', 'financeiro',
           'pessoa', 'unidade_cadastro', 'cadastro']


NOME_MOL = 'PARQUE MONTE OLIMPO'


def unidade_cadastro_apto(codigo, proprietario=None, locatario=None):
    return codigo, [locatario or pessoa('Locatário:', 'PESSOA FICTICIA LOCATARIA', CPF_LOC, email='loc@example.invalid'),
                    proprietario or pessoa('Proprietário:', SACADO_SM, CPF_PROP)]


def cadastro_blocos(unidades=None, *, por_pagina=40, nome=NOME_MOL):
    """Variante da DOMO com linha "Bloco: NN" e unidade "02-202"; paginação recomeça em cada bloco."""
    unidades = unidades if unidades is not None else [unidade_cadastro_apto('02-202')]
    por_bloco = {}
    for codigo, pessoas in unidades:
        linhas = por_bloco.setdefault(codigo[:2], [])
        linhas.append([(48.0, codigo), (102.3, 'Tipo:'), (126.3, 'Apto')])
        linhas.append([(27.5, 'Observações:')])
        for p in pessoas:
            linhas += _linhas_pessoa(p)
    paginas = []
    for bloco, linhas in por_bloco.items():
        partes = [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]
        for n, parte in enumerate(partes, 1):
            conteudo = [(218.2, 804.5, ADM_DOMO), (510.9, 786.5, f'Pág: {n}/{len(partes)}'), (31.1, 786.5, '17/09/2026'),
                        (196.7, 786.5, 'UNIDADES POR PROPRIETÁRIOS/LOCATÁRIOS'), (235.9, 768.5, nome),
                        (24.9, 756.5, 'Bloco:'), (54.5, 756.5, bloco), (24.5, 0.7, RODAPE)]
            y = 745.4
            for linha in parte:
                conteudo += [(x, y, t) for x, t in linha]
                y -= 12
            paginas.append(conteudo)
    return pdf(paginas)


__all__ += ['NOME_MOL', 'unidade_cadastro_apto', 'cadastro_blocos']
