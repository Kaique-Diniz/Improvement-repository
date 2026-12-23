"""DALLAS (OMA): relatório "Inadimplência" impresso em PDF pelo navegador; a letra final da unidade é o bloco da
saída, como no template. Geometria reproduzida da impressão real; somente nomes e valores fictícios."""
from datetime import date
from decimal import Decimal
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.export.identifiers import PerfilIdentificadores
from conversor.domain.canonical import Origem, Unidade
from conversor.readers.oma_pdf import LeitorOMAPDF
from conversor.readers.oma_xlsx import configuracao_subcondominio
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PERFIS_SAIDA_PATH, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot

PERFIL = 'dallas'
POSICAO = date(2026, 9, 22)
CTX = ContextoLeitura('cond_oma_dallas', 'oma', 'f', 'inadimplencia', PERFIL)
CTX_ORIGEM = Origem(arquivo_id='a', sha256='0' * 64, leitor_versao='v', identificador='i')
VALORES_X = (311, 356, 405, 453, 489, 528)
CABECALHO = (('Recibo', 37), ('Vencimento', 75), ('Emissão', 137), ('Conta', 183), ('Histórico', 217), ('Multa', 384),
             ('Juros', 502), ('Total', 537))


def brl(v):
    return f'{v:,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')


def comp(conta, historico, principal, multa='0'):
    principal, multa = Decimal(principal), Decimal(multa)
    return dict(conta=conta, historico=historico, valores=(principal, principal, multa, Decimal(0), Decimal(0), principal + multa))


def recibo(numero, venc, componentes, marca=None):
    return dict(numero=numero, venc=venc, marca=marca, componentes=componentes)


def somar(vs):
    return tuple(sum(c) for c in zip(*vs))


def _celula(x, centro, linhas):
    topo = centro + 13.4 * (len(linhas) - 1) / 2
    return [(x, topo - 13.4 * i, t) for i, t in enumerate(linhas)]


def _valores(y, vs):
    return [(x, y, brl(v)) for x, v in zip(VALORES_X, vs)]


def relatorio(unidades, *, nome='DALLAS', total_unidades=None, quebra_apos=None, pagina_errada=False, desalinhar=False,
              acumulado=None):
    """unidades: [(unidade, nome, [recibos])]; quebra_apos: nº de linhas da 1ª página antes da quebra."""
    linhas = []  # (tipo, dados)
    total_geral = []
    for unidade, nome_u, recibos in unidades:
        linhas.append(('unidade', (unidade, nome_u)))
        totais = []
        for r in recibos:
            for i, c in enumerate(r['componentes']):
                linhas.append(('componente', (r if i == 0 else None, c)))
            t = somar([c['valores'] for c in r['componentes']])
            linhas.append(('recibo', t))
            totais.append(t)
        tu = somar(totais)
        linhas.append(('total_unidade', tu))
        total_geral.append(tu)
    paginas, atual, pi = [], [], 1
    def novo(pi):
        hy = 600.9 if pi == 1 else 795.6
        texto = [(x, hy, t) for t, x in CABECALHO] + [(274, hy + 6.7, 'Valor'), (322, hy + 6.7, 'Valor'),
            (418, hy + 6.7, 'Atualização'), (266, hy - 6.7, 'Original'), (312, hy - 6.7, 'Principal'), (421, hy - 6.7, 'Monetária')]
        if pi == 1:
            texto += [(261, 763.6, 'Inadimplência'), (240, 750.3, f'Posição em: {POSICAO:%d/%m/%Y}'),
                      (212, 691.5, f'Total de unidades inadimplentes: {total_unidades or len(unidades)}'),
                      (37, 652.9, 'Condomínio:'), (89, 652.9, nome), (37, 638.8, 'Endereço:'), (78, 638.8, 'RUA FICTICIA 1')]
        return texto, hy - 25.3
    texto, y = novo(1)
    for n, (tipo, dados) in enumerate(linhas):
        if (quebra_apos is not None and n == quebra_apos) or y < 60:
            paginas.append(texto); pi += 1; texto, y = novo(pi)
        if tipo == 'unidade':
            texto += [(54, y, 'Bloco'), (85, y, '0 -'), (101, y, 'Unidade'), (147, y, dados[0]), (186, y, f': {dados[1]}')]
        elif tipo == 'componente':
            r, c = dados
            if r:
                texto += _celula(41, y, [r['numero']] + ([r['marca']] if r['marca'] else []))
                texto += [(92, y + (3 if desalinhar else 0), f"{r['venc']:%d/%m/%Y}"), (150, y, '092026'), (196, y, c['conta'])]
            else:
                texto.append((190, y, c['conta']))
            texto += _celula(217, y, c['historico']) + _valores(y, c['valores'])
        elif tipo == 'recibo':
            texto += [(217, y, 'Total do recibo:')] + _valores(y, dados)
        else:
            texto += _celula(196, y, ['Total da', 'unidade:']) + _valores(y, dados)
        y -= 45
    if y < 60:
        paginas.append(texto); pi += 1; texto, y = novo(pi)
    ya = y - 5
    tg = acumulado or somar(total_geral)
    texto += [(198, ya, 'Total acumulado:'), (328, ya + 6.7, 'R$'), (373, ya + 6.7, 'R$'), (552, ya + 6.7, 'R$'),
              (303, ya - 4.4, brl(tg[0])), (348, ya - 4.4, brl(tg[1])), (528, ya - 4.4, brl(tg[5])),
              (391, ya + 0.8, f'R$ {brl(tg[2])}'), (436, ya + 0.8, f'R$ {brl(tg[3])}'), (481, ya + 0.8, f'R$ {brl(tg[4])}')]
    paginas.append(texto)
    total = len(paginas)
    return pdf([[(24, 819.4, '22/09/2026, 10:00'), (321, 819.4, 'Relatorio')] + t +
                [(24, 16.2, 'about:blank'), (560, 16.2, str(i if not pagina_errada else i + 1)), (565, 16.2, '/'),
                 (567, 16.2, str(total))] for i, t in enumerate(paginas, 1)])


