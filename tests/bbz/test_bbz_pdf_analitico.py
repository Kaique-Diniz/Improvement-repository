"""BBZ "Relação Analítica de Pendentes Atualizado Monetariamente" em PDF (fixtures sintéticas)."""
from decimal import Decimal
import json

import pytest

from conversor.readers import bbz_xlsx
from conversor.readers.bbz_xlsx import LeitorBBZPDF
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from tests.bbz.analitico_fixtures import (componente, fechamento, para_associacao, recibo, relatorio, relatorio_padrao,
                                          total_recibo, total_unidade, unidade, valores as v)

CTX = ContextoLeitura(condominio_id='cond_sintetico', administradora_id='adm_bbz', formato_id=LeitorBBZPDF.formato_id,
                      arquivo_id='financeiro', codigo_condominio='9999')


def ler(conteudo, protegido=False):
    return LeitorBBZPDF(protegido).ler(conteudo, contexto=CTX)


def test_unidade_e_recibo_continuados_na_pagina_seguinte_formam_um_recibo():
    lote = ler(relatorio_padrao())
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('01', '000101'), ('02', '000203')]
    # O documento do cabeçalho financeiro não entra no nome.
    assert [p.nome for p in lote.pessoas] == ['TITULAR INTEGRALMENTE FICTICIO', 'OUTRO TITULAR FICTICIO']
    b = {x.identificador: x for x in lote.boletos}
    assert sorted(b) == ['12345678', '12345679', '22345678']
    acordo = b['12345678']
    assert acordo.composicao.total_original == Decimal('350.00')
    assert [i.descricao_original for i in acordo.composicao.itens] == ['COND. AGO/26', 'FUNDO RESERVA', 'CONSUMO AGUA']
    assert {o.pagina for o in acordo.origens} == {1, 2}
    # Marcador impresso entre recibo e vencimento vira o mesmo apontamento do relatório anterior.
    assert [a.codigo_original for a in acordo.apontamentos] == ['A']
    assert not b['12345679'].apontamentos and b['12345679'].multa == Decimal('6.00')
    codigos = [r.codigo for r in lote.ressalvas]
    resumo = next(r for r in lote.ressalvas if r.codigo == 'BBZ_RESUMO_DE_PROCESSOS_DO_RELATORIO')
    assert json.loads(resumo.valores_originais[0])['processos'] == [
        {'tipo': 'Acordo', 'unidades': 1, 'valor_total': '350.00'}]
    fechamento_ = json.loads(next(r for r in lote.ressalvas if r.codigo == 'BBZ_FECHAMENTO_RECONCILIADO').valores_originais[0])
    assert fechamento_['fechamento_total_impresso'] is True and fechamento_['unidades'] == 2
    assert codigos.count('BBZ_RECIBO_RECONCILIADO') == 3


def test_protegido_so_com_permissao_do_perfil_e_extracao_permitida():
    with pytest.raises(ErroLeitura) as erro:
        ler(relatorio_padrao(protecao='permitida'))
    assert erro.value.codigo == 'PDF_NAO_EXTRAIVEL_COM_SEGURANCA'
    assert len(ler(relatorio_padrao(protecao='permitida'), protegido=True).boletos) == 3
    for protecao in ('senha', 'proibida'):
        with pytest.raises(ErroLeitura) as erro:
            ler(relatorio_padrao(protecao=protecao), protegido=True)
        assert erro.value.codigo == 'BBZ_PDF_EXTRACAO_NAO_AUTORIZADA'


def test_protegido_de_outro_formato_nao_e_aceito(monkeypatch):
    monkeypatch.setattr(bbz_xlsx, 'TITULO_ANALITICO', 'TITULO QUE NAO EXISTE')
    with pytest.raises(ErroLeitura) as erro:
        ler(relatorio_padrao(protecao='permitida'), protegido=True)
    assert erro.value.codigo == 'FORMATO_DESCONHECIDO'


def _simples(*corpo, quantidade=1, total=v('300,00')):
    return relatorio([[unidade(), *corpo, total_unidade(total), *fechamento(quantidade, total, ())]])


def _codigo(conteudo):
    with pytest.raises(ErroLeitura) as erro:
        ler(conteudo)
    return erro.value.codigo


