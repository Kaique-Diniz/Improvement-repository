"""Parque Monte Olimpo (DOMO, Condomínio21): relatório e cadastro "Microsoft: Print To PDF" (texto em contornos).

Somente fixtures fictícias: o texto sintético é desenhado com uma fonte de teste e lido com o alfabeto de teste.
"""
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers import pdf_vetorial
from conversor.readers.condominio21_pdf import LeitorCondominio21PDF, identificar
from conversor.readers.condominio21_unidades import LeitorUnidadesProprietariosC21, identificar as identificar_cadastro
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures_domo import (ADM_DOMO, CPF_PROP, NOME_ECO, NOME_MOL, NOME_SABIA, SACADO_SM, cadastro, cadastro_blocos,
                            componente, financeiro, unidade_cadastro_apto)
from .fixtures_vetorial import VERSAO_TESTE, alfabeto_teste, usar_alfabeto_teste, vetorizar

PERFIL = 'parque_monte_olimpo'
BASE = date(2026, 10, 19)


@pytest.fixture
def alfabeto(monkeypatch):
    return usar_alfabeto_teste(monkeypatch)


def ctx(cond='cond_domo_parque_monte_olimpo'):
    return ContextoLeitura(cond, 'adm_domo', 'x', 'teste', PERFIL)


def taxa(mes, venc, valor='297.16', parcela='13/16'):
    return [componente(natureza=f'Taxa de Condomínio ({parcela})', mes=mes, venc=venc, valor=valor)]


def multa(mes, venc, valor='208.74', parcela='12/16'):
    return [componente(natureza=f'Multa ({parcela})', mes=mes, venc=venc, valor=valor)]


def texto():
    return financeiro([('02-202', [(SACADO_SM, multa('05/2023', '14/05/2023') + taxa('05/2023', '14/05/2023', '88.42', '12/16')
                                    + taxa('06/2023', '14/06/2023'))]),
                       ('05-101', [(SACADO_SM, taxa('10/2026', '06/10/2026', '229.70', '08/10'))]),
                       ('03-303', [(SACADO_SM, taxa('07/2026', '06/07/2026', '100.00', '05/10'))])], nome=NOME_MOL, base=BASE)


def relatorio():
    return vetorizar(texto())


def ficha():
    return vetorizar(cadastro_blocos([unidade_cadastro_apto('02-202'), unidade_cadastro_apto('03-303'),
                                      unidade_cadastro_apto('05-101')]))


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_domo_prazo_31_linha_609_somente_unidades_da_regua():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['administradora_impressa'], p['aliases'], p['dias'],
            p['origem_regua']['linha']) == ('condominio21', 'adm_domo', ADM_DOMO, [NOME_MOL], 31, 609)
    (exclusao,) = p['exclusoes']
    assert exclusao['tipo'] == 'nao' and exclusao['condicao']['condicoes'] == [
        {'tipo': 'unidade_original', 'bloco': '02', 'unidade': '202'},
        {'tipo': 'unidade_original', 'bloco': '05', 'unidade': '101'}]


def test_alfabeto_real_versionado_e_coerente():
    versao, por_estrutura = pdf_vetorial.alfabeto()
    assert versao == 'print_to_pdf_arial@3'
    protos = [p for lista in por_estrutura.values() for p in lista]
    assert len(protos) >= 256
    for est, w, h, dy, grade, rotulo in protos:
        # Rótulo de um caractere, 'Il' (mesmo desenho) ou par sobreposto pela fonte (ex.: 'AT').
        assert rotulo and len(rotulo) <= 2 and not rotulo.isspace() and grade and len({len(r) for r in grade}) == 1


def test_resolver_i_maiusculo_e_l_minusculo():
    assert pdf_vetorial._resolver('Ilnadimplência') == 'Inadimplência'
    assert pdf_vetorial._resolver('MuIlta') == 'Multa'
    assert pdf_vetorial._resolver('CIlasse') == 'Classe'
    assert pdf_vetorial._resolver('IlLHA') == 'ILHA'


def test_decodifica_as_mesmas_partes_do_texto(alfabeto):
    from conversor.readers.condominio21_pdf import _pontos
    original = sorted(p for pi, total, partes in _pontos(texto()) for p in partes if not p[2].startswith('Condomínio21'))
    decodificado = sorted(p for pi, total, partes in pdf_vetorial.partes(relatorio()) for p in partes
                          if not p[2].startswith(('Condomínio21', '(SQL', '- Group')))
    assert [(round(x, 1), t) for x, y, t in decodificado] == [(round(x, 1), t) for x, y, t in original]


def test_identifica_e_le_com_reconciliacao(alfabeto):
    assert identificar(relatorio()) == (ADM_DOMO, NOME_MOL)
    assert identificar_cadastro(ficha()) == (ADM_DOMO, NOME_MOL)
    lote = LeitorCondominio21PDF().ler(relatorio(), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('02', '202'), ('03', '303'), ('05', '101')]
    assert sum(b.composicao.total_original for b in lote.boletos) == Decimal('924.02')
    # Um boleto por natureza no mesmo Mês Ref/vencimento: 05/2023 vira Multa + Taxa.
    assert sorted((b.vencimento.isoformat(), b.composicao.itens[0].descricao_original, str(b.composicao.total_original))
                  for b in lote.boletos if b.vencimento.year == 2023) == [
        ('2023-05-14', 'Multa (12/16)', '208.74'), ('2023-05-14', 'Taxa de Condomínio (12/16)', '88.42'),
        ('2023-06-14', 'Taxa de Condomínio (13/16)', '297.16')]
    (nota,) = [r for r in lote.ressalvas if r.codigo == 'C21_TEXTO_VETORIAL_DECODIFICADO']
    assert (nota.gravidade, nota.valores_originais) == ('informativo', (VERSAO_TESTE,))
    assert any(r.codigo == 'C21_FECHAMENTO_RECONCILIADO' for r in lote.ressalvas)


