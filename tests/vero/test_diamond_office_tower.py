"""Diamond Office Tower (LELLO, mesmo relatório do Vero, unidade sem bloco): somente documentos fictícios."""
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

PID = 'diamond_office_tower'
REF_LELLO = '2838 - DIAMOND OFFICE TOWER'
SUFIXO = 'CONDOMINIO EDIFICIO DIAMOND OFFICE TOWER'


def diamond(grupos=None):
    return financeiro(grupos if grupos is not None else [('000095', NOME, [recibo(dias=36)])], referencia=REF_LELLO)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_lello_prazo_35_linha_5():
    p = PERFIS[PID]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['referencia_lello']) == (
        'lello_vero', 'lello', 35, 5, REF_LELLO)


def test_reconhecimento_pela_referencia_impressa():
    perfil, _, leitor = reconhecer(diamond())
    assert (perfil['id'], leitor) == (PID, 'vero_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura):
        reconhecer(diamond(), perfil_informado='arbos_butanta')


def test_unidade_sem_bloco_preservada_e_contexto_lello_2_recusado():
    lote = LeitorVeroXLSX().ler(diamond(), contexto=ContextoLeitura(PERFIS[PID]['condominio_id'], 'lello', 'x', 'teste', PID))
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('', '000095')]
    with pytest.raises(ErroLeitura) as erro:
        LeitorVeroXLSX().ler(diamond(), contexto=ContextoLeitura(PERFIS[PID]['condominio_id'], 'lello_2', 'x', 'teste', PID))
    assert erro.value.codigo == 'VERO_CONTEXTO_DIVERGENTE'


def test_conversao_prazo_35_codigos_e_cota_sem_numero(tmp_path):
    raw = diamond([('000095', NOME, [recibo(900001, dias=50), recibo(900002, dias=36), recibo(900003, dias=35)])])
    r = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='diamond_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    linhas = linhas_xlsx(tmp_path)
    # 35 dias exatos não passam (> 35); o template não numera as cotas (NU_PARCELA continua numerada).
    assert [(l['NM_DIVIDA_CEDENTE'], l['NU_PARCELA']) for l in linhas] == [
        (f'COTA {REF - timedelta(days=50):%m/%Y}', 1), (f'COTA {REF - timedelta(days=36):%m/%Y}', 2)]
    l = linhas[0]
    assert (l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) == (
        f'BL00-UNI0095-{SUFIXO}', 'BL00-UNI0095', 'LELLO', SUFIXO)


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.xlsx', diamond())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
