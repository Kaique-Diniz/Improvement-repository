"""Do It Pinheiros: identificadores do template, descrições COND./vencimento e mapa de divisões.

Fixtures integralmente sintéticas; nenhum dado real.
"""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from conversor.application.debt_descriptions import competencia_cond_unica
from conversor.application.exp04_preparation import preparar
from conversor.domain.documents import resolver_documento
from conversor.export.identifiers import complemento_do_it
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar
from .fixtures import CPF, NOME, REF, conhecer, doit_cad, doit_fin, pessoa


@pytest.mark.parametrize('bloco,unidade,esperado', [
    ('1', '000101', 'BL01-UNI0101'), ('1', '002516', 'BL01-UNI2516'), ('1', '1', 'BL01-UNI0001'),
    ('2', 'LOJA01', 'BLLJ-UNI0001')])
def test_complemento_do_it_segue_template(bloco, unidade, esperado):
    assert complemento_do_it(bloco, unidade) == esperado


@pytest.mark.parametrize('bloco,unidade', [('3', '000101'), ('1', '012345'), ('2', '000101'), ('1', 'LOJA01'),
                                           ('01', '000101'), ('2', 'loja01')])
def test_complemento_do_it_recusa_forma_nao_documentada(bloco, unidade):
    with pytest.raises(ValueError):
        complemento_do_it(bloco, unidade)


def _boleto(*historicos):
    itens = tuple(SimpleNamespace(descricao_original=h) for h in historicos)
    return SimpleNamespace(composicao=SimpleNamespace(itens=itens))


@pytest.mark.parametrize('historicos,esperado', [
    (('FUNDO DE RESERVA', 'COND. OUTUBRO/2026'), '2026-10'),
    (('COND.JUNHO/2026', 'FUNDO INADIMPLENCIA'), '2026-06'),
    (('COND MARÇO/2026',), '2026-03'),
    (('COND. 09/2026',), '2026-09'),
    (('COND. OUTUBRO/2026', 'COND. OUTUBRO/2026'), '2026-10'),
    (('COND. OUTUBRO/2026', 'COND.SETEMBRO/2026'), None),
    (('LAUDO PERICIAL 1/3', 'ENERGIA AREA COMUM'), None),
    (('COND. OUTUBRO/2026 COMPLEMENTO',), None)])
def test_competencia_cond_unica_sem_inferencia(historicos, esperado):
    assert competencia_cond_unica(_boleto(*historicos)) == esperado


def test_mapa_divisoes_so_texto_exato_e_duplicado_mesmo_documento(monkeypatch):
    perfil = PERFIS['do_it_pinheiros']
    assert perfil['mapa_divisoes_cadastro'] == {'SETOR RESIDENCIAL': '1', 'LOJAS': '2'}
    f = doit_fin()
    # mesma pessoa cadastrada duas vezes com o mesmo documento -> associação única
    c = doit_cad([pessoa(divisao='SETOR RESIDENCIAL', numero='0001'),
                  pessoa(divisao='SETOR RESIDENCIAL', numero='0001', email='outro@example.invalid')])
    conhecer(monkeypatch, 'do_it_pinheiros', f, c)
    _, lote, _, _, ret = preparar(f, 'do_it_pinheiros', cadastro=c)
    assert ret.get('ASSOCIACAO_INDIVIDUAL_COMPROVADA') == 1
    titular = lote.pessoas[0]
    assert resolver_documento(titular).valor == CPF and set(titular.contato.emails) == {'titular@example.invalid', 'outro@example.invalid'}
    assert any(r.codigo == 'DOIT_TITULAR_DUPLICADO_MESMO_DOCUMENTO' for r in lote.ressalvas)
    # variação de grafia da divisão não é promovida a bloco
    c2 = doit_cad([pessoa(divisao='Setor Residencial', numero='0001')])
    conhecer(monkeypatch, 'do_it_pinheiros', f, c2)
    _, _, _, _, ret2 = preparar(f, 'do_it_pinheiros', cadastro=c2)
    assert ret2.get('DIVISAO_UNIDADE_NAO_COMPROVADA') == 1


