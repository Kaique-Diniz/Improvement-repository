"""Monte dos Pinheiros (IN HOUSE 2, uCondo): bloco impresso "BL 01"; só documentos fictícios."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.ucondo.test_monte_das_araucarias import linha_valores, relatorio as relatorio_ucondo
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'monte_dos_pinheiros'
NOME = 'Monte dos Pinheiros'
REF = date(2026, 10, 23)
SUFIXO = 'MONTE DOS PINHEIROS'
LOTES = (('BL 01', '1102', ('PESSOA FICTICIA', '529.982.247-25', '(16) 90000-0001', 'f@example.invalid'),
          [('Ref. Julho de 2026', '10/07/2026', linha_valores(400)),
           ('Acordo 77 - Parcela 1/6', '22/08/2026', linha_valores(150)),     # 62 dias
           ('Acordo 77 - Parcela 2/6', '23/08/2026', linha_valores(150))]),   # 61 dias: fora
         ('BL 02', '0106', ('EMPRESA FICTICIA', '11.222.333/0001-81', None, None),
          [('Ref. Junho de 2026', '10/06/2026', linha_valores(380))]))


def relatorio():
    return relatorio_ucondo(LOTES, nome=NOME, rotulo='Bloco {} apto {}')


def test_perfil_prazo_61_regua_538():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['exclusoes'], p['origem_regua']['linha'],
            p['ucondo_parcelas_acordo']) == ('ucondo_pdf', 'adm_in_house_2', [NOME], 61, [], 538, 'incluir')


def test_reconhece_pelo_nome_impresso_com_bloco_bl_espaco():
    assert reconhecer(relatorio())[0]['id'] == PERFIL


def test_conversao_bloco_bl_01_vira_bl01(tmp_path):
    r = analisar(relatorio(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='mdp_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['CEDENTE'], d['VENCIMENTO'].strftime('%Y-%m-%d'), d['VL_PARCELA']) for d in dividas) == [
        (f'BL01-UNI1102-{SUFIXO}', '2026-07-10', 400), (f'BL01-UNI1102-{SUFIXO}', '2026-08-22', 150),
        (f'BL02-UNI0106-{SUFIXO}', '2026-06-10', 380)]
    assert {d['CPF'] for d in dividas} == {'52998224725', '11222333000181'}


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
    assert not any('Pendente de confirmação' in r for r in PERFIS[PERFIL]['ressalvas'])
