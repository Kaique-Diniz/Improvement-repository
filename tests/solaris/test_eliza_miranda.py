"""Residencial Eliza Miranda – Condomínio Pernambuco (Administração Solaris): fixtures fictícias."""
from collections import Counter
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conversor.domain.eliza_miranda import complemento_unidade
from conversor.readers.solaris_identity import IdentidadeSolarisNaoComprovada
from conversor.readers.solaris_xlsx import LeitorSolarisInadimplencia, LeitorSolarisUnidades, telefones
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PedidoDiagnostico, analisar, reconhecer
from .fixtures import CPF, NOME, REF, cadastro, cobranca, inadimplencia, unidade_cadastro

PERFIL = 'eliza_miranda_pernambuco'


def ctx():
    return ContextoLeitura('condominio_eliza_miranda_pernambuco', 'solaris', 'x', 'teste', PERFIL)


def executar(tmp_path, raw=None, cad=None, modo='A'):
    return analisar(raw if raw is not None else inadimplencia(), PedidoDiagnostico(data_ref=REF, modo=modo, condominio=PERFIL),
                    processamento_id='eliza_ficticio', destino=tmp_path, cadastro=cad, historico=(),
                    estado_historico='nao_disponivel')


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_leitor_separa_valores_e_confere_atual_e_rodape():
    lote = LeitorSolarisInadimplencia().ler(inadimplencia([cobranca(honorarios=3.0)]), contexto=ctx())
    (b,) = lote.boletos
    assert b.composicao.total_original == Decimal('100.00') and b.competencia is None
    assert (b.juros, b.multa, b.correcao) == (Decimal('1.50'), Decimal('2.00'), Decimal('0.50'))
    assert 'SOLARIS_HONORARIOS_PRESERVADOS' in {r.codigo for r in lote.ressalvas}
    (u,) = lote.unidades
    assert (u.bloco_original, u.unidade_original) == ('BB', 'AP201')


@pytest.mark.parametrize('raw,codigo', [
    (lambda: inadimplencia([cobranca(atual=999.0)]), 'SOLARIS_ATUAL_DIVERGE_DA_SOMA'),
    (lambda: inadimplencia([cobranca()], itens=2), 'SOLARIS_CONTAGEM_DE_ITENS_DIVERGENTE'),
    (lambda: inadimplencia([cobranca(), cobranca()]), 'SOLARIS_LANCAMENTO_DUPLICADO'),
    (lambda: inadimplencia([cobranca(), cobranca(nome='OUTRA PESSOA FICTICIA', descricao='Outra')]),
     'SOLARIS_RESPONSAVEIS_DISTINTOS_NA_UNIDADE'),
    (lambda: inadimplencia([cobranca(unidade='BLOCO 1 APTO 2')]), 'SOLARIS_UNIDADE_FORA_DO_PADRAO')])
def test_inconsistencias_bloqueiam(raw, codigo):
    with pytest.raises(ErroLeitura) as erro:
        LeitorSolarisInadimplencia().ler(raw(), contexto=ctx())
    assert erro.value.codigo == codigo


def test_identificador_independe_da_posicao_da_linha():
    a, b = cobranca(descricao='Taxa A'), cobranca(descricao='Taxa B', dias=60)
    ids = [{x.identificador for x in LeitorSolarisInadimplencia().ler(inadimplencia(l), contexto=ctx()).boletos}
           for l in ([a, b], [b, a])]
    assert ids[0] == ids[1]


@pytest.mark.parametrize('bloco,unidade,esperado', [('BB', 'AP201', 'BLB-UNIAP201'), ('B', 'AP003', 'BLB-UNIAP003'),
                                                     ('BJ', 'AP404', 'BLJ-UNIAP404')])
def test_codificacao_do_template(bloco, unidade, esperado):
    assert complemento_unidade(bloco, unidade) == esperado


@pytest.mark.parametrize('bloco,unidade', [('BK', 'AP201'), ('C', 'AP201'), ('BB', 'LJ201'), ('BB', 'AP2011')])
def test_unidade_fora_do_padrao_nao_e_codificada(bloco, unidade):
    with pytest.raises(ValueError):
        complemento_unidade(bloco, unidade)


