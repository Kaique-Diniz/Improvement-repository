"""Condomínio Sublime Vila Prudente (BBZ 1297): identidade, prazo 30 da régua, códigos do template de
outubro/2026 e integração pendente de aprovação. Fixtures sintéticas."""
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

PERFIL = 'sublime_vila_prudente'
REF = date(2026, 10, 10)
SUFIXO = 'CONDOMINIO SUBLIME VILA PRUDENTE'
NOME_IMPRESSO = 'CONDOMINIO SUBLIME VILA PRUDENTE'


def _fin(codigo='1297', nome=NOME_IMPRESSO, recibos=None):
    return planilha([unidade('000101', bloco='A', recibos=recibos or [recibo('90000001', due=date(2026, 8, 10))])],
                    codigo=codigo, nome=nome)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz_prazo_30_da_regua_e_integracao_pendente():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1297', 30, 468)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'PENDENTE_COMPROVACAO')


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1297', 'bbz_inadimplencia_xlsx_v1')
    perfil, codigo, leitor = reconhecer(cadastro(codigo='001297', nome=NOME_IMPRESSO), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1298'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,complemento', [('A', '000101', 'BLA-UNI0101'), ('B', '001502', 'BLB-UNI1502')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('C', '000101'), ('0', '000101'), ('A', '0012345'), ('B', 'LJ0001')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_aprovada_prazo_30_e_codigos_do_template(tmp_path, monkeypatch):
    monkeypatch.setitem(PERFIS, PERFIL, dict(PERFIS[PERFIL], integracao_status='APROVADA'))
    fin = _fin(recibos=[recibo('90000001', due=date(2026, 9, 9)), recibo('90000002', due=date(2026, 9, 10))])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='sublime_ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    # 31 dias passa, 30 não (> 30).
    assert r['resumo']['elegivel'] == 1 and r['resumo']['nao_elegivel'] == 1
    assert [u['cedente'] for u in r['codificacao_template']['unidades'].values()] == [f'BLA-UNI0101-{SUFIXO}']
    assert r['codificacao_template']['uso'] != 'diagnostico_com_identificadores_sinteticos_nao_integrar'


def test_sem_aprovacao_de_integracao_saida_usa_identificadores_sinteticos(tmp_path, monkeypatch):
    monkeypatch.setitem(PERFIS, PERFIL, dict(PERFIS[PERFIL], integracao_status='PENDENTE_COMPROVACAO'))
    fin = _fin(recibos=[recibo('90000001', due=date(2026, 9, 9))])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='sublime_pendente', destino=tmp_path)
    assert r['codificacao_template']['uso'] == 'diagnostico_com_identificadores_sinteticos_nao_integrar'
