"""Jardins do Brasil – subcondomínio Amazônia (BBZ 1146 -> easyCollector 1190). Fixtures sintéticas."""
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from conversor.application.debt_descriptions import POLITICAS_BBZ
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.bbz.conftest import planilha, recibo, unidade, xlsx  # noqa: F401 (fixture)

PERFIL = 'jardins_do_brasil_amazonia'
REF = date(2026, 12, 11)
NOME = 'COND JARDINS DO BRASIL - RESID AMAZONIA'


def _linhas(destino):
    wb = load_workbook(destino / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx', data_only=True)
    try:
        ws = wb['Dados']; h = [c.value for c in ws[1]]
        return [dict(zip(h, (c.value for c in row))) for row in ws.iter_rows(min_row=2)]
    finally:
        wb.close()


def _cota(id, dias, mes='NOV/2026'):
    return recibo(id, due=REF - timedelta(days=dias), componentes=[
        (f'COTA CONDOMINIAL {mes}', '300.00'), (f'COTA/AREA COMUM {mes}', '50.00'), ('FUNDO DE RESERVA', '30.00'),
        ('AGUA APTO - 09/10 A 10/11 5,20 M3', '40.00'), ('ESCADA ACADEMIA PC. 3/6', '20.00')])


def test_perfil_com_prazo_30_da_regua_e_destino_1190():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['codigo_administrativo'], p['codigo_easycollector'], p['dias'], p['origem_regua']['linha']) == (
        'bbz', '1146', '1190', 30, 172)
    assert not p.get('exigir_escopo_documental_destino')


def test_reconhece_amazonia_pelo_codigo_proprio_sem_confundir_com_abrolhos():
    perfil, codigo, _ = reconhecer(planilha([unidade('000101', bloco='A')], codigo='1146', nome=NOME))
    assert (perfil['id'], codigo, perfil['identidade_integracao']['codigo_easycollector']) == (PERFIL, '1146', '1190')
    perfil, _, _ = reconhecer(planilha([unidade('000101', bloco='D')], codigo='575', nome='CONDOMINIO JARDINS DO BRASIL'))
    assert perfil['id'] == 'abrolhos'
    with pytest.raises(ErroLeitura):
        reconhecer(planilha([unidade('000101', bloco='A')], codigo='575', nome=NOME))


def test_politica_15_reconhece_acessorios_sem_definir_competencia_pela_area_comum():
    regras = {r.id: r for r in POLITICAS_BBZ['descricao_obrigacao_bbz_condominio@1.5.0'].regras}
    assert regras['cota_area_comum'].papel == 'acessorio' and regras['cota_documental'].papel == 'principal'
    assert 'descricao_obrigacao_bbz_condominio@1.4.0' in POLITICAS_BBZ


def test_conversao_codigos_por_bloco_prazo_estrito_e_competencia(tmp_path):
    r = analisar(planilha([
        unidade('000101', bloco='A', recibos=[_cota('90000001', 31), _cota('90000002', 30, 'DEZ/2026')]),
        unidade('VG0001', bloco='VG', recibos=[_cota('90000003', 45, 'OUT/2026')])], codigo='1146', nome=NOME),
        PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='ficticio', destino=tmp_path)
    assert r['codificacao_template']['perfil_id'] == 'bbz_jardins_do_brasil_amazonia_template_diagnostico'
    linhas = sorted(_linhas(tmp_path), key=lambda l: l['CEDENTE'])  # 30 dias exatos não passam (> 30)
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in linhas] == [
        ('BLA-UNI0101-1190', 'BLA-UNI0101', 'COTA 11/2026'), ('BLVG-UNI0001-1190', 'BLVG-UNI0001', 'COTA 10/2026')]
    assert {(l['NM_CEDENTE_CEDENTE'], l['PRODUTO_CEDENTE']) for l in linhas} == {('BBZ', 'JARDIM DO BRASIL SUBCONDOMINIO AMAZONIA')}
    assert 'BBZ_HISTORICO_NAO_RECONHECIDO_OU_AMBIGUO' not in {o['codigo'] for o in r['ocorrencias']}


def test_bloco_fora_do_template_nao_recebe_codigo_de_integracao(tmp_path):
    r = analisar(planilha([unidade('000101', bloco='D', recibos=[_cota('90000001', 60)])], codigo='1146', nome=NOME),
                 PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='ficticio', destino=tmp_path)
    (codigo,) = r['codificacao_template']['unidades'].values()
    assert (codigo['estado'], codigo['motivo']) == ('provisorio', 'TORRE_SEM_MAPEAMENTO_DOCUMENTAL')
    assert all(not str(l['CEDENTE']).endswith('-1190') for l in _linhas(tmp_path))
