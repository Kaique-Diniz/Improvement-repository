"""On Melo Alves (BBZ 1145): identidade, prazo 30, códigos do template. Fixtures sintéticas."""
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from conversor.readers.exp04_identity import PERFIS_EXP04
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade, xlsx  # noqa: F401 (fixture)

PERFIL = 'on_melo_alves'
REF = date(2026, 10, 9)


def _fin(unidades, **kw):
    p = PERFIS[PERFIL]
    return planilha(unidades, codigo=kw.get('codigo', p['codigo_origem_documentado']), nome=kw.get('nome', p['aliases'][0]))


def _linhas(destino):
    wb = load_workbook(destino / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    try:
        ws = wb['Dados']; h = [c.value for c in ws[1]]
        return [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()


def test_perfil_exp04_com_prazo_30_e_regua():
    p = PERFIS[PERFIL]
    assert PERFIL in PERFIS_EXP04 and p['familia'] == 'bbz_exp04'
    assert (p['codigo_origem_documentado'], p['dias'], p['origem_regua']['linha']) == ('1145', 30, 139)


def test_reconhece_pelo_codigo_e_nome_impressos():
    perfil, codigo, leitor = reconhecer(_fin([unidade('000215', bloco='0', recibos=[recibo('90000001')])]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1145', 'bbz_inadimplencia_xlsx_v1')


def test_nome_com_codigo_de_outro_condominio_e_recusado():
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(_fin([unidade('000215', bloco='0', recibos=[recibo('90000001')])], codigo='1343'))
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'


def test_conversao_prazo_estrito_codigos_e_descricao(tmp_path):
    r = analisar(_fin([unidade('000215', bloco='0', recibos=[
        recibo('90000001', due=REF - timedelta(days=31), componentes=[('COTA CONDOMINIAL - AGO/2026', '100.00')]),
        recibo('90000002', due=REF - timedelta(days=30), componentes=[('COTA CONDOMINIAL - SET/2026', '100.00')])])]),
        PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='ficticio', destino=tmp_path)
    assert r['perfil'] == PERFIL
    assert r['codificacao_template']['perfil_id'] == 'on_melo_alves_template_diagnostico'
    (l,) = _linhas(tmp_path)  # 30 dias exatos não passam (> 30)
    assert (l['CEDENTE'], l['COMPLEMENTO'], l['NM_CONTRATO_CEDENTE']) == (
        'BL00-UNI0215-ON MELO ALVES', 'BL00-UNI0215', 'BL00-UNI0215-ON MELO ALVES')
    assert (l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['NM_DIVIDA_CEDENTE']) == (
        'BBZ', 'CONDOMINIO ON MELO ALVES', 'COTA 08/2026')
