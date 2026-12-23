"""London Park (OTAC, Condomínio21, carta com seção ACORDOS): somente documentos fictícios."""
from collections import Counter
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.condominio21_pdf import LeitorCondominio21PDF, originais
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import proprietario
from .fixtures_london import BASE_LP, SACADO, cadastro, componente, financeiro, parcela

PERFIL = 'london_park'


def ctx():
    return ContextoLeitura('condominio_london_park', 'otac', 'x', 'teste', PERFIL)


def cenario(**kw):
    """A-101: cotas de 08 e 09/2026 e parcela 02/05 vencida do acordo 7 (03 a 05/05 a vencer); B-005: cota de outubro."""
    unidades = [
        ('A-101', [(SACADO, [componente(mes='08/2026', venc='10/08/2026', valor='300.00'),
                             componente(natureza='Fundo de Reserva', mes='08/2026', venc='10/08/2026', valor='30.00'),
                             componente(mes='09/2026', venc='27/09/2026', valor='300.00'),
                             componente(natureza='Taxa de Condomínio (02/05)', mes='09/2026', venc='15/09/2026', valor='50.00'),
                             componente(natureza='Fundo de Reserva (02/05)', mes='09/2026', venc='15/09/2026', valor='5.00')])]),
        ('B-005', [(SACADO, [componente(mes='10/2026', venc='10/10/2026', valor='310.00')])])]
    acordos = [('A-101', SACADO, [parcela(parcela=f'0{i}/05', mes=f'{9 + i}/2026' if 9 + i <= 12 else f'0{i - 3}/2027',
                                          venc=f'15/{9 + i}/2026' if 9 + i <= 12 else f'15/0{i - 3}/2027')
                                  for i in (3, 4, 5)])]
    return financeiro(unidades, acordos, **kw)


def linhas(tmp):
    w = load_workbook(next(tmp.rglob('TESTE_LOCAL_NAO_IMPORTAR.xlsx')))
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_otac_prazo_31_linha_629():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['administradora_impressa'], p['dias'], p['origem_regua']['linha']) == (
        'condominio21', 'otac', 'OTAC CONDOMÍNIOS', 31, 629)
    assert p['exclusoes'] == []


def test_reconhece_financeiro_e_cadastro_pelo_nome_impresso():
    assert reconhecer(cenario())[0]['id'] == PERFIL
    assert reconhecer(cadastro(), cadastro=True)[0]['id'] == PERFIL


def test_unidade_letra_hifen_e_acordos_retidos():
    lote = LeitorCondominio21PDF().ler(cenario(), contexto=ctx())
    assert sorted((u.bloco_original, u.unidade_original) for u in lote.unidades) == [('A', '101'), ('B', '005')]
    dados = originais(lote)
    criticos = {r.registro_id: r for r in lote.ressalvas if r.gravidade == 'critico'}
    a_vencer = [b for b in lote.boletos if dados[b.id].get('secao') == 'acordos']
    assert [(dados[b.id]['acordo'], dados[b.id]['parcela'], b.competencia) for b in a_vencer] == [
        ('7', '03/05', None), ('7', '04/05', None), ('7', '05/05', None)]
    assert {criticos[b.id].codigo for b in a_vencer} == {'C21_PARCELA_DE_ACORDO_RETIDA'}
    vencida, = [b for b in lote.boletos if b.vencimento == date(2026, 9, 15)]
    assert (criticos[vencida.id].codigo, criticos[vencida.id].valores_originais) == (
        'C21_PARCELA_DE_ACORDO_VENCIDA_RETIDA', ('7', '02/05'))
    assert sum(b.id in criticos for b in lote.boletos) == 4


def test_parcela_na_natureza_sem_acordo_comprovado_fica_retida():
    raw = financeiro([('A-101', [(SACADO, [componente(natureza='Taxa de Condomínio (02/07)', venc='15/09/2026')])])])
    lote = LeitorCondominio21PDF().ler(raw, contexto=ctx())
    assert [r.codigo for r in lote.ressalvas if r.gravidade == 'critico'] == ['C21_PARCELA_SEM_ACORDO_COMPROVADO_RETIDA']


@pytest.mark.parametrize('alvo,codigo', [("Total 'A-101':", 'C21_TOTAL_ACORDOS_UNIDADE_DIVERGENTE'),
                                         ('Total:', 'C21_TOTAL_ACORDOS_DIVERGENTE')])
def test_totais_da_secao_de_acordos_sao_conferidos(alvo, codigo):
    def mutar(pi, conteudo):
        # Altera só o total da seção de acordos (valor na coluna x=545 na mesma linha do rótulo x>=450).
        ys = [y for x, y, t in conteudo if t == alvo and x >= 450]
        return [(x, y, '9,99') if y in ys and x == 545 else (x, y, t) for x, y, t in conteudo]
    with pytest.raises(ErroLeitura) as e:
        LeitorCondominio21PDF().ler(cenario(mutar=mutar), contexto=ctx())
    assert e.value.codigo == codigo


def test_quantidade_de_lancamentos_impressa_e_conferida():
    with pytest.raises(ErroLeitura) as e:
        LeitorCondominio21PDF().ler(cenario(quantidade=99), contexto=ctx())
    assert e.value.codigo == 'C21_QUANTIDADE_DE_LANCAMENTOS_DIVERGENTE'


def test_paginacao_dentro_da_secao_de_acordos():
    lote = LeitorCondominio21PDF().ler(cenario(por_pagina=16), contexto=ctx())
    assert sum(r.codigo == 'C21_PARCELA_DE_ACORDO_RETIDA' for r in lote.ressalvas) == 3


def test_conversao_prazo_31_sem_parcela_no_rotulo_e_acordos_fora(tmp_path):
    cad = cadastro([proprietario()])
    r = analisar(cenario(), PedidoDiagnostico(data_ref=BASE_LP, modo='A'), processamento_id='london_ficticio',
                 destino=tmp_path, cadastro=cad, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 27/09 tem exatamente 31 dias em 28/10 (não passa); a parcela 02/05 de acordo vencida fica retida.
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], l['VL_PARCELA']) for l in dividas] == [
        ('BLA-UNI0101-CONDOMINIO LONDON PARK', 'BLA-UNI0101', 'COTA 08/2026', 330)]
    d = dividas[0]
    assert (d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE'], d['CPF']) == (
        'OTAC ADMINISTRACAO DE CONDOMINIOS', 'CONDOMINIO LONDON PARK', '11144477735')


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_cadastro(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE_LP.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', cenario()), 'cadastro': ('c.pdf', cadastro())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-18', 'NAO_EXECUTADA')