def test_colisao_entre_bloco_b_e_bb_bloqueia(tmp_path):
    raw = inadimplencia([cobranca('B AP201'), cobranca('BB AP201', descricao='Outra')])
    with pytest.raises(ErroLeitura) as erro:
        executar(tmp_path, raw)
    assert erro.value.codigo == 'ELIZA_MIRANDA_COLISAO_DE_CODIFICACAO'


@pytest.mark.parametrize('texto,esperado,pendentes', [
    ('(92) 99999-0001', [('92', '999990001')], []),
    ('99999-0001 3333-0002', [('', '999990001'), ('', '33330002')], []),
    ('92 9.9999-0001', [('92', '999990001')], []),
    ('(092)999990001', [('92', '999990001')], []),
    ('(92) 999999-0001', [], ['(92) 999999-0001'])])
def test_telefones_sem_herdar_ddd(texto, esperado, pendentes):
    assert telefones(texto) == (esperado, pendentes)


def test_cadastro_aceita_cpf_sem_pontos_e_recusa_dv_invalido():
    cad = LeitorSolarisUnidades().ler(cadastro([unidade_cadastro(documento='529982247-25'),
                                                unidade_cadastro('BB AP202', documento='529982247-26')]), contexto=ctx())
    docs = [p.evidencias_documentais[0].documento.valor if p.evidencias_documentais else None for p in cad.pessoas]
    assert docs == [CPF, None]
    assert Counter(r.codigo for r in cad.ressalvas)['SOLARIS_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO'] == 1


def test_sem_nome_do_condominio_exige_confirmacao():
    with pytest.raises(IdentidadeSolarisNaoComprovada) as erro:
        reconhecer(inadimplencia())
    assert PERFIL in erro.value.candidatos
    perfil, _, leitor = reconhecer(inadimplencia(), perfil_informado=PERFIL)
    assert (perfil['id'], perfil['identificacao_diagnostica'], leitor) == (
        PERFIL, 'condominio_informado_pelo_usuario', 'solaris_inadimplencia_xlsx_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(cadastro(), perfil_informado=PERFIL)
    assert erro.value.codigo == 'CADASTRO_NO_CAMPO_DE_INADIMPLENCIA'


def test_conversao_a_prazo_30_vencimento_e_cadastro_por_unidade(tmp_path):
    raw = inadimplencia([cobranca(nome='NOME NA INADIMPLENCIA', dias=45, descricao='Taxa A'),
                         cobranca(nome='NOME NA INADIMPLENCIA', dias=45, descricao='Taxa B', valor=50.0),
                         cobranca(nome='NOME NA INADIMPLENCIA', dias=30, descricao='Taxa C')])
    resultado = executar(tmp_path, raw, cadastro([unidade_cadastro(fone='99999-0001')]))
    assert resultado['perfil'] == PERFIL
    linhas = linhas_xlsx(tmp_path)
    assert len(linhas) == 2  # 30 dias exatos não passam (> 30)
    venc = REF.fromordinal(REF.toordinal() - 45)
    assert sorted(l['NM_DIVIDA_CEDENTE'] for l in linhas) == [f'COTA {venc:%m/%Y} - 1', f'COTA {venc:%m/%Y} - 2']
    r = linhas[0]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BLB-UNIAP201-PERNAMBUCO RESIDENCIAL ELIZAMIRANDA'
    assert (r['COMPLEMENTO'], r['NM_CEDENTE_CEDENTE']) == ('BLB-UNIAP201', 'ADMINISTRACAO SOLARIS')
    assert r['PRODUTO_CEDENTE'] == 'RESIDENCIAL ELIZA MIRANDA - CONDOMINIO PERNANBUCO'
    assert (r['NOME'], r['CPF'], r['EMAIL1']) == (NOME, CPF, 'titular@example.invalid')
    assert (r['DDD1'] or '', r['FONE1']) == ('', '999990001')  # sem DDD na fonte: não é inventado
