"""Soho Residence (CIPA, fonte composta Residence [2575] + Lojas [2584]): somente documentos fictícios."""
from datetime import date, timedelta
from decimal import Decimal
import re

import pytest
from openpyxl import load_workbook

from conversor.adapters.document_probe import SondadorLocal
from conversor.application.cipa_cadastro import associar
from conversor.domain.soho import complemento_unidade
from conversor.readers.cipa_cadastro_pdf import LeitorCadastroCipa, identificar as identificar_cadastro
from conversor.readers.cipa_pdf import BORDAS, COLUNAS, EMPRESA, TITULO, LARGURA, LeitorCipaDevedores, identificar, pdf_cipa_aceito
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer

PERFIL = 'soho_residence'
REF = date(2026, 12, 14)
SUFIXO = 'CONDOMINIO SOHO RESIDENCE'
X_COLUNAS = (29, 81, 151, 200, 251, 296, 343, 374, 419, 455, 520)


def brl(v):
    return f'{Decimal(str(v)):,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')


def a_direita(coluna, texto, y):
    """x tal que a borda direita (métrica do leitor, corpo 7) caia na coluna."""
    return (round(BORDAS[coluna] - sum(LARGURA[c] for c in texto) * 7, 1), y, texto)


def recibo(numero, dias, valor, correcao=0, multa=0, juros=0, taxa=0):
    return dict(numero=numero, venc=REF - timedelta(days=dias), dias=dias,
                valores=dict(recibo=valor, correcao=correcao, multa=multa, juros=juros, taxa=taxa))


def unidade(rotulo, nome, recibos, *, escritorio=None):
    return dict(rotulo=rotulo, nome=nome, recibos=recibos, escritorio=escritorio)


def _valores(v, y, *, pct=True):
    total = sum(Decimal(str(x)) for x in v.values())
    itens = [a_direita(k, brl(v[k]), y) for k in ('recibo', 'correcao', 'multa', 'juros', 'taxa')]
    if pct:
        itens += [a_direita('multa_pct', '2,00', y), a_direita('juros_dia', '0,03', y)]
    return itens + [a_direita('total', brl(total), y)], total


def financeiro(unidades, *, nome='Soho Residence', codigo='2575', por_pagina=None, total_condominio=None):
    corpo = [[(29, 'Filial :'), (60, 'Matriz [ 1 ]')], [(29, 'Gerente :'), (70, 'GERENTE FICTICIO [ 9999 ]')],
             [(29, 'Condominio:'), (87, f'{nome} [ {codigo} ]')]]
    geral = dict.fromkeys(('recibo', 'correcao', 'multa', 'juros', 'taxa'), Decimal(0))
    for u in unidades:
        corpo.append([(41, 'Unidade :'), (77, u['rotulo']), (355, 'Escritorio de Cobranca :')])
        condomino = [(30, 'Condomino :'), (77, u['nome'])]
        if u['escritorio']:
            condomino.append((439, u['escritorio']))  # meia linha abaixo do rótulo, na altura do nome
        corpo.append(condomino)
        corpo.append([(41, 'Telefone :'), (77, '(21)99999-0001')])
        soma = dict.fromkeys(geral, Decimal(0))
        for r in u['recibos']:
            corpo.append(('RECIBO', r))
            for k in soma:
                soma[k] += Decimal(str(r['valores'][k]))
        corpo.append(('TOTAL', 'Total da Unidade :', 62, soma))
        for k in geral:
            geral[k] += soma[k]
    corpo.append([(29, 'Totais')])
    corpo.append(('TOTAL', 'Total do Condominio :', 37, total_condominio or geral))
    corpo.append(('TOTAL', 'Total do Gerente :', 53, geral))
    blocos = [corpo] if not por_pagina else [corpo[i:i + por_pagina] for i in range(0, len(corpo), por_pagina)]
    paginas = []
    for n, bloco in enumerate(blocos, 1):
        itens = [(451, 803, 'Pagina :'), (482, 803, str(n)), (110, 798, EMPRESA), (439, 790, 'Data/Hora :'),
                 (482, 790, '14/12/2026 10:00:00'), (222, 788, TITULO), (30, 770, f'Periodo ate {REF:%d/%m/%Y}')]
        itens += [(x, 747, t) for x, t in zip(X_COLUNAS, COLUNAS)]
        y = 735
        if n > 1 and isinstance(bloco[0], tuple) and bloco[0][0] == 'RECIBO':
            # Unidade que continua: o cabeçalho da unidade é repetido no topo da página.
            anterior = [u for u in unidades if any(r is bloco[0][1] for r in u['recibos'])][0]
            bloco = [[(41, 'Unidade :'), (77, anterior['rotulo']), (355, 'Escritorio de Cobranca :')],
                     [(30, 'Condomino :'), (77, anterior['nome'])], [(41, 'Telefone :')]] + bloco
        for linha in bloco:
            if isinstance(linha, tuple) and linha[0] == 'RECIBO':
                r = linha[1]
                valores, _ = _valores(r['valores'], y)
                itens += [(29, y, r['numero']), (81, y, f"{r['venc']:%d/%m/%Y}"), (359, y, f"{r['dias'] - 6} D")] + valores
            elif isinstance(linha, tuple) and linha[0] == 'TOTAL':
                valores, _ = _valores(linha[3], y, pct=False)
                itens += [(linha[2], y, linha[1])] + valores
            else:
                itens += [(x, y, t) for x, t in linha]
            y -= 10
        paginas.append(itens)
    return pdf(paginas)


