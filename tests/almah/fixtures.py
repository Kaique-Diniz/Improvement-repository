"""Relatórios AlmahCondos inteiramente fictícios, nas coordenadas do layout real (Gibran)."""
from datetime import date, timedelta
from decimal import Decimal

from conversor.web.demo import pdf

NOME_COND = 'CONDOMINIO EDIFICIO GIBRAN'
EMISSAO = date(2026, 10, 15)
CPF = '11144477735'
OUTRO_CPF = '52998224725'
PROPRIETARIO = 'PESSOA FICTICIA PROPRIETARIA'
LOCATARIO = 'PESSOA FICTICIA LOCATARIA'
CABECALHO_INAD = ((45.8, 'CLI/UNID'), (104.6, 'DOC'), (142.4, 'COMPTO.'), (198.9, 'VENC'), (272.8, 'VL ORIG'),
                  (334.6, 'VL'), (361.0, 'MULTA'), (398.9, 'JUROS'), (435.5, 'VL TOTAL'), (481.1, 'ACORDO'),
                  (518.7, 'STATUS'))


def brl(v):
    inteiro, dec = f'{Decimal(v):.2f}'.split('.')
    return f'{int(inteiro):,}'.replace(',', '.') + ',' + dec


def venc(dias):
    return EMISSAO - timedelta(days=dias)


def boleto(unidade='0101', doc='100001', dias=40, orig='300.00', multa='6.00', juros='3.00', nn='5001', acordo=False,
           pagto='0', total=None):
    v = venc(dias)
    o, m, j = map(Decimal, (orig, multa, juros))
    return dict(tipo='APARTAMENTO', unidade=unidade, doc=doc, venc=v, comp=f'{v:%m/%Y}', orig=o, pagto=Decimal(pagto),
                multa=m, juros=j, total=Decimal(total) if total else o + m + j, nn=nn, acordo=acordo)


def agrupamento(componentes, doc='200001', dias=40, multa='4.00', juros='2.00', orig=None):
    """componentes: [(unidade, doc, valor)]."""
    v = venc(dias)
    soma = sum((Decimal(c[2]) for c in componentes), Decimal(0))
    o = Decimal(orig) if orig else soma
    m, j = Decimal(multa), Decimal(juros)
    return dict(tipo='AGRUPAMENTO', doc=doc, venc=v, comp=f'{v:%m/%Y}', orig=o, pagto=Decimal(0), multa=m, juros=j,
                total=o + m + j, componentes=[(u, d, Decimal(val)) for u, d, val in componentes])


