"""Tricolor (CONAC, Relação Analítica de Pendentes 1922 em PDF): prazo 30, BL00-UNI####-TRICOLOR, COTA MM/AAAA - N
numerada por unidade. Somente documentos fictícios."""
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
from .fixtures import EMITIDO, recibo, unidade

PERFIL = 'tricolor'
COTA = (('1', 'Cota condominial 10/2026', '800.00'), ('10', 'Fundo de reserva 10/2026', '80.00'))


@pytest.fixture
def relatorio(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condominio: 1922 - Tricolor')
    return fixtures.relatorio


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_conac',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2) if r[29].value]


def test_perfil_zangari_conac_prazo_30_linha_73():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['dias'], p['origem_regua']['linha'],
            p['exclusoes']) == ('zangari_pdf', 'adm_conac', '1922', 30, 73, [])
    s = _perfil_saida()
    assert (s.sufixo_cedente, s.produto, s.rotulo_divida, s.sufixo_parcela_vencimento) == (
        'TRICOLOR', 'TRICOLOR', 'vencimento_apresentacao', True)


def test_reconhecimento_pelo_codigo_e_nome_impressos(relatorio):
    perfil, codigo, leitor = reconhecer(relatorio([unidade('901')]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1922', 'zangari_pendentes_pdf_v1')


def test_relatorio_nao_e_aceito_como_cadastro(relatorio):
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(relatorio([unidade('901')]), cadastro=True)
    assert erro.value.codigo == 'ZGR_RELATORIO_DE_PENDENTES_NAO_E_CADASTRO'


@pytest.mark.parametrize('numero,complemento', [('901', 'BL00-UNI0901'), ('1204', 'BL00-UNI1204'), ('0101', 'BL00-UNI0101')])
def test_codigos_do_template(numero, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_conac') == (
        f'{complemento}-TRICOLOR', complemento)


@pytest.mark.parametrize('bloco,numero', [('1', '901'), ('0', 'LOJA'), ('0', '12345')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_conac')


def test_conversao_prazo_30_numerada_por_unidade(tmp_path, relatorio):
    raw = relatorio([unidade('901', [recibo('1000001', dias=90, itens=COTA, marca='J'), recibo('1000002', dias=31, itens=COTA),
                                     recibo('1000003', dias=30, itens=COTA)]),
                     unidade('903', [recibo('1000004', dias=45, itens=COTA, marca='AE')], contatos=())],
                    tipos={'Jurídico': (1, sum(v for _, _, v in recibo(itens=COTA)['itens'])),
                           'Acordo ExtraJudicial': (1, sum(v for _, _, v in recibo(itens=COTA)['itens']))})
    r = analisar(raw, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='tri_ficticio', destino=tmp_path,
                 cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    venc = lambda d: EMITIDO.fromordinal(EMITIDO.toordinal() - d)
    # 31 dias passa e 30 não (> 30); marcas J e AE só na auditoria; " - N" por unidade em ordem de vencimento.
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in linhas_xlsx(tmp_path)] == [
        ('BL00-UNI0901-TRICOLOR', f'COTA {venc(90):%m/%Y} - 1'), ('BL00-UNI0901-TRICOLOR', f'COTA {venc(31):%m/%Y} - 2'),
        ('BL00-UNI0903-TRICOLOR', f'COTA {venc(45):%m/%Y} - 1')]


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio, relatorio):
    raw = relatorio([unidade('901', [recibo('1000001', dias=31, itens=COTA)], contatos=())])
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMITIDO.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('RelPendentes.pdf', raw)})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-12-05', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
