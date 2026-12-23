"""HM Smart São Carlos - Condomínio II (IN HOUSE 2, uCondo): acordos com "Entrada"; só documentos fictícios."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.ucondo.test_monte_das_araucarias import linha_valores, relatorio as relatorio_ucondo
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'hm_smart_sao_carlos_ii'
NOME = 'Hm Smart Sao Carlos - Condominio Ii'
REF = date(2026, 10, 23)
SUFIXO = 'HM SMART SAO CARLOS-COND. II'
LOTES = (('A', '12', ('PESSOA FICTICIA', '529.982.247-25', '(16) 90000-0001', 'f@example.invalid'),
          [('Acordo 321 - Entrada', '10/08/2026', linha_valores(300)),
           ('Acordo 321 - Parcela 1/6', '10/09/2026', linha_valores(150)),     # 43 dias
           ('Acordo 321 - Parcela 2/6', '22/09/2026', linha_valores(150)),     # 31 dias: fora
           ('Ref. Julho de 2026', '10/07/2026', linha_valores(400))]),)


def relatorio():
    return relatorio_ucondo(LOTES, nome=NOME, rotulo='Bloco {} apto {}')


def test_perfil_prazo_31_regua_515_acordos_incluidos_e_distinto_do_hm_i():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['exclusoes'], p['origem_regua']['linha'],
            p['ucondo_parcelas_acordo']) == ('ucondo_pdf', 'adm_in_house_2', [NOME], 31, [], 515, 'incluir')
    assert PERFIS['hm_smart_sao_carlos_i']['condominio_id'] != p['condominio_id']


def test_reconhece_pelo_nome_impresso():
    assert reconhecer(relatorio())[0]['id'] == PERFIL


def test_conversao_prazo_31_com_entrada_e_parcelas(tmp_path):
    r = analisar(relatorio(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='hm2_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['COMPLEMENTO'], d['VENCIMENTO'].strftime('%Y-%m-%d'), d['VL_PARCELA']) for d in dividas) == [
        ('BLA-UNI0012', '2026-07-10', 400), ('BLA-UNI0012', '2026-08-10', 300), ('BLA-UNI0012', '2026-09-10', 150)]
    assert {d['CEDENTE'] for d in dividas} == {f'BLA-UNI0012-{SUFIXO}'}
    assert {(d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE']) for d in dividas} == {('IN HOUSE_2', 'HM SMART SAO CARLOS - CONDOMINIO II')}
    assert any('entrada' in d['NM_DIVIDA_CEDENTE'] for d in dividas)


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', relatorio())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-23', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