def ficha(id_, nome, unidades, *, segmento='Soho Residence', tipo='Fisica', documento='', email='', telefones=(), emails=()):
    return dict(id=id_, nome=nome, unidades=unidades, segmento=segmento, tipo=tipo, documento=documento, email=email,
                telefones=telefones, emails=emails)


def cadastro(fichas, *, quebrar_id=False):
    corpo = []
    for f in fichas:
        u0, *outras = f['unidades']
        rotulo = f"{u0} - {f['segmento']} - 0,25% - Login: {f['id']}"
        if quebrar_id:
            corpo += [[(31, f"{f['nome']} -"), (275, rotulo)], [(31, f"[{f['id']}]")]]
        else:
            corpo.append([(31, f"{f['nome']} - [{f['id']}]"), (275, rotulo)])
        corpo += [[(54, f"Login: {f['id']}"), (275, f"{u} - {f['segmento']} - 0,25 %")] for u in outras]
        if f['tipo'] == 'Fisica':
            corpo += [[(53, 'Fisica')], [(67, 'Nascimento :'), (116, '01/01/1980'), (474, 'CPF :'), (494, f['documento'])],
                      [(88, 'E-Mail :'), (116, f['email'])], [(53, 'Dados Complementares')], [(97, 'Senha :'), (126, '1234')]]
        else:
            corpo += [[(53, 'Dados Complementares')], [(53, 'Juridico')], [(104, 'CGC :'), (126, f['documento'])],
                      [(99, 'E-Mail :'), (126, f['email'])], [(53, 'Dados Complementares')]]
        corpo += [[(53, 'Telefones')], [(53, 'Telefone'), (155, 'Tipo de Telefone'), (296, 'Descricao'), (454, 'ID')]]
        corpo += [[(53, t), (155, 'Celular')] for t in f['telefones']]
        corpo += [[(53, 'E-mails')], [(545, 'Status')], 'DESCE', [(53, 'E-mail'), (428, 'Descricao')]]
        corpo += [[(53, e), (545, s)] for e, s in f['emails']]
    itens = [(448, 750, 'Pagina :'), (479, 750, '1'), (436, 737, 'Data/Hora :'), (479, 737, '14/12/2026 10:00:00'),
             (256, 736, 'Relatorio de Condomino'), (31, 717, 'Nome')]
    y = 700
    for linha in corpo:
        if linha == 'DESCE':
            y += 13  # "E-mail / Descricao" 1 pt abaixo de "Status"
            continue
        itens += [(x, y, t) for x, t in linha]
        y -= 14
    return pdf([itens])


