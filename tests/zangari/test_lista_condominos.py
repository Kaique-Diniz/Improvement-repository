"""Lista geral de Condôminos ("Relatório de Condôminos") como cadastro por unidade do Ibirapuera Park - Residencial.

Geometria reproduzida da lista real (colunas, cabeçalho repetido, células multilinha centradas na linha do
Status); somente nomes, documentos e contatos fictícios.
"""
from openpyxl import load_workbook
import json

import pytest
from fastapi.testclient import TestClient

from conversor.readers.lista_condominos_pdf import LeitorListaCondominos
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.ephemeral import criar_app_efemero
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer
from tests.web.test_classic_local import ORIGIN, boot
from tests.zangari import fixtures
from .fixtures import CPF, EMITIDO, recibo, unidade
from .test_ibirapuera_park_residencial import PERFIL, proteger

CTX = ContextoLeitura('cond', 'adm', 'f', 'cadastro', 'p')
CABECALHO = (('Condômino', 68), ('Telefone', 165), ('E-mail', 278), ('Unidade', 367), ('Ramal', 472), ('Perfil', 545),
             ('Veículos', 597), ('Nº documento', 653), ('Gênero', 777), ('Status', 813))
SECUNDARIO = ((405, 5, 'Vaga de'), (443, 5, 'Hobby'), (501, 5, 'Baixou'), (729, 5, 'Data de'),
              (404, -6, 'garagem'), (448, -6, 'ramal'), (507, -6, 'App'), (720, -6, 'nascimento'))
OUTRO_DOC = '529.982.247-25'


def condomino(unidade_, nome, perfil='Proprietário', telefones=(), emails=(), documento='-', status='Ativo'):
    """nome/perfil/documento: str ou tupla de linhas (célula multilinha)."""
    return dict(unidade=unidade_, nome=nome, perfil=perfil, telefones=telefones, emails=emails, documento=documento,
                status=status)


def _celula(x, centro, linhas):
    linhas = (linhas,) if isinstance(linhas, str) else tuple(linhas)
    topo = centro + 9 * (len(linhas) - 1) / 2
    return [(x, topo - 9 * i, t) for i, t in enumerate(linhas)]


def lista(paginas, *, nome='IBIRAPUERA PARK - RES', totais=None, final=None, desalinhar=False):
    """paginas: listas de condôminos; totais: (total, ativos, inativos) impressos (padrão: fecham com a lista)."""
    ativos = sum(c['status'] == 'Ativo' for p in paginas for c in p)
    total, ativos, inativos = totais or (ativos + 2, ativos, 2)
    saida = []
    for pi, condominos in enumerate(paginas, 1):
        hy = 371 if pi == 1 else 580
        texto = [(x, hy, t) for t, x in CABECALHO] + [(x, hy + d, t) for x, d, t in SECUNDARIO]
        if pi == 1:
            texto += [(684, 585, 'Emitido em: 10/11/2026 14:33:51'), (257, 569, f'Condomínio {nome}'),
                      (301, 510, 'Lista geral de Condôminos'), (336, 464, 'Relatório de Condôminos'),
                      (0, 405, 'Total:'), (25, 405, str(total)), (58, 405, 'Ativos:'), (91, 405, str(ativos)),
                      (122, 405, 'Inativos:'), (162, 405, str(inativos))]
        y = hy - 40
        for c in condominos:
            texto += [(818, y, c['status']), (370, y + (3 if desalinhar else 0), c['unidade']), (508, y, 'Não'),
                      (744, y, '-'), (792, y, '-')]
            texto += _celula(50, y, c['nome']) + _celula(535, y, c['perfil']) + _celula(655, y, c['documento'])
            if c['telefones']:
                texto += _celula(150, y, c['telefones'])
            if c['emails']:
                texto += _celula(218, y, c['emails'])
            y -= 40
        if final and pi == len(paginas):
            texto.append((390, y - 20, final))
        saida.append(texto)
    return pdf(saida)


def padrao(**kw):
    return lista([
        [condomino('000111', ('PESSOA FICTICIA', 'DEVEDORA'), telefones=('11999990001,', '(11) 3333-0001'),
                   emails=('devedor@example.invalid',), documento='111.444.777-35'),
         condomino('000111', 'COPROPRIETARIA FICTICIA', telefones=('99998888',), emails=('copro@example.invalid',),
                   documento=OUTRO_DOC),
         condomino('000111', 'CONJUGE FICTICIO', perfil=('Proprietário:', 'Cônjuge'), telefones=('11977770000',))],
        [condomino('000222', 'OUTRA PESSOA FICTICIA', telefones=('(11) 98888-0002',), documento=OUTRO_DOC),
         condomino('000333', 'FILHA FICTICIA', perfil=('Proprietário:', 'Filho'), telefones=('11966660003',))],
    ], **kw)


def ler(conteudo):
    return LeitorListaCondominos('IBIRAPUERA PARK - RES', '0').ler(conteudo, contexto=CTX)


def codigos(lote, gravidade=None):
    return sorted(r.codigo for r in lote.ressalvas if gravidade in (None, r.gravidade))


