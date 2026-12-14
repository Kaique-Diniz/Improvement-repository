"""Residencial Mediterrâneo (PROPSTARTER, Relação Analítica de Pendentes 0020): somente documentos fictícios."""
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conversor.domain.mediterraneo import complemento_unidade
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.zangari import fixtures
from .fixtures import CPF, EMITIDO, recibo, unidade

PERFIL = 'residencial_mediterraneo'
COTA = (('1', 'CONDOMÍNIO AGO/2026', '900.00'), ('2', 'FUNDO DE RESERVA', '90.00'))


@pytest.fixture
def relatorio(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condomínio: 0020 - COND. RES. MEDITERRANEO')
    return fixtures.relatorio


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_perfil_prazo_60_decidido_com_conflito_da_regua_registrado():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['codigo_administrativo'], p['dias']) == (
        'zangari_pdf', 'adm_propstarter', '0020', 60)
    assert 'origem_regua' not in p
    assert (p['conflito_prazo']['regua']['linha'], p['conflito_prazo']['regua']['dias']) == (228, 30)


def test_reconhecimento_pelo_codigo_e_nome_impressos(relatorio):
    perfil, codigo, leitor = reconhecer(relatorio([unidade('A00013', bloco='1')]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '0020', 'zangari_pendentes_pdf_v1')


@pytest.mark.parametrize('bloco,unidade_,esperado', [('1', 'A00013', 'BL1A-UNI0013'), ('2', 'B00182', 'BL2B-UNI0182'),
                                                     ('3', 'C00201', 'BL3C-UNI0201'), ('4', 'D00064', 'BL4D-UNI0064')])
def test_codificacao_documental(bloco, unidade_, esperado):
    assert complemento_unidade(bloco, unidade_) == esperado


@pytest.mark.parametrize('bloco,unidade_', [('1', 'B00013'), ('5', 'E00013'), ('0', 'A00013'), ('1', 'A10013'),
                                            ('1', 'A0013'), ('1', 'a00013'), ('1', '000013')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, unidade_):
    with pytest.raises(ValueError):
        complemento_unidade(bloco, unidade_)


def test_conversao_prazo_60_marcas_incluidas_e_rotulo_pelo_vencimento(tmp_path, relatorio):
    raw = relatorio([
        unidade('A00013', [recibo('1000001', dias=90, itens=COTA), recibo('1000002', dias=61, marca='J', itens=COTA),
                           recibo('1000003', dias=60, itens=COTA)], bloco='1', contatos=()),
        unidade('D00064', [recibo('1000004', dias=75, marca='A',
                                  itens=(('9', 'GARAGEM EXTRA (01) SET/2026', '405.25'),))], bloco='4', contatos=())],
        tipos={'Acordo': (1, Decimal('405.25')), 'Jurídico': (1, Decimal('990.00'))})
    resultado = analisar(raw, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='md_ficticio',
                         destino=tmp_path, cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PERFIL
    dividas = [l for l in linhas_xlsx(tmp_path) if l['VL_PARCELA']]
    venc = lambda d: EMITIDO.fromordinal(EMITIDO.toordinal() - d)
    # 60 dias exatos não passam (> 60); marcas A e J entram pelo prazo; garagem extra também é COTA pelo vencimento.
    assert [(l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [
        ('BL1A-UNI0013', f'COTA {venc(90):%m/%Y} - 1'), ('BL1A-UNI0013', f'COTA {venc(61):%m/%Y} - 2'),
        ('BL4D-UNI0064', f'COTA {venc(75):%m/%Y} - 1')]
    r = dividas[0]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BL1A-UNI0013-MEDITERRÂNEO'
    assert (r['NM_CEDENTE_CEDENTE'], r['PRODUTO_CEDENTE']) == ('PROPSTARTER', 'MEDITERRÂNEO')
    assert (r['NOME'], r['CPF'], r['FONE1'], r['EMAIL1']) == ('PESSOA FICTICIA DEVEDORA', CPF, None, None)