def ctx(codigo='2575'):
    p = PERFIS[PERFIL]
    return ContextoLeitura(p['condominio_id'], p['administradora_id'], 'x', 'teste', codigo)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


APT = 'APT 304 - 1A [123456]'


def test_perfil_fonte_composta_prazo_30_da_regua():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['dias'], p['origem_regua']['linha']) == ('cipa_pdf', 'adm_cipa', 30, 199)
    assert [(s['codigo_origem'], s['nome_documentado']) for s in p['fontes_compostas']['segmentos']] == [
        ('2575', 'Soho Residence'), ('2584', 'Soho Lojas'), ('2585', 'Soho Salas')]


def test_codificacao_documental_dos_templates():
    assert complemento_unidade('1A', 'APT 304') == 'BL1A-UNI0304'
    assert complemento_unidade('2C', 'APT 1907') == 'BL2C-UNI1907'
    assert complemento_unidade('', 'Loja AB') == 'BL00-LJAB'
    assert complemento_unidade('', 'SL 101') == 'BL00-SL0101'  # decisão do responsável (14/12/2026)
    for bloco, numero in (('3A', 'APT 304'), ('1A', 'SL 101'), ('', 'SL 12345'), ('', 'Sala 101'), ('1A', 'APT 12345')):
        with pytest.raises(ValueError):
            complemento_unidade(bloco, numero)


def test_reconhece_segmentos_pelo_nome_e_codigo_impressos():
    fin = financeiro([unidade(APT, 'PESSOA FICTICIA UM', [recibo('7000001', 60, 1000)])])
    assert identificar(fin) == ('Soho Residence', '2575')
    assert reconhecer(fin)[1:] == ('2575', 'cipa_devedores_reajuste_pdf_v1')
    lojas = financeiro([unidade('Loja AB [7]', 'EMPRESA FICTICIA LTDA', [recibo('7000002', 60, 500)])],
                       nome='Soho Lojas', codigo='2584')
    assert reconhecer(lojas)[1] == '2584'
    cad = cadastro([ficha('900000001', 'PESSOA FICTICIA UM', ['APT 304 - 1A'], documento='111.444.777-35')])
    assert identificar_cadastro(cad) == 'Soho Residence'
    assert reconhecer(cad, cadastro=True)[1:] == ('2575', 'cipa_relatorio_condomino_pdf_v1')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(cad)
    assert erro.value.codigo == 'CADASTRO_NO_CAMPO_DE_INADIMPLENCIA'
    salas = financeiro([unidade('SL 101 [1]', 'PESSOA FICTICIA', [recibo('7000003', 60, 100)])], nome='Soho Salas', codigo='2585')
    assert reconhecer(salas)[1] == '2585'
    # Área Comum (devedores são os próprios segmentos) e códigos não declarados não são aceitos.
    for nome, codigo in (('Soho Area Comum', '2586'), ('Soho Residence', '2576'), ('Soho Salas', '2575')):
        with pytest.raises(ErroLeitura) as erro:
            reconhecer(financeiro([unidade('SL 101 [1]', 'PESSOA FICTICIA', [recibo('7000003', 60, 100)])],
                                  nome=nome, codigo=codigo))
        assert erro.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'


