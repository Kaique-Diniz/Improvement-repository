"""Condomínio Residencial Itaquera (ALTERNATIVA ADM): somente documentos fictícios.

Inadimplência em planilha XLSX da administradora (sem totais impressos) e cadastro AlmahCondos "PROPRIETÁRIOS" com
unidades em bloco ("01 BLOCO A"). Só "REF. MÊS MM/AAAA" vira cota; demais naturezas ficam retidas. Prazo 30 da
régua; BLA-UNI0001-CONDOMINIO RESIDENCIAL ITAQUERA; COTA MM/AAAA - N pelo vencimento.
"""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.almah_pdf import LeitorAlmahProprietarios
from conversor.readers.almah_planilha_xlsx import LeitorAlmahPlanilhaInadimplencia, eh_almah_planilha
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import (CAB_PLANILHA, CORTE, NOME_ITA, NOME_ITA_CADASTRO, linha_planilha, planilha, proprietario,
                       proprietarios)

PID = 'itaquera'
PRODUTO = 'CONDOMINIO RESIDENCIAL ITAQUERA'


def ctx():
    return ContextoLeitura(PERFIS[PID]['condominio_id'], 'adm_alternativa', 'x', 'teste', PID)


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def completo():
    return planilha([linha_planilha('BLOCO A 01', 'BL 600001', 90),
                     linha_planilha('BLOCO A 01', 'BL 600002', 60, nome='PESSOA FICTICIA *'),
                     linha_planilha('BLOCO A 01', 'BL 600003', 45, complemento='REF.: ACORDO VENCIDO.'),
                     linha_planilha('BLOCO A 01', 'BL 600004', 40,
                                    complemento=f'REF. MÊS 08/2026 MULTA POR ANIMAL FICTICIO'),
                     linha_planilha('BLOCO A 01', 'BC 600005', 50),
                     linha_planilha('BLOCO A 01', 'BL 600006', 10)])


def cad():
    return proprietarios([proprietario('01 BLOCO A'), proprietario('02 BLOCO A', cpf='529.982.247-25')],
                         nome=NOME_ITA_CADASTRO, desloc=1.0)


def test_perfil_alternativa_prazo_30_linha_631():
    p = PERFIS[PID]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['nome_impresso'], p['nome_impresso_cadastro'],
            p['almah_variantes']) == ('almah_pdf', 30, 631, NOME_ITA, NOME_ITA_CADASTRO,
                                      {'inadimplencia': 'planilha_xlsx', 'cadastro': 'proprietarios'})
    assert reconhecer(completo())[1] == PID and reconhecer(cad(), cadastro=True)[1] == PID


def test_planilha_identificada_so_com_titulo_e_cabecalho_exatos():
    assert eh_almah_planilha(completo()) == (NOME_ITA, CORTE)
    assert eh_almah_planilha(planilha(cabecalho=CAB_PLANILHA[:-1] + ('Total',))) is None
    with pytest.raises(ErroLeitura):
        reconhecer(planilha(nome='OUTRO FICTICIO'))
    with pytest.raises(ErroLeitura):
        reconhecer(completo(), cadastro=True)


def test_natureza_so_cota_explicita_e_demais_retidas():
    lote = LeitorAlmahPlanilhaInadimplencia(NOME_ITA).ler(completo(), contexto=ctx())
    cota, marcada, acordo, multa, bc, recente = lote.boletos
    u, = lote.unidades
    assert (u.bloco_original, u.unidade_original) == ('A', '01')
    assert cota.competencia is not None and cota.composicao.total_original == Decimal('250.00')
    assert (cota.multa, cota.juros) == (Decimal('5.00'), Decimal('2.50'))
    criticos = {r.registro_id for r in lote.ressalvas if r.codigo == 'ALMAH_PLANILHA_NATUREZA_NAO_VALIDADA_RETIDA'}
    assert criticos == {acordo.id, multa.id, bc.id}
    assert acordo.competencia is None and multa.competencia is None and bc.competencia is not None
    assert {r.registro_id for r in lote.ressalvas if r.codigo == 'ALMAH_PLANILHA_MARCA_SEM_LEGENDA_NO_NOME'} == {marcada.id}
    assert sum(r.codigo == 'ALMAH_PLANILHA_LINHA_ORIGINAL' for r in lote.ressalvas) == 6
    assert any(r.codigo == 'ALMAH_PLANILHA_SEM_TOTAIS_IMPRESSOS' for r in lote.ressalvas)


@pytest.mark.parametrize('linhas_ruins, codigo', [
    ([linha_planilha(total='999.00')], 'ALMAH_PLANILHA_TOTAL_DO_BOLETO_DIVERGENTE'),
    ([linha_planilha(doc='BL 600001'), linha_planilha(doc='BL 600001', dias=70)], 'ALMAH_PLANILHA_DOCUMENTO_REPETIDO'),
    ([linha_planilha(unidade='A 01')], 'ALMAH_PLANILHA_UNIDADE_OU_DOCUMENTO_INVALIDO'),
])
def test_linha_inconsistente_rejeita_a_planilha(linhas_ruins, codigo):
    with pytest.raises(ErroLeitura) as e:
        LeitorAlmahPlanilhaInadimplencia(NOME_ITA).ler(planilha(linhas_ruins), contexto=ctx())
    assert e.value.codigo == codigo


def test_cadastro_com_bloco_em_duas_linhas():
    c = LeitorAlmahProprietarios(NOME_ITA_CADASTRO).ler(cad(), contexto=ctx())
    assert c.unidades_lidas == ('01 BLOCO A', '02 BLOCO A')
    assert c.pessoas[0].documento.valor == '11144477735'


def test_conversao_cotas_com_bloco_e_proprietario_do_cadastro(tmp_path):
    r = analisar(completo(), PedidoDiagnostico(data_ref=CORTE, modo='A'), processamento_id='itaquera_ficticio',
                 destino=tmp_path, cadastro=cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    assert sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'][:4], l['NM_DIVIDA_CEDENTE'][-4:],
                   l['VL_PARCELA'], l['PRODUTO_CEDENTE'], l['CPF']) for l in dividas) == [
        ('BLA-UNI0001-' + PRODUTO, 'BLA-UNI0001', 'COTA', ' - 1', 250.0, PRODUTO, '11144477735'),
        ('BLA-UNI0001-' + PRODUTO, 'BLA-UNI0001', 'COTA', ' - 2', 250.0, PRODUTO, '11144477735')]
    assert {l['NOME'] for l in dividas} == {'PESSOA FICTICIA PROPRIETARIA'}


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': CORTE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.xlsx', completo()), 'cadastro': ('c.pdf', cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
