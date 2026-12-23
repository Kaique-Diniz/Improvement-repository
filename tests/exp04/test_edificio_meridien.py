"""Condomínio Edifício Meridien (BBZ 550): identidade, prazo 30 da régua, códigos do template de
setembro/2026 e integração aprovada pelo responsável. Fixtures sintéticas."""
from datetime import date
import json

import pytest

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.cadastro_fixtures import cadastro
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'edificio_meridien'
REF = date(2026, 10, 10)
SUFIXO = 'CONDOMINIO EDIFICIO MERIDIEN'
NOME_IMPRESSO = 'EDIFICIO MERIDIEN'


def _fin(codigo='550', nome=NOME_IMPRESSO, recibos=None):
    return planilha([unidade('000101', bloco='0', recibos=recibos or [recibo('90000001', due=date(2026, 8, 10))])],
                    codigo=codigo, nome=nome)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz_prazo_30_da_regua_e_status_aprovados():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('550', 30, 577)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '550', 'bbz_inadimplencia_xlsx_v1')
    perfil, codigo, leitor = reconhecer(cadastro(codigo='000550', nome=NOME_IMPRESSO), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='551'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('numero,complemento', [('000101', 'BL00-UNI0101'), ('001502', 'BL00-UNI1502')])
def test_codigos_do_template(numero, complemento):
    assert _perfil_saida().codificar(_unidade('0', numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('A', '000101'), ('00', '000101'), ('0', '0012345'), ('0', 'LJ0001')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_aprovada_prazo_30_e_codigos_do_template(tmp_path):
    fin = _fin(recibos=[recibo('90000001', due=date(2026, 9, 9)), recibo('90000002', due=date(2026, 9, 10))])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='meridien_ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    # 31 dias passa, 30 não (> 30).
    assert r['resumo']['elegivel'] == 1 and r['resumo']['nao_elegivel'] == 1
    assert [u['cedente'] for u in r['codificacao_template']['unidades'].values()] == [f'BL00-UNI0101-{SUFIXO}']
    assert r['codificacao_template']['uso'] != 'diagnostico_com_identificadores_sinteticos_nao_integrar'


def test_sem_aprovacao_de_integracao_saida_usa_identificadores_sinteticos(tmp_path, monkeypatch):
    monkeypatch.setitem(PERFIS, PERFIL, dict(PERFIS[PERFIL], integracao_status='PENDENTE_COMPROVACAO'))
    fin = _fin(recibos=[recibo('90000001', due=date(2026, 9, 9))])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='meridien_pendente', destino=tmp_path)
    assert r['codificacao_template']['uso'] == 'diagnostico_com_identificadores_sinteticos_nao_integrar'
