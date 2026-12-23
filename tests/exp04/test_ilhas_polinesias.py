"""Residencial Ilhas Polinésias (GRAICHE, código 301): identidade, prazo 30 da régua, escopo da régua só nas
unidades 43, 144 e 172 do bloco 3 e códigos dos templates. Fixtures sintéticas."""
from datetime import date
import json

import pytest
from openpyxl import load_workbook

from conversor.domain.billing_rules import PredicadoUnidade
from conversor.domain.canonical import Origem, Unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade

PERFIL = 'ilhas_polinesias'
REF = date(2026, 11, 9)
SUFIXO = 'ILHAS POLINESIAS'


def _fin(unidades=None, codigo='301', nome='ILHAS POLINESIAS'):
    return planilha(unidades or [unidade('000043', bloco='3', recibos=[recibo('90000001', due=date(2026, 10, 5))])],
                    codigo=codigo, nome=nome)


def _perfil_saida():
    (p,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8'))
            if x['condominio_id'] == PERFIS[PERFIL]['condominio_id']]
    return PerfilIdentificadores.model_validate(p)


def _unidade(bloco, numero):
    o = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='x', identificador='i')
    return Unidade(id='u', condominio_id=PERFIS[PERFIL]['condominio_id'], administradora_id='adm_graiche',
                   bloco_original=bloco, unidade_original=numero, chave_normalizada='k', normalizador_versao='v', origem=o)


def _linhas(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_perfil_exp04_graiche_prazo_30_da_regua_e_escopo_das_unidades():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and (p['familia'], p['administradora_id']) == ('bbz_exp04', 'adm_graiche')
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('301', 30, 144)
    assert (p['politica_cobranca_status'], p['integracao_status']) == (
        'CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO', 'APROVADA')
    (regra,) = p['exclusoes']
    assert {(c['bloco'], c['unidade']) for c in regra['condicao']['condicoes']} == {
        ('3', '000043'), ('3', '000144'), ('3', '000172')}


def test_reconhece_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin())
    assert (perfil['id'], codigo, leitor) == (PERFIL, '301', 'bbz_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin(codigo='302'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


@pytest.mark.parametrize('numero,complemento', [('000043', 'BL03-UNI0043'), ('000144', 'BL03-UNI0144'),
                                                ('000172', 'BL03-UNI0172')])
def test_codigos_do_template(numero, complemento):
    assert _perfil_saida().codificar(_unidade('3', numero), administradora_id='adm_graiche') == (
        f'{complemento}-{SUFIXO}', complemento)


@pytest.mark.parametrize('bloco', ['1', '2', '03'])
def test_bloco_sem_evidencia_nao_e_codificado(bloco):
    with pytest.raises(ErroLeitura):
        _perfil_saida().codificar(_unidade(bloco, '000043'), administradora_id='adm_graiche')


def test_predicado_de_unidade_e_literal():
    with pytest.raises(ValueError):
        PredicadoUnidade(tipo='unidade_original', bloco='3', unidade='')
    assert PredicadoUnidade(tipo='unidade_original', bloco='3', unidade='000043').unidade == '000043'


def test_so_unidades_da_regua_entram_e_prazo_30(tmp_path):
    fin = _fin([unidade('000043', bloco='3', recibos=[recibo('90000001', due=date(2026, 10, 9)),   # 31 dias: entra
                                                      recibo('90000002', due=date(2026, 10, 10))]),  # 30 dias: não
                unidade('000144', bloco='3', recibos=[recibo('90000003', due=date(2026, 3, 5))]),
                unidade('000041', bloco='3', recibos=[recibo('90000004', due=date(2026, 6, 5))]),   # fora da régua
                unidade('000043', bloco='1', recibos=[recibo('90000005', due=date(2025, 1, 5), marcador='J')]),
                unidade('000022', bloco='2', recibos=[recibo('90000006', due=date(2026, 9, 5))])])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='ilhas_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    assert (r['resumo']['elegivel'], r['resumo']['nao_elegivel']) == (2, 4)
    linhas = _linhas(tmp_path)
    assert sorted((x['CEDENTE'], str(x['VENCIMENTO'].date()), x['VL_PARCELA']) for x in linhas) == [
        (f'BL03-UNI0043-{SUFIXO}', '2026-10-09', 100), (f'BL03-UNI0144-{SUFIXO}', '2026-03-05', 100)]
    assert {(x['NM_CEDENTE_CEDENTE'], x['PRODUTO_CEDENTE']) for x in linhas} == {
        ('GRAICHE', 'CONDOMINIO RESIDENCIAL ILHAS POLINESIAS')}


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