def inadimplencia(grupos=None, *, nome=NOME_COND, registros=None, subtotal=None, mutar=None):
    """grupos: lista de grupos (cada um, lista de boletos/agrupamentos) fechados por subtotal."""
    grupos = grupos if grupos is not None else [[boleto()]]
    itens = [(195.6, 767.6, 'RELATÓRIO DE INADIMPLÊNCIA'),
             (71.9, 738.8, 'Condomínio'), (126.2, 738.8, nome), (335.5, 738.8, 'Ignorar'), (375.4, 738.8, 'Não'),
             (71.9, 713.5, 'Boletos em'), (126.2, 713.5, f'{EMISSAO:%d/%m/%Y}'), (71.9, 703.9, 'Atraso Até'),
             (52.7, 688.3, 'Multas e Juros'), (126.2, 688.3, 'Sim')]
    itens += [(x, 637.3, t) for x, t in CABECALHO_INAD] + [(320.2, 628.3, 'PAGTO')]
    y, todos = 612.0, []

    def valores(y, b, x_orig=272.8):
        return [(x_orig, y, brl(b['orig'])), (327.4, y, brl(b['pagto'])), (364.0, y, brl(b['multa'])),
                (401.9, y, brl(b['juros'])), (440.3, y, brl(b['total'])), (518.4, y, 'Vencido')]

    for grupo in grupos:
        for b in grupo:
            todos.append(b)
            if b['tipo'] == 'AGRUPAMENTO':
                itens += [(45.8, y, 'AGRUPAMENTO'), (104.6, y, 'BL'), (142.4, y, 'REF. MÊS'),
                          (198.9, y, f"{b['venc']:%d/%m/%Y}")] + valores(y, b)
                itens += [(104.6, y - 9.6, b['doc']), (142.4, y - 9.6, b['comp'])]
                y -= 25.8
                for u, d, val in b['componentes']:
                    itens += [(52.4, y, 'APARTAMENTO'), (104.6, y, 'BL'), (142.4, y, 'REF. MÊS'),
                              (198.9, y, f"{b['venc']:%d/%m/%Y}"), (272.8, y, brl(val))]
                    itens += [(77.6, y - 9.6, '|' + u), (104.6, y - 9.6, d), (142.4, y - 9.6, b['comp'])]
                    y -= 25.8
                continue
            itens += [(45.8, y, 'APARTAMENTO'), (104.6, y, 'BC' if b['acordo'] else 'BL'),
                      (142.4, y, 'REF. ACORDO' if b['acordo'] else 'REF. MÊS'),
                      (198.9, y, f"{b['venc']:%d/%m/%Y}")] + valores(y, b)
            itens += [(45.8, y - 9.6, b['unidade']), (104.6, y - 9.6, b['doc']),
                      (142.4, y - 9.6, '1234 Parc:' if b['acordo'] else b['comp'])]
            if b['acordo']:
                itens.append((520.5, y - 9.6, 'Acordo'))
            itens += [(104.6, y - 19.2, 'NN: ' + b['nn']), (142.4, y - 19.2, '01/02' if b['acordo'] else 'Parc: 01/01')]
            y -= 35.4
        somas = subtotal or {k: sum((b[k] for b in grupo), Decimal(0)) for k in ('orig', 'pagto', 'multa', 'juros', 'total')}
        itens += [(224.4, y, str(len(grupo))), (267.6, y, brl(somas['orig'])), (324.7, y, brl(somas['pagto'])),
                  (360.7, y, brl(somas['multa'])), (398.6, y, brl(somas['juros'])), (435.2, y, brl(somas['total']))]
        y -= 16.2
    tot = {k: sum((b[k] for b in todos), Decimal(0)) for k in ('orig', 'pagto', 'multa', 'juros', 'total')}
    itens += [(214.8, y, 'TOTAL'), (262.8, y, brl(tot['orig'])), (324.7, y, brl(tot['pagto'])),
              (355.9, y, brl(tot['multa'])), (398.6, y, brl(tot['juros'])), (430.4, y, brl(tot['total']))]
    y -= 13.3
    itens += [(42.8, y, str(len(todos) if registros is None else registros)), (50.0, y, 'registro(s) encontrado(s)'),
              (42.8, y - 9.0, '1 Unidade(s) Inadimplente(s) (0,50 %)')]
    itens += [(42.8, 9.0, f'Emitido em {EMISSAO:%d/%m/%Y} 10:00 por EMISSOR FICTICIO - Powered By'),
              (311.5, 9.0, 'AlmahCondos'), (364.6, 9.0, '- v2.4.28'), (526.8, 9.0, '1'), (531.0, 9.0, 'de'),
              (547.8, 9.0, '1')]
    if mutar:
        itens = mutar(itens)
    return pdf([itens])


def unidade_cad(unidade='0101', nome=PROPRIETARIO, cpf=CPF, fone='67999990001', email=('pessoa.ficticia@exam', 'ple.invalid'),
                locatarios=()):
    return dict(unidade=unidade, nome=nome, cpf=cpf, fone=fone, email=email, locatarios=locatarios)