def test_valor_original_separado_de_encargos_e_escritorio_fora_do_nome():
    fin = financeiro([unidade(APT, 'PESSOA FICTICIA UM', [recibo('7000001', 70, 1000, 12.5, 20, 35.1, 4.4)],
                              escritorio='ESCRITORIO')])
    lote = LeitorCipaDevedores().ler(fin, contexto=ctx())
    (u,), (b,), (p,) = lote.unidades, lote.boletos, lote.pessoas
    assert (u.bloco_original, u.unidade_original) == ('1A', 'APT 304')
    assert (str(b.composicao.total_original), str(b.correcao), str(b.multa), str(b.juros)) == ('1000.00', '12.50', '20.00', '35.10')
    assert (b.identificador, b.vencimento) == ('7000001', REF - timedelta(days=70))
    assert p.nome == 'PESSOA FICTICIA UM'
    codigos = [r.codigo for r in lote.ressalvas]
    assert {'CIPA_ESCRITORIO_DE_COBRANCA', 'CIPA_FECHAMENTO_RECONCILIADO', 'CIPA_TELEFONES_DO_FINANCEIRO'} <= set(codigos)


def test_unidade_continua_na_pagina_seguinte():
    fin = financeiro([unidade(APT, 'PESSOA FICTICIA UM', [recibo(f'700000{i}', 40 + 30 * i, 1000) for i in range(5)])],
                     por_pagina=8)
    assert len(LeitorCipaDevedores().ler(fin, contexto=ctx()).boletos) == 5
    # Quebra logo após o cabeçalho da unidade (sem recibos na primeira página) também continua.
    fin = financeiro([unidade(APT, 'PESSOA FICTICIA UM', [recibo('7000001', 40, 1000)])], por_pagina=6)
    assert len(LeitorCipaDevedores().ler(fin, contexto=ctx()).boletos) == 1


def test_fechamento_do_condominio_divergente_bloqueia():
    fin = financeiro([unidade(APT, 'PESSOA FICTICIA UM', [recibo('7000001', 60, 1000)])],
                     total_condominio=dict(recibo=Decimal('1000.01'), correcao=0, multa=0, juros=0, taxa=0))
    with pytest.raises(ErroLeitura) as erro:
        LeitorCipaDevedores().ler(fin, contexto=ctx())
    assert erro.value.codigo in ('CIPA_FECHAMENTO_DIVERGENTE', 'CIPA_TOTAL_DIVERGENTE_DA_SOMA')


def test_cadastro_pessoa_juridica_multiplas_unidades_e_email_inativo():
    cad = cadastro([
        ficha('900000001', 'PESSOA FICTICIA UM', ['APT 304 - 1A'], documento='111.444.777-35', email='um@example.invalid',
              telefones=('(21)99999-0001', '(21) 3333-4444'), emails=(('velho@example.invalid', 'Inativo'),
                                                                      ('dois@example.invalid', 'Ativo'))),
        ficha('900000002', 'EMPRESA FICTICIA LTDA', ['APT 305 - 1A', 'APT 306 - 1A'], tipo='Juridico',
              documento='11.222.333/0001-81')], quebrar_id=True)
    lote = LeitorCadastroCipa().ler(cad, contexto=ctx())
    assert sorted(u.unidade_original for u in lote.unidades) == ['APT 304', 'APT 305', 'APT 306']
    um = next(p for p in lote.pessoas if p.nome == 'PESSOA FICTICIA UM')
    assert um.documento.valor == '111.444.777-35'
    assert [(t.ddd, t.numero) for t in um.contato.telefones] == [('21', '999990001'), ('21', '33334444')]
    assert um.contato.emails == ('um@example.invalid', 'dois@example.invalid')
    empresas = [p for p in lote.pessoas if p.nome == 'EMPRESA FICTICIA LTDA']
    assert len(empresas) == 2 and {p.documento.tipo for p in empresas} == {'cnpj'}
    fichas = [r.valores_originais[0] for r in lote.ressalvas if r.codigo == 'CIPA_CADASTRO_FICHA_ORIGINAL']
    assert fichas and not any('1234' in f or 'Senha' in f or 'Nascimento' in f for f in fichas)


