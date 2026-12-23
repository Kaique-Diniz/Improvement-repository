"""Residencial Pablo Picasso (CONAC, Relação Analítica de Pendentes): somente documentos fictícios."""
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conversor.domain.pablo_picasso import complemento_unidade
from conversor.readers.text_support import ContextoLeitura
from conversor.readers.zangari_pdf import LeitorZangariPendentes, normalizar_telefone
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from tests.zangari import fixtures
from .fixtures import CPF, EMITIDO, recibo, unidade

PERFIL = 'residencial_pablo_picasso'
COTA = (('1', 'Cota condominial 08/2026', '900.00'), ('2', 'Fundo de reserva 08/2026', '90.00'))


@pytest.fixture
def relatorio(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condominio: 1471 - Pablo Picasso 1471')
    return fixtures.relatorio


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_reconhecimento_pelo_codigo_e_nome_impressos(relatorio):
    perfil, codigo, leitor = reconhecer(relatorio([unidade('0207')]))
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1471', 'zangari_pendentes_pdf_v1')


@pytest.mark.parametrize('unidade_,esperado', [('0207', 'blo00-uni0207'), ('1010', 'blo00-uni1010'),
                                               ('0101', 'blo00-uni0101'), ('BAR', 'blo00-uniBAR')])
def test_codificacao_documental(unidade_, esperado):
    assert complemento_unidade('0', unidade_) == esperado


@pytest.mark.parametrize('bloco,unidade_', [('1', '0207'), ('0', '0011'), ('0', '1101'), ('0', '0200'), ('0', '207'),
                                            ('0', 'bar'), ('0', 'LOJA')])
def test_unidade_sem_formato_documentado_nao_e_codificada(bloco, unidade_):
    with pytest.raises(ValueError):
        complemento_unidade(bloco, unidade_)


@pytest.mark.parametrize('texto,esperado', [('2199999-0001', '(21) 99999-0001'), ('213333-4444', '(21) 3333-4444'),
                                            ('99999-0001', '99999-0001'), ('9999-0001', '9999-0001')])
def test_ddd_colado_ao_numero_so_muda_a_grafia(texto, esperado):
    assert normalizar_telefone(texto) == esperado


def test_telefone_com_ddd_colado_e_segmentado(relatorio):
    raw = relatorio([unidade('0207', contatos=('Celular: 2199999-0001', 'Telefone comercial: 213333-4444'))])
    (pessoa,) = LeitorZangariPendentes().ler(raw, contexto=ContextoLeitura(
        'condominio_residencial_pablo_picasso', 'adm_conac', 'x', 'teste', PERFIL)).pessoas
    assert [(t.ddd, t.numero) for t in pessoa.contato.telefones] == [('21', '999990001'), ('21', '33334444')]


def test_conversao_prazo_91_marcas_incluidas_e_rotulo_pelo_vencimento(tmp_path, relatorio):
    raw = relatorio([
        unidade('0207', [recibo('1000001', dias=120, itens=COTA), recibo('1000002', dias=92, marca='AE', itens=COTA),
                         recibo('1000003', dias=91, itens=COTA)]),
        unidade('BAR', [recibo('1000004', dias=100, marca='A', itens=(('9', 'ALUGUEL AGO A SET/26', '700.00'),))],
                nome='EMPRESA FICTICIA LTDA', tipo='CNPJ', doc='11.222.333/0001-81',
                contatos=('E-mail: empresa@example.invalid',))],
        tipos={'Acordo': (1, Decimal('700.00')), 'Acordo ExtraJudicial': (1, Decimal('990.00'))})
    resultado = analisar(raw, PedidoDiagnostico(data_ref=EMITIDO, modo='A'), processamento_id='pp_ficticio',
                         destino=tmp_path, cadastro=None, historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PERFIL
    dividas = [l for l in linhas_xlsx(tmp_path) if l['VL_PARCELA']]
    venc = lambda d: EMITIDO.fromordinal(EMITIDO.toordinal() - d)
    # 91 dias exatos não passam (> 91); marcas A e AE entram pelo prazo; cada recibo é uma dívida, sem " - N".
    assert [(l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [
        ('blo00-uni0207', f'COTA {venc(120):%m/%Y}'), ('blo00-uni0207', f'COTA {venc(92):%m/%Y}'),
        ('blo00-uniBAR', f'COTA {venc(100):%m/%Y}')]
    r = dividas[0]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'blo00-uni0207-1358'
    assert (r['NM_CEDENTE_CEDENTE'], r['PRODUTO_CEDENTE']) == (
        'CONAC IMOVEIS', 'CONDOMINIO DO EDIFICIO RESIDENCIAL PABLO PICASSO')
    assert (r['NOME'], r['CPF'], r['DDD1'], r['FONE1']) == ('PESSOA FICTICIA DEVEDORA', CPF, '11', '999990001')
    assert dividas[2]['CEDENTE'] == 'blo00-uniBAR-1358'


def test_relacao_exportada_em_xlsx_e_reconhecida_e_convertida(tmp_path):
    """Mesmo relatório em XLSX (variante do leitor ZANGARI): identidade 1471 + nome impresso, prazo 91."""
    from datetime import date, timedelta
    from tests.zangari.test_ouro_branco import planilha, recibo as recibo_x, unidade as unidade_x
    ref = date(2026, 10, 5)
    itens = (('1', 'Cota condominial 06/2026', 900.0), ('2', 'Fundo de reserva 06/2026', 90.0))
    raw = planilha([unidade_x('0207', [recibo_x('1000001', 102, itens, marca='AE'), recibo_x('1000002', 101, itens, marca='AE')])],
                   codigo='1471', nome='Pablo Picasso 1471')
    perfil, codigo, leitor = reconhecer(raw)
    assert (perfil['id'], codigo, leitor) == (PERFIL, '1471', 'zangari_pendentes_xlsx_v1')
    analisar(raw, PedidoDiagnostico(data_ref=ref, modo='A'), processamento_id='pp_xlsx', destino=tmp_path, cadastro=None,
             historico=(), estado_historico='nao_disponivel')
    dividas = [l for l in linhas_xlsx(tmp_path) if l['VL_PARCELA']]
    # recibo_x conta os dias a partir de 15/10/2026 (fixture do Ouro Branco): 92 e 91 dias antes de 05/10/2026.
    venc = date(2026, 10, 15) - timedelta(days=102)
    assert (ref - venc).days == 92
    esperados = [(f'COTA {venc:%m/%Y}', 'blo00-uni0207-1358')]
    assert [(l['NM_DIVIDA_CEDENTE'], l['CEDENTE']) for l in dividas] == esperados


def test_homologacao_diagnostica_registrada():
    from conversor.web.service import PERFIS
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-21', 'conversao_diagnostica_A', '2026-10-05', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 21/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
