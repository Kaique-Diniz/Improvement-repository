"""Solon (BBZ 2, código 146): só inadimplência BBZ em XLSX (sem cadastro), prazo 31 da régua e códigos por tabela
documental dos templates (BLA/BLB-UNI#### e vagas VAGA{vaga}). Fixtures inteiramente sintéticas."""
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

PERFIL = 'solon'
REF = date(2026, 10, 8)
NOME = 'CONDOMINIO SOLON - VILA ROSALIA'


def _fin(codigo='146', bloco='A', numero='000021'):
    # 06/09 tem 32 dias em 08/10 (entra); 07/09 tem 31 (não entra: atraso estritamente superior a 31).
    return planilha([unidade(numero, bloco=bloco, recibos=[recibo('90000001', due=date(2026, 9, 6)),
                                                            recibo('90000002', due=date(2026, 9, 7))])],
                    codigo=codigo, nome=NOME)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_bbz',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_bbz2_prazo_31_sem_cadastro():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_bbz')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('146', 31, 97)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    assert set(p['fontes_homologacao_sha256']) == {'inadimplencia'}
    assert _perfil_saida().codificador == 'tabela_documental'


def test_reconhece_pelo_codigo_e_nome_impressos():
    perfil, codigo, _ = reconhecer(_fin())
    assert (perfil['id'], codigo) == (PERFIL, '146')
    with pytest.raises(ErroLeitura):
        reconhecer(_fin(codigo='147'), perfil_informado=PERFIL)


@pytest.mark.parametrize('bloco,numero,cedente,complemento', [
    ('A', '000021', '000021A000021157', 'BLA-UNI0021'), ('VAGA', '169M', 'VAGA169M', 'VAGA169M'),
    # Conflito entre templates resolvido pelo mais recente (decisão do Host Paraíso).
    ('VAGA', '168M', 'VAGA168M', 'VAGA168M')])
def test_codigos_da_tabela_dos_templates(bloco, numero, cedente, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz') == (cedente, complemento)


@pytest.mark.parametrize('bloco,numero', [('A', '000062'), ('VAGA', '402G'), ('B', '000213'), ('C', '000021'),
                                          ('A', '21')])
def test_unidade_fora_da_tabela_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura) as erro:
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_bbz')
    assert erro.value.codigo == 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL'


def test_conversao_prazo_31_sem_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='solon_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE'], linha['CPF']) == ('BBZ2', 'SOLON', None)
    assert (linha['CEDENTE'], linha['NM_CONTRATO_CEDENTE'], linha['COMPLEMENTO']) == (
        '000021A000021157', '000021A000021157', 'BLA-UNI0021')


def test_unidade_sem_codigo_gera_alerta(tmp_path):
    r = analisar(_fin(numero='000062'), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='solon_62',
                 destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    (u,) = r['codificacao_template']['unidades'].values()
    assert u['estado'] != 'codificado_para_teste'
    (o,) = [o for o in r['ocorrencias'] if o['codigo'] == 'CODIGO_INTEGRACAO_FORA_DA_TABELA_DOCUMENTAL']
    assert o['gravidade'] == 'alerta'


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_so_inadimplencia(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.xlsx', _fin())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
