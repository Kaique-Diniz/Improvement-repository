"""Parque Sun Valley (Litorânea Gestão, Superlógica W002C/W045A em PDF, sem paginação): somente documentos fictícios."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.superlogica_pdf import (LeitorSuperlogicaW002C, LeitorSuperlogicaW002D, LeitorSuperlogicaW045ASemPaginacao,
                                               identificar, leitor)
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'parque_sun_valley'
REF = date(2026, 10, 15)
SUFIXO = 'CONDOMINIO PARQUE SUN VALLEY'
CPF = '52998224725'
COLUNAS = ((42.4, 'Venc.'), (85.7, 'Comp.'), (144.9, 'Cód.'), (215.7, 'Descrição'), (338.1, 'Valor'), (379.5, 'Juros'),
           (423.6, 'Multa'), (459.9, 'Atualiz.'), (506.2, 'Honor.'), (555.7, 'Total'))
X_VALORES = (334.2, 381.4, 428.7, 472.0, 515.3, 550.8)
COLUNAS_ACORDOS = ((42.4, 'Acordo'), (115.0, 'Cód'), (140.4, 'Vencimento'), (222.1, 'Descrição'), (426.2, 'Parcela'), (554.8, 'Valor'))
X_ACORDOS = (42.4, 105.3, 140.4, 222.1, 426.2, 554.8)
EMISSAO = 'Emitido em 15/10/2026 10:00:00'


def brl(v):
    return f'{v:,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')


def lanc(codigo, dias, descricao, valor, juros=0):
    venc = REF - timedelta(days=dias)
    return dict(codigo=codigo, venc=venc, comp=f'{venc:%m/%Y}', descricao=descricao, valor=valor, juros=juros)


def financeiro(unidades, acordos, *, por_pagina=None, fechamento=None, emissoes=None, paginacao=False):
    corpo = [(36.8, 'Inadimplência com composição (detalhado)'),
             (36.8, f'Valores atualizados até {REF:%d/%m/%Y}; Tipo da Cobrança: todos; Com sacado; Status Juridico: Todos; '
                    'Apenas não garantidas')]
    for rotulo, nome, lancamentos in unidades:
        corpo += [(36.8, f'{rotulo} - {nome}'), 'COLUNAS']
        soma = [0] * 6
        for l in lancamentos:
            vals = [l['valor'], l['juros'], 0, 0, 0]
            vals.append(sum(vals))
            soma = [a + b for a, b in zip(soma, vals)]
            corpo.append([(42.4, f"{l['venc']:%d/%m/%y}"), (85.7, l['comp']), (137.2, l['codigo']), (215.7, l['descricao'])]
                         + [(x, brl(v)) for x, v in zip(X_VALORES, vals)])
        corpo.append([(42.4, 'Total')] + [(x, brl(v)) for x, v in zip(X_VALORES, soma)])
    corpo.append((36.8, 'Acordos em andamento'))
    total, cods, numeros = 0, set(), set()
    for rotulo, nome, parcelas in acordos:
        corpo += [(36.8, f'{rotulo} - {nome}'), [(x, t) for x, t in COLUNAS_ACORDOS]]
        soma = 0
        for numero, cod, venc, descricao, parcela, valor in parcelas:
            corpo.append(list(zip(X_ACORDOS, (numero, cod, venc, descricao, parcela, brl(valor)))))
            soma += valor
            cods.add(cod)
            numeros.add(numero)
        corpo.append([(42.4, 'Total'), (550.8, brl(soma))])
        total += soma
    n, a, u = fechamento or (len(cods), len(numeros), len(acordos))
    corpo += [[(42.4, str(n)), (112.6, 'Total'), (550.8, brl(total))], (42.4, 'cobranças'), (42.4, f'de {a}'),
              (42.4, 'acordos'), (42.4, f'de {u}'), (42.4, 'unidades')]
    inicios = [0] if not por_pagina else list(range(0, len(corpo), por_pagina))
    blocos = [corpo[i:i + (por_pagina or len(corpo))] for i in inicios]
    secao_acordos = corpo.index((36.8, 'Acordos em andamento'))
    paginas = []
    for i, bloco in enumerate(blocos):
        # Quebra no meio de uma unidade da inadimplência repete o cabeçalho de colunas (como no relatório real).
        if i and inicios[i] < secao_acordos and bloco[0] != 'COLUNAS' and isinstance(bloco[0], list):
            bloco = ['COLUNAS'] + bloco
        itens, y = [], 794.0
        for linha in bloco:
            if linha == 'COLUNAS':
                itens += [(x, y, t) for x, t in COLUNAS]
            elif isinstance(linha, tuple):
                itens.append((linha[0], y, linha[1]))
            else:
                itens += [(x, y, t) for x, t in linha]
            y -= 12.6
        itens += [(257.6, 828.4, (emissoes or {}).get(i, EMISSAO)), (100.5, 30.4, 'ADMINISTRADORA FICTICIA LTDA')]
        if paginacao:
            itens.append((530.9, 20.0, f'Página {i + 1} de {len(blocos)}'))
        if i == 0:
            itens.append((0.1, 29.0, 'W002C SUN VALLEY (66)'))
        paginas.append(itens)
    return pdf(paginas)


def contatos(registros):
    """registros: (unidade ou '', nome, papel, documento, [linhas do endereço])."""
    itens = [(381.0, 828.4, EMISSAO), (36.8, 794.0, 'Contatos das unidades')]
    itens += [(x, 767.0, t) for x, t in ((42.4, 'Unidade'), (85.7, 'Nome/Telefone/Celular'), (301.2, 'Tipo'),
                                         (353.4, 'Endereço'), (589.3, 'CPF/CNPJ'), (636.4, 'E-mail'), (795.5, 'Fração'))]
    y = 753.5
    for rotulo, nome, papel, doc, endereco in registros:
        linha = [(85.7, nome), (301.2, papel), (353.4, endereco[0]), (815.4, '0')] + ([(581.5, doc)] if doc else [])
        if rotulo:
            linha.append((42.4, rotulo))
        itens += [(x, y, t) for x, t in linha]
        for extra in endereco[1:]:
            y -= 7.5
            itens.append((353.4, y, extra))
        y -= 13.5
    itens += [(42.4, y, f'Total de Contatos: {len(registros)}'), (100.5, 30.4, 'ADMINISTRADORA FICTICIA LTDA'),
              (0.1, 29.0, 'W045A SUN VALLEY (66)')]
    return pdf([itens])


ENDERECO = ['AVENIDA FICTICIA, 100', 'BAIRRO FICTICIO - CIDADE FICTICIA - BA - 40000000']
ACORDOS = [('0101 05', 'PESSOA FICTICIA DO ACORDO', [('0007', '900101', '20/10/2026', 'Acordo Judicial', 'Parcela 3 de 6', 80),
                                                       ('0007', '900101', '20/10/2026', 'Juros', 'Parcela 3 de 6', 2.5)])]


def unidades():
    return [('0303 01', 'PESSOA FICTICIA UM', [lanc('800001', 40, 'Multa Infracao', 392.65, 50), lanc('800002', 10, 'Multa Infracao', 472)]),
            ('0203 02', 'PESSOA FICTICIA DOIS', [lanc('800003', 60, 'Acordo', 300), lanc('800003', 60, 'Juros', 9.9),
                                                 lanc('800004', 100, 'Multa Infracao', 285)]),
            ('0006 04', 'PESSOA FICTICIA TRES', [lanc('800005', 90, 'Taxa Condominial', 410)])]


def cadastro():
    return contatos([('0303 01', 'PESSOA FICTICIA UM', 'Proprietário', CPF, ENDERECO),
                     ('', 'OUTRA PESSOA FICTICIA', 'Residente', '', ENDERECO),
                     ('0203 02', 'PESSOA FICTICIA DOIS', 'Proprietário', '', ['AVENIDA FICTICIA, 200', 'BAIRRO - CIDADE', 'BA - 40000-000']),
                     ('LOJA 01', 'EMPRESA FICTICIA', 'Proprietário', '', ENDERECO)])


def ctx():
    p = PERFIS[PERFIL]
    return ContextoLeitura(p['condominio_id'], p['administradora_id'], 'x', 'teste', PERFIL)


def test_perfil_prazo_30_somente_multas_da_regua():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['superlogica_pdf_variante'], p['administradora_id'], p['nome_impresso'], p['codigo_relatorio'],
            p['dias'], p['origem_regua']['linha']) == (
        'superlogica_pdf', 'w002c_sem_paginacao', 'adm_litoranea_gestao', 'SUN VALLEY', '66', 30, 312)
    assert p['exclusoes'] == [{'id': 'parque_sun_valley_somente_multas', 'tipo': 'nao',
                               'condicao': {'tipo': 'descricoes_composicao', 'descricoes': ['Multa Infracao']}}]
    assert isinstance(leitor(p, False), LeitorSuperlogicaW002C)
    assert isinstance(leitor(p, True), LeitorSuperlogicaW045ASemPaginacao)
    assert type(leitor(PERFIS['reserva_marajoara_park'], False)) is LeitorSuperlogicaW002D


def test_reconhece_pelo_rodape_impresso():
    assert identificar(financeiro(unidades(), ACORDOS)) == ('W002C', 'SUN VALLEY', '66')
    perfil, _, formato = reconhecer(financeiro(unidades(), ACORDOS))
    assert (perfil['id'], formato) == (PERFIL, 'superlogica_w002c_pdf_v1')
    perfil, _, formato = reconhecer(cadastro(), cadastro=True)
    assert (perfil['id'], formato) == (PERFIL, 'superlogica_w045a_sem_paginacao_pdf_v1')


def test_w002c_le_reconcilia_e_preserva_acordos_em_andamento():
    lote = LeitorSuperlogicaW002C('SUN VALLEY', '66').ler(financeiro(unidades(), ACORDOS, por_pagina=6), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [
        ('01', '0303'), ('02', '0203'), ('04', '0006'), ('05', '0101')]
    assert len(lote.boletos) == 5
    codigos = [r.codigo for r in lote.ressalvas]
    assert codigos.count('SL_PDF_ACORDO_EM_ANDAMENTO_PRESERVADO') == 1
    assert {'SL_PDF_FECHAMENTO_DE_ACORDOS_RECONCILIADO', 'SL_PDF_SEM_PAGINACAO'} <= set(codigos)
    mista = [r for r in lote.ressalvas if r.codigo == 'SL_PDF_W002C_COMPOSICAO_MISTA_NAO_VALIDADA']
    assert [(r.gravidade, r.valores_originais) for r in mista] == [('critico', ('Acordo', 'Juros'))]


@pytest.mark.parametrize('kwargs,codigo', [
    ({'fechamento': (2, 1, 1)}, 'SL_PDF_FECHAMENTO_DE_ACORDOS_DIVERGENTE'),
    ({'por_pagina': 7, 'emissoes': {1: 'Emitido em 16/10/2026 10:00:00'}}, 'SL_PDF_EMISSOES_DIVERGENTES'),
    ({'paginacao': True}, 'SL_PDF_PAGINACAO_INESPERADA')])
def test_w002c_inconsistencias_encerram_a_leitura(kwargs, codigo):
    with pytest.raises(ErroLeitura) as e:
        LeitorSuperlogicaW002C('SUN VALLEY', '66').ler(financeiro(unidades(), ACORDOS, **kwargs), contexto=ctx())
    assert e.value.codigo == codigo


def test_w045a_sem_paginacao_loja_textual_e_endereco_em_tres_linhas():
    lote = LeitorSuperlogicaW045ASemPaginacao('SUN VALLEY', '66').ler(cadastro(), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('01', '0303'), ('01', 'LOJA'), ('02', '0203')]
    assert [p.nome for p in lote.pessoas] == ['PESSOA FICTICIA UM', 'PESSOA FICTICIA DOIS', 'EMPRESA FICTICIA']
    assert [r.codigo for r in lote.ressalvas].count('SL_CONTATO_NAO_ASSOCIAVEL') == 1


def test_conversao_somente_multas_acima_de_30_dias(tmp_path):
    r = analisar(financeiro(unidades(), ACORDOS), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='psv_ficticio',
                 destino=tmp_path, cadastro=cadastro(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    linhas = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    dividas = [l for l in linhas if l['VL_PARCELA']]
    # 0303 01: 40 dias (entra) e 10 dias (prazo); 0203 02: acordo misto fora, multa de 100 dias entra;
    # 0006 04: taxa condominial fora (só multas, régua).
    venc1, venc2 = REF - timedelta(days=40), REF - timedelta(days=100)
    assert sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA']) for l in dividas) == [
        (f'BLO01-UNI0303-{SUFIXO}', 'BLO01-UNI0303', f'COTA {venc1:%m/%Y} - 1', 392.65),
        (f'BLO02-UNI0203-{SUFIXO}', 'BLO02-UNI0203', f'COTA {venc2:%m/%Y} - 1', 285)]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in dividas} == {('LITORANEA GESTAO', SUFIXO)}
    assert [l['CPF'] for l in sorted(dividas, key=lambda l: l['CEDENTE'])] == [CPF, None]


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', financeiro(unidades(), ACORDOS)), 'cadastro': ('c.pdf', cadastro())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-15', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
