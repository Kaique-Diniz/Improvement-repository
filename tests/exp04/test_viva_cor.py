"""Viva Cor (GRAICHE, código 1640): inadimplência BBZ em XLSX, Relatório de Unidades em PDF, prazo 30 da régua,
códigos BLA/BLB-UNI####-1189 e vagas BLVG-UNI{texto}-1189, rótulo numerado "COTA MM/AAAA - N". Fixtures sintéticas."""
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
from tests.bbz.cadastro_fixtures import CPF, cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'viva_cor'
REF = date(2026, 10, 27)
NOME = 'VIVA COR'


def _fin(bloco='B', numero='000043', codigo='1640'):
    # 26/09 tem 31 dias em 27/10 (entra); 27/09 tem 30 (não entra: atraso estritamente superior a 30).
    return planilha([unidade(numero, bloco=bloco, recibos=[recibo('90000001', due=date(2026, 8, 10)),
                                                           recibo('90000002', due=date(2026, 9, 26)),
                                                           recibo('90000003', due=date(2026, 9, 27))])],
                    codigo=codigo, nome=NOME)


def _cad(bloco='B', numero='000043'):
    return cadastro([ficha(numero, bloco=bloco)], codigo='001640', nome=NOME)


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
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1640', 30, 586)
    assert _perfil_saida().sufixo_parcela_bbz
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1640', 'bbz_inadimplencia_xlsx_v1')
    perfil, _, leitor = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1641'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,cedente,complemento', [
    ('A', '000063', 'BLA-UNI0063-1189', 'BLA-UNI0063'), ('B', '000216', 'BLB-UNI0216-1189', 'BLB-UNI0216'),
    ('VAGA', '1M0334', 'BLVG-UNI1M0334-1189', 'BLVG-UNI1M0334'), ('VAGA', '3P0114', 'BLVG-UNI3P0114-1189', 'BLVG-UNI3P0114')])
def test_codigos_do_template(bloco, numero, cedente, complemento):
    assert _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche') == (cedente, complemento)


@pytest.mark.parametrize('bloco,numero', [('VAGA', '1G0334'), ('VAGA', '000334'), ('VAGA', '1M334'), ('C', '000063'),
                                          ('A', '1M0334')])
def test_vaga_ou_bloco_fora_do_padrao_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche')


@pytest.mark.parametrize('bloco,numero', [('B', '000043'), ('VAGA', '2M0171')])
def test_conversao_prazo_30_rotulo_numerado_e_cpf_do_cadastro(tmp_path, bloco, numero):
    r = analisar(_fin(bloco, numero), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='viva_cor_ficticio',
                 destino=tmp_path, cadastro=_cad(bloco, numero), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (2, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    linhas = sorted((dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)), key=lambda x: x['VENCIMENTO'])
    assert [(x['NM_DIVIDA_CEDENTE'], x['NU_PARCELA']) for x in linhas] == [('COTA 08/2026 - 1', 1), ('COTA 09/2026 - 2', 2)]
    assert {(x['CPF'], x['NM_CEDENTE_CEDENTE'], x['PRODUTO_CEDENTE']) for x in linhas} == {(CPF, 'GRAICHE', NOME)}
    codigo = _perfil_saida().codificar(_unidade(bloco, numero), administradora_id='adm_graiche')
    assert {(x['CEDENTE'], x['NM_CONTRATO_CEDENTE'], x['COMPLEMENTO']) for x in linhas} == {(codigo[0], codigo[0], codigo[1])}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_xlsx_e_cadastro_pdf(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('r.xlsx', _fin()), 'cadastro': ('u.pdf', _cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
