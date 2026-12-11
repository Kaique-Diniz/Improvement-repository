"""Wish Passeio Castanheiras (OTAC, Condomínio21): somente documentos fictícios."""
from collections import Counter
from datetime import date
from decimal import Decimal
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from conversor.application.condominio21 import associar
from conversor.domain.otac_wish import complemento_unidade
from conversor.export.identifiers import PerfilIdentificadores
from conversor.readers.condominio21_cadastro import LeitorCadastroCondominio21
from conversor.readers.condominio21_pdf import LeitorCondominio21PDF, originais
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from .fixtures import (CNPJ, CPF, OUTRO_CPF, SACADO, cadastro, componente, financeiro, proprietario, unidade)

REF = date(2026, 11, 11)


def ctx(formato='x'):
    return ContextoLeitura('condominio_wish_passeio_castanheiras', 'otac', formato, 'teste', 'wish_passeio_castanheiras')


def ler(raw):
    return LeitorCondominio21PDF().ler(raw, contexto=ctx())


def ler_cadastro(raw):
    return LeitorCadastroCondominio21().ler(raw, contexto=ctx())


def executar(tmp_path, raw=None, cad=None, modo='A', ref=REF):
    return analisar(raw if raw is not None else financeiro(), PedidoDiagnostico(data_ref=ref, modo=modo),
                    processamento_id='wish_ficticio', destino=tmp_path, cadastro=cad, historico=(),
                    estado_historico='nao_disponivel')


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_boleto_agrupa_componentes_por_sacado_mes_e_vencimento_com_encargos_separados():
    lote = ler(financeiro([unidade('0101 A, VS 0010', [(SACADO, [
        componente('Taxa de Condomínio', valor='300.00'), componente('Fundo de Reserva', valor='15.00'),
        componente('Taxa de Condomínio', mes='09/2026', venc='10/10/2026', valor='300.00')])])]))
    assert len(lote.unidades) == 1 and lote.unidades[0].bloco_original == 'A'
    assert lote.unidades[0].unidade_original == '0101'
    b1, b2 = sorted(lote.boletos, key=lambda b: b.vencimento)
    assert b1.composicao.total_original == Decimal('315.00') and b1.competencia == '2026-08'
    assert (b1.juros, b1.multa, b1.correcao) == (Decimal('2.00'), Decimal('4.00'), Decimal('1.00'))
    assert [i.codigo for i in b1.composicao.itens] == ['taxa_de_condominio', 'fundo_de_reserva']
    assert b2.competencia == '2026-09' and b2.vencimento == date(2026, 10, 10)
    original = json.loads(next(r for r in lote.ressalvas if r.codigo == 'C21_UNIDADE_ORIGINAL').valores_originais[0])
    assert original['vinculadas'] == ['VS 0010']
    assert originais(lote)[b1.id]['mes_ref'] == '08/2026'


def test_dois_sacados_exigem_subtotal_e_geram_boletos_distintos():
    lote = ler(financeiro([unidade('0202 B', [(SACADO, [componente()]), ('OUTRA PESSOA FICTICIA', [componente()])])]))
    assert len(lote.boletos) == 2
    assert {originais(lote)[b.id]['sacado'] for b in lote.boletos} == {SACADO, 'OUTRA PESSOA FICTICIA'}
    assert any(r.codigo == 'C21_SACADOS_DISTINTOS_NA_UNIDADE' for r in lote.ressalvas)


def test_natureza_repetida_no_boleto_recebe_codigo_numerado_e_aviso():
    lote = ler(financeiro([unidade('0101 A', [(SACADO, [componente('Energia', valor='10.00'),
                                                        componente('Energia', valor='12.00')])])]))
    assert [i.codigo for i in lote.boletos[0].composicao.itens] == ['energia', 'energia_2']
    assert any(r.codigo == 'C21_NATUREZA_REPETIDA_NO_BOLETO' for r in lote.ressalvas)


@pytest.mark.parametrize('mutar,codigo', [
    (lambda pi, c: [(x, y, '999,00') if t == '103,50' and x == 530 and y < 660 and y > 640 else (x, y, t)
                    for x, y, t in c], 'C21_TOTAL_UNIDADE_DIVERGENTE'),
    (lambda pi, c: [p for p in c if not p[2].startswith('Pág:')], 'C21_PAGINACAO_INCOMPLETA'),
    (lambda pi, c: [p for p in c if not p[2].startswith('Condomínio21')], 'C21_RODAPE_INVALIDO'),
    (lambda pi, c: [(x, y, 'OUTRO CONDOMINIO') if t.startswith('CONDOMINIO WISH') else (x, y, t) for x, y, t in c],
     'C21_IDENTIDADE_DIVERGENTE'),
])
def test_divergencias_estruturais_bloqueiam_a_leitura(mutar, codigo):
    with pytest.raises(ErroLeitura) as erro:
        ler(financeiro(mutar=mutar))
    assert erro.value.codigo == codigo