def cadastro(unidades=None, *, nome=NOME_COND, registros=None, sem_tipo=False, quebra=False):
    """sem_tipo: unidade "|0101" (Square); quebra: fim do endereço da última unidade e fechamento na página 2."""
    unidades = unidades if unidades is not None else [unidade_cad()]
    itens = [(334.2, 531.7, 'PROPRIETÁRIOS E LOCATÁRIOS'), (59.2, 519.3, 'Condomínios'), (109.2, 519.3, nome),
             (88.7, 505.2, 'Tipo'), (109.2, 505.2, 'Todos'),
             (53.0, 456.8, 'NOME'), (246.7, 456.8, 'CNPJ'), (430.3, 456.8, 'TELEFONE'), (597.2, 456.8, 'CIDADE'),
             (745.2, 456.8, 'ESTADO'), (53.0, 444.4, nome), (246.7, 444.4, '00.000.000/0001-91'),
             (430.3, 444.4, '6700000000'), (597.2, 444.4, 'CAMPO GRANDE'), (745.2, 444.4, 'MS')]
    itens += [(x, 428.7, t) for x, t in ((53.0, 'Unidade'), (94.3, 'Dia Venc.'), (138.8, 'Fração'), (177.5, 'Proprietário'),
                                         (279.9, 'CPF/CNJP'), (351.3, 'Endereço'), (450.3, 'Telefone'), (514.6, 'E-mail'),
                                         (614.5, 'Boleto/Envio'), (699.8, 'Acesso'), (738.5, 'Entrada'))]
    y = 410.6
    for u in unidades:
        email = u['email'] if isinstance(u['email'], tuple) else (u['email'],)
        itens += [(53.0, y, 'APARTAMENT'), (138.8, y, '0,0050000'), (177.5, y, u['nome']), (614.5, y, 'SOMENTE POR'),
                  (351.3, y, 'RUA FICTICIA, 1')]
        itens += [(279.9, y - 3.4, u['cpf']), (450.3, y - 3.4, u['fone']), (514.6, y - 3.4, email[0]),
                  (665.3, y - 3.4, 'NÃO'), (701.6, y - 3.4, 'Ativo'), (733.1, y - 3.4, '01/01/2020')]
        itens += [(53.0, y - 6.8, ('|' if sem_tipo else 'O |') + u['unidade']), (138.8, y - 6.8, '10'),
                  (614.5, y - 6.8, 'E-MAIL')]
        itens += [(514.6, y - 6.8, e) for e in email[1:]]
        y -= 6.8
        for nome_loc in u['locatarios']:
            itens += [(94.1, y - 9.7, 'Locatário'), (271.4, y - 9.7, 'CPF/CNPJ'), (396.7, y - 9.7, 'Telefone'),
                      (481.9, y - 9.7, 'E-mail'), (624.4, y - 9.7, 'Sínd & Cons'), (688.8, y - 9.7, 'Acesso'),
                      (737.8, y - 9.7, 'Entrada')]
            itens += [(94.1, y - 18.4, nome_loc), (271.4, y - 18.4, OUTRO_CPF), (396.7, y - 18.4, '67999990002'),
                      (624.4, y - 18.4, 'NÃO'), (674.8, y - 18.4, 'Ativo'), (733.3, y - 18.4, '01/01/2021')]
            y -= 18.4
        y -= 11.6
    fechamento = [(53.0, y, f'{len(unidades) if registros is None else registros} registro(s) encontrado(s)'),
                  (53.0, y - 11.3, 'Fração total: 1,0000')]

    def rodape(pagina, total):
        return [(55.5, 23.4, f'Emitido em {EMISSAO:%d/%m/%Y} 10:00 por EMISSOR FICTICIO - Powered By'),
                (363.2, 23.4, 'AlmahCondos'), (416.4, 23.4, '- v2.4.28'), (732.2, 23.4, f'{pagina} de {total}')]
    if not quebra:
        return pdf([itens + fechamento + rodape(1, 1)])
    pagina2 = [(351.3, 536.4, 'CAMPO GRANDE-MS'), (53.0, 520.0, fechamento[0][2]), (53.0, 508.7, fechamento[1][2])]
    return pdf([itens + rodape(1, 2), pagina2 + rodape(2, 2)])


# ---------------------------------------------------------------- variante Hannover (sem encargos; PROPRIETÁRIOS)

NOME_CURTO = 'HANNOVER'
NOME_CADASTRO = 'CONDOMINIO EDIFICIO HANNOVER'
ADMIN = ((299.5, 820.2, 'ADMINISTRADORA FICTICIA DE CONDOMINIOS LTDA'), (472.7, 810.0, '00.000.000/0001-91'))
CAB_SEM = ((45.5, 'CLI/UNID'), (89.9, 'DOC'), (157.2, 'COMPTO.'), (253.2, 'VENC'), (321.7, 'VL ORIG'),
           (370.9, 'VL PAGTO'), (425.0, 'VL TOTAL'), (473.3, 'ACORDO'), (516.0, 'STATUS'))


