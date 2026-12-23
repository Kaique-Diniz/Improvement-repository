"""Condomínio Square Residence (ALTERNATIVA ADM, AlmahCondos em PDF): somente documentos fictícios.

Relatório com encargos em que a unidade abre o boleto (sem APARTAMENTO) e o nosso número fica abaixo de "NN:";
página seguinte sem cabeçalho de colunas. Cadastro com unidade "|0101" sem tipo. Prazo 90 da régua;
BL00-UNI0101-CONDOMINIO SQUARE RESIDENCE e vagas VE-01 / VE-01-M01 sem prefixo; COTA MM/AAAA sem número.
"""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.almah_pdf import LeitorAlmahCadastro, LeitorAlmahInadimplenciaUnidadeNaLinha
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import (EMISSAO, NOME_SQ, OUTRO_CPF, agrupamento, boleto, cadastro, inadimplencia_unidade_na_linha,
                       unidade_cad, venc)

PID = 'square_residence'
PRODUTO = 'CONDOMINIO SQUARE RESIDENCE'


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
    return inadimplencia_unidade_na_linha(
        [[boleto('0101', '100001', 120, nn='50010001')]],
        pagina2=[[agrupamento([('0202', '200002', '900.00'), ('VE-01', '200003', '60.00'),
                               ('VE-02-M01', '200004', '70.00')], doc='200001', dias=100)]])


def cad(**kw):
    return cadastro([unidade_cad('0101'), unidade_cad('0202', cpf=OUTRO_CPF), unidade_cad('VE-01'),
                     unidade_cad('VE-02-M01')], nome=NOME_SQ, sem_tipo=True, **kw)


def test_perfil_alternativa_prazo_90_linha_467():
    p = PERFIS[PID]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['nome_impresso'], p['almah_variantes']) == (
        'almah_pdf', 90, 467, NOME_SQ, {'inadimplencia': 'unidade_na_linha', 'cadastro': 'proprietarios_locatarios'})
    assert reconhecer(completo())[1] == PID and reconhecer(cad(), cadastro=True)[1] == PID


def test_unidade_na_linha_agrupamento_e_pagina_sem_cabecalho():
    lote = LeitorAlmahInadimplenciaUnidadeNaLinha(NOME_SQ).ler(completo(), contexto=ctx())
    u = {x.id: x.unidade_original for x in lote.unidades}
    assert sorted((u[b.unidade_id], b.identificador, b.composicao.total_original) for b in lote.boletos) == [
        ('0101', '100001', Decimal('300.00')), ('0202', '200002', Decimal('900.00')),
        ('VE-01', '200003', Decimal('60.00')), ('VE-02-M01', '200004', Decimal('70.00'))]
    apto = next(b for b in lote.boletos if b.identificador == '100001')
    assert (apto.multa, apto.juros, apto.competencia) == (Decimal('6.00'), Decimal('3.00'), f'{venc(120):%Y-%m}')
    original = next(r for r in lote.ressalvas if r.codigo == 'ALMAH_BOLETO_ORIGINAL')
    assert '"nn": "NN: 50010001"' in original.valores_originais[0]
    assert sum(r.codigo == 'ALMAH_COMPONENTE_DE_AGRUPAMENTO' for r in lote.ressalvas) == 3


def test_variante_padrao_nao_le_unidade_na_linha():
    from conversor.readers.almah_pdf import LeitorAlmahInadimplencia
    with pytest.raises(ErroLeitura):
        LeitorAlmahInadimplencia(NOME_SQ).ler(completo(), contexto=ctx())


def test_cadastro_sem_tipo_e_endereco_continuado_na_pagina_seguinte():
    c = LeitorAlmahCadastro(NOME_SQ).ler(cad(quebra=True), contexto=ctx())
    assert c.unidades_lidas == ('0101', '0202', 'VE-01', 'VE-02-M01')
    assert [p.documento.valor for p in c.pessoas][:2] == ['11144477735', OUTRO_CPF]


def test_conversao_prazo_90_codigos_e_descricao(tmp_path):
    r = analisar(completo(), PedidoDiagnostico(data_ref=EMISSAO, modo='A'), processamento_id='square_ficticio',
                 destino=tmp_path, cadastro=cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    dividas = sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA'], l['PRODUTO_CEDENTE'])
                     for l in linhas(tmp_path) if l['VL_PARCELA'])
    assert dividas == sorted([
        ('BL00-UNI0101-' + PRODUTO, 'BL00-UNI0101', f'COTA {venc(120):%m/%Y}', 300.0, PRODUTO),
        ('BL00-UNI0202-' + PRODUTO, 'BL00-UNI0202', f'COTA {venc(100):%m/%Y}', 900.0, PRODUTO),
        ('VE-01-' + PRODUTO, 'VE-01', f'COTA {venc(100):%m/%Y}', 60.0, PRODUTO),
        ('VE-02-M01-' + PRODUTO, 'VE-02-M01', f'COTA {venc(100):%m/%Y}', 70.0, PRODUTO)])


def test_prazo_de_90_dias_e_estrito(tmp_path):
    curto = inadimplencia_unidade_na_linha([[boleto('0101', '100001', 90, nn='50010001')]])
    r = analisar(curto, PedidoDiagnostico(data_ref=EMISSAO, modo='A'), processamento_id='square_prazo',
                 destino=tmp_path, cadastro=cad(), historico=(), estado_historico='nao_disponivel')
    assert r['resumo']['dividas_efetivamente_geradas'] == 0


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMISSAO.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', completo()), 'cadastro': ('c.pdf', cad())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
