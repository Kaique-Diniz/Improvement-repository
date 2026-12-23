"""Residencial Buena Vista (AUTO GESTÃO, Basis "Cálculo de Débitos Atualizados"): só documentos fictícios."""
from datetime import date
from decimal import Decimal
import json

import pytest
from openpyxl import load_workbook

from conversor.export.identifiers import FormatoTipoUnidade
from conversor.readers.basis_debitos_pdf import LeitorBasisDebitosPDF, identificar, separar_anotacoes
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, classificar_lote, reconhecer
from .fixtures import RESPONSAVEL, calculo, recibo

PID = 'residencial_buena_vista'


def ler(raw):
    return LeitorBasisDebitosPDF().ler(raw, contexto=ContextoLeitura(
        'cond_basis_residencial_buena_vista', 'auto_gestao', 'x', 'teste', PID))


def executar(tmp_path, principal, adicionais=(), ref=date(2026, 9, 21)):
    return analisar(principal, PedidoDiagnostico(data_ref=ref, modo='A'), processamento_id='bv_ficticio',
                    destino=tmp_path, historico=(), estado_historico='nao_disponivel',
                    inadimplencias_adicionais=tuple(adicionais))


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_reconhece_pelo_titulo_e_nome_impressos_com_codigo_bloco_unidade():
    perfil, codigo, leitor = reconhecer(calculo())
    assert perfil['id'] == PID and codigo == 'SERRA NEGRA/033' and leitor == 'basis_calculo_debitos_pdf_v1'
    assert perfil['dias'] == 30 and perfil['origem_regua']['linha'] == 222
    with pytest.raises(ErroLeitura):
        reconhecer(calculo(titulo='CONDOMÍNIO FICTÍCIO DIVERSO'))
    with pytest.raises(ErroLeitura):
        reconhecer(calculo(), perfil_informado='wish_passeio_castanheiras')


def test_recibo_principal_como_valor_original_e_encargos_separados():
    lote = ler(calculo([recibo(), recibo('23456-1-M', '07/09/2026', '480.00', honorarios='12.00')]))
    u, = lote.unidades
    assert (u.bloco_original, u.unidade_original) == ('SERRA NEGRA', '033')
    b1, b2 = sorted(lote.boletos, key=lambda b: b.vencimento)
    assert b1.identificador == '123456-1-M' and b1.competencia is None
    assert b1.composicao.total_original == Decimal('500.00')
    assert (b1.multa, b1.correcao, b1.juros) == (Decimal('10.00'), Decimal('5.00'), Decimal('7.50'))
    assert b2.composicao.total_original == Decimal('480.00')
    assert any(r.codigo == 'BASIS_HONORARIOS_FORA_DO_VALOR_ORIGINAL' for r in lote.ressalvas)
    assert lote.pessoas[0].nome == RESPONSAVEL


def test_anotacoes_apos_nome_sao_separadas_e_preservadas_sem_interpretacao():
    assert separar_anotacoes('NOME A *e-mail* (CJ)') == ('NOME A', ('*e-mail*', '(CJ)'))
    assert separar_anotacoes('NOME B (AI)*E-MAIL*') == ('NOME B', ('(AI)', '*E-MAIL*'))
    assert separar_anotacoes('NOME (XX) MEIO') == ('NOME (XX) MEIO', ())
    lote = ler(calculo(nome=RESPONSAVEL + ' *e-mail* (CJ)'))
    assert lote.pessoas[0].nome == RESPONSAVEL
    anotacao = next(r for r in lote.ressalvas if r.codigo == 'BASIS_ANOTACAO_APOS_NOME_NAO_INTERPRETADA')
    assert anotacao.valores_originais == ('*e-mail*', '(CJ)')


def test_quebra_de_pagina_preserva_recibos():
    recibos = [recibo(f'{100000 + n}-1-M', f'07/{(n % 12) + 1:02d}/20{10 + n // 12}') for n in range(70)]
    lote = ler(calculo(recibos, por_pagina=30))
    assert len(lote.boletos) == 70
    assert sum(b.composicao.total_original for b in lote.boletos) == Decimal('35000.00')


@pytest.mark.parametrize('kwargs,codigo', [
    ({'contagem': 2}, 'BASIS_CONTAGEM_DE_RECIBOS_DIVERGENTE'),
    ({'total': [Decimal('1.00')] * 7}, 'BASIS_TOTAL_DA_UNIDADE_DIVERGENTE'),
    ({'recibos': [recibo(), recibo()]}, 'BASIS_RECIBO_REPETIDO'),
    ({'bloco': 'Bloco 1'}, 'BASIS_IDENTIFICACAO_DA_UNIDADE_INVALIDA'),
])
def test_divergencias_bloqueiam_a_leitura(kwargs, codigo):
    with pytest.raises(ErroLeitura) as erro:
        ler(calculo(**kwargs))
    assert erro.value.codigo == codigo