def test_falhas_estruturais():
    rec = recibo('12345678', '10/08/2026', '1', 'COND. AGO/26', v('300,00'))
    assert len(ler(_simples(rec, total_recibo(v('300,00')))).boletos) == 1
    # Cabeçalho repetido da mesma unidade na mesma página não é continuação.
    assert _codigo(_simples(rec, total_recibo(v('300,00')), unidade())) == 'BBZ_UNIDADE_NAO_FECHADA'
    # Recibo reaberto na mesma página, ou com outro vencimento na página seguinte.
    assert _codigo(_simples(rec, rec, total_recibo(v('600,00')))) == 'BBZ_CONTINUACAO_DE_RECIBO_AMBIGUA'
    outro_venc = relatorio([[unidade(), rec],
                            [unidade(), recibo('12345678', '10/09/2026', '1', 'COND. AGO/26', v('300,00')),
                             total_recibo(v('600,00')), total_unidade(v('600,00')), *fechamento(1, v('600,00'), ())]])
    assert _codigo(outro_venc) == 'BBZ_CONTINUACAO_DE_RECIBO_AMBIGUA'
    # Outro recibo antes do total do recibo aberto com mais de um lançamento.
    assert _codigo(_simples(rec, componente('10', 'FUNDO RESERVA', v('30,00')),
                            recibo('12345679', '10/09/2026', '1', 'X', v('1,00')))) == 'BBZ_RECIBO_NAO_FECHADO'
    # Recibo de um lançamento sem total fecha pelo próprio lançamento; a soma da unidade continua conferida.
    assert _codigo(_simples(rec, recibo('12345679', '10/09/2026', '1', 'X', v('1,00')))) == 'BBZ_TOTAL_UNIDADE_DIVERGENTE'
    # Lançamento só com conta sem recibo aberto.
    assert _codigo(_simples(componente('10', 'FUNDO RESERVA', v('30,00')))) == 'BBZ_LINHA_NAO_RECONHECIDA'
    # Contagem do fechamento diferente das unidades lidas.
    assert _codigo(_simples(rec, total_recibo(v('300,00')), quantidade=2)) == 'BBZ_CONTAGEM_OU_FECHAMENTO_INVALIDO'
    # Total do condomínio diferente da soma das unidades.
    divergente = relatorio([[unidade(), rec, total_recibo(v('300,00')), total_unidade(v('300,00')),
                             *fechamento(1, v('301,00'), ())]])
    assert _codigo(divergente) == 'BBZ_TOTAL_CONDOMINIO_DIVERGENTE'
    # Depois do fechamento só a tabela de processos.
    sobra = relatorio([[unidade(), rec, total_recibo(v('300,00')), total_unidade(v('300,00')),
                        *fechamento(1, v('300,00'), ()), [(2, 'TEXTO SOLTO 1,00')]]])
    assert _codigo(sobra) == 'BBZ_CONTEUDO_APOS_FECHAMENTO'
    sem_fechamento = relatorio([[unidade(), rec, total_recibo(v('300,00')), total_unidade(v('300,00'))]])
    assert _codigo(sem_fechamento) == 'BBZ_RELATORIO_INCOMPLETO'


@pytest.mark.parametrize('marcador', ['P', 'D', 'B', 'X'])
def test_marcador_sem_semantica_homologada_falha(marcador):
    rec = recibo('12345678', '10/08/2026', '1', 'COND. AGO/26', v('300,00'), marcador=marcador)
    assert _codigo(_simples(rec, total_recibo(v('300,00')))) == 'BBZ_RECIBO_OU_MARCADOR_INVALIDO'


def test_recibo_fora_do_padrao_falha():
    sem_emissao = [(2, '12345678'), (24, 'SEM DATA'), (141, 'R$')] + list(zip((160, 182, 204, 220, 240, 258), v('300,00')))
    assert _codigo(_simples(sem_emissao, total_recibo(v('300,00')))) == 'BBZ_LINHA_NAO_RECONHECIDA'


def _associacao(*corpo, total=v('300,00'), quantidade=1, numero='12'):
    pagina = [unidade('03', numero), *corpo, total_unidade(total), *fechamento(quantidade, total, (('Jurídico', '1', '300,00'),))]
    return relatorio(para_associacao([pagina]), rotulo_identidade='ASSOCIACAO', nome='ASSOCIACAO SINTETICA DE LOTES')


def test_rotulos_de_associacao_viram_quadra_e_lote_textuais():
    lote = ler(_associacao(recibo('123456', '10/08/2026', '1', 'TX MANUTENCAO AGO/26', v('300,00'), marcador='J'),
                           total_recibo(v('300,00'))))
    (u,) = lote.unidades
    assert (u.bloco_original, u.unidade_original) == ('03', '12')
    (b,) = lote.boletos
    assert b.identificador == '123456' and [a.codigo_original for a in b.apontamentos] == ['J']
    codigos = {r.codigo for r in lote.ressalvas}
    assert {'BBZ_ROTULOS_ASSOCIACAO_QUADRA_LOTE', 'BBZ_RESUMO_DE_PROCESSOS_DO_RELATORIO'} <= codigos


def test_rotulos_misturados_falham():
    pagina = para_associacao([[unidade('03', '12'), recibo('12345678', '10/08/2026', '1', 'TX', v('300,00')),
                               total_recibo(v('300,00')), total_unidade(v('300,00')), *fechamento(1, v('300,00'), ())]])
    pagina[0][0] = unidade('03', '12')  # cabeçalho de unidade com Bloco/Unidade num relatório de associação
    assert _codigo(relatorio(pagina, rotulo_identidade='ASSOCIACAO')) == 'BBZ_ROTULOS_MISTOS'


def test_recibo_de_um_lancamento_sem_total_impresso_fecha_pelo_proprio_lancamento():
    lote = ler(_simples(recibo('12345678', '10/08/2026', '1', 'COND. AGO/26', v('100,00')),
                        recibo('12345679', '10/09/2026', '1', 'COND. SET/26', v('200,00'))))
    assert sorted(b.composicao.total_original for b in lote.boletos) == [Decimal('100.00'), Decimal('200.00')]
    implicitos = [r for r in lote.ressalvas if r.codigo == 'BBZ_TOTAL_DE_RECIBO_COM_LANCAMENTO_UNICO_NAO_IMPRESSO']
    assert len(implicitos) == 2 and all(r.gravidade == 'informativo' for r in implicitos)


def test_recibo_de_varios_lancamentos_sem_total_falha():
    assert _codigo(_simples(recibo('12345678', '10/08/2026', '1', 'COND. AGO/26', v('100,00')),
                            componente('10', 'FUNDO RESERVA', v('100,00')),
                            recibo('12345679', '10/09/2026', '1', 'COND. SET/26', v('100,00')))) == 'BBZ_RECIBO_NAO_FECHADO'


def test_total_impresso_divergente_continua_falhando_com_recibo_seguinte():
    assert _codigo(_simples(recibo('12345678', '10/08/2026', '1', 'COND. AGO/26', v('100,00')),
                            recibo('12345679', '10/09/2026', '1', 'COND. SET/26', v('100,00')),
                            total_recibo(v('150,00')), total=v('250,00'))) == 'BBZ_TOTAL_RECIBO_DIVERGENTE'
