"""Residencial Parque dos Rios I (BRCondomínio, Administração Solaris): somente documentos fictícios."""
from collections import Counter
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conversor.application.brcondominio import associar
from conversor.domain.parque_dos_rios import complemento_unidade
from conversor.readers.brcondominio_pdf import LeitorBRCondominioDebitos, LeitorBRCondominioUnidades
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from .fixtures import CPF, GERADO, NOME_COND, OUTRO_CPF, debitos, pessoa, titulo, unidades

PERFIL = 'parque_dos_rios_i'


def ctx():
    return ContextoLeitura('condominio_parque_dos_rios_i', 'solaris', 'x', 'teste', PERFIL)


def ler(raw):
    return LeitorBRCondominioDebitos(NOME_COND).ler(raw, contexto=ctx())


def ler_cadastro(raw):
    return LeitorBRCondominioUnidades(NOME_COND).ler(raw, contexto=ctx())


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_leitor_le_por_posicao_com_descricao_continuada_entre_paginas():
    raw = debitos([[titulo('10000001', descricao=('TAXA EXTRA -', 'PAGAMENTO DE DIVIDAS'))],
                   [titulo('10000002', valor='50.00', dias=120)]])
    lote = ler(raw)
    assert [b.identificador for b in lote.boletos] == ['10000001', '10000002']
    b = lote.boletos[0]
    assert b.composicao.total_original == Decimal('100.00') and (b.multa, b.juros) == (Decimal('2.00'), Decimal('3.00'))
    assert b.composicao.itens[0].descricao_original == 'TAXA EXTRA - PAGAMENTO DE DIVIDAS'
    assert b.competencia is None and lote.unidades[0].unidade_original == 'T1302'
    codigos = Counter(r.codigo for r in lote.ressalvas)
    assert codigos['BRC_TOTAL_UNIDADE_RECONCILIADO'] == 1 and codigos['BRC_TOTAL_GERAL_RECONCILIADO'] == 1


def test_devido_arredondado_pela_fonte_fica_informativo():
    lote = ler(debitos([[titulo(devido='105.01')]]))
    assert 'BRC_DEVIDO_ARREDONDADO_PELA_FONTE' in {r.codigo for r in lote.ressalvas}


@pytest.mark.parametrize('raw,codigo', [
    (lambda: debitos(total_unidade='999.00'), 'BRC_TOTAL_UNIDADE_VALOR_DIVERGENTE'),
    (lambda: debitos([[titulo(devido='200.00')]]), 'BRC_DEVIDO_DIVERGENTE'),
    (lambda: debitos([[titulo(pagamento='01/12/2026')]]), 'BRC_TITULO_COM_PAGAMENTO_NAO_SUPORTADO'),
    (lambda: debitos([[titulo('10000001'), titulo('10000001', descricao=('Outra',))]]), 'BRC_TITULO_REPETIDO')])
def test_inconsistencias_bloqueiam(raw, codigo):
    with pytest.raises(ErroLeitura) as erro:
        ler(raw())
    assert erro.value.codigo == codigo


def test_outro_condominio_e_recusado():
    with pytest.raises(ErroLeitura) as erro:
        LeitorBRCondominioDebitos('CONDOMINIO RESIDENCIAL PARQUE DOS RIOS 2').ler(debitos(), contexto=ctx())
    assert erro.value.codigo == 'BRC_IDENTIDADE_DIVERGENTE'


@pytest.mark.parametrize('unidade,esperado', [('T1302', 'BLT1-0302'), ('T4203', 'BLT4-0203')])
def test_codificacao_do_template(unidade, esperado):
    assert complemento_unidade(unidade) == esperado


@pytest.mark.parametrize('unidade', ['T0302', 'T13021', 'SÍNDICO', '1302'])
def test_unidade_fora_do_padrao_nao_e_codificada(unidade):
    with pytest.raises(ValueError):
        complemento_unidade(unidade)