def test_subtotal_do_recibo_conferido():
    def mutar(pi, c):
        return [(x, y, '7,51') if t == '7,50' and x == 325 else (x, y, t) for x, y, t in c]
    with pytest.raises(ErroLeitura) as erro:
        ler(calculo(mutar=mutar))
    assert erro.value.codigo == 'BASIS_SUBTOTAL_DO_RECIBO_DIVERGENTE'


def test_bloco_nominal_exige_saida_igual_ao_original():
    base = dict(bloco_original='POÇOS DE CALDAS', tipo='numerica', bloco_cedente='POÇOS DE CALDAS',
                bloco_complemento='POÇOS DE CALDAS', bloco_nominal=True, prefixo_cedente='UNI',
                prefixo_complemento='UNI', largura_cedente=4, largura_complemento=4)
    FormatoTipoUnidade.model_validate(base)
    with pytest.raises(ValueError):
        FormatoTipoUnidade.model_validate(dict(base, bloco_cedente='POCOS'))
    with pytest.raises(ValueError):
        FormatoTipoUnidade.model_validate(dict(base, bloco_nominal=False))


def test_lote_por_unidade_classifica_e_bloqueia_unidade_repetida():
    a, b = calculo(), calculo([recibo('654321-1-M')], bloco='GRAMADO', unidade='053')
    c = classificar_lote([a, b])
    assert c['valido'] and c['perfil'] == PID and c['modo'] == 'um_arquivo_por_unidade'
    assert [s['codigo_origem'] for s in c['segmentos']] == ['GRAMADO/053', 'SERRA NEGRA/033']
    duplicado = classificar_lote([a, calculo([recibo('999999-1-M')])])
    assert any(i.get('erro') == 'FONTE_COMPOSTA_DUPLICADA' for i in duplicado['itens'])


def test_conversao_varias_unidades_prazo_30_codigos_e_descricao(tmp_path):
    a = calculo([recibo('100001-1-M', '07/07/2026'), recibo('100002-1-M', '07/08/2026', '520.00'),
                 recibo('100003-1-M', '07/09/2026')])
    b = calculo([recibo('200001-1-M', '07/07/2026', '410.00')], bloco='POÇOS DE CALDAS', unidade='102')
    resultado = executar(tmp_path, b, [a])
    assert resultado['perfil'] == PID
    linhas = linhas_xlsx(tmp_path)
    # 07/09 + 30 dias ainda não venceu para cobrança em 21/09/2026.
    assert [(r['COMPLEMENTO'], r['NM_DIVIDA_CEDENTE'], r['NU_PARCELA']) for r in linhas] == [
        ('BLPOÇOS DE CALDAS-UNI0102', 'COTA 07/2026 - 1', 1),
        ('BLSERRA NEGRA-UNI0033', 'COTA 07/2026 - 1', 1), ('BLSERRA NEGRA-UNI0033', 'COTA 08/2026 - 2', 2)]
    r = linhas[1]
    assert r['CEDENTE'] == r['NM_CONTRATO_CEDENTE'] == 'BLSERRA NEGRA-UNI0033-RESIDENCIAL BUENA VISTA'
    assert r['NM_CEDENTE_CEDENTE'] == 'AUTO GESTAO' and r['PRODUTO_CEDENTE'] == 'RESIDENCIAL BUENA VISTA'
    assert r['NOME'] == RESPONSAVEL and r['CPF'] in (None, '')
    assert Decimal(str(linhas[2]['VL_PARCELA'])) == Decimal('520.00')
    auditoria = json.dumps(json.loads((tmp_path / 'auditoria.json').read_text(encoding='utf-8')), ensure_ascii=False)
    assert '100002-1-M' in auditoria


def test_identificar_devolve_bloco_e_unidade_impressos():
    assert identificar(calculo(bloco='MONTE SIÃO', unidade='123'))[2:] == ('MONTE SIÃO', '123')


@pytest.mark.parametrize('condominio', ['auto', PID])
def test_http_envio_em_lote_de_unidades(tmp_path, condominio):
    from fastapi.testclient import TestClient
    from conversor.web.ephemeral import criar_app_efemero
    from tests.web.test_classic_local import ORIGIN, boot
    a = calculo([recibo('100001-1-M', '07/07/2026')])
    b = calculo([recibo('200001-1-M', '07/07/2026')], bloco='GRAMADO', unidade='053')
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': '2026-09-21', 'modo': 'A', 'condominio': condominio},
                   files=[('inadimplencia', ('a.pdf', a)), ('lote', ('a.pdf', a)), ('lote', ('b.pdf', b))])
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PID
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PID]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['importacao_easycollector']) == ('HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-16', 'NAO_EXECUTADA')
