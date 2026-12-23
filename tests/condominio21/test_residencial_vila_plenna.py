"""Residencial Vila Plenna (DOMO, Condomínio21): unidade "01-14", cadastro com blocos 01/02 e garagens "GA".

Somente fixtures fictícias: texto sintético desenhado com a fonte de teste ("Print To PDF") e alfabeto de teste.
"""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.condominio21_pdf import LeitorCondominio21PDF, TEXTO_VETORIAL
from conversor.readers.condominio21_unidades import LeitorUnidadesProprietariosC21
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures_domo import ADM_DOMO, CPF_PROP, SACADO_SM, cadastro_blocos, componente, financeiro, unidade_cadastro_apto
from .fixtures_vetorial import usar_alfabeto_teste, vetorizar

PERFIL = 'residencial_vila_plenna'
NOME = 'RESIDENCIAL VILA PLENNA'
BASE = date(2026, 9, 18)


@pytest.fixture
def alfabeto(monkeypatch):
    return usar_alfabeto_teste(monkeypatch)


def ctx():
    return ContextoLeitura('cond_domo_residencial_vila_plenna', 'adm_domo', 'x', 'teste', PERFIL)


def cota(mes, venc, valor='330.96'):
    return [componente(natureza='Taxa de Condomínio', mes=mes, venc=venc, valor=valor),
            componente(natureza='Fundo de Reserva', mes=mes, venc=venc, valor='16.55')]


def texto(unidades=None):
    return financeiro(unidades or [('01-14', [(SACADO_SM, cota('07/2026', '15/07/2026') + cota('08/2026', '15/08/2026')
                                                 + cota('08/2026', '18/08/2026'))]),
                                   ('01-63', [(SACADO_SM, cota('06/2026', '15/06/2026'))]),
                                   ('02-04', [(SACADO_SM, cota('07/2026', '15/07/2026', '335.46'))])], nome=NOME, base=BASE)


def ficha():
    return vetorizar(cadastro_blocos([unidade_cadastro_apto('01-14'), unidade_cadastro_apto('01-63'),
                                      unidade_cadastro_apto('02-04'), unidade_cadastro_apto('GA-023')], nome=NOME))


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_domo_prazo_31_linha_652_outro_juridico():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['administradora_impressa'], p['aliases'], p['dias'],
            p['origem_regua']['linha']) == ('condominio21', 'adm_domo', ADM_DOMO, [NOME], 31, 652)
    assert p['exclusoes'] == [{'id': 'residencial_vila_plenna_outro_juridico', 'tipo': 'qualquer',
                               'condicoes': [{'tipo': 'unidade_original', 'bloco': '01', 'unidade': '63'}]}]
    assert ('adm_domo', 'cond_domo_residencial_vila_plenna') in TEXTO_VETORIAL


def test_reconhece_vetorial_pelo_condominio_impresso(alfabeto):
    assert reconhecer(vetorizar(texto()))[1:] == (PERFIL, LeitorCondominio21PDF.formato_id)
    assert reconhecer(ficha(), cadastro=True)[1:] == (PERFIL, LeitorUnidadesProprietariosC21.formato_id)


def test_unidade_bloco_hifen_dois_digitos(alfabeto):
    lote = LeitorCondominio21PDF().ler(vetorizar(texto()), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('01', '14'), ('01', '63'), ('02', '04')]


def test_garagem_no_relatorio_nao_e_documentada():
    with pytest.raises(ErroLeitura) as e:
        LeitorCondominio21PDF().ler(texto([('GA-023', [(SACADO_SM, cota('07/2026', '15/07/2026'))])]), contexto=ctx())
    assert e.value.codigo == 'C21_UNIDADE_NAO_DOCUMENTADA'


def test_cadastro_com_bloco_de_garagens_preservado(alfabeto):
    registros = LeitorUnidadesProprietariosC21().ler(ficha(), contexto=ctx()).registros
    assert [r.unidade for r in registros] == ['01-14', '01-63', '02-04', 'GA-023']


def test_conversao_prazo_31_exclui_outro_juridico(alfabeto, tmp_path):
    r = analisar(vetorizar(texto()), PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='vpl_ficticio',
                 destino=tmp_path, cadastro=ficha(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 15/08 tem 34 dias em 18/09 (> 31); 18/08 tem 31 e fica fora; 01-63 fora pela régua (outro jurídico).
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA']) for l in dividas] == [
        ('BL01-UNI0014-RESIDENCIAL VILA PLENNA', 'COTA 07/2026 - 1', 347.51),
        ('BL01-UNI0014-RESIDENCIAL VILA PLENNA', 'COTA 08/2026 - 2', 347.51),
        ('BL02-UNI0004-RESIDENCIAL VILA PLENNA', 'COTA 07/2026 - 1', 352.01)]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['CPF']) for l in dividas} == {
        ('DOMO', NOME, CPF_PROP.replace('.', '').replace('-', ''))}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_cadastro_vetoriais(alfabeto, tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', vetorizar(texto())), 'cadastro': ('c.pdf', ficha())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-09-18', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