def padrao(**kw):
    return relatorio([
        ('00007B', 'PESSOA FICTICIA B', [recibo('10000001', date(2026, 7, 1), [
            comp('51', ['COND', 'JULHO/2026'], '900.00', '18.00'), comp('1627', ['FUNDO DE', 'RESERVA', '07/26'], '90.00')],
            marca='J')]),
        ('00005F', 'PESSOA FICTICIA F', [recibo('10000002', date(2026, 8, 10), [
            comp('51', ['COND', 'AGOSTO/2026'], '900.00'), comp('5410', ['FUNDO DE', 'OBRAS'], '50.00')])]),
        ('ZELAD', 'CONDOMINIO FICTICIO', [recibo('10000003', date(2026, 9, 1), [comp('2526', ['ALUGUEL'], '100.00')])]),
    ], **kw)


def leitor():
    return LeitorOMAPDF(configuracao_subcondominio(PERFIS[PERFIL]))


def test_perfil_prazo_60_linha_6_e_codificacao():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha'], p['exclusoes']) == (
        'oma', 'oma', 60, 6, [])
    assert p['oma_subcondominio'] == {'nome_impresso': 'DALLAS', 'blocos_inadimplencia': ['0'],
                                      'formato_unidade': 'cinco_digitos_letra', 'unidades_literais': ['ZELAD']}
    (s,) = [x for x in json.loads(PERFIS_SAIDA_PATH.read_text(encoding='utf-8')) if x['condominio_id'] == p['condominio_id']]
    s = PerfilIdentificadores.model_validate(s)
    def un(u):
        return Unidade(id='u', condominio_id=p['condominio_id'], administradora_id='oma', bloco_original='0', unidade_original=u,
                       chave_normalizada='k', normalizador_versao='v', origem=CTX_ORIGEM)
    assert s.codificar(un('00007B'), administradora_id='oma') == ('BLB-UNI0007-183', 'BLB-UNI0007')
    assert s.codificar(un('00011K'), administradora_id='oma') == ('BLK-UNI0011-183', 'BLK-UNI0011')
    for fora in ('00007L', 'ZELAD'):
        with pytest.raises(ErroLeitura) as e:
            s.codificar(un(fora), administradora_id='oma')
        assert e.value.codigo == 'UNIDADE_SEM_CODIFICACAO_DOCUMENTAL'



@pytest.mark.parametrize('formato', [
    {'letras_sufixo': 'AB', 'letra_como_bloco': True, 'bloco_cedente': 'A', 'bloco_complemento': 'A'},
    {'letra_como_bloco': True, 'bloco_cedente': 'LETRA', 'bloco_complemento': 'LETRA'},
    {'letras_sufixo': 'AB', 'bloco_cedente': 'LETRA', 'bloco_complemento': 'LETRA'},
])
def test_letra_como_bloco_exige_declaracao_explicita(formato):
    from conversor.export.identifiers import FormatoTipoUnidade
    with pytest.raises(ValueError):
        FormatoTipoUnidade.model_validate({'bloco_original': '0', 'tipo': 'numerica', 'prefixo_cedente': 'UNI',
                                           'prefixo_complemento': 'UNI', **formato})


