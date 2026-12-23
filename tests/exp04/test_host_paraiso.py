"""Host Paraíso Living Spaces (GRAICHE, código 1147): inadimplência BBZ em XLSX, Relatório de Unidades em PDF,
prazo 31 da régua e códigos de integração por tabela documental (sem regra derivável). Fixtures sintéticas."""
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

PERFIL = 'host_paraiso'
REF = date(2026, 10, 28)
NOME = 'HOST PARAISO LIVING SPACES'


def _fin(codigo='1147', nome=NOME, numero='000511'):
    # 27/09 tem 31 dias em 28/10 (não entra: atraso estritamente superior a 31); 26/09 tem 32 (entra).
    return planilha([unidade(numero, bloco='0', recibos=[recibo('90000001', due=date(2026, 9, 26)),
                                                        recibo('90000002', due=date(2026, 9, 27))])],
                    codigo=codigo, nome=nome)


def _cad(numero='000511'):
    return cadastro([ficha(numero, bloco='0')], codigo='001147', nome=NOME)


def _saida_json():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return p


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_graiche',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def test_perfil_exp04_graiche_prazo_31_da_regua():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_graiche')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1147', 31, 606)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')


def test_reconhece_inadimplencia_e_cadastro_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1147', 'bbz_inadimplencia_xlsx_v1')
    perfil, _, leitor = reconhecer(_cad(), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'bbz_cadastro_geral_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='1148'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('numero,cedente,complemento', [
    ('000511', '0000511000511182', 'UNIDADE 511'), ('000305', '0003050000305182', 'UNIDADE 305'),
    ('000702', '000702000702182', 'UNIDADE 702'), ('001308', '0013080001308182', 'UNIDADE 1308')])
def test_codigos_da_tabela_dos_templates(numero, cedente, complemento):
    perfil = PerfilIdentificadores.model_validate(_saida_json())
    assert perfil.codificar(_unidade('0', numero), administradora_id='adm_graiche') == (cedente, complemento)


@pytest.mark.parametrize('bloco,numero', [('0', '000205'), ('0', '001001'), ('0', '000210'), ('1', '000511'),
                                          ('0', '511'), ('0', '0000511')])
def test_unidade_fora_da_tabela_ou_com_chave_diferente_nao_e_codificada(bloco, numero):
    with pytest.raises(ErroLeitura) as erro:
        PerfilIdentificadores.model_validate(_saida_json()).codificar(_unidade(bloco, numero), administradora_id='adm_graiche')
    assert erro.value.codigo == 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL'


def test_tabela_documental_bloqueia_colisao_chave_repetida_e_mistura_de_regras():
    base = _saida_json()
    tabela = base['tabela_unidades']
    for mutacao in (
            dict(tabela_unidades=[*tabela, dict(tabela[0], unidade_original='009999')]),  # código repetido
            dict(tabela_unidades=[*tabela, dict(tabela[0], cedente='1')]),               # chave repetida
            dict(tabela_unidades=[*tabela[1:], dict(tabela[0], complemento=tabela[1]['complemento'])]),
            dict(sufixo_cedente='HOST PARAISO'), dict(tabela_unidades=[]),
            dict(codificador='bloco_tipo_unidade')):
        with pytest.raises(ValidationError):
            PerfilIdentificadores.model_validate(dict(base, **mutacao))


def test_conversao_prazo_31_com_cpf_do_cadastro(tmp_path):
    r = analisar(_fin(), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='host_ficticio', destino=tmp_path,
                 cadastro=_cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (1, 1)
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    (linha,) = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    assert (linha['CPF'], linha['NM_CEDENTE_CEDENTE'], linha['PRODUTO_CEDENTE']) == (CPF, 'GRAICHE', NOME)
    assert (linha['CEDENTE'], linha['NM_CONTRATO_CEDENTE'], linha['COMPLEMENTO']) == (
        '0000511000511182', '0000511000511182', 'UNIDADE 511')
    assert not [o for o in r['ocorrencias'] if o['codigo'] == 'CODIGO_INTEGRACAO_FORA_DA_TABELA_DOCUMENTAL']


def test_unidade_fora_da_tabela_sai_com_identificador_provisorio_e_alerta(tmp_path):
    r = analisar(_fin(numero='001001'), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='host_fora',
                 destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    (u,) = r['codificacao_template']['unidades'].values()
    assert (u['estado'], u['motivo']) == ('provisorio', 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL')
    (o,) = [o for o in r['ocorrencias'] if o['codigo'] == 'CODIGO_INTEGRACAO_FORA_DA_TABELA_DOCUMENTAL']
    assert o['gravidade'] == 'alerta'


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
