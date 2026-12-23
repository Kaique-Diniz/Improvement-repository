"""Mandarim (GRAICHE, código 692): inadimplência BBZ em XLSX sem cadastro, prazo 30 da régua e códigos
BL-UNI####-974 (sem código de bloco) dos templates. Fixtures sintéticas."""
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'mandarim'
REF = date(2026, 11, 5)
NOME = 'MANDARIM'


def _fin(codigo='692', nome=NOME):
    # 05/10 tem 31 dias em 05/11 (entra); 06/10 tem 30 (não entra: atraso estritamente superior a 30).
    return planilha([unidade('000205', bloco='0', recibos=[recibo('90000001', due=date(2026, 10, 5)),
                                                          recibo('90000002', due=date(2026, 10, 6))])],
                    codigo=codigo, nome=nome)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_graiche',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_graiche_prazo_30_da_regua():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_graiche')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('692', 30, 33)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '692', 'bbz_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='693'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('numero,cedente,complemento', [
    ('000205', 'BL-UNI0205-974', 'BL-UNI0205'), ('002207', 'BL-UNI2207-974', 'BL-UNI2207'),
    ('003601', 'BL-UNI3601-974', 'BL-UNI3601')])
def test_codigos_do_template_sem_codigo_de_bloco(numero, cedente, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_graiche') == (cedente, complemento)


@pytest.mark.parametrize('bloco,numero', [('1', '000205'), ('A', '000205')])
def test_bloco_nao_documentado_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura) as erro:
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche')
    assert erro.value.codigo == 'TORRE_SEM_MAPEAMENTO_DOCUMENTAL'


def test_conversao_prazo_30_sem_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='mandarim_ficticio',
                 destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['CPF'], linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == (None, 'GRAICHE', NOME)
    assert (linha['CEDENTE'], linha['NM_CONTRATO_CEDENTE'], linha['COMPLEMENTO']) == (
        'BL-UNI0205-974', 'BL-UNI0205-974', 'BL-UNI0205')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_xlsx(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('INADIMPLENCIA.xlsx', _fin())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
