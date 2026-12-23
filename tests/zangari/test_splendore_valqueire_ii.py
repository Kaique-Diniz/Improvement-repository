"""Splendore Valqueire II (CONAC, Relação Analítica de Pendentes 1901 em XLSX): prazo 30, exclusão das unidades
502/503 do bloco 2 (outro jurídico) e dos vencimentos anteriores a 01/02/2024 (garantidora), BL0{bloco}-UNI####
-Splendore Valqueire II e a área "Lazer" pelo código legado BL00-UNILAZER. Somente planilhas fictícias."""
from datetime import date, timedelta
import json

import pytest
from fastapi.testclient import TestClient

from conversor.domain.billing_rules import PredicadoVencimento
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from tests.zangari.test_ouro_branco import COTA, _unidade as _unidade_ouro, linhas_xlsx, planilha, recibo, unidade

PERFIL = 'splendore_valqueire_ii'
BASE = date(2026, 10, 15)  # recibo() conta os dias a partir de 15/10/2026
REF = date(2026, 10, 10)
SUFIXO = 'Splendore Valqueire II'


def _relatorio(**kw):
    dias_antes_de_2024 = (BASE - date(2024, 1, 10)).days
    return planilha([
        unidade('101', [recibo('3000001', 36, COTA), recibo('3000002', 35, COTA, marca='A'),
                        recibo('3000003', dias_antes_de_2024, COTA, marca='J')], bloco='1'),
        unidade('502', [recibo('3000004', 90, COTA, marca='J')], bloco='2', contatos=()),
        unidade('503', [recibo('3000005', 90, COTA)], bloco='2', contatos=()),
        unidade('Lazer', [recibo('3000006', 60, (('1', 'Consumo de agua', 100.0),)),
                          recibo('3000007', 60, (('2', 'Consumo de gas', 50.0),))], bloco='0', contatos=())],
        codigo='1901', nome='Splendore Valqueire II', **kw)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    return _unidade_ouro(bloco, numero).model_copy(update={'condominio_id': PERFIS[PERFIL]['condominio_id']})


def test_perfil_prazo_30_linha_293_e_exclusoes_da_regua():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['dias'], p['origem_regua']['linha']) == (
        'zangari_pdf', 'adm_conac', '1901', 30, 293)
    juridico, garantidora = p['exclusoes']
    assert {(c['bloco'], c['unidade']) for c in juridico['condicoes']} == {('2', '502'), ('2', '503')}
    assert (garantidora['tipo'], garantidora['operador'], garantidora['valor']) == ('vencimento', 'lt', '2024-02-01')


def test_predicado_de_vencimento_exige_data_valida():
    assert PredicadoVencimento.model_validate({'tipo': 'vencimento', 'operador': 'lt', 'valor': '2024-02-01'}).valor == date(2024, 2, 1)
    with pytest.raises(ValueError):
        PredicadoVencimento.model_validate({'tipo': 'vencimento', 'operador': 'lt', 'valor': '01/02/2024'})


def test_reconhecimento_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_relatorio())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1901', 'zangari_pendentes_xlsx_v1')


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('1', '101', 'BL01-UNI0101'), ('2', '503', 'BL02-UNI0503'), ('3', '502', 'BL03-UNI0502'), ('0', 'Lazer', 'BL00-UNILAZER')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_conac') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('4', '101'), ('0', '101'), ('0', 'LAZER'), ('1', 'Lazer'), ('1', '12345')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_conac')


def test_conversao_prazo_30_outro_juridico_e_garantidora_excluidos(tmp_path):
    r = analisar(_relatorio(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='spv_ficticio', destino=tmp_path,
                 cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    v = lambda d: BASE - timedelta(days=d)
    assert (REF - v(36)).days == 31 and (REF - v(35)).days == 30
    dividas = linhas_xlsx(tmp_path)
    # 31 dias passa e 30 não; 502/503 do bloco 2 e o recibo de 2023 ficam fora; cada recibo do Lazer é uma dívida.
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA']) for l in dividas] == [
        (f'BL01-UNI0101-{SUFIXO}', f'COTA {v(36):%m/%Y}', 440),
        (f'BL00-UNILAZER-{SUFIXO}', f'COTA {v(60):%m/%Y}', 100), (f'BL00-UNILAZER-{SUFIXO}', f'COTA {v(60):%m/%Y}', 50)]
    assert (dividas[0]['NM_CEDENTE_CEDENTE'], dividas[0]['PRODUTO_CEDENTE']) == ('CONAC IMOVEIS', SUFIXO)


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
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-10-10', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
