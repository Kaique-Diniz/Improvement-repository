"""Condomínio Solar dos Duques (CONDOFY): unidade "Bloco N-NNN", dois clientes na unidade e planilha com BLOCO."""
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.condofy_devedores_pdf import LeitorCondofyDevedoresPDF
from conversor.readers.proprietarios_unidade_xlsx import LeitorProprietariosUnidade
from conversor.readers.text_support import ContextoLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import CPF_A, NEGOCIACAO, NORMAIS, cota, planilha, relatorio

PERFIL = 'solar_dos_duques'
BASE_SD = date(2026, 10, 14)
CNPJ_SD = '00120484000102'
CAB = ['BLOCO', 'Unidade', 'Nome / Razão social proprietário', 'email principal', 'email secundário', 'CPF / CNPJ',
       'Celular', 'Outro tel / fixo']


def ctx():
    return ContextoLeitura('cond_condofy_solar_dos_duques', 'condofy', 'x', 'teste', PERFIL)


def cenario(segundo_cliente=True):
    def mutar(conteudo):
        if not segundo_cliente:
            return conteudo
        # Na 2ª cota da unidade Bloco 1-404, outro "Nome Cliente" impresso (como no relatório real).
        alvo = next(y for x, y, t in conteudo if t == '08-02-2026')
        return conteudo + [(71, alvo, 'OUTRO CLIENTE FICTICIO')]
    return relatorio([
        (NORMAIS, [('Bloco 1-102', 'PESSOA FICTICIA UM', [cota('Normal', '08-07-2026'), cota('Normal', '08-09-2026')]),
                   ('Bloco 1-404', 'PESSOA FICTICIA QUATRO', [cota('Normal', '08-01-2026'), cota('Normal', '08-02-2026')])]),
        (NEGOCIACAO, [('Bloco 2-201', 'PESSOA FICTICIA DOIS', [cota('Jurídico', '08-05-2026')])])],
        nome='Solar dos Duques', cnpj=CNPJ_SD, mutar=mutar)


def cadastro():
    return planilha([(1.0, 102.0, 'PESSOA FICTICIA UM', 'um@example.invalid', None, CPF_A, '(21) 9 9999-0001 ', None),
                     (1.0, 404.0, 'PESSOA FICTICIA QUATRO', 'q@example.invalid', None, '529.982.247-25', None, None),
                     (2.0, 201.0, 'PESSOA FICTICIA DOIS', 'd@example.invalid', None, '11.222.333/0001-81\n', None,
                      '(21) 2345-6789')], cabecalho=CAB)


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_prazo_60_linha_146():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['dias'], p['origem_regua']['linha'], p['cnpj_impresso']) == ('condofy_pdf', 60, 146, CNPJ_SD)


def test_unidade_com_bloco_e_dois_clientes_retida():
    lote = LeitorCondofyDevedoresPDF().ler(cenario(), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [
        ('Bloco 1', '102'), ('Bloco 1', '404'), ('Bloco 2', '201')]
    retidas = {r.registro_id for r in lote.ressalvas if r.codigo == 'CONDOFY_CLIENTES_DISTINTOS_NA_UNIDADE'}
    u404 = next(u.id for u in lote.unidades if u.unidade_original == '404')
    assert retidas == {b.id for b in lote.boletos if b.unidade_id == u404}
    sem = LeitorCondofyDevedoresPDF().ler(cenario(segundo_cliente=False), contexto=ctx())
    assert not [r for r in sem.ressalvas if r.codigo == 'CONDOFY_CLIENTES_DISTINTOS_NA_UNIDADE']


def test_planilha_com_bloco_e_telefones():
    c = LeitorProprietariosUnidade().ler(cadastro(), contexto=ctx())
    assert [(r.unidade, len(r.telefones), r.documento is not None) for r in c.registros] == [
        ('Bloco 1-102', 1, True), ('Bloco 1-404', 0, True), ('Bloco 2-201', 1, True)]


def test_conversao_codigo_bloco_e_retencao(tmp_path):
    r = analisar(cenario(), PedidoDiagnostico(data_ref=BASE_SD, modo='A'), processamento_id='duques_ficticio',
                 destino=tmp_path, cadastro=cadastro(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 14/10, > 60 dias: 08-07 (98) e 08-05 entram; 08-09 (36) fica fora; a 404 (dois clientes) fica retida.
    assert sorted((l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['CPF']) for l in dividas) == [
        ('BL01-UNI0102-SOLAR DOS DUQUES', 'BL01-UNI0102', 'COTA 07/2026', CPF_A.replace('.', '').replace('-', '')),
        ('BL02-UNI0201-SOLAR DOS DUQUES', 'BL02-UNI0201', 'COTA 05/2026', '11222333000181')]
    assert {l['FONE1'] for l in dividas} == {'999990001', '23456789'}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE_SD.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.xlsx', cadastro())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
