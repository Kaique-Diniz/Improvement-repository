"""Condomínio New Worker Tower (BBZ2, código 64 nas duas fontes): inadimplência BBZ em XLSX e Relatório de Unidades
em PDF protegido sem senha, prazo 41 da régua, códigos BL00-UNI####. Fixtures sintéticas."""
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

PERFIL = 'new_worker_tower'
REF = date(2026, 10, 6)
NOME = 'CONDOMINIO EDIFICIO NEW WORKER TOWER'
SUFIXO = 'CONDOMINIO NEW WORKER TOWER'


def _fin(codigo='64', nome=NOME):
    # 24/08 tem 43 dias em 06/10 (entra); 26/08 tem 41 (não entra: atraso estritamente superior a 41).
    return planilha([unidade('000705', bloco='0', recibos=[recibo('90000001', due=date(2026, 8, 24)),
                                                          recibo('90000002', due=date(2026, 8, 26))])],
                    codigo=codigo, nome=nome)


def _cad(codigo='0064', protecao=None):
    return cadastro([ficha('000705', bloco='0')], codigo=codigo, nome=NOME, protecao=protecao)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz2_prazo_41_e_cadastro_protegido_declarado():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('64', 41, 24)
    assert p['cadastro_pdf_protegido_sem_senha'] is True and 'cadastro_documentado' not in p
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, _ = reconhecer(_fin())
    assert (perfil['id'], codigo) == (PERFIL, '64')
    perfil, codigo, _ = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], codigo) == (PERFIL, '64')
    with pytest.raises(ErroLeitura):
        reconhecer(_fin(codigo='65'), perfil_informado=PERFIL)


@pytest.mark.parametrize('bloco,numero,complemento', [
    ('0', '000003', 'BL00-UNI0003'), ('0', '000705', 'BL00-UNI0705'), ('0', '001708', 'BL00-UNI1708')])
def test_codigos_do_template(bloco, numero, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco,numero', [('1', '000705'), ('00', '000705'), ('0', 'VG0270'), ('0', '0012345')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')


def test_conversao_prazo_41_com_cpf_do_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='nwt_ficticio', destino=tmp_path,
                 cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['NOME'], linha['CPF']) == (NOME_TITULAR, CPF)
    assert (linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == ('BBZ2', SUFIXO)
    assert (linha['CEDENTE'], linha['NM_CONTRATO_CEDENTE'], linha['COMPLEMENTO']) == (
        f'BL00-UNI0705-{SUFIXO}', f'BL00-UNI0705-{SUFIXO}', 'BL00-UNI0705')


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
                   files={'inadimplencia': ('r.xlsx', _fin()), 'cadastro': ('u.pdf', _cad(codigo='0065', protecao='permitida'))})
        assert r.status_code == 422



def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