def test_associacao_exige_mesmo_nome_na_mesma_unidade():
    fin = financeiro([unidade(APT, 'PESSOA FICTICIA UM', [recibo('7000001', 60, 1000)]),
                      unidade('APT 305 - 1A [123457]', 'PESSOA SEM FICHA', [recibo('7000002', 60, 1000)])])
    lote = LeitorCipaDevedores().ler(fin, contexto=ctx())
    cad = LeitorCadastroCipa().ler(cadastro([
        ficha('900000001', 'Pessoa Fictícia Um', ['APT 304 - 1A'], documento='111.444.777-35', email='um@example.invalid'),
        ficha('900000003', 'OUTRA PESSOA FICTICIA', ['APT 304 - 1A', 'APT 305 - 1A'], documento='529.982.247-25',
              email='outra@example.invalid')]), contexto=ctx())
    saida, por_boleto, resumo, revisao = associar(lote, cad)
    um, sem = saida.pessoas
    assert (um.nome, um.documento.valor, um.contato.emails) == ('PESSOA FICTICIA UM', '111.444.777-35', ('um@example.invalid',))
    assert (sem.nome, sem.documento, sem.contato.emails) == ('PESSOA SEM FICHA', None, ())
    assert [d['motivo'] for d in revisao] == ['CIPA_CADASTRO_SEM_FICHA_DO_CONDOMINO']
    assert (resumo['unidades_associadas'], resumo['unidades_com_outros_condominos_nao_transferidos']) == (1, 1)


def test_conversao_composta_prazo_30_codigos_e_cadastro_por_segmento(tmp_path):
    fin = financeiro([unidade(APT, 'PESSOA FICTICIA UM', [recibo('7000001', 31, 1000, 5, 20, 3), recibo('7000002', 30, 900)])])
    lojas = financeiro([unidade('Loja AB [7]', 'EMPRESA FICTICIA LTDA', [recibo('7000003', 60, 500)])],
                       nome='Soho Lojas', codigo='2584')
    salas = financeiro([unidade('SL 101 [3]', 'PESSOA FICTICIA SALA', [recibo('7000004', 45, 300)])],
                       nome='Soho Salas', codigo='2585')
    cad = cadastro([ficha('900000001', 'PESSOA FICTICIA UM', ['APT 304 - 1A'], documento='111.444.777-35',
                          email='um@example.invalid', telefones=('(21)99999-0001',))])
    cad_lojas = cadastro([ficha('900000002', 'EMPRESA FICTICIA LTDA', ['Loja AB', 'Loja AC'], segmento='Soho Lojas',
                                tipo='Juridico', documento='11.222.333/0001-81')])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='soho_ficticio',
                 destino=tmp_path, cadastro=cad_lojas, inadimplencias_adicionais=(salas, lojas), cadastros_adicionais=(cad,))
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas_xlsx(tmp_path) if l['VL_PARCELA']]
    venc = lambda d: REF - timedelta(days=d)
    # 30 dias exatos não passam (> 30); valor = Vl Recibo; rótulo pelo vencimento.
    assert [(l['CEDENTE'], l['COMPLEMENTO'], l['NM_DIVIDA_CEDENTE'], str(l['VL_PARCELA'])) for l in dividas] == [
        (f'BL1A-UNI0304-{SUFIXO}', 'BL1A-UNI0304', f'COTA {venc(31):%m/%Y} - 1', '1000'),
        (f'BL00-LJAB-{SUFIXO}', 'BL00-LJAB', f'COTA {venc(60):%m/%Y} - 1', '500'),
        (f'BL00-SL0101-{SUFIXO}', 'BL00-SL0101', f'COTA {venc(45):%m/%Y} - 1', '300')]
    a, b, c = dividas
    # Salas sem cadastro fornecido: nome do financeiro, sem documento.
    assert (c['NOME'], c['CPF']) == ('PESSOA FICTICIA SALA', None)
    assert (a['NM_CEDENTE_CEDENTE'], a['PRODUTO_CEDENTE'], a['NOME'], a['CPF'], a['DDD1'], a['FONE1'], a['EMAIL1']) == (
        'CIPA', 'SOHO RESIDENCE', 'PESSOA FICTICIA UM', '11144477735', '21', '999990001', 'um@example.invalid')
    assert (b['NOME'], b['CPF']) == ('EMPRESA FICTICIA LTDA', '11222333000181')
    # O cadastro de lojas nunca é cruzado com a unidade do residencial (e vice-versa): ids por código.
    with pytest.raises(ErroLeitura) as erro:
        analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='soho_dup',
                 destino=tmp_path / 'dup', cadastro=cad, cadastros_adicionais=(cad,))
    assert erro.value.codigo == 'CADASTRO_COMPOSTO_DUPLICADO'