def boleto_simples(unidade='1001', doc='400001', dias=70, orig='500.00', pagto='0', total=None, referencia='mes'):
    """referencia: 'mes' (REF. MÊS), 'sem' (só Parc:) ou 'acordo' (REF. ACORDO)."""
    v = venc(dias)
    o = Decimal(orig)
    return dict(unidade=unidade, doc=doc, venc=v, comp=f'{v:%m/%Y}', orig=o, pagto=Decimal(pagto),
                total=Decimal(total) if total else o, referencia=referencia)


def inadimplencia_sem_encargos(paginas=None, *, nome=NOME_CURTO, filtro='Não', registros=None, admin_pagina2=ADMIN):
    """paginas: lista de páginas; cada página, lista de grupos (listas de boletos) fechados por subtotal."""
    paginas = paginas if paginas is not None else [[[boleto_simples()]]]
    saida, todos = [], []
    for pi, grupos in enumerate(paginas, 1):
        itens = list(ADMIN if pi == 1 else admin_pagina2)
        if pi == 1:
            itens += [(195.6, 767.6, 'RELATÓRIO DE INADIMPLÊNCIA'), (71.9, 738.8, 'Condomínio'), (126.2, 738.8, nome),
                      (71.9, 713.5, 'Boletos em'), (126.2, 713.5, f'{EMISSAO:%d/%m/%Y}'),
                      (52.7, 688.3, 'Multas e Juros'), (126.2, 688.3, filtro)]
            itens += [(x, 637.3, t) for x, t in CAB_SEM]
            y = 621.1
        else:
            y = 773.6
        for grupo in grupos:
            for b in grupo:
                todos.append(b)
                ref = b.get('referencia', 'mes')
                comp1 = {'mes': 'REF. MÊS ' + b['comp'], 'sem': 'Parc: 01/01', 'acordo': 'REF. ACORDO 1234'}[ref]
                itens += [(45.8, y, b['unidade']), (90.2, y, 'BL ' + b['doc']), (132.2, y, 'NN:'),
                          (157.5, y, comp1), (253.5, y, f"{b['venc']:%d/%m/%Y}"),
                          (322.0, y, brl(b['orig'])), (392.9, y, brl(b['pagto'])), (430.1, y, brl(b['total'])),
                          (513.9 if ref == 'acordo' else 516.0, y, 'Vencido')]
                itens.append((90.2, y - 9.6, '1' + b['doc'] + '0000000'))
                if ref != 'sem':
                    itens.append((157.5, y - 9.6, 'Parc: 01/02' if ref == 'acordo' else 'Parc: 01/01'))
                if ref == 'acordo':
                    itens.append((518.1, y - 9.6, 'Acordo'))
                y -= 25.9
            s = {k: sum((b[k] for b in grupo), Decimal(0)) for k in ('orig', 'pagto', 'total')}
            itens += [(274.9, y, str(len(grupo))), (316.9, y, brl(s['orig'])), (390.2, y, brl(s['pagto'])),
                      (425.0, y, brl(s['total']))]
            y -= 16.2
        if pi == len(paginas):
            s = {k: sum((b[k] for b in todos), Decimal(0)) for k in ('orig', 'pagto', 'total')}
            itens += [(265.2, y, 'TOTAL'), (312.1, y, brl(s['orig'])), (390.2, y, brl(s['pagto'])),
                      (420.2, y, brl(s['total']))]
            itens += [(42.8, y - 13.2, str(len(todos) if registros is None else registros)),
                      (54.2, y - 13.2, 'registro(s) encontrado(s)'),
                      (42.8, y - 22.2, '1 Unidade(s) Inadimplente(s) (2,27 %)')]
        itens += [(42.8, 9.0, f'Emitido em {EMISSAO:%d/%m/%Y} 10:00 por EMISSOR FICTICIO - Powered By'),
                  (303.1, 9.0, 'AlmahCondos'), (356.2, 9.0, '- v2.4.28'), (526.8, 9.0, str(pi)), (531.0, 9.0, 'de'),
                  (547.8, 9.0, str(len(paginas)))]
        saida.append(itens)
    return pdf(saida)


