"""Parque das Acácias (SPAVIER, Superlógica XLSX, código 65): somente documentos fictícios.

003A sem a coluna "Atualiz." (9 colunas) e unidade impressa só com o número ("104", "1104"), sem bloco;
045A com a unidade só na primeira linha do grupo. Prazo 31 da régua; códigos BL00-UNI####-CONDOMINIO PARQUE
DAS ACACIAS e descrição COTA MM/AAAA - N pelo mês do vencimento, como o template.
"""
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from conversor.readers.superlogica_identity import leitor
from conversor.readers.superlogica_xlsx import CABECALHO_SEM_ATUALIZACAO
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from .fixtures import BASE, CPF, NOME, _salvar, brl, contato, contatos, inadimplentes, lancamento

PERFIL = 'parque_das_acacias'
NOME_IMPRESSO = 'CONDOMINIO PARQUE DAS ACACIAS'


def venc(dias):
    return f'{BASE - timedelta(days=dias):%d/%m/%y}'


def lanc9(dias=61, comp=None, codigo=9000001, principal='300.00', juros='3.00', multa='6.00', honorarios='0.00'):
    v = BASE - timedelta(days=dias)
    valores = [Decimal(x) for x in (principal, juros, multa, honorarios)]
    return [f'{v:%d/%m/%y}', comp or f'{v:%m/%Y}', dias, codigo] + [brl(x) for x in valores] + [brl(sum(valores))]


def inad9(unidades=None, *, nome=NOME_IMPRESSO, codigo='65', cabecalho=CABECALHO_SEM_ATUALIZACAO):
    """unidades: lista de (número impresso, nome, [lançamentos de 9 colunas])."""
    unidades = unidades if unidades is not None else [('104', NOME, [lanc9()])]
    b = Workbook(); s = b.active; s.title = 'pasta1'
    s.append([f'003A {nome} ({codigo})']); s.append(['Inadimplentes'])
    s.append([f'Valores atualizados até {BASE:%d/%m/%Y}'])
    principal = total = Decimal(0)
    for numero, pessoa, lancs in unidades:
        s.append([f'{numero}    - {pessoa}']); s.append(list(cabecalho))
        soma = [Decimal(0)] * 5
        for l in lancs:
            s.append(l)
            soma = [a + Decimal(x.replace('.', '').replace(',', '.')) for a, x in zip(soma, l[4:])]
        s.append([None, None, None, 'Total'] + [brl(x) for x in soma])
        principal += soma[0]; total += soma[4]
    s.append([f'{len(unidades)} unidades inadimplentes (10,00%)', None, brl(principal), None, None, None, brl(total),
              None, None])
    return _salvar(b)


def cont(registros=None):
    registros = registros if registros is not None else [contato(unidade='104')]
    return contatos(registros, nome=NOME_IMPRESSO, codigo='65')


def continuacao(nome, tipo):
    return [None, nome, tipo, '', '(16) 99999-0002', '', '', '', '', '', '', '', '', '', '']


def ctx():
    return ContextoLeitura(PERFIS[PERFIL]['condominio_id'], 'adm_spavier', 'x', 'teste', PERFIL)


def linhas(tmp):
    w = load_workbook(tmp / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    try:
        valores = list(w['Dados'].values)
    finally:
        w.close()
    return [dict(zip(valores[0], v)) for v in valores[1:]]


def test_perfil_spavier_prazo_31_linha_673():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha']) == (
        'superlogica_xlsx', 'adm_spavier', 31, 673)
    assert (p['nome_impresso'], p['codigo_relatorio'], p['superlogica_formato_unidade'],
            p['superlogica_proprietario_no_grupo']) == (NOME_IMPRESSO, '65', 'numero_sem_bloco', True)


def test_reconhece_pelo_relatorio_nome_e_codigo():
    assert reconhecer(inad9())[0]['id'] == PERFIL
    assert reconhecer(cont(), cadastro=True)[0]['id'] == PERFIL
    with pytest.raises(ErroLeitura):
        reconhecer(inad9(codigo='66'))


def test_layout_de_9_colunas_tem_atualizacao_zero_e_reconcilia():
    lote = leitor(PERFIS[PERFIL], False).ler(inad9([('104', NOME, [lanc9(61), lanc9(45, codigo=9000002)]),
                                                   ('1104', NOME, [lanc9(40, codigo=9000003)])]), contexto=ctx())
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('', '104'), ('', '1104')]
    assert {b.correcao for b in lote.boletos} == {Decimal(0)} and {b.juros for b in lote.boletos} == {Decimal('3.00')}
    assert {r.codigo for r in lote.ressalvas} >= {'SL_TOTAL_UNIDADE_RECONCILIADO', 'SL_FECHAMENTO_RECONCILIADO'}


