"""Condomínio Vista Parque Villa Lobos (SELL): relatório analítico de pendentes em PDF, sem cadastro; só fictícios."""
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.analitico_fixtures import fechamento, recibo, relatorio, total_recibo, total_unidade, unidade, valores as v
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'vista_parque_villa_lobos'
REF = date(2026, 10, 15)
NOME = 'CONDOMINIO VISTA PARQUE VILLA LOBO'


def _fin(codigo='0462', nome=NOME):
    # Unidade 0072: cotas de 09/09 (36 dias, > 35) e 10/09 (35 dias, fora); unidade 0021: 10/08.
    paginas = [[unidade('0', '0072'),
                recibo('90000001', '09/09/2026', '1', 'COND. SET/26', v('100,00')),
                total_recibo(v('100,00')),
                recibo('90000002', '10/09/2026', '1', 'COND. SET/26', v('100,00')),
                total_recibo(v('100,00')), total_unidade(v('200,00')),
                unidade('0', '0021', 'OUTRO TITULAR FICTICIO', '000.000.002-72'),
                recibo('90000003', '10/08/2026', '1', 'COND. AGO/26', v('100,00')),
                total_recibo(v('100,00')), total_unidade(v('100,00')),
                *fechamento(2, v('300,00'), ())]]
    return relatorio(paginas, codigo=codigo, nome=nome)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_sell',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_sell_prazo_35_linha_477():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['codigo_origem_documentado'],
            p['integracao_status']) == ('bbz_exp04', 'adm_sell', 35, 477, '462', 'APROVADA')
    assert p['exclusoes'] == []


def test_reconhece_pelo_codigo_e_nome_truncado_impressos():
    perfil, codigo, _ = reconhecer(_fin())
    assert perfil['id'] == PERFIL


@pytest.mark.parametrize('numero,cedente,complemento', [('0072', 'BL-UNI0072-VISTA PARQUE VILLA LOBOS', 'BL-UNI0072'),
                                                        ('72', 'BL-UNI0072-VISTA PARQUE VILLA LOBOS', 'BL-UNI0072')])
def test_codigos_do_template(numero, cedente, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_sell') == (cedente, complemento)


def test_conversao_prazo_35_sem_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vista_ficticio',
                 destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    # 36 dias e 66 dias passam; 35 não (> 35). A unidade 72 ("outro jurídico") não é excluída.
    assert r['resumo']['elegivel'] == 2 and r['resumo']['nao_elegivel'] == 1


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('p.pdf', _fin())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_conversao_usa_codigos_do_template_com_integracao_aprovada(tmp_path):
    from openpyxl import load_workbook
    analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vista_ficticio',
             destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    w = load_workbook(next(tmp_path.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    linhas = [dict(zip(valores[0], v)) for v in valores[1:] if v[29]]
    assert sorted((l['CEDENTE'], l['NM_CEDENTE_CEDENTE']) for l in linhas) == [
        ('BL-UNI0021-VISTA PARQUE VILLA LOBOS', 'SELL'), ('BL-UNI0072-VISTA PARQUE VILLA LOBOS', 'SELL')]


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