def proprietario(unidade='1001', nome=('PESSOA FICTICIA', 'PROPRIETARIA'), cpf='111.444.777-35', fone='67 999990001',
                 email='pessoa.ficticia@example.invalid'):
    return dict(unidade=unidade, nome=nome, cpf=cpf, fone=fone, email=email)


def proprietarios(unidades=None, *, nome=NOME_CADASTRO, registros=None, desloc=0.0):
    """desloc: soma a todas as colunas após Unidade (relatórios com largura de coluna diferente)."""
    d = desloc
    unidades = unidades if unidades is not None else [proprietario()]
    adm = [(547.1, 574.2, 'ADMINISTRADORA FICTICIA DE CONDOMINIOS LTDA'), (720.3, 564.0, '00.000.000/0001-91')]
    itens = adm + [(370.1, 521.6, 'PROPRIETÁRIOS'), (215.3, 492.8, 'Condomínios'), (274.4, 492.8, nome),
                   (45.5, 420.2, 'NOME'), (210.5, 420.2, 'CNPJ'), (372.5, 420.2, 'TELEFONE'), (430.7, 420.2, 'CIDADE'),
                   (547.1, 420.2, 'ESTADO'), (45.8, 404.0, nome), (210.8, 404.0, '00.000.000/0001-91')]
    itens += [(x + (d if x > 100 else 0), 389.6, t) for x, t in (
        (80.3, 'Unidade'), (126.8, 'Dia'), (151.7, 'Fração Total'), (210.5, 'Proprietário'), (300.5, 'CPF/CNPJ'),
        (372.5, 'Endereço'), (430.7, 'Telefone'), (493.1, 'E-mail'), (636.0, 'Boleto/Envio'), (717.3, 'Síndico /'),
        (769.2, 'Acesso'))]
    itens += [(124.7 + d, 381.8, 'Venc'), (713.1 + d, 381.8, 'Conselheiro')]
    y = 367.4
    for u in unidades:
        # Unidade com bloco ("01 BLOCO A") quebra em duas linhas, como no relatório: "01 BLOCO" e "A".
        numero, _, letra = u['unidade'].rpartition(' ')
        if ' BLOCO' in u['unidade']:
            itens += [(80.6, y, numero), (88.0, y - 7.8, letra)]
        else:
            itens.append((80.6, y, u['unidade']))
        itens += [(152.0 + d, y, '0,0227272727'), (210.8 + d, y, u['nome'][0]),
                  (300.8 + d, y, u['cpf']), (372.8 + d, y, 'RUA FICTICIA'), (636.3 + d, y, 'IMPRESSO E POR E-'),
                  (731.1 + d, y, 'NÃO'), (767.7 + d, y, 'Liberado')]
        if u['fone']:
            itens.append((431.0 + d, y, u['fone']))
        if u['email']:
            itens.append((493.4 + d, y, u['email']))
        itens += [(372.8 + d, y - 7.8, 'NUMERO,100'), (636.3 + d, y - 7.8, 'MAIL')]
        itens += [(210.8 + d, y - 7.8, parte) for parte in u['nome'][1:]]
        itens += [(372.8 + d, y - 15.6, '79000-000'), (372.8 + d, y - 23.4, 'CAMPO GRANDE'), (372.8 + d, y - 31.2, 'MS')]
        y -= 45.0
    itens += [(42.8, y, str(len(unidades) if registros is None else registros)), (54.2, y, 'registro(s) encontrado(s)'),
              (45.5, y - 9.0, 'Fração Total:'), (113.0, y - 9.0, '1')]
    itens += [(42.8, 10.5, f'Emitido em {EMISSAO:%d/%m/%Y} 10:00 por EMISSOR FICTICIO - Powered By'),
              (302.9, 10.5, 'AlmahCondos'), (356.0, 10.5, '- v2.4.28'), (774.3, 10.5, '1'), (778.5, 10.5, 'de'),
              (795.3, 10.5, '1')]
    return pdf([itens])


