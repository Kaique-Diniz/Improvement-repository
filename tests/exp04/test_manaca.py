"""Condomínio Manacá (BBZ 2, código 211 nas duas fontes): inadimplência BBZ em XLSX e Relatório de Unidades em PDF
protegido sem senha, prazo 30 da régua, códigos BLO0{bloco}-UNI#### e vagas BLOVG-UNIVG####. Fixtures sintéticas."""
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
from tests.bbz.cadastro_fixtures import CPF, NOME as NOME_TITULAR, cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'manaca'
REF = date(2026, 11, 9)
NOME = 'CONDOMINIO RESERVA MANACA'
SUFIXO = 'CONDOMINIO MANACA'


def _fin(codigo='211', nome=NOME):
    # 09/10 tem 31 dias em 09/11 (entra); 10/10 tem 30 (não entra: atraso estritamente superior a 30).
    return planilha([unidade('000062', bloco='2', recibos=[recibo('90000001', due=date(2026, 10, 9)),
                                                          recibo('90000002', due=date(2026, 10, 10))])],
                    codigo=codigo, nome=nome)


def _cad(codigo='0211', protecao=None):
    return cadastro([ficha('000062', bloco='2')], codigo=codigo, nome=NOME, protecao=protecao)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz2_prazo_30_e_cadastro_protegido_declarado():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('211', 30, 135)
    assert p['cadastro_pdf_protegido_sem_senha'] is True and 'cadastro_documentado' not in p
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, _ = reconhecer(_fin())
    assert (perfil['id'], codigo) == (PERFIL, '211')
    perfil, codigo, _ = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], codigo) == (PERFIL, '211')
    with pytest.raises(ErroLeitura):
        reconhecer(_fin(codigo='212'), perfil_informado=PERFIL)


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('1', '000011', 'BLO01-UNI0011'), ('2', '000062', 'BLO02-UNI0062'), ('6', '000271', 'BLO06-UNI0271'),
    ('VG', 'VG0270', 'BLOVG-UNIVG0270')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('7', '000011'), ('0', '000211'), ('VG', '000270'), ('VG', 'VG270'),
                                          ('2', 'VG0270'), ('2', '0012345')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_prazo_30_com_cpf_do_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='manaca_ficticio', destino=tmp_path,
                 cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['NOME'], linha['CPF']) == (NOME_TITULAR, CPF)
    assert (linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == ('BBZ2', SUFIXO)
    assert (linha['CEDENTE'], linha['NM_CONTRATO_CEDENTE'], linha['COMPLEMENTO']) == (
        f'BLO02-UNI0062-{SUFIXO}', f'BLO02-UNI0062-{SUFIXO}', 'BLO02-UNI0062')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_xlsx_e_cadastro_pdf_protegido(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.xlsx', _fin()), 'cadastro': ('u.pdf', _cad(protecao='permitida'))})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_http_cadastro_protegido_de_outro_codigo_e_recusado(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('r.xlsx', _fin()), 'cadastro': ('u.pdf', _cad(codigo='0212', protecao='permitida'))})
        assert r.status_code == 422


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