def test_leitura_reconcilia_e_preserva_marca_e_unidade_textual():
    lote = leitor().ler(padrao(quebra_apos=9), contexto=CTX)
    assert sorted(u.unidade_original for u in lote.unidades) == ['00005F', '00007B', 'ZELAD']
    assert {u.bloco_original for u in lote.unidades} == {'0'}
    assert sorted(b.identificador for b in lote.boletos) == ['10000001.J', '10000002', '10000003']
    b = next(b for b in lote.boletos if b.identificador == '10000001.J')
    assert (b.composicao.total_original, b.multa, b.vencimento) == (Decimal('990.00'), Decimal('18.00'), date(2026, 7, 1))
    assert [i.descricao_original for i in b.composicao.itens] == ['COND JULHO/2026', 'FUNDO DE RESERVA 07/26']
    assert {r.codigo for r in lote.ressalvas} >= {'OMA_FECHAMENTO_RECONCILIADO', 'OMA_PDF_TOTAL_DE_UNIDADES_CONFERIDO'}
    assert {o.pagina for b in lote.boletos for o in b.origens} == {1, 2}


@pytest.mark.parametrize('kw, codigo', [
    ({'total_unidades': 4}, 'OMA_PDF_TOTAL_DE_UNIDADES_DIVERGENTE'),
    ({'pagina_errada': True, 'quebra_apos': 9}, 'OMA_PDF_PAGINACAO_INVALIDA'),
    ({'desalinhar': True}, 'OMA_PDF_CELULA_SEM_LINHA'),
    ({'acumulado': (Decimal(1),) * 6}, 'OMA_TOTAL_GERAL_DIVERGENTE'),
    ({'nome': 'OUTRO FICTICIO'}, 'OMA_IDENTIDADE_DIVERGENTE'),
])
def test_falhas_estruturais(kw, codigo):
    with pytest.raises(ErroLeitura) as e:
        leitor().ler(padrao(**kw), contexto=CTX)
    assert e.value.codigo == codigo


def test_reconhecimento_pelo_nome_impresso():
    perfil, codigo, formato = reconhecer(padrao())
    assert (perfil['id'], codigo, formato) == (PERFIL, PERFIL, 'oma_inadimplencia_pdf_v1')
    for kw, esperado in (({'nome': 'OUTRO FICTICIO'}, 'OMA_CONDOMINIO_NAO_CONFIGURADO'),):
        with pytest.raises(ErroLeitura) as e:
            reconhecer(padrao(**kw))
        assert e.value.codigo == esperado
    with pytest.raises(ErroLeitura) as e:
        reconhecer(padrao(), cadastro=True)
    assert e.value.codigo == 'OMA_INADIMPLENCIA_NAO_E_CADASTRO'


def test_formato_de_unidade_fora_da_lista_fechada_e_recusado():
    with pytest.raises(ErroLeitura) as e:
        configuracao_subcondominio({'oma_subcondominio': {'nome_impresso': 'X', 'blocos_inadimplencia': ['0'],
                                                          'formato_unidade': 'qualquer'}})
    assert e.value.codigo == 'OMA_SUBCONDOMINIO_CONFIGURACAO_INVALIDA'


def test_conversao_prazo_60_letra_como_bloco(tmp_path):
    r = analisar(padrao(quebra_apos=9), PedidoDiagnostico(data_ref=POSICAO, modo='A'), processamento_id='dls_ficticio',
                 destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    # 00005F (43 dias) e ZELAD (21 dias) ficam fora do prazo de 60 dias.
    assert [(d['CEDENTE'], d['COMPLEMENTO'], d['NM_DIVIDA_CEDENTE'], d['NU_PARCELA'], d['VL_PARCELA'], d['PRODUTO_CEDENTE'])
            for d in dividas] == [('BLB-UNI0007-183', 'BLB-UNI0007', 'COTA 07/2026', 1, 990.0, 'DALLAS')]


def test_http(tmp_path):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': POSICAO.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', padrao())})
        assert r.status_code == 200, r.text
        assert (r.json()['perfil'], r.json()['resumo']['elegivel']) == (PERFIL, 1)
    assert not list(tmp_path.iterdir())


def test_homologacao_diagnostica_registrada():
    h = PERFIS['dallas']['homologacao_diagnostico']
    assert (h['estado'], h['data'], h['escopo'], h['data_referencia'], h['importacao_easycollector'], set(h['fontes'])) == (
        'HOMOLOGADO_PELO_RESPONSAVEL', '2026-12-23', 'conversao_diagnostica_A', '2026-09-22', 'NAO_EXECUTADA',
        {'inadimplencia', 'template'})
    assert any('homologada pelo responsável em 23/12/2026' in r for r in PERFIS['dallas']['ressalvas'])