# ---------------------------------------------------------------- variante Nebraska (com correção monetária)

NOME_NEB = 'NEBRASKA'
NOME_NEB_CADASTRO = 'CONDOMINIO EDIFICIO NEBRASKA'
CAB_CORRECAO = ((45.5, 'CLI/UNID'), (89.9, 'DOC'), (124.7, 'COMPTO.'), (164.4, 'VENC'), (223.2, 'VL ORIG'), (277.9, 'VL'),
                (308.5, 'MULTA'), (353.5, 'JUROS'), (389.0, 'CORREÇÃO'), (438.8, 'VL TOTAL'), (483.5, 'ACORDO'),
                (519.3, 'STATUS'))
VALORES_X = (223.5, 271.0, 311.8, 356.8, 406.7, 443.9)
CHAVES_C = ('orig', 'pagto', 'multa', 'juros', 'correcao', 'total')


def boleto_correcao(unidade='1001', doc='500001', dias=40, orig='400.00', multa='8.00', juros='4.00', correcao='2.00',
                    tipo_doc='BL', rotulo=None, acordo=False, total=None):
    """rotulo: None -> "MM/AAAA" direto; 'mes' -> "REF. MÊS" acima da competência."""
    v = venc(dias)
    o, m, j, c = map(Decimal, (orig, multa, juros, correcao))
    return dict(unidade=unidade, doc=doc, venc=v, comp=f'{v:%m/%Y}', orig=o, pagto=Decimal(0), multa=m, juros=j,
                correcao=c, total=Decimal(total) if total else o + m + j + c, tipo_doc=tipo_doc, rotulo=rotulo,
                acordo=acordo)


def inadimplencia_com_correcao(grupos=None, *, nome=NOME_NEB, correcao_filtro='Sim', y0=612.0):
    grupos = grupos if grupos is not None else [[boleto_correcao()]]
    itens = list(ADMIN) + [(195.6, 767.6, 'RELATÓRIO DE INADIMPLÊNCIA'), (71.9, 738.8, 'Condomínio'), (126.2, 738.8, nome),
                           (71.9, 713.5, 'Boletos em'), (126.2, 713.5, f'{EMISSAO:%d/%m/%Y}'),
                           (52.7, 688.3, 'Multas e Juros'), (126.2, 688.3, 'Sim'), (81.5, 672.7, 'Correção'),
                           (126.2, 672.7, correcao_filtro)]
    itens += [(x, 637.3, t) for x, t in CAB_CORRECAO] + [(263.4, 628.3, 'PAGTO'), (384.2, 628.3, 'MONETÁRIA')]
    y, todos = y0, []
    for grupo in grupos:
        for b in grupo:
            todos.append(b)
            comp1 = 'REF.' if b['acordo'] else ('REF. MÊS' if b['rotulo'] == 'mes' else b['comp'])
            itens += [(45.8, y, 'ÚNICO'), (90.2, y, b['tipo_doc']), (125.0, y, comp1), (164.7, y, f"{b['venc']:%d/%m/%Y}"),
                      (519.3, y, 'Vencido')] + [(x, y, brl(b[k])) for x, k in zip(VALORES_X, CHAVES_C)]
            itens += [(45.8, y - 9.6, b['unidade']), (90.2, y - 9.6, b['doc'])]
            nn = '2' + b['doc'][-5:] + '01'
            if b['acordo']:
                itens += [(125.0, y - 9.6, 'ACORDO'), (521.4, y - 9.6, 'Acordo'), (90.2, y - 19.2, 'NN:'),
                          (125.0, y - 19.2, '1234'), (90.2, y - 28.8, nn), (125.0, y - 28.8, 'Parc:'),
                          (125.0, y - 38.4, '01/02')]
                y -= 54.6
            elif b['rotulo'] == 'mes':
                itens += [(125.0, y - 9.6, b['comp']), (90.2, y - 19.2, 'NN:'), (125.0, y - 19.2, 'Parc:'),
                          (90.2, y - 28.8, nn), (125.0, y - 28.8, '01/01')]
                y -= 45.0
            else:
                itens += [(125.0, y - 9.6, 'Parc:'), (90.2, y - 19.2, 'NN:'), (125.0, y - 19.2, '01/01'),
                          (90.2, y - 28.8, nn)]
                y -= 45.0
        s = {k: sum((b[k] for b in grupo), Decimal(0)) for k in CHAVES_C}
        itens += [(183.3, y + 6.2, str(len(grupo)))] + [(x - 5, y + 6.2, brl(s[k])) for x, k in zip(VALORES_X, CHAVES_C)]
        y -= 10.0
    s = {k: sum((b[k] for b in todos), Decimal(0)) for k in CHAVES_C}
    itens += [(173.7, y, 'TOTAL')] + [(x - 5, y, brl(s[k])) for x, k in zip(VALORES_X, CHAVES_C)]
    itens += [(42.8, y - 13.2, str(len(todos))), (54.2, y - 13.2, 'registro(s) encontrado(s)'),
              (42.8, y - 22.2, '1 Unidade(s) Inadimplente(s) (1,67 %)')]
    itens += [(42.8, 9.0, f'Emitido em {EMISSAO:%d/%m/%Y} 10:00 por EMISSOR FICTICIO - Powered By'),
              (324.1, 9.0, 'AlmahCondos'), (377.2, 9.0, '- v2.4.28'), (526.8, 9.0, '1'), (531.0, 9.0, 'de'),
              (547.8, 9.0, '1')]
    return pdf([itens])


