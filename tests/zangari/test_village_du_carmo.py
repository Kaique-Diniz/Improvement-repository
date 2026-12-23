"""Village du Carmo (CONAC, Relação Analítica de Pendentes 2071 em XLSX): variante XLSX do leitor ZANGARI, prazo 60,
BL00-UNI####-CONDOMINIO DO EDIFICIO VILLAGE DU CA (literal do template, nome cortado; 49 caracteres), COTA MM/AAAA sem
" - N". Somente planilhas fictícias."""
from datetime import date, timedelta
import json

import pytest
from fastapi.testclient import TestClient

from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from tests.zangari.test_ouro_branco import COTA, _unidade as _unidade_ouro, linhas_xlsx, planilha, recibo, unidade

PERFIL = 'village_du_carmo'
REF = date(2026, 10, 15)  # recibo() conta os dias a partir de 15/10/2026
CEDENTE = 'CONDOMINIO DO EDIFICIO VILLAGE DU CA'


def _relatorio(**kw):
    return planilha([unidade('101', [recibo('2000001', 61, COTA), recibo('2000002', 60, COTA, marca='AE')]),
                     unidade('302', [recibo('2000003', 90, COTA)], contatos=())],
                    codigo='2071', nome='Village Du Carmo', **kw)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    return _unidade_ouro(bloco, numero).model_copy(update={'condominio_id': PERFIS[PERFIL]['condominio_id']})


def test_perfil_zangari_conac_prazo_60_linha_619_sem_exclusoes():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['dias'], p['origem_regua']['linha'],
            p['exclusoes']) == ('zangari_pdf', 'adm_conac', '2071', 60, 619, [])
    s = _perfil_saida()
    assert (s.sufixo_cedente, s.sufixo_parcela_vencimento, s.produto) == (
        CEDENTE, False, 'CONDOMINIO DO EDIFICIO VILLAGE DU CARMO')


def test_reconhecimento_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_relatorio())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '2071', 'zangari_pendentes_xlsx_v1')


@pytest.mark.parametrize('kw', [{'codigo': '2072'}, {'nome': 'Village Du Carmo II'}])
def test_identidade_divergente_nao_e_reconhecida(kw):
    raw = planilha([unidade('101', [recibo('2000001', 61, COTA)])], **{'codigo': '2071', 'nome': 'Village Du Carmo', **kw})
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(raw)
    assert erro.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'


@pytest.mark.parametrize('numero,complemento', [('101', 'BL00-UNI0101'), ('1204', 'BL00-UNI1204')])
def test_codigo_literal_do_template_com_nome_cortado(numero, complemento):
    cedente, compl = _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_conac')
    assert (cedente, compl) == (f'{complemento}-{CEDENTE}', complemento) and len(cedente) == 49


@pytest.mark.parametrize('bloco,numero', [('1', '101'), ('0', 'LOJA'), ('0', '12345')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_conac')


def test_conversao_prazo_60_marcas_incluidas(tmp_path):
    r = analisar(_relatorio(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vdc_ficticio', destino=tmp_path,
                 cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = linhas_xlsx(tmp_path)
    v = lambda d: REF - timedelta(days=d)
    # 61 e 90 dias passam (> 60), 60 não; a marca J/AE fica só na auditoria.
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [
        (f'BL00-UNI0101-{CEDENTE}', f'COTA {v(61):%m/%Y}'), (f'BL00-UNI0302-{CEDENTE}', f'COTA {v(90):%m/%Y}')]
    assert (dividas[0]['NM_CEDENTE_CEDENTE'], dividas[0]['PRODUTO_CEDENTE']) == (
        'CONAC IMOVEIS', 'CONDOMINIO DO EDIFICIO VILLAGE DU CARMO')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('RelPendentes.xlsx', _relatorio())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-10-15', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