def test_contagem_de_unidades_divergente_bloqueia():
    with pytest.raises(ErroLeitura) as erro:
        ler(financeiro(contagem_unidades=2))
    assert erro.value.codigo == 'C21_CONTAGEM_DE_UNIDADES_DIVERGENTE'


def test_quebra_de_pagina_preserva_lancamentos():
    unidades = [unidade(f'{n:04d} A', [(SACADO + f' {n}', [componente(), componente('Fundo de Reserva', valor='5.00')])])
                for n in range(101, 121)]
    lote = ler(financeiro(unidades, por_pagina=17))
    assert len(lote.unidades) == 20 and len(lote.boletos) == 20
    assert sum(b.composicao.total_original for b in lote.boletos) == Decimal('2100.00')


@pytest.mark.parametrize('bloco,unidade_txt,esperado', [
    ('A', '0101', 'BLA-UNI0101'), ('B', '1702', 'BLB-UNI1702'), ('', 'VS 0022', 'BL00-VS0022'),
    ('', 'VD 080 A', 'BL00-VD080A'), ('', 'ARM 006', 'BL00-ARM006'), ('', 'ESC 015', 'BL00-ESC015'),
    ('', 'V 12PCD', 'BL00-V12PCD')])
def test_codificacao_documental_do_template(bloco, unidade_txt, esperado):
    assert complemento_unidade(bloco, unidade_txt) == esperado


@pytest.mark.parametrize('bloco,unidade_txt', [('C', '0101'), ('A', '101'), ('', 'LOJA 1'), ('A', 'VS 0022')])
def test_unidade_fora_do_padrao_documentado_nao_e_codificada(bloco, unidade_txt):
    with pytest.raises(ValueError):
        complemento_unidade(bloco, unidade_txt)


def test_perfil_de_saida_rejeita_configuracao_de_outro_condominio():
    caminho = Path(__file__).parents[2] / 'src/conversor/web/perfis_saida.json'
    base = next(p for p in json.loads(caminho.read_text(encoding='utf-8')) if p.get('codificador') == 'otac_wish_documental')
    PerfilIdentificadores.model_validate(base)
    with pytest.raises(ValueError):
        PerfilIdentificadores.model_validate(dict(base, condominio_id='condominio_itajuba'))


def test_cadastro_le_nomes_quebrados_telefones_sem_ddd_e_confere_total():
    cad = ler_cadastro(cadastro([
        proprietario('NOME FICTICIO BEM LONGO QUE QUEBRA EM DUAS LINHAS', telefone='3333-4444'),
        proprietario('EMPRESA FICTICIA LTDA', documento='11.222.333/0001-81', whatsapp='', email='')]))
    a, b = cad.registros
    assert a.nome == 'NOME FICTICIO BEM LONGO QUE QUEBRA EM DUAS LINHAS'
    assert a.documento.valor == CPF and [(t.ddd, t.numero) for t in a.telefones] == [('', '33334444'), ('16', '999990001')]
    assert a.emails == ('titular@example.invalid',)
    assert b.documento.tipo == 'cnpj' and b.documento.valor == CNPJ and b.telefones == () and b.emails == ()
    with pytest.raises(ErroLeitura) as erro:
        ler_cadastro(cadastro([proprietario()], total=2))
    assert erro.value.codigo == 'C21_CADASTRO_TOTAL_DIVERGENTE'


def test_cadastro_de_outro_condominio_e_recusado():
    with pytest.raises(ErroLeitura) as erro:
        ler_cadastro(cadastro(condominio='CONDOMINIO FICTICIO DIVERSO'))
    assert erro.value.codigo == 'C21_CADASTRO_IDENTIDADE_DIVERGENTE'


def test_associacao_por_nome_identico_unico_e_retencao_de_homonimos():
    lote = ler(financeiro([unidade('0101 A', [(SACADO, [componente()])]),
                           unidade('0102 A', [('HOMONIMO FICTICIO', [componente()])]),
                           unidade('0103 A', [('SEM CADASTRO FICTICIO', [componente()])])]))
    cad = ler_cadastro(cadastro([
        proprietario(), proprietario(SACADO, email='outro@example.invalid'),  # mesmo documento: contatos somados
        proprietario('HOMONIMO FICTICIO', documento='111.444.777-35'),
        proprietario('HOMONIMO FICTICIO', documento='529.982.247-25')]))
    lote2, pessoas, resumo, revisao = associar(lote, cad)
    por_sacado = {originais(lote)[b.id]['sacado']: pessoas[b.id] for b in lote.boletos}
    titular = por_sacado[SACADO]
    assert titular.documento.valor == CPF and titular.nome == SACADO
    assert titular.contato.emails == ('titular@example.invalid', 'outro@example.invalid')
    assert por_sacado['HOMONIMO FICTICIO'].documento is None
    assert por_sacado['SEM CADASTRO FICTICIO'].documento is None
    assert resumo['associacoes_concordantes'] == 1 and resumo['associacoes_retidas'] == 1
    assert resumo['lancamentos_sem_cadastro'] == 1
    assert [r['motivo'] for r in revisao] == ['C21_NOME_REPETIDO_COM_DOCUMENTOS_DISTINTOS_NO_CADASTRO']
    assert OUTRO_CPF not in json.dumps([p.model_dump(mode='json') for p in pessoas.values()])