NOME_PIT = 'PITANGUEIRAS'
NOME_PIT_CADASTRO = 'CONDOMINIO EDIFICIO PITANGUEIRAS'


# ---------------------------------------------------------------- planilha XLSX da administradora (Itaquera)

NOME_ITA = 'ITAQUERA'
NOME_ITA_CADASTRO = 'CONDOMINIO RESIDENCIAL ITAQUERA'
CORTE = date(2026, 9, 30)
CAB_PLANILHA = ('PROPRIETÁRIO', 'Unidade', 'Doc', 'Complemento', 'Venc', 'Vlr Original', 'Multa', 'Juros', 'Vlr Total')


def linha_planilha(unidade='BLOCO A 01', doc='BL 600001', dias=60, complemento=None, orig='250.00', multa='5.00',
                   juros='2.50', nome='PESSOA FICTICIA', total=None):
    v = CORTE - timedelta(days=dias)
    o, m, j = Decimal(orig), Decimal(multa), Decimal(juros)
    return [nome, unidade, doc, complemento if complemento is not None else f'REF. MÊS {v:%m/%Y}', f'{v:%d/%m/%Y}',
            brl(o), brl(m), brl(j), brl(Decimal(total) if total else o + m + j)]


def planilha(linhas=None, *, nome=NOME_ITA, cabecalho=CAB_PLANILHA):
    from io import BytesIO
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = 'Planilha1'
    ws.append([f'{nome} INADIMPLENCIA ATÉ {CORTE:%d/%m/%Y}'])
    ws.merge_cells('A1:I1')
    ws.append(list(cabecalho))
    for i, linha in enumerate(linhas if linhas is not None else [linha_planilha()]):
        if i:
            ws.append([])
        ws.append(linha)
    b = BytesIO()
    wb.save(b)
    return b.getvalue()


# ---------------------------------------------------------------- variante Square Residence (unidade na linha)

NOME_SQ = 'CONDOMINIO SQUARE RESIDENCE'


