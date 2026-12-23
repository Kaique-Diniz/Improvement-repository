"""Condomínio Edifício Nebraska (ALTERNATIVA ADM, AlmahCondos em PDF): somente documentos fictícios.

Variante com correção monetária (coluna CORREÇÃO; boleto em até cinco linhas) + Proprietários e Locatários. Prazo 30
da régua; unidade "1001" -> BL00-UNI1001-NEBRASKA; descrição COTA MM/AAAA - N do vencimento; acordo e BC retidos.
"""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.almah_pdf import FORMATO_COM_CORRECAO, LeitorAlmahCadastro, LeitorAlmahInadimplenciaComCorrecao
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import (CPF, EMISSAO, NOME_NEB, NOME_NEB_CADASTRO, PROPRIETARIO, boleto_correcao, cadastro,
                       inadimplencia, inadimplencia_com_correcao, unidade_cad, venc)

PID = 'nebraska'


def ctx():
    return ContextoLeitura(PERFIS[PID]['condominio_id'], 'adm_alternativa', 'x', 'teste', PID)


def ler(raw):
    return LeitorAlmahInadimplenciaComCorrecao(NOME_NEB).ler(raw, contexto=ctx())


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def completo():
    return inadimplencia_com_correcao([
        [boleto_correcao('1001', '500001', 31), boleto_correcao('1001', '500002', 60, rotulo='mes'),
         boleto_correcao('1001', '500003', 30)],
        [boleto_correcao('1002', '500004', 70, acordo=True), boleto_correcao('1002', '500005', 300, tipo_doc='BC')]])


def cad():
    return cadastro([unidade_cad('1001'), unidade_cad('1002'), unidade_cad('1003*')], nome=NOME_NEB_CADASTRO)


def test_perfil_alternativa_prazo_30_linha_580():
    p = PERFIS[PID]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['nome_impresso'], p['nome_impresso_cadastro'],
            p['almah_variantes']['inadimplencia']) == ('almah_pdf', 30, 580, NOME_NEB, NOME_NEB_CADASTRO, 'com_correcao')


def test_reconhece_variante_com_correcao():
    assert reconhecer(inadimplencia_com_correcao())[1:] == (PID, FORMATO_COM_CORRECAO)
    assert reconhecer(cad(), cadastro=True)[1] == PID


def test_correcao_separada_e_competencia_com_e_sem_rotulo():
    lote = ler(inadimplencia_com_correcao([[boleto_correcao('1001', '500001', 40),
                                            boleto_correcao('1001', '500002', 60, rotulo='mes')]]))
    assert [(b.composicao.total_original, b.multa, b.juros, b.correcao, b.competencia) for b in lote.boletos] == [
        (Decimal('400.00'), Decimal('8.00'), Decimal('4.00'), Decimal('2.00'), f'{venc(40):%Y-%m}'),
        (Decimal('400.00'), Decimal('8.00'), Decimal('4.00'), Decimal('2.00'), f'{venc(60):%Y-%m}')]


def test_acordo_e_bc_sem_acordo_retidos():
    lote = ler(inadimplencia_com_correcao([[boleto_correcao('1002', '500004', 70, acordo=True),
                                            boleto_correcao('1002', '500005', 300, tipo_doc='BC')]]))
    criticos = {r.registro_id: r.codigo for r in lote.ressalvas if r.gravidade == 'critico'}
    a, bc = lote.boletos
    assert (criticos[a.id], criticos[bc.id], a.competencia) == (
        'ALMAH_PARCELA_DE_ACORDO_RETIDA', 'ALMAH_DOCUMENTO_BC_SEM_ACORDO_RETIDO', None)


def test_corpo_perto_do_rodape_e_lido():
    assert len(ler(inadimplencia_com_correcao([[boleto_correcao()]], y0=110.0)).boletos) == 1


@pytest.mark.parametrize('raw,codigo', [
    (lambda: inadimplencia_com_correcao(correcao_filtro='Não'), 'ALMAH_FILTRO_DE_ENCARGOS_INCOMPATIVEL'),
    (lambda: inadimplencia_com_correcao([[boleto_correcao(total='415.00')]]), 'ALMAH_TOTAL_DO_BOLETO_DIVERGENTE'),
    (lambda: inadimplencia(nome=NOME_NEB), 'ALMAH_FILTRO_DE_ENCARGOS_INCOMPATIVEL'),
])
def test_falha_fechada(raw, codigo):
    with pytest.raises(ErroLeitura) as e:
        ler(raw())
    assert e.value.codigo == codigo


def test_unidade_do_cadastro_com_marca_fica_como_impressa():
    c = LeitorAlmahCadastro(NOME_NEB_CADASTRO).ler(cad(), contexto=ctx())
    assert c.unidades_lidas == ('1001', '1002', '1003*')
    assert [r.valores_originais for r in c.ressalvas if r.codigo == 'ALMAH_CADASTRO_UNIDADE_COM_MARCA_NAO_EXPLICADA'] == [('1003*',)]


def test_conversao_prazo_30_numerada_pelo_vencimento(tmp_path):
    r = analisar(completo(), PedidoDiagnostico(data_ref=EMISSAO, modo='A'), processamento_id='nebraska_ficticio',
                 destino=tmp_path, cadastro=cad(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PID
    dividas = [[l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA'], l['NOME'], l['CPF'], l['PRODUTO_CEDENTE']]
               for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 30 dias exatos não passam; acordo e BC ficam retidos.
    comum = [PROPRIETARIO, CPF, 'CONDOMINIO EDIFICIO NEBRASKA']
    assert sorted(dividas, key=lambda d: d[1][-1]) == [
        ['BL00-UNI1001-NEBRASKA', f'COTA {venc(60):%m/%Y} - 1', 400.0, *comum],
        ['BL00-UNI1001-NEBRASKA', f'COTA {venc(31):%m/%Y} - 2', 400.0, *comum]]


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
    assert 'acordo' in h['decisoes_aceitas'] and 'retidos' in h['decisoes_aceitas']
