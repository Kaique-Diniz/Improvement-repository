"""Monte das Araucárias (IN HOUSE 2, uCondo "Relatório de Inadimplentes"): somente documentos fictícios."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.ucondo_pdf import FORMATO, LeitorUcondoInadimplentesPDF
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.sinteticos.layouts_sinteticos import pdf_posicionado
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'monte_das_araucarias'
NOME = 'Condomínio Monte das Araucárias'
REF = date(2026, 10, 9)
SUFIXO = 'CONDOMINIO MONTE DAS ARAUCARIAS'
ROTULOS = [(21, 'Pendência'), (281, 'Vencimento'), (358, 'Valor Original'), (464, 'Correção'), (569, 'Multa'),
           (652, 'Juros'), (712, 'Honorários'), (826, 'Total')]
X_VALORES = (369, 474, 554, 640, 730, 796)


def brl(v):
    inteiro, centavos = f'{v:.2f}'.split('.')
    return f"R$ {int(inteiro):,}".replace(',', '.') + ',' + centavos


def valores(y, vs):
    return [(x, y, brl(v)) for x, v in zip(X_VALORES, vs)]


def linha_valores(v, corr=0, multa=0, juros=0, hon=0):
    return (v, corr, multa, juros, hon, v + corr + multa + juros + hon)


LOTES = (('C1', '0001', ('PESSOA FICTICIA UM', '529.982.247-25', '(16) 90000-0001', 'um@example.invalid'),
          [('Ref. Julho de 2026', '07/07/2026', linha_valores(500, multa=10, juros=5)),
           ('Ref. Agosto de 2026', '07/08/2026', linha_valores(510, hon=7)),
           ('Ref. Setembro de 2026', '07/09/2026', linha_valores(520))]),
         ('C3', '0015', ('EMPRESA FICTICIA', '11.222.333/0001-81', '(9)  9999-9999', None),
          [('Ref. Julho de 2025', '07/07/2025', linha_valores(653.79))]))


def relatorio(lotes=LOTES, *, nome=NOME, total_lote=None, totalizacao=None, paginas_impressas=None, rotulo='Quadra {} lote {}'):
    paginas, corpo, y = [], [], 500
    todas = [r for *_, rs in lotes for r in rs]
    for bloco, numero, pessoa, rs in lotes:
        corpo.append([(21, 0, rotulo.format(bloco, numero))])
        corpo.append([(x, 0, t) for x, t in zip((37, 244, 447, 650), pessoa) if t])
        corpo.append([(x, 0, t) for x, t in ROTULOS])
        soma = [0] * 6
        for ref, venc, vs in rs:
            corpo.append([(21, 0, ref), (287, 0, venc)] + valores(0, vs))
            soma = [a + b for a, b in zip(soma, vs)]
        corpo.append(valores(0, total_lote or soma))
    geral = [sum(vs[i] for *_, vs in todas) for i in range(6)]
    corpo.append([(22, 0, 'Totalizações Gerais')])
    corpo.append([(89, 0, 'Unidades com Atrasos'), (228, 0, 'Quantidade de Atrasos')] + [(x, 0, t) for x, t in ROTULOS[2:]])
    corpo.append([(186, 0, str(len(lotes))), (326, 0, str(len(todas)))] + [(x, 0, brl(v)) for x, v in zip(
        (363, 475, 549, 626, 730, 791), totalizacao or geral)])
    atual = []
    for linha in corpo:
        if y < 60:
            paginas.append(atual); atual, y = [], 500
        atual += [(x, y, t) for x, _, t in linha]
        y -= 22
    paginas.append(atual)
    total = len(paginas)
    saida = []
    for i, p in enumerate(paginas, 1):
        saida.append([(359, 576, 'Relatório de Inadimplentes'), (353, 562, nome), (361, 549, 'Período 01/01/2000 à 09/10/2026'),
                      (22, 27, 'Gerado em 09/10/2026 17:05'), (334, 27, 'uCondo - Sistema de Gestão de Condomínios'),
                      (774, 27, 'Página'), (817, 27, str(i)), (825, 27, 'de'), (16, 0, str(paginas_impressas or total))] + p)
    return pdf_posicionado(saida)


def ler(conteudo):
    p = PERFIS[PERFIL]
    return LeitorUcondoInadimplentesPDF(NOME).ler(conteudo, contexto=ContextoLeitura(
        p['condominio_id'], p['administradora_id'], FORMATO, 'x', PERFIL))


def test_perfil_prazo_61_regua_232_sem_exclusoes():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['aliases'], p['dias'], p['exclusoes'], p['origem_regua']['linha']) == (
        'ucondo_pdf', 'adm_in_house_2', [NOME], 61, [], 232)


def test_reconhece_pelo_nome_impresso():
    perfil, codigo, leitor = reconhecer(relatorio())
    assert (perfil['id'], codigo, leitor) == (PERFIL, PERFIL, FORMATO)


def test_outro_condominio_nao_e_reconhecido():
    with pytest.raises(ErroLeitura, match='CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'):
        reconhecer(relatorio(nome='Condomínio Fictício Qualquer'))


def test_leitura_reconciliada_com_competencia_documento_e_contatos():
    lote = ler(relatorio())
    assert len(lote.unidades) == 2 and len(lote.boletos) == 4
    assert [(u.bloco_original, u.unidade_original) for u in lote.unidades] == [('C1', '0001'), ('C3', '0015')]
    assert [(b.competencia, str(b.composicao.total_original), str(b.multa), str(b.juros)) for b in lote.boletos][:2] == [
        ('2026-07', '500.00', '10.00', '5.00'), ('2026-08', '510.00', '0.00', '0.00')]
    um, empresa = lote.pessoas
    assert (um.documento.tipo, len(um.contato.telefones), um.contato.emails) == ('cpf', 1, ('um@example.invalid',))
    assert (empresa.documento.tipo, empresa.contato.telefones, empresa.contato.emails) == ('cnpj', (), ())
    codigos = {(r.codigo, r.gravidade) for r in lote.ressalvas}
    assert ('UCONDO_TELEFONE_NAO_RECONHECIDO', 'alerta') in codigos
    assert ('UCONDO_HONORARIOS_FORA_DO_VALOR_ORIGINAL', 'informativo') in codigos
    fechamento = next(r for r in lote.ressalvas if r.codigo == 'UCONDO_FECHAMENTO_RECONCILIADO')
    assert json.loads(fechamento.valores_originais[0])['atrasos'] == 4


def test_unidade_continua_na_pagina_seguinte():
    muitos = (('C4', '0025', ('PESSOA FICTICIA', '529.982.247-25', None, None),
               [(f'Ref. {m} de 2025', f'07/{i:02d}/2025', linha_valores(100 + i)) for i, m in enumerate(
                   ('Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro',
                    'Novembro', 'Dezembro'), 1)] + [(f'Ref. {m} de 2026', f'07/{i:02d}/2026', linha_valores(200 + i))
                                                    for i, m in enumerate(('Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio',
                                                                           'Junho', 'Julho', 'Agosto', 'Setembro'), 1)]),)
    lote = ler(relatorio(muitos))
    assert len(lote.boletos) == 21 and len({o.pagina for b in lote.boletos for o in b.origens}) == 2


@pytest.mark.parametrize('kwargs,codigo', [
    ({'total_lote': linha_valores(1)}, 'UCONDO_TOTAL_DA_UNIDADE_DIVERGENTE'),
    ({'totalizacao': linha_valores(1)}, 'UCONDO_TOTALIZACAO_DIVERGENTE'),
    ({'paginas_impressas': 9}, 'UCONDO_PAGINACAO_INVALIDA'),
    ({'lotes': (('C1', '0001', ('PESSOA FICTICIA', None, None, None), [('Acordo 1/3', '07/07/2026', linha_valores(5))]),)},
     'UCONDO_PENDENCIA_NAO_RECONHECIDA'),
    ({'lotes': (('C1', '0001', ('PESSOA FICTICIA', None, None, None), [('Ref. Julho de 2026', '07/07/2026', (5, 0, 0, 0, 0, 6))]),)},
     'UCONDO_TOTAL_DA_LINHA_DIVERGENTE'),
])
def test_inconsistencias_bloqueiam_a_leitura(kwargs, codigo):
    with pytest.raises(ErroLeitura, match=codigo):
        ler(relatorio(**kwargs))


def test_conversao_prazo_61_estrito_e_cota_pela_competencia(tmp_path):
    lotes = (('C1', '0001', ('PESSOA FICTICIA UM', '529.982.247-25', '(16) 90000-0001', None),
              [('Ref. Julho de 2026', '07/07/2026', linha_valores(500)),     # 94 dias
               ('Ref. Agosto de 2026', '09/08/2026', linha_valores(510)),     # 61 dias: fora
               ('Ref. Agosto de 2026', '08/08/2026', linha_valores(520))]),)  # 62 dias
    r = analisar(relatorio(lotes), PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='mda_ficticio', destino=tmp_path,
                 historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(next(tmp_path.rglob('*.xlsx'))).active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    assert sorted((d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['VL_PARCELA']) for d in dividas) == [
        (f'BLC1-LOTE0001-{SUFIXO}', 'BLC1-LOTE0001', 'COTA 07/2026 - 1', 500),
        (f'BLC1-LOTE0001-{SUFIXO}', 'BLC1-LOTE0001', 'COTA 08/2026 - 2', 520)]
    assert {(d['NM_CEDENTE_CEDENTE'], d['PRODUTO_CEDENTE'], d['CPF']) for d in dividas} == {('IN HOUSE_2', SUFIXO, '52998224725')}


@pytest.mark.parametrize('condominio', ['auto', PERFIL])
def test_http(tmp_path, condominio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': condominio},
                   files={'inadimplencia': ('i.pdf', relatorio())})
        assert r.status_code == 200, r.text
        assert r.json()['perfil'] == PERFIL
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS[PERFIL]['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector']) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-22', 'conversao_diagnostica_A', '2026-10-09', 'NAO_EXECUTADA')
    assert any('homologada pelo responsável em 22/12/2026' in r for r in PERFIS[PERFIL]['ressalvas'])