def test_reconhecimento_pelo_cabecalho_impresso_nos_dois_papeis():
    perfil, _, leitor = reconhecer(financeiro())
    assert perfil['id'] == 'wish_passeio_castanheiras' and leitor == 'condominio21_inadimplentes_pdf_v1'
    perfil, _, leitor = reconhecer(cadastro(), cadastro=True)
    assert perfil['id'] == 'wish_passeio_castanheiras' and leitor == 'condominio21_proprietarios_pdf_v1'
    with pytest.raises(ErroLeitura):
        reconhecer(financeiro(), perfil_informado='itajuba')


def test_conversao_a_usa_mes_do_vencimento_prazo_31_e_cadastro(tmp_path):
    raw = financeiro([
        unidade('0101 A', [(SACADO, [componente(mes='08/2026', venc='10/09/2026'),
                                     componente(mes='09/2026', venc='10/10/2026')])]),
        unidade('VD 080 A', [('EMPRESA FICTICIA LTDA', [componente('Fundo de Reserva', mes='09/2026',
                                                                    venc='10/10/2026', valor='20.00')])])])
    resultado = executar(tmp_path, raw, cadastro([proprietario(), proprietario(
        'EMPRESA FICTICIA LTDA', documento='11.222.333/0001-81', whatsapp='', email='')]),
        ref=date(2026, 11, 10))  # 10/10 com 31 dias: ainda não vencida para cobrança
    assert resultado['perfil'] == 'wish_passeio_castanheiras'
    assert resultado['cadastro_wish_passeio_castanheiras']['associacoes_concordantes'] == 3
    linhas = linhas_xlsx(tmp_path)
    assert [(r['COMPLEMENTO'], r['NM_DIVIDA_CEDENTE'], r['NU_PARCELA']) for r in linhas] == [
        ('BLA-UNI0101', 'COTA 09/2026 - 1', 1)]
    r = linhas[0]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BLA-UNI0101-CONDOMINIO WISH PASSEIO CASTANHEIRAS'
    assert r['NM_CEDENTE_CEDENTE'] == 'OTAC ADMINISTRACAO DE CONDOMINIOS'
    assert r['PRODUTO_CEDENTE'] == 'CONDOMINIO WISH PASSEIO CASTANHEIRAS'
    assert r['NOME'] == SACADO and r['CPF'] == CPF and r['EMAIL1'] == 'titular@example.invalid'
    assert (r['DDD1'], r['FONE1']) == ('16', '999990001')
    assert Decimal(str(r['VL_PARCELA'])) == Decimal('100.00')


def test_conversao_com_prazo_cumprido_numera_por_unidade_e_mantem_competencia_na_auditoria(tmp_path):
    raw = financeiro([unidade('0101 A', [(SACADO, [componente(mes='08/2026', venc='10/09/2026'),
                                                   componente(mes='09/2026', venc='10/10/2026')])]),
                      unidade('VD 080 A', [('EMPRESA FICTICIA LTDA', [componente(
                          'Fundo de Reserva', mes='09/2026', venc='10/10/2026', valor='20.00')])])])
    executar(tmp_path, raw)
    linhas = linhas_xlsx(tmp_path)
    assert Counter((r['COMPLEMENTO'], r['NM_DIVIDA_CEDENTE']) for r in linhas) == Counter({
        ('BLA-UNI0101', 'COTA 09/2026 - 1'): 1, ('BLA-UNI0101', 'COTA 10/2026 - 2'): 1,
        ('BL00-VD080A', 'COTA 10/2026 - 1'): 1})
    assert all(r['CPF'] in (None, '') for r in linhas)  # sem cadastro: documento vazio
    auditoria = json.loads((tmp_path / 'auditoria.json').read_text(encoding='utf-8'))
    texto = json.dumps(auditoria, ensure_ascii=False)
    assert '"competencia": "2026-08"' in texto and 'lancamento_original_condominio21' in texto
