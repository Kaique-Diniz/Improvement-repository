"""Veredas do Carmo (GRAICHE, código 1612): inadimplência BBZ em XLSX, Relatório de Unidades em PDF, prazo 20 da
régua, códigos BL{bloco}-UNI####-1094, rótulo numerado "COTA MM/AAAA - N" e unidades com "X" declaradas
equivalentes. Fixtures sintéticas."""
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
from tests.bbz.cadastro_fixtures import CPF, cadastro, ficha
from tests.bbz.conftest import planilha, recibo, unidade
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'veredas_do_carmo'
REF = date(2026, 10, 1)
NOME = 'VEREDAS DO CARMO'


def _fin(unidades=(('GO', 'GO0011'),), codigo='1612'):
    # 10/09 tem 21 dias em 01/10 (entra); 11/09 tem 20 (não entra: atraso estritamente superior a 20).
    return planilha([unidade(numero, bloco=bloco, recibos=[
        recibo(f'9{i}000001', due=date(2026, 8, 10)), recibo(f'9{i}000002', due=date(2026, 9, 10)),
        recibo(f'9{i}000003', due=date(2026, 9, 11))]) for i, (bloco, numero) in enumerate(unidades)],
        codigo=codigo, nome=NOME)


def _cad(unidades=(('GO', 'GO0011'),)):
    return cadastro([ficha(numero, bloco=bloco) for bloco, numero in unidades], total=len(unidades),
                    codigo='001612', nome=NOME)


def _saida_json():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return p


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_graiche',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def _linhas(destino):
    ws = load_workbook(destino / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]


def test_perfil_exp04_graiche_prazo_20_da_regua():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_graiche')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1612', 20, 353)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    (aceita,) = p['cadastro_bbz_contagem_divergente_aceita']
    assert (aceita['fichas'], aceita['resumo']) == (504, 503)


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1612', 'bbz_inadimplencia_xlsx_v1')
    perfil, _, leitor = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1613'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('bloco,numero,cedente,complemento', [
    ('AM', 'AM0028', 'BLAM-UNI0028-1094', 'BLAM-UNI0028'), ('BR', 'BR0104', 'BLBR-UNI0104-1094', 'BLBR-UNI0104'),
    ('GO', 'GO0022', 'BLGO-UNI0022-1094', 'BLGO-UNI0022'), ('GO', 'GO022X', 'BLGO-UNI0022-1094', 'BLGO-UNI0022'),
    ('GO', 'GO057X', 'BLGO-UNI0057-1094', 'BLGO-UNI0057'), ('SP', 'SP081X', 'BLSP-UNI0081-1094', 'BLSP-UNI0081')])
def test_codigos_do_template_e_unidades_equivalentes(bloco, numero, cedente, complemento):
    perfil = PerfilIdentificadores.model_validate(_saida_json())
    assert perfil.codificar(_unidade(bloco, numero), administradora_id='adm_graiche') == (cedente, complemento)


@pytest.mark.parametrize('bloco,numero', [('GO', 'GO033X'), ('SP', 'GO0022'), ('AM', 'AM022X'), ('XX', 'XX0001')])
def test_grafia_nao_declarada_ou_bloco_divergente_nao_e_codificado(bloco, numero):
    with pytest.raises(ErroLeitura):
        PerfilIdentificadores.model_validate(_saida_json()).codificar(_unidade(bloco, numero), administradora_id='adm_graiche')


def test_equivalencias_e_sufixo_validados_no_perfil():
    base = _saida_json(); eqs = base['unidades_equivalentes']
    for mutacao in (dict(unidades_equivalentes=[*eqs, dict(eqs[0], unidade_equivalente='GO0099')]),  # fonte repetida
                    dict(unidades_equivalentes=[*eqs, dict(eqs[0], unidade_fonte='GO099X')]),       # destino repetido
                    dict(unidades_equivalentes=[*eqs, {'bloco_original': 'GO', 'unidade_fonte': 'GO0022',
                                                       'unidade_equivalente': 'GO0099'}]),             # cadeia
                    dict(unidades_equivalentes=[dict(eqs[0], unidade_equivalente='GO022X')]),
                    dict(rotulo_divida='vencimento_apresentacao')):
        with pytest.raises(ValidationError):
            PerfilIdentificadores.model_validate(dict(base, **mutacao))


def test_rotulo_numerado_por_unidade_e_prazo_20(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='veredas_ficticio',
                 destino=tmp_path, cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL and (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (2, 1)
    linhas = sorted(_linhas(tmp_path), key=lambda x: x['VENCIMENTO'])
    assert [(x['NM_DIVIDA_CEDENTE'], x['NU_PARCELA']) for x in linhas] == [('COTA 08/2026 - 1', 1), ('COTA 09/2026 - 2', 2)]
    assert {(x['CPF'], x['NM_CEDENTE_CEDENTE'], x['PRODUTO_CEDENTE']) for x in linhas} == {(CPF, 'GRAICHE', NOME)}
    assert {(x['CEDENTE'], x['NM_CONTRATO_CEDENTE'], x['COMPLEMENTO']) for x in linhas} == {
        ('BLGO-UNI0011-1094', 'BLGO-UNI0011-1094', 'BLGO-UNI0011')}


def test_unidade_com_x_usa_a_ficha_cadastral_equivalente(tmp_path):
    r = analisar(_fin((('GO', 'GO022X'),)), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='veredas_x',
                 destino=tmp_path, cadastro=_cad((('GO', 'GO0022'),)), historico=(), estado_historico='nao_disponivel')
    assert {(x['CPF'], x['CEDENTE']) for x in _linhas(tmp_path)} == {(CPF, 'BLGO-UNI0022-1094')}
    assert [o for o in r['ocorrencias'] if o['codigo'] == 'BBZ_UNIDADE_EQUIVALENTE_DECLARADA']


def test_unidade_com_x_e_unidade_regular_no_mesmo_financeiro_bloqueiam(tmp_path):
    with pytest.raises(ErroLeitura) as erro:
        analisar(_fin((('GO', 'GO022X'), ('GO', 'GO0022'))), PedidoDiagnostico(data_ref=REF, modo='A'),
                 processamento_id='veredas_colisao', destino=tmp_path, cadastro=_cad((('GO', 'GO0022'),)),
                 historico=(), estado_historico='nao_disponivel')
    # Integração aprovada: o código repetido é barrado já na codificação; sem ela, no vínculo cadastral.
    assert erro.value.codigo in ('CEDENTE_AMBIGUO_APOS_CODIFICACAO', 'EQUIVALENCIA_DE_UNIDADE_COLIDE')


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
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
