"""Tucuna (LELLO_2, mesmo relatório do Vero): somente documentos fictícios."""
from datetime import timedelta

import pytest
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.vero_xlsx import LeitorVeroXLSX
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from .fixtures import NOME, REF, financeiro, recibo

PID = 'tucuna'
REF_TUCUNA = '10181 - CONDOMINIO EDIFICIO TUCUNA'


def tucuna(grupos=None, **kw):
    return financeiro(grupos if grupos is not None else [('000061', NOME, [recibo()])], referencia=REF_TUCUNA, **kw)


def ler(raw):
    return LeitorVeroXLSX().ler(raw, contexto=ContextoLeitura('cond_lello_tucuna', 'lello_2', 'x', 'teste', PID))


def test_reconhecimento_pela_referencia_impressa_e_prazo_da_regua():
    perfil, _, _ = reconhecer(tucuna())
    assert perfil['id'] == PID and perfil['identificacao_diagnostica'] == 'referencia_impressa_no_documento'
    assert perfil['dias'] == 61 and perfil['origem_regua']['linha'] == 278


def test_titulo_com_espaco_nao_separavel_e_o_mesmo_titulo():
    def nbsp(_, s):
        s['A2'] = '* PDF\xa0* Email\xa0* XLS'
    lote = ler(tucuna(mutar=nbsp))
    assert [u.unidade_original for u in lote.unidades] == ['000061']


def test_titulo_diferente_continua_bloqueando():
    def outro(_, s):
        s['A2'] = '* PDF * XLS'
    with pytest.raises(ErroLeitura) as erro:
        ler(tucuna(mutar=outro))
    assert erro.value.codigo == 'VERO_TITULO_INVALIDO'


def test_referencia_de_outro_condominio_lello_nao_e_aceita():
    with pytest.raises(ErroLeitura) as erro:
        ler(financeiro([('000061', NOME, [recibo()])], referencia='10326 - ARBOS BUTANTA'))
    assert erro.value.codigo == 'VERO_IDENTIDADE_DIVERGENTE'


def test_conversao_prazo_61_codigos_do_template(tmp_path):
    raw = tucuna([('000061', NOME, [recibo(900001, dias=62), recibo(900002, dias=61)])])
    resultado = analisar(raw, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='tucuna_ficticio',
                         destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PID
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    linhas = [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]
    venc = REF - timedelta(days=62)
    assert [(r['CEDENTE'], r['COMPLEMENTO'], r['NM_DIVIDA_CEDENTE']) for r in linhas] == [
        ('BL00-UNI0061-TUCUNA', 'BL00-UNI0061', f'COTA {venc:%m/%Y} - 1')]
    assert linhas[0]['NM_CEDENTE_CEDENTE'] == 'LELLO_2' and linhas[0]['PRODUTO_CEDENTE'] == 'CONDOMINIO EDIFICIO TUCUNA'


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
