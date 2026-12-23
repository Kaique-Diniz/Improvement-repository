"""Scorpius e Edifício Antares (LELLO_2, mesmo relatório do Vero): somente documentos fictícios."""
from datetime import timedelta

import pytest
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from .fixtures import NOME, REF, financeiro, recibo

PID = 'scorpius_antares'


def relatorio(grupos=None, **kw):
    return financeiro(grupos if grupos is not None else [('100043', NOME, [recibo()])],
                      referencia='10538 - EDIFICIO SCORPIUS E EDIFICIO ANTARES', **kw)


def ler(raw):
    return LeitorVeroXLSX().ler(raw, contexto=ContextoLeitura('cond_lello_scorpius_antares', 'lello_2', 'x', 'teste', PID))


def test_digito_do_bloco_e_unidade_preservados_como_texto():
    lote = ler(relatorio([('100043', NOME, [recibo(900001)]), ('200154', NOME + ' B', [recibo(900002)])]))
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('1', '00043'), ('2', '00154')]


@pytest.mark.parametrize('unidade', ['A00043', '110043', '10043', '1000043'])
def test_unidade_fora_da_gramatica_bloqueia(unidade):
    with pytest.raises(ErroLeitura) as erro:
        ler(relatorio([(unidade, NOME, [recibo()])]))
    assert erro.value.codigo == 'VERO_UNIDADE_INVALIDA_OU_DUPLICADA'


def test_conversao_prazo_60_bloco_1_comprovado_e_outro_bloco_provisorio(tmp_path):
    perfil, _, _ = reconhecer(relatorio())
    assert perfil['id'] == PID and perfil['dias'] == 60 and perfil['origem_regua']['linha'] == 614
    raw = relatorio([('100043', NOME, [recibo(900001, dias=61), recibo(900002, dias=60)]),
                     ('200154', NOME + ' B', [recibo(900003, dias=70)])])
    resultado = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='sco_ficticio',
                         destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    linhas = [dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)]
    um = [r for r in linhas if r['COMPLEMENTO'] == 'BL01-UNI0043']
    assert [(r['CEDENTE'], r['NM_DIVIDA_CEDENTE']) for r in um] == [
        ('BL01-UNI0043-SCORPIUS E EDIFICIO ANTARES', f'COTA {REF - timedelta(days=61):%m/%Y} - 1')]
    assert um[0]['PRODUTO_CEDENTE'] == 'CONDOMINIO SCORPIUS E EDIFICIO ANTARES' and um[0]['NM_CEDENTE_CEDENTE'] == 'LELLO_2'
    # Bloco 2 não está no template: nunca vira BL02 por suposição.
    assert not any('BL02' in str(r['CEDENTE']) for r in linhas)
    estados = {u['unidade_original']: u['estado'] for u in resultado['codificacao_template']['unidades'].values()}
    assert estados == {'00043': 'codificado_para_teste', '00154': 'provisorio'}


def test_homologacao_diagnostica_registrada():
    from conversor.web.service import PERFIS
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