def test_associacao_somente_ao_proprietario_unico():
    lote = ler(debitos([[titulo('1', 'T1302'), titulo('2', 'T1303'), titulo('3', 'T1304'), titulo('4', 'T1401')]]))
    cad = ler_cadastro(unidades([
        ('T1302', [pessoa(), pessoa('OCUPANTE FICTICIO', 'Proprietário/Ocupante', '529.982.247-25')]),
        ('T1303', [pessoa('A FICTICIA'), pessoa('B FICTICIA', documento='529.982.247-25')]),
        ('T1304', [pessoa('INQUILINO FICTICIO', 'Inquilino')])]))
    _, pessoas, resumo, revisao = associar(lote, cad)
    por_unidade = {lote.unidades[i].unidade_original: p for i, p in enumerate(
        pessoas[b.id] for b in lote.boletos)}
    assert por_unidade['T1302'].nome == 'PESSOA FICTICIA PROPRIETARIA' and por_unidade['T1302'].documento.valor == CPF
    assert [(t.ddd, t.numero) for t in por_unidade['T1302'].contato.telefones] == [('92', '999990001')]
    assert all(por_unidade[u].nome == '' and por_unidade[u].documento is None for u in ('T1303', 'T1304', 'T1401'))
    assert sorted(r['motivo'] for r in revisao) == ['BRC_PROPRIETARIOS_MULTIPLOS', 'BRC_PROPRIETARIO_AUSENTE',
                                                   'BRC_UNIDADE_SEM_CADASTRO']
    assert resumo['unidades_associadas'] == 1 and OUTRO_CPF not in str(por_unidade['T1302'].documento.valor)


def test_reconhecimento_pelo_nome_impresso_e_papel():
    perfil, _, leitor = reconhecer(debitos())
    assert (perfil['id'], leitor) == (PERFIL, 'brcondominio_lista_debitos_pdf_v1')
    perfil, _, leitor = reconhecer(unidades(), cadastro=True)
    assert (perfil['id'], leitor) == (PERFIL, 'brcondominio_unidades_expandidas_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(unidades())
    assert erro.value.codigo == 'CADASTRO_NO_CAMPO_DE_INADIMPLENCIA'


def test_conversao_a_prazo_60_vencimento_e_proprietario(tmp_path):
    raw = debitos([[titulo('10000001', dias=61), titulo('10000002', dias=61, valor='40.00'), titulo('10000003', dias=60)]])
    resultado = analisar(raw, PedidoDiagnostico(data_ref=GERADO, modo='A'), processamento_id='pr_ficticio',
                         destino=tmp_path, cadastro=unidades(), historico=(), estado_historico='nao_disponivel')
    assert resultado['perfil'] == PERFIL
    linhas = linhas_xlsx(tmp_path)
    assert len(linhas) == 2  # 60 dias exatos não passam (> 60)
    venc = GERADO.fromordinal(GERADO.toordinal() - 61)
    assert [l['NM_DIVIDA_CEDENTE'] for l in linhas] == [f'COTA {venc:%m/%Y} - 1', f'COTA {venc:%m/%Y} - 2']
    r = linhas[0]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BLT1-0302-1073' and r['COMPLEMENTO'] == 'BLT1-0302'
    assert (r['NM_CEDENTE_CEDENTE'], r['PRODUTO_CEDENTE']) == ('ADMINISTRACAO SOLARIS', 'RESIDENCIAL PARQUE DOS RIOS I')
    assert (r['NOME'], r['CPF'], r['EMAIL1'], r['DDD1'], r['FONE1']) == (
        'PESSOA FICTICIA PROPRIETARIA', CPF, 'titular@example.invalid', '92', '999990001')


def test_sem_proprietario_a_divida_fica_retida_por_titular_ausente(tmp_path):
    resultado = analisar(debitos([[titulo(dias=90)]]), PedidoDiagnostico(data_ref=GERADO, modo='A'),
                         processamento_id='pr_sem_cadastro', destino=tmp_path, cadastro=None, historico=(),
                         estado_historico='nao_disponivel')
    assert resultado['revisao_cadastral_parque_dos_rios_i'][0]['motivo'] == 'BRC_UNIDADE_SEM_CADASTRO'
    (cota,) = resultado['cotas']
    assert cota['impedimentos_tecnicos'] == ['TITULAR_AUSENTE'] and cota['boletos_retidos']
    assert not (tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').exists()