def inadimplencia_unidade_na_linha(grupos=None, *, nome=NOME_SQ, pagina2=None):
    """Como `inadimplencia`, mas a unidade abre o boleto (sem APARTAMENTO) e o nosso número vem abaixo de "NN:".

    pagina2: grupos impressos na página 2, sem cabeçalho de colunas.
    """
    grupos = grupos if grupos is not None else [[boleto()]]
    topo = [(195.6, 767.6, 'RELATÓRIO DE INADIMPLÊNCIA'),
            (71.9, 738.8, 'Condomínio'), (126.2, 738.8, nome), (335.5, 738.8, 'Ignorar'), (375.4, 738.8, 'Não'),
            (71.9, 713.5, 'Boletos em'), (126.2, 713.5, f'{EMISSAO:%d/%m/%Y}'), (71.9, 703.9, 'Atraso Até'),
            (52.7, 688.3, 'Multas e Juros'), (126.2, 688.3, 'Sim')]
    topo += [(x, 637.3, t) for x, t in CABECALHO_INAD] + [(320.2, 628.3, 'PAGTO')]
    todos = []

    def valores(y, b):
        return [(272.8, y, brl(b['orig'])), (327.4, y, brl(b['pagto'])), (364.0, y, brl(b['multa'])),
                (401.9, y, brl(b['juros'])), (440.3, y, brl(b['total'])), (518.4, y, 'Vencido')]

    def pagina(grupos, y):
        itens = []
        for grupo in grupos:
            for b in grupo:
                todos.append(b)
                if b['tipo'] == 'AGRUPAMENTO':
                    itens += [(45.5, y, 'AGRUPAMENTO'), (104.6, y, 'BL'), (144.2, y, 'REF. MÊS'),
                              (198.9, y, f"{b['venc']:%d/%m/%Y}")] + valores(y, b)
                    itens += [(104.6, y - 9.6, b['doc']), (144.2, y - 9.6, b['comp'])]
                    y -= 25.8
                    for u, d, val in b['componentes']:
                        itens += [(101.0 - 4.2 * len(u), y, u), (104.6, y, 'BL'), (144.2, y, 'REF. MÊS'),
                                  (198.9, y, f"{b['venc']:%d/%m/%Y}"), (272.8, y, brl(val))]
                        itens += [(104.6, y - 9.6, d), (144.2, y - 9.6, b['comp'])]
                        y -= 25.8
                    continue
                itens += [(45.8, y, b['unidade']), (104.6, y, 'BL'), (144.2, y, 'REF. MÊS'),
                          (198.9, y, f"{b['venc']:%d/%m/%Y}")] + valores(y, b)
                itens += [(104.6, y - 9.6, b['doc']), (144.2, y - 9.6, b['comp'])]
                itens += [(104.6, y - 19.2, 'NN:'), (144.2, y - 19.2, 'Parc: 01/01'), (104.6, y - 28.8, b['nn'])]
                y -= 45.0
            somas = {k: sum((b[k] for b in grupo), Decimal(0)) for k in ('orig', 'pagto', 'multa', 'juros', 'total')}
            itens += [(224.4, y, str(len(grupo))), (267.6, y, brl(somas['orig'])), (324.7, y, brl(somas['pagto'])),
                      (360.7, y, brl(somas['multa'])), (398.6, y, brl(somas['juros'])), (435.2, y, brl(somas['total']))]
            y -= 16.2
        return itens, y

    paginas = [pagina(grupos, 612.0)]
    if pagina2:
        paginas.append(pagina(pagina2, 780.0))
    itens, y = paginas[-1]
    tot = {k: sum((b[k] for b in todos), Decimal(0)) for k in ('orig', 'pagto', 'multa', 'juros', 'total')}
    itens += [(214.8, y, 'TOTAL'), (262.8, y, brl(tot['orig'])), (324.7, y, brl(tot['pagto'])),
              (355.9, y, brl(tot['multa'])), (398.6, y, brl(tot['juros'])), (430.4, y, brl(tot['total']))]
    itens += [(42.8, y - 13.3, str(len(todos))), (50.0, y - 13.3, 'registro(s) encontrado(s)'),
              (42.8, y - 22.3, '1 Unidade(s) Inadimplente(s) (0,50 %)')]
    n = len(paginas)
    saida = []
    for i, (itens, _) in enumerate(paginas, 1):
        saida.append((topo if i == 1 else []) + itens + [
            (42.8, 9.0, f'Emitido em {EMISSAO:%d/%m/%Y} 10:00 por EMISSOR FICTICIO - Powered By'),
            (311.5, 9.0, 'AlmahCondos'), (364.6, 9.0, '- v2.4.28'), (526.8, 9.0, str(i)), (531.0, 9.0, 'de'),
            (547.8, 9.0, str(n))])
    return pdf(saida)
