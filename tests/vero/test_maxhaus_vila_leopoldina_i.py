"""Maxhaus Vila Leopoldina I (LELLO_2, mesmo relatório do Vero): somente documentos fictícios."""
from datetime import timedelta

import pytest
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from .fixtures import NOME, REF, financeiro, recibo

PID = 'maxhaus_vila_leopoldina_i'
REF_MVL = '2922 - MAXHAUS VLA'


def mvl(grupos=None, **kw):
    return financeiro(grupos if grupos is not None else [('A00011', NOME, [recibo()])], referencia=REF_MVL, **kw)


def ler(raw):
    return LeitorVeroXLSX().ler(raw, contexto=ContextoLeitura('cond_lello_maxhaus_vila_leopoldina_i', 'lello_2', 'x', 'teste', PID))


def test_bloco_letra_e_vaga_preservados_como_texto():
    lote = ler(mvl([('A00011', NOME, [recibo(900001)]), ('V00193', NOME + ' B', [recibo(900002)]),
                    ('VG212P', NOME + ' C', [recibo(900003)])]))
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [
        ('', 'VG212P'), ('A', '00011'), ('V', '00193')]


@pytest.mark.parametrize('unidade', ['B00011', 'A0011', 'A10011', 'VG212', 'a00011'])
def test_unidade_fora_da_gramatica_bloqueia(unidade):
    with pytest.raises(ErroLeitura) as erro:
        ler(mvl([(unidade, NOME, [recibo()])]))
    assert erro.value.codigo == 'VERO_UNIDADE_INVALIDA_OU_DUPLICADA'


def test_reconhecimento_pela_referencia_impressa_e_prazo_da_regua():
    perfil, _, _ = reconhecer(mvl())
    assert perfil['id'] == PID and perfil['identificacao_diagnostica'] == 'referencia_impressa_no_documento'
    assert perfil['dias'] == 35 and perfil['origem_regua']['linha'] == 282


def test_conversao_prazo_35_codigos_do_template_e_vaga_provisoria(tmp_path):
    raw = mvl([('A00011', NOME, [recibo(900001, dias=36), recibo(900002, dias=35)]),
               ('L00201', NOME + ' L', [recibo(900003, dias=40)]),
               ('VG212P', NOME + ' VAGA', [recibo(900004, dias=40)])])
    resultado = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='mvl_ficticio',
                         destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PID
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    linhas = [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]
    sufixo = 'CONDOMINIO MAXHAUS VILA LEOPOLDINA I'
    venc = REF - timedelta(days=36)
    # Vaga sem codificação comprovada: identificador provisório, nunca um código BLO inventado.
    assert [r['COMPLEMENTO'] for r in linhas if 'VG212P' in r['COMPLEMENTO']] == ['/VG212P']
    assert {(r['CEDENTE'], r['COMPLEMENTO'], r['NM_DIVIDA_CEDENTE']) for r in linhas if 'VG' not in r['COMPLEMENTO']} == {
        (f'BLOA-UNI0011-{sufixo}', 'BLOA-UNI0011', f'COTA {venc:%m/%Y} - 1'),
        (f'BLOL-UNI0201-{sufixo}', 'BLOL-UNI0201', f'COTA {REF - timedelta(days=40):%m/%Y} - 1')}
    estados = {u['unidade_original']: u['estado'] for u in resultado['codificacao_template']['unidades'].values()}
    assert estados['VG212P'] == 'provisorio'


def test_homologacao_diagnostica_registrada():
    from conversor.web.service import PERFIS
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