def test_mesmo_nome_documentos_distintos_continua_ambiguo(monkeypatch):
    f = doit_fin()
    c = doit_cad([pessoa(divisao='SETOR RESIDENCIAL', numero='0001'),
                  pessoa(divisao='SETOR RESIDENCIAL', numero='0001', documento='00000000272')])
    conhecer(monkeypatch, 'do_it_pinheiros', f, c)
    _, lote, _, _, ret = preparar(f, 'do_it_pinheiros', cadastro=c)
    assert ret.get('TITULAR_AMBIGUO_OU_NOME_DIVERGENTE') == 1 and not resolver_documento(lote.pessoas[0]).valor


def test_do_it_saida_com_codigos_do_template_e_cota_cond(tmp_path, monkeypatch):
    componentes = [('COND. OUTUBRO/2026', '100.00'), ('FUNDO DE RESERVA', '10.00')]
    f = doit_fin(dias=(40, 35, 31), componentes=componentes)
    c = doit_cad([pessoa(divisao='SETOR RESIDENCIAL', numero='0001')])
    conhecer(monkeypatch, 'do_it_pinheiros', f, c)
    r = analisar(f, PedidoDiagnostico(data_ref=REF, modo='A', condominio='do_it_pinheiros'),
                 processamento_id='ficticio', destino=tmp_path / 'saida', cadastro=c)
    assert r['manifesto_diagnostico']['identificadores_sinteticos_nao_integrar'] is False
    assert r['codificacao_template']['perfil_id'] == 'do_it_pinheiros_template_diagnostico'
    assert r['cadastro_do_it_pinheiros']['associacoes_comprovadas'] == 1
    rot = sorted(r['rotulos_template'].values(), key=lambda v: v['vencimento'])
    # todos os recibos trazem "COND. OUTUBRO/2026": competência documental, não o vencimento
    assert [v['rotulo'] for v in rot] == ['COTA 10/2026 - 1', 'COTA 10/2026 - 2', 'COTA 10/2026 - 3']
    assert {v['base'] for v in rot} == {'competencia_documental_cond'}
    wb = load_workbook(tmp_path / 'saida' / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    try:
        ws = wb['Dados']; h = [x.value for x in ws[1]]
        linhas = [dict(zip(h, (x.value for x in row))) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()
    assert {(l['CEDENTE'], l['COMPLEMENTO'], l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE'], l['CPF'], l['NOME'])
            for l in linhas} == {('BL01-UNI0001-CONDOMINIO DO IT PINHEIROS', 'BL01-UNI0001', 'GRAICHE',
                                  'CONDOMINIO DO IT PINHEIROS', CPF, NOME)}


def test_do_it_sem_cond_usa_mes_do_vencimento_e_loja(tmp_path, monkeypatch):
    f = doit_fin(dias=(31,), componentes=[('FUNDO DE RESERVA', '10.00')], bloco='2', numero='LOJA01')
    r = analisar(f, PedidoDiagnostico(data_ref=REF, modo='A', condominio='do_it_pinheiros'),
                 processamento_id='ficticio', destino=tmp_path / 'saida')
    (rot,) = r['rotulos_template'].values()
    venc = REF - timedelta(days=31)
    assert rot['rotulo'] == f'COTA {venc:%m/%Y} - 1' and rot['base'] == 'vencimento_apresentacao'
    assert rot['competencia'] is None
    (u,) = r['codificacao_template']['unidades'].values()
    assert u['cedente'] == 'BLLJ-UNI0001-CONDOMINIO DO IT PINHEIROS'


def test_do_it_bloco_nao_documentado_nao_recebe_codigo(tmp_path):
    f = doit_fin(dias=(31,), bloco='3')
    r = analisar(f, PedidoDiagnostico(data_ref=REF, modo='A', condominio='do_it_pinheiros'),
                 processamento_id='ficticio', destino=tmp_path / 'saida')
    (u,) = r['codificacao_template']['unidades'].values()
    assert not u['cedente'].startswith('BL') and u['estado'] != 'codificado'