def test_cadastro_com_bloco_e_unidade_bloco_hifen(alfabeto):
    lote = LeitorUnidadesProprietariosC21().ler(ficha(), contexto=ctx())
    assert [r.unidade for r in lote.registros] == ['02-202', '03-303', '05-101']
    assert all(r.documento is not None for r in lote.registros)


def test_texto_do_mesmo_relatorio_continua_lido():
    lote = LeitorCondominio21PDF().ler(texto(), contexto=ctx())
    assert len(lote.boletos) == 5 and not any(r.codigo == 'C21_TEXTO_VETORIAL_DECODIFICADO' for r in lote.ressalvas)


def test_glifo_desconhecido_encerra_a_leitura():
    # Alfabeto real: a fonte sintética não corresponde a nenhum protótipo; nada é adivinhado.
    with pytest.raises(ErroLeitura) as e:
        LeitorCondominio21PDF().ler(relatorio(), contexto=ctx())
    assert e.value.codigo == 'VETORIAL_GLIFO_NAO_RECONHECIDO'


def test_glifo_ambiguo_encerra_a_leitura(monkeypatch):
    versao, por_estrutura = alfabeto_teste()
    (est, protos), = [(k, v) for k, v in por_estrutura.items() if v[0][-1] == '2']
    por_estrutura[est] = protos + [protos[0][:-1] + ('Z',)]
    usar_alfabeto_teste(monkeypatch, (versao, por_estrutura))
    with pytest.raises(ErroLeitura) as e:
        LeitorCondominio21PDF().ler(relatorio(), contexto=ctx())
    assert e.value.codigo == 'VETORIAL_GLIFO_NAO_RECONHECIDO'


def test_vetorial_de_condominio_nao_autorizado_e_recusado(alfabeto):
    for nome, cond in ((NOME_SABIA, 'cond_domo_lotes_recanto_do_sabia'), (NOME_ECO, 'cond_domo_eco_residence_jardim_gibertoni')):
        doc = vetorizar(financeiro([('101', [(SACADO_SM, taxa('06/2026', '20/06/2026'))])], nome=nome))
        with pytest.raises(ErroLeitura) as e:
            identificar(doc)
        assert e.value.codigo == 'C21_PDF_NAO_EXTRAIVEL'
        with pytest.raises(ErroLeitura) as e:
            LeitorCondominio21PDF().ler(doc, contexto=ctx(cond))
        assert e.value.codigo == 'C21_PDF_NAO_EXTRAIVEL'
    with pytest.raises(ErroLeitura):
        identificar_cadastro(vetorizar(cadastro(nome=NOME_SABIA)))


def test_reconhece_pelo_condominio_impresso(alfabeto):
    assert reconhecer(relatorio())[1:] == (PERFIL, LeitorCondominio21PDF.formato_id)
    assert reconhecer(ficha(), cadastro=True)[1:] == (PERFIL, LeitorUnidadesProprietariosC21.formato_id)


def test_lancamentos_repetidos_da_mesma_natureza_somados(alfabeto):
    doc = vetorizar(financeiro([('02-202', [(SACADO_SM, taxa('06/2023', '14/06/2023', '28.35') + taxa('06/2023', '14/06/2023', '86.58')
                                             + taxa('06/2023', '14/06/2023', '182.23'))])], nome=NOME_MOL, base=BASE))
    (boleto,) = LeitorCondominio21PDF().ler(doc, contexto=ctx()).boletos
    assert (len(boleto.composicao.itens), boleto.composicao.total_original) == (3, Decimal('297.16'))


def test_conversao_prazo_31_somente_unidades_da_regua(alfabeto, tmp_path):
    r = analisar(relatorio(), PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='mol_ficticio', destino=tmp_path,
                 cadastro=ficha(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 05-101 vence em 06/10 (13 dias em 19/10): fora do prazo; 03-303 fora da régua ("somente 02-202 e 05-101").
    # Natureza impressa literal, sem sufixo, uma linha por natureza (decisão do responsável em 21/12/2026).
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA'], l['NU_PARCELA']) for l in dividas] == [
        ('BL02-UNI0202-PARQUE MONTE OLIMPO', 'Multa (12/16)', 208.74, 1),
        ('BL02-UNI0202-PARQUE MONTE OLIMPO', 'Taxa de Condomínio (12/16)', 88.42, 2),
        ('BL02-UNI0202-PARQUE MONTE OLIMPO', 'Taxa de Condomínio (13/16)', 297.16, 3)]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['COMPLEMENTO'], l['CPF']) for l in dividas} == {
        ('DOMO', NOME_MOL, 'BL02-UNI0202', CPF_PROP.replace('.', '').replace('-', ''))}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_aceita_vetorial_autorizado(alfabeto, tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', relatorio()), 'cadastro': ('c.pdf', ficha())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_http_recusa_vetorial_nao_autorizado(alfabeto, tmp_path):
    doc = vetorizar(financeiro([('101', [(SACADO_SM, taxa('06/2026', '20/06/2026'))])], nome=NOME_ECO))
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', doc)})
    assert (r.status_code, r.json()['detail']) == (422, 'DOCUMENTO_NAO_EXTRAIVEL_COM_SEGURANCA')


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-10-19', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
