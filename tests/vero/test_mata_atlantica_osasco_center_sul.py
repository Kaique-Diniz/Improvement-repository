"""Res Mata Atlântica Osasco Center Sul (LELLO, lojas sem bloco): somente documentos fictícios."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import NOME, REF, financeiro, recibo

PID = 'mata_atlantica_osasco_center_sul'
CID = 'cond_lello_mata_atlantica_osasco_center_sul'
REF_LELLO = '5895 - RES MATA ATLANTICA RES-OSASCO CENTER SUL'
SUFIXO = 'MATA ATLANTICA - OSASCO CENTER SUL'


def osasco(grupos=None):
    return financeiro(grupos if grupos is not None else [('000005', NOME, [recibo(dias=91)])], referencia=REF_LELLO)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_lello_prazo_90_linha_286_sem_exclusao():
    p = PERFIS[PID]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['referencia_lello'], p['exclusoes']) == (
        'lello_vero', 'lello', 90, 286, REF_LELLO, [])


def test_reconhecimento_distinto_do_residencial():
    perfil, _, _ = reconhecer(osasco())
    assert perfil['id'] == PID
    perfil, _, _ = reconhecer(financeiro([('100016', NOME, [recibo()])], referencia='5894 - RESERVA MATA ATLANTICA RESIDENCIAL'))
    assert perfil['id'] == 'reserva_mata_atlantica'


@pytest.mark.parametrize('codigo', ['00005', 'L00005', '1000005'])
def test_loja_fora_da_gramatica_bloqueia(codigo):
    with pytest.raises(ErroLeitura) as erro:
        LeitorVeroXLSX().ler(osasco([(codigo, NOME, [recibo()])]), contexto=ContextoLeitura(CID, 'lello', 'x', 'teste', PID))
    assert erro.value.codigo == 'VERO_UNIDADE_INVALIDA_OU_DUPLICADA'


def test_conversao_prazo_90_codigos_cota_e_multa(tmp_path):
    raw = osasco([('000005', NOME, [recibo(900001, dias=120), recibo(900002, dias=91), recibo(900003, dias=90),
                                    recibo(900004, dias=100, componentes=[(1, 'MULTA FICTICIA', '50.00')])])])
    r = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='osasco_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    linhas = linhas_xlsx(tmp_path)
    assert {(l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in linhas} == {
        (f'BL00-UNI0005-{SUFIXO}', 'BL00-UNI0005', 'LELLO', 'RES MATA ATLANTICA RES-OSASCO CENTER SUL')}
    assert [l['NM_DIVIDA_CEDENTE'] for l in linhas] == [
        f'COTA {REF - timedelta(days=120):%m/%Y} - 1', f'MULTA {REF - timedelta(days=100):%m/%Y} - 2',
        f'COTA {REF - timedelta(days=91):%m/%Y} - 3']


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.xlsx', osasco())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'NAO_EXECUTADA')