def test_upload_aceita_xref_quebrada_somente_de_pdf_cipa():
    fin = financeiro([unidade(APT, 'PESSOA FICTICIA UM', [recibo('7000001', 60, 1000)])])
    deslocado = re.sub(rb'startxref\s+([0-9]+)', lambda m: b'startxref\n' + str(int(m[1]) * 2).encode(), fin)
    assert tuple(SondadorLocal().sondar(deslocado, arquivo_id='x').bloqueios) == ('DOCUMENTO_INVALIDO',)
    assert pdf_cipa_aceito(deslocado)
    assert LeitorCipaDevedores().ler(deslocado, contexto=ctx()).boletos
    outro = pdf([[(31, 800, 'RELATORIO QUALQUER')]])
    outro = re.sub(rb'startxref\s+([0-9]+)', lambda m: b'startxref\n' + str(int(m[1]) * 2).encode(), outro)
    assert not pdf_cipa_aceito(outro)


def test_http_fonte_composta_com_xref_deslocada(tmp_path):
    from io import BytesIO
    from fastapi.testclient import TestClient
    from conversor.web.ephemeral import criar_app_efemero
    from tests.web.test_classic_local import ORIGIN, boot

    def deslocar(conteudo):
        return re.sub(rb'startxref\s+([0-9]+)', lambda m: b'startxref\n' + str(int(m[1]) * 2).encode(), conteudo)

    fin = deslocar(financeiro([unidade(APT, 'PESSOA FICTICIA UM', [recibo('7000001', 60, 1000)])]))
    lojas = deslocar(financeiro([unidade('Loja AB [7]', 'EMPRESA FICTICIA LTDA', [recibo('7000003', 60, 500)])],
                                nome='Soho Lojas', codigo='2584'))
    salas = deslocar(financeiro([unidade('SL 101 [3]', 'PESSOA FICTICIA SALA', [recibo('7000004', 45, 300)])],
                                nome='Soho Salas', codigo='2585'))
    cad = deslocar(cadastro([ficha('900000001', 'PESSOA FICTICIA UM', ['APT 304 - 1A'], documento='111.444.777-35')]))
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        assert c.post('/api/identificar', files={'inadimplencia': ('a.pdf', fin)}).json()['perfil'] == PERFIL
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('a.pdf', fin), 'inadimplencia_adicional': ('b.pdf', lojas),
                          'inadimplencia_adicional_2': ('d.pdf', salas), 'cadastro': ('c.pdf', cad)})
        assert r.status_code == 200, r.text
        ws = load_workbook(BytesIO(c.get('/api/conversoes/' + r.json()['id'] + '/excel').content)).active
        assert sorted(row[6] for row in ws.iter_rows(min_row=2, values_only=True)) == ['BL00-LJAB', 'BL00-SL0101', 'BL1A-UNI0304']
        # PDF quebrado que não é relatório CIPA continua recusado pela sondagem.
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('a.pdf', fin), 'cadastro': ('c.pdf', deslocar(pdf([[(31, 800, 'OUTRO PDF')]])))})
        assert r.status_code == 422 and r.json()['detail'] == 'DOCUMENTO_NAO_EXTRAIVEL_COM_SEGURANCA'
    assert not list(tmp_path.iterdir())
