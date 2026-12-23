"""Prime Office Park - Granja Viana (LELLO_2, mesmo relatório do Vero): somente documentos fictícios."""
from datetime import timedelta

import pytest
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from .fixtures import NOME, REF, financeiro, recibo

PID = 'prime_office_park_granja_viana'
SUFIXO = 'PRIME OFFICE PARK - GRANJA VIANA'


def relatorio(grupos=None, **kw):
    return financeiro(grupos if grupos is not None else [('A00006', NOME, [recibo()])],
                      referencia='5907 - PRIME OFFICE PARK GRANJA VIANNA', **kw)


@pytest.mark.parametrize('unidade', ['D00006', 'A0006', '100006'])
def test_unidade_fora_da_gramatica_bloqueia(unidade):
    with pytest.raises(ErroLeitura) as erro:
        LeitorVeroXLSX().ler(relatorio([(unidade, NOME, [recibo()])]), contexto=ContextoLeitura(
            'cond_lello_prime_office_park_granja_viana', 'lello_2', 'x', 'teste', PID))
    assert erro.value.codigo == 'VERO_UNIDADE_INVALIDA_OU_DUPLICADA'


def test_conversao_prazo_60_codigos_do_template(tmp_path):
    perfil, _, _ = reconhecer(relatorio())
    assert perfil['id'] == PID and perfil['dias'] == 60 and perfil['origem_regua']['linha'] == 68
    raw = relatorio([('A00006', NOME, [recibo(900001, dias=61), recibo(900002, dias=60)]),
                     ('C00405', NOME + ' C', [recibo(900003, dias=90)])])
    analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='pop_ficticio', destino=tmp_path,
             historico=(), estado_historico='nao_disponivel')
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    linhas = {r['COMPLEMENTO']: r for r in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2))}
    assert set(linhas) == {'BLA-UNI0006', 'BLC-UNI0405'}
    a = linhas['BLA-UNI0006']
    assert a['CEDENTE'] == a['NM_CONTRATO_CEDENTE'] == f'BLA-UNI0006-{SUFIXO}'
    assert a['NM_DIVIDA_CEDENTE'] == f'COTA {REF - timedelta(days=61):%m/%Y} - 1'
    assert a['PRODUTO_CEDENTE'] == SUFIXO and a['NM_CEDENTE_CEDENTE'] == 'LELLO_2'


def test_homologacao_diagnostica_registrada():
    from conversor.web.service import PERFIS
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
