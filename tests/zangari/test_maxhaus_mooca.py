"""Condomínio Maxhaus Mooca (SELL, Relação Analítica de Pendentes 0491): somente documentos fictícios."""
from decimal import Decimal
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from tests.zangari import fixtures
from .fixtures import CPF, EMITIDO, recibo, unidade

PERFIL = 'maxhaus_mooca'
COTA = (('1', 'CONDOMINIO', '500.00'),)


@pytest.fixture
def relatorio(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condomínio: 0491 - CONDOMÍNIO MAXHAUS MC')
    return fixtures.relatorio


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_sell',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_zangari_sell_prazo_30_linha_532():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['dias'], p['origem_regua']['linha']) == (
        'zangari_pdf', 'adm_sell', '491', 30, 532)
    assert p['exclusoes'] == []


def test_reconhecimento_pelo_codigo_e_nome_impressos(relatorio):
    perfil, codigo, leitor = reconhecer(relatorio([unidade('000051', bloco='1')]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '0491', 'zangari_pendentes_pdf_v1')
    with pytest.raises(ErroLeitura):
        reconhecer(relatorio([unidade('000051', bloco='1')]), cadastro=True)


@pytest.mark.parametrize('bloco,numero,cedente,complemento', [
    ('1', '000051', '0000511000051180', 'BL01-UNI0051'), ('2', '000023', '0000232000023180', 'BL02-UNI0023'),
    ('0', 'VG0121', 'VG01210VG0121180', 'BL00-UNIVG0121')])
def test_codigos_da_tabela_documental(bloco, numero, cedente, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_sell') == (cedente, complemento)


@pytest.mark.parametrize('bloco,numero', [('1', '009999'), ('3', '000051'), ('1', '000222')])
def test_unidade_sem_codigo_regular_nao_e_codificada(bloco, numero):
    # 000222 só tem código irregular nos templates de 2025: fica fora da tabela.
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_sell')


def test_conversao_prazo_30_acordo_incluido_e_rotulo_pelo_vencimento(tmp_path, relatorio):
    raw = relatorio([unidade('000051', [recibo('1000001', dias=31, itens=COTA), recibo('1000002', dias=45, marca='A', itens=COTA),
                                        recibo('1000003', dias=30, itens=COTA)], bloco='1', contatos=())],
                    tipos={'Acordo': (1, Decimal('500.00'))})
    r = analisar(raw, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='mooca_ficticio',
                 destino=tmp_path, cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    venc = lambda d: EMITIDO.fromordinal(EMITIDO.toordinal() - d)
    dividas = linhas_xlsx(tmp_path)
    # 30 dias exatos não passam (> 30); a marca A (Acordo) entra pelo prazo.
    assert [l['NM_DIVIDA_CEDENTE'] for l in dividas] == [f'COTA {venc(45):%m/%Y} - 1', f'COTA {venc(31):%m/%Y} - 2']
    l = dividas[0]
    assert (l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) == (
        '0000511000051180', 'BL01-UNI0051', 'SELL', 'MAXHAUS MOOCA')
    assert (l['NOME'], l['CPF']) == ('PESSOA FICTICIA DEVEDORA', CPF)


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio, relatorio):
    raw = relatorio([unidade('000051', [recibo('1000001', dias=31, itens=COTA)], bloco='1', contatos=())])
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMITIDO.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('p.pdf', raw)})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
