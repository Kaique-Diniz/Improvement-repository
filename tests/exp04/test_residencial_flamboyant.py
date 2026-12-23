"""Residencial Flamboyant (BBZ 2, código 530 nas duas fontes): inadimplência BBZ em XLSX e Relatório de Unidades em
PDF protegido sem senha, prazo 30 da régua, CEDENTE = COMPLEMENTO "Uni#### Bloco BB" e descrição COTA MM/AAAA - N.
Fixtures inteiramente sintéticas."""
from datetime import date
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pydantic import ValidationError

from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.cadastro_fixtures import CPF, NOME as NOME_TITULAR, cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'residencial_flamboyant'
REF = date(2026, 10, 15)
NOME = 'CONDOMINIO RESIDENCIAL FLAMBOYANT'


def _fin(codigo='530'):
    # 14/09 tem 31 dias em 15/10 (entra); 15/09 tem 30 (não entra: atraso estritamente superior a 30).
    return planilha([unidade('000011', bloco='14', recibos=[
        recibo('90000001', due=date(2026, 9, 14), componentes=[('COTA CONDOMINIAL SET/2026', '300.00')]),
        recibo('90000002', due=date(2026, 9, 15), componentes=[('COTA CONDOMINIAL SET/2026', '300.00')])])],
        codigo=codigo, nome=NOME)


def _cad(codigo='0530', protecao=None):
    return cadastro([ficha('000011', bloco='14')], codigo=codigo, nome=NOME, protecao=protecao)


def _dados_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return p


def _perfil_saida():
    return PerfilIdentificadores.model_validate(_dados_saida())


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz2_prazo_30_e_codificador_documental():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('530', 30, 329)
    assert p['cadastro_pdf_protegido_sem_senha'] is True
    assert p['integracao_status'] == 'APROVADA'
    s = _perfil_saida()
    assert (s.codificador, s.sufixo_parcela_bbz, s.sufixo_cedente) == ('flamboyant_documental', True, None)


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo():
    perfil, codigo, _ = reconhecer(_fin())
    assert (perfil['id'], codigo) == (PERFIL, '530')
    perfil, codigo, _ = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], codigo) == (PERFIL, '530')


@pytest.mark.parametrize('bloco,numero,codigo', [
    ('14', '000011', 'Uni0011 Bloco 14'), ('01', '000011', 'Uni0011 Bloco 01'), ('26', '000104', 'Uni0104 Bloco 26')])
def test_cedente_igual_ao_complemento(bloco, numero, codigo):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (codigo, codigo)


@pytest.mark.parametrize('bloco,numero', [('27', '000011'), ('00', '000011'), ('1', '000011'), ('14', '012345'),
                                          ('14', 'A00011')])
def test_bloco_ou_unidade_sem_evidencia_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura) as erro:
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')
    assert erro.value.codigo == 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL'


@pytest.mark.parametrize('mudanca', [{'condominio_id': 'cond_outro'}, {'sufixo_cedente': 'X'}])
def test_codificador_so_vale_para_o_proprio_perfil(mudanca):
    with pytest.raises(ValidationError):
        PerfilIdentificadores.model_validate(dict(_dados_saida(), **mudanca))


def test_conversao_prazo_30_com_cpf_e_numero_da_cota(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='flam_ficticio', destino=tmp_path,
                 cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['CEDENTE'], linha['NM_CONTRATO_CEDENTE'], linha['COMPLEMENTO']) == ('Uni0011 Bloco 14', 'Uni0011 Bloco 14', 'Uni0011 Bloco 14')
    assert (linha['NOME'], linha['CPF']) == (NOME_TITULAR, CPF)
    assert (linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE'], linha['NM_DIVIDA_CEDENTE']) == (
        'BBZ2', 'RESIDENCIAL FLAMBOYANT', 'COTA 09/2026 - 1')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_xlsx_e_cadastro_protegido(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.xlsx', _fin()), 'cadastro': ('u.pdf', _cad(protecao='permitida'))})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