def test_cabecalho_impresso_diferente_do_layout_e_recusado():
    # 9 colunas exigem exatamente o cabeçalho sem "Atualiz."; outro rótulo não é aceito.
    errado = ('Vencimento', 'Compet.', 'Atraso', 'Código', 'Principal', 'Juros', 'Multa', 'Atualiz.', 'Total')
    with pytest.raises(ErroLeitura):
        leitor(PERFIS[PERFIL], False).ler(inad9(cabecalho=errado), contexto=ctx())


def test_layout_de_10_colunas_continua_valendo():
    perfil = dict(PERFIS[PERFIL], superlogica_formato_unidade='numero_bloco')
    lote = leitor(perfil, False).ler(inadimplentes([('004 BLOCO 01', NOME, [lancamento(atualizacao='0.50')])],
                                                   nome=NOME_IMPRESSO, codigo='65'), contexto=ctx())
    assert [b.correcao for b in lote.boletos] == [Decimal('0.50')]


@pytest.mark.parametrize('numero', ['10', '12345', '104 A', '104 BLOCO 01'])
def test_unidade_fora_do_padrao_fica_retida(numero):
    lote = leitor(PERFIS[PERFIL], False).ler(inad9([(numero, NOME, [lanc9()])]), contexto=ctx())
    assert 'SL_UNIDADE_FORA_DO_PADRAO_DOCUMENTADO' in {r.codigo for r in lote.ressalvas}


def test_contatos_so_do_proprietario_do_grupo():
    lote = leitor(PERFIS[PERFIL], True).ler(cont([
        contato(unidade='104'), continuacao('MORADOR FICTICIO', 'Residente'),
        contato(unidade='1104', nome='OUTRA PESSOA FICTICIA', documento=''),
        continuacao('IMOBILIARIA FICTICIA', 'Imobiliária')]), contexto=ctx())
    assert sorted((p.nome, p.unidade_id) for p in lote.pessoas) == sorted(
        [(NOME, u.id) for u in lote.unidades if u.unidade_original == '104']
        + [('OUTRA PESSOA FICTICIA', u.id) for u in lote.unidades if u.unidade_original == '1104'])


def test_dois_proprietarios_no_grupo_nao_associam_ninguem():
    lote = leitor(PERFIS[PERFIL], True).ler(cont([
        contato(unidade='104'), contato(unidade='1104'), continuacao('SEGUNDA PESSOA', 'Proprietário')]), contexto=ctx())
    assert [p.nome for p in lote.pessoas] == [NOME]
    assert 'SL_PROPRIETARIOS_MULTIPLOS_NAO_ASSOCIADOS' in {r.codigo for r in lote.ressalvas}


def test_conversao_prazo_31_codigos_e_mes_do_vencimento(tmp_path):
    # Competência impressa do mês anterior ao vencimento: o rótulo usa o mês do vencimento, como o template.
    v61 = BASE - timedelta(days=61)
    anterior = f'{(v61.replace(day=1) - timedelta(days=1)):%m/%Y}'
    raw = inad9([('104', NOME, [lanc9(61, comp=anterior), lanc9(32, codigo=9000002), lanc9(31, codigo=9000003)])])
    r = analisar(raw, PedidoDiagnostico(data_ref=BASE, modo='A'), processamento_id='acacias_ficticio', destino=tmp_path,
                 cadastro=cont(), historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas(tmp_path) if l['VL_PARCELA']]
    # 31 dias exatos não passam (> 31).
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE']) for l in dividas] == [
        ('BL00-UNI0104-CONDOMINIO PARQUE DAS ACACIAS', 'BL00-UNI0104', f'COTA {v61:%m/%Y} - 1'),
        ('BL00-UNI0104-CONDOMINIO PARQUE DAS ACACIAS', 'BL00-UNI0104', f'COTA {BASE - timedelta(days=32):%m/%Y} - 2')]
    d = dividas[0]
    assert (d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE'], d['NOME'], d['CPF'], d['VL_PARCELA']) == (
        'SPAVIER', 'CONDOMINIO PARQUE DAS ACACIAS', NOME, CPF, 300)


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http_inadimplencia_e_contatos(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': BASE.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.xlsx', inad9()), 'cadastro': ('c.xlsx', cont())})
        assert r.status_code == 200, r.text
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-17', 'NAO_EXECUTADA')