def test_proprietarios_ativos_formam_o_contato_da_unidade():
    lote = ler(padrao(final='Sem unidade'))
    assert sorted(u.unidade_original for u in lote.unidades) == ['000111', '000222']
    p111 = next(p for p in lote.pessoas if p.nome.startswith('PESSOA'))
    p222 = next(p for p in lote.pessoas if p.nome.startswith('OUTRA'))
    assert p111.nome == 'PESSOA FICTICIA DEVEDORA / COPROPRIETARIA FICTICIA'
    assert [(t.ddd, t.numero) for t in p111.contato.telefones] == [('11', '999990001'), ('11', '33330001'), ('', '99998888')]
    assert p111.contato.emails == ('devedor@example.invalid', 'copro@example.invalid')
    # Dois documentos válidos distintos entre os proprietários: nenhum é escolhido.
    assert p111.evidencias_documentais == ()
    assert [e.documento.valor for e in p222.evidencias_documentais] == ['52998224725']
    assert codigos(lote, 'critico') == [] and codigos(lote, 'alerta') == []
    notas = {r.codigo for r in lote.ressalvas}
    assert {'LCD_DOCUMENTOS_MULTIPLOS_NAO_ATRIBUIDOS', 'LCD_UNIDADE_SEM_PROPRIETARIO_ATIVO', 'LCD_TEXTO_FINAL_PRESERVADO',
            'LCD_INATIVOS_NAO_LISTADOS', 'LCD_TOTAIS_RECONCILIADOS'} <= notas
    nao = [r.valores_originais[0] for r in lote.ressalvas if r.codigo == 'LCD_CONTATO_NAO_ASSOCIADO']
    assert sorted(nao) == ['Proprietário: Cônjuge', 'Proprietário: Filho']
    originais = [json.loads(r.valores_originais[0]) for r in lote.ressalvas if r.codigo == 'LCD_CONTATO_ORIGINAL']
    assert len(originais) == 5 and originais[0]['nome'] == 'PESSOA FICTICIA DEVEDORA'


@pytest.mark.parametrize('kw, codigo', [
    ({'totais': (9, 7, 2)}, 'LCD_TOTAL_DIVERGENTE'),
    ({'totais': (9, 5, 2)}, 'LCD_TOTAIS_INCONSISTENTES'),
    ({'desalinhar': True}, 'LCD_CELULA_SEM_LINHA'),
    ({'nome': 'OUTRO CONDOMINIO FICTICIO'}, 'LCD_IDENTIDADE_DIVERGENTE'),
])
def test_falhas_estruturais(kw, codigo):
    with pytest.raises(ErroLeitura) as e:
        ler(padrao(**kw))
    assert e.value.codigo == codigo


def test_reconhecimento_so_como_cadastro_do_perfil_declarado():
    perfil, codigo, leitor = reconhecer(padrao(), cadastro=True)
    assert (perfil['id'], codigo, leitor) == (PERFIL, None, 'lista_condominos_pdf_v1')
    with pytest.raises(ErroLeitura) as e:
        reconhecer(padrao())
    assert e.value.codigo == 'LCD_LISTA_DE_CONDOMINOS_NAO_E_INADIMPLENCIA'
    with pytest.raises(ErroLeitura) as e:
        reconhecer(padrao(nome='OUTRO CONDOMINIO FICTICIO'), cadastro=True)
    assert e.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'
    assert PERFIS[PERFIL]['lista_condominos'] == {'nome_impresso': 'IBIRAPUERA PARK - RES', 'bloco': '0',
                                                   'nome_financeiro': True}


@pytest.fixture
def relatorio(monkeypatch):
    monkeypatch.setattr(fixtures, 'CONDOMINIO', 'Condomínio: 1991 - IBIRAPUERA PARK - RES')
    # 000111: devedor coincide com um dos proprietários; 000222: único proprietário com outro CPF válido.
    return lambda: proteger(fixtures.relatorio([
        unidade('000111', [recibo('2000001', 42, (('1', 'COTA ORD. OUTUBRO', '900.00'),))], contatos=()),
        unidade('000222', [recibo('2000003', 45, (('1', 'COTA ORD. OUTUBRO', '700.00'),))], nome='DEVEDOR FICTICIO',
                contatos=())]))


def test_conversao_nome_financeiro_contatos_do_cadastro(tmp_path, relatorio):
    r = analisar(relatorio(), PedidoDiagnostico(data_ref=EMITIDO, modo='A'), cadastro=padrao(),
                 processamento_id='ibp_lista_ficticia', destino=tmp_path, historico=(), estado_historico='nao_disponivel')
    assert r['perfil'] == PERFIL
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    dividas = [d for d in (dict(zip(cab, [c.value for c in x])) for x in ws.iter_rows(min_row=2)) if d['VL_PARCELA']]
    # 000222: CPF do cadastro diverge do relatório financeiro -> revisão, sem linha. DDD vazio: célula vazia.
    assert [(d['COMPLEMENTO'], d['NOME'], d['CPF'], d['DDD1'], d['FONE1'], d['DDD3'], d['FONE3'], d['EMAIL2'])
            for d in dividas] == [('BL00-UNI0111', 'PESSOA FICTICIA DEVEDORA', CPF, '11', '999990001', None, '99998888',
                                   'copro@example.invalid')]
    ocorrencias = {(o['codigo'], o['gravidade']) for o in r['ocorrencias']}
    assert {('DIVERGENCIA_NOME_ENTRE_FONTES', 'informativo'), ('DOCUMENTOS_CONFLITANTES', 'critico')} <= ocorrencias
    assert r['resumo']['revisao'] == 1


def test_http_com_cadastro(tmp_path, relatorio):
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/conversoes', data={'data_ref': EMITIDO.isoformat(), 'modo': 'A', 'condominio': 'auto'},
                   files={'inadimplencia': ('i.pdf', relatorio()), 'cadastro': ('c.pdf', padrao())})
        assert r.status_code == 200, r.text
        assert (r.json()['perfil'], r.json()['resumo']['elegivel']) == (PERFIL, 1)
    assert not list(tmp_path.iterdir())


def test_relatorio_de_pendentes_no_campo_de_cadastro_continua_recusado(relatorio):
    with pytest.raises(ErroLeitura) as e:
        reconhecer(relatorio(), cadastro=True)
    assert e.value.codigo == 'ZGR_RELATORIO_DE_PENDENTES_NAO_E_CADASTRO'
