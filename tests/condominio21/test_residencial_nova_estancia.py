"""Residencial Nova Estância (DOMO, Condomínio21): carta da DOMO e cadastro por unidade, "Microsoft: Print To PDF".

Somente fixtures fictícias: texto sintético desenhado com a fonte de teste e lido com o alfabeto de teste.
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
from .fixtures_domo import ADM_DOMO, CPF_PROP, NOME_SABIA, SACADO_SM, cadastro, componente, financeiro, unidade_cadastro
from .fixtures_vetorial import usar_alfabeto_teste, vetorizar

PERFIL = 'residencial_nova_estancia'
NOME = 'EDIFICIO RESIDENCIAL NOVA ESTANCIA'
BASE = date(2026, 10, 25)


@pytest.fixture
def alfabeto(monkeypatch):
    return usar_alfabeto_teste(monkeypatch)


def ctx():
    return ContextoLeitura('cond_domo_residencial_nova_estancia', 'adm_domo', 'x', 'teste', PERFIL)


def cota(mes, venc, valor='200.00'):
    return [componente(natureza='Taxa de Condomínio', mes=mes, venc=venc, valor=valor)]


def texto():
    return financeiro([('042', [(SACADO_SM, cota('06/2026', '25/06/2026') + cota('07/2026', '25/07/2026')
                                 + cota('08/2026', '25/08/2026'))]),
                       ('121', [(SACADO_SM, cota('08/2026', '24/08/2026', '442.12'))])], nome=NOME, base=BASE)


def relatorio():
    return vetorizar(texto())


def ficha():
    return vetorizar(cadastro([unidade_cadastro('042'), unidade_cadastro('121')], nome=NOME))


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_domo_prazo_61_linha_684():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['administradora_impressa'], p['aliases'], p['dias'],
            p['origem_regua']['linha'], p['exclusoes']) == (
        'condominio21', 'adm_domo', ADM_DOMO, [NOME], 61, 684, [])
    assert ('adm_domo', 'cond_domo_residencial_nova_estancia') in TEXTO_VETORIAL


def test_reconhece_vetorial_pelo_condominio_impresso(alfabeto):
    assert reconhecer(relatorio())[1:] == (PERFIL, LeitorCondominio21PDF.formato_id)
    assert reconhecer(ficha(), cadastro=True)[1:] == (PERFIL, LeitorUnidadesProprietariosC21.formato_id)


def test_le_unidade_numerica_textual_com_reconciliacao(alfabeto):
    lote = LeitorCondominio21PDF().ler(relatorio(), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('', '042'), ('', '121')]
    assert any(r.codigo == 'C21_TEXTO_VETORIAL_DECODIFICADO' for r in lote.ressalvas)
    assert [r.unidade for r in LeitorUnidadesProprietariosC21().ler(ficha(), contexto=ctx()).registros] == ['042', '121']


def test_texto_do_mesmo_relatorio_continua_lido():
    assert len(LeitorCondominio21PDF().ler(texto(), contexto=ctx()).boletos) == 4


def test_documento_de_outro_condominio_nao_e_lido_neste_contexto(alfabeto):
    with pytest.raises(ErroLeitura):
        LeitorCondominio21PDF().ler(vetorizar(financeiro([('042', [(SACADO_SM, cota('06/2026', '25/06/2026'))])],
                                                         nome=NOME_SABIA)), contexto=ctx())


def test_conversao_prazo_61_cota_numerada(alfabeto, tmp_path):
    r = analisar(relatorio(), PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='nes_ficticio', destino=tmp_path,
                 cadastro=ficha(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # Em 25/10: 25/08 tem 61 dias (fica fora); 24/08 tem 62 e entra.
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA']) for l in dividas] == [
        ('BL00-UNI0042-RESIDENCIAL NOVA ESTANCIA', 'COTA 06/2026 - 1', 200),
        ('BL00-UNI0042-RESIDENCIAL NOVA ESTANCIA', 'COTA 07/2026 - 2', 200),
        ('BL00-UNI0121-RESIDENCIAL NOVA ESTANCIA', 'COTA 08/2026 - 1', 442.12)]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['COMPLEMENTO'][:8], l['CPF']) for l in dividas} == {
        ('DOMO', 'RESIDENCIAL NOVA ESTANCIA', 'BL00-UNI', CPF_PROP.replace('.', '').replace('-', ''))}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_cadastro_vetoriais(alfabeto, tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', relatorio()), 'cadastro': ('c.pdf', ficha())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-08-26', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
