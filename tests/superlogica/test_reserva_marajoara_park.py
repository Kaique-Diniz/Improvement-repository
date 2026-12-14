"""Reserva Marajoara Park (BERVEL, Superlógica W002D/W045A em PDF): somente documentos fictícios."""
from datetime import date, timedelta

import pytest
from openpyxl import load_workbook

from conversor.readers.superlogica_pdf import LeitorSuperlogicaW002D, LeitorSuperlogicaW045A, identificar
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.demo import pdf
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer

PERFIL = 'reserva_marajoara_park'
REF = date(2026, 12, 9)
SUFIXO = 'CONDOMINIO RESERVA MARAJOARA PARK'
COLUNAS = ((42.4, 'Venc.'), (78.5, 'Comp.'), (123.5, 'Cód.'), (186.8, 'Descrição'), (374.5, 'Valor'), (408.7, 'Juros'),
           (445.6, 'Multa'), (475.6, 'Atualiz.'), (513.8, 'Honor.'), (556.0, 'Total'))
X_VALORES = (367.2, 407.2, 446.7, 482.8, 522.8, 547.8)


def brl(v):
    return f'{v:,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')


def lanc(codigo, dias, descricao, valor, encargos=(0, 0, 0, 0), comp=None):
    venc = REF - timedelta(days=dias)
    return dict(codigo=codigo, venc=venc, comp=comp or f'{venc:%m/%Y}', descricao=descricao, valor=valor, encargos=encargos)


def unidade(rotulo, lancamentos, nome='PESSOA FICTICIA DEVEDORA'):
    return dict(rotulo=rotulo, nome=nome, lancamentos=lancamentos)


def moldura(n, total, rel, nome, codigo):
    itens = [(268.0, 828.4, 'suporte@example.invalid'), (100.5, 30.4, 'ADMINISTRADORA FICTICIA LTDA'),
             (530.9, 28.0, f'Página {n} de {total}'), (100.5, 10.2, 'www.example.invalid')]
    if n == 1:
        itens.append((0.1, 28.7, f'{rel} {nome} ({codigo})'))
    return itens


def financeiro(unidades, *, nome='Reserva Marajoara Park', codigo='65', por_pagina=None, total_cortado=False):
    paginas, corpo = [], []
    corpo.append((36.8, None, 'Inadimplência com composição para cobrança (detalhado)'))
    corpo.append((36.8, None, f'Valores atualizados até {REF:%d/%m/%Y}; Cobranças vencidas até {REF:%d/%m/%Y}; '
                               'Tipo da Cobrança: todos; Com sacado; Status Juridico: Todos; Apenas não garantidas'))
    for u in unidades:
        corpo.append((36.8, None, f"{u['rotulo']} - {u['nome']}"))
        corpo.append('COLUNAS')
        soma = [0] * 6
        for l in u['lancamentos']:
            vals = [l['valor'], *l['encargos']]
            vals.append(sum(vals))
            soma = [a + b for a, b in zip(soma, vals)]
            corpo.append([(42.4, f"{l['venc']:%d/%m/%y}"), (78.5, l['comp']), (115.9, l['codigo']), (186.8, l['descricao'])]
                         + [(x, brl(v)) for x, v in zip(X_VALORES, vals)])
        textos = [brl(v) for v in soma]
        if total_cortado:
            textos[-1] = textos[-1][:-1]
        corpo.append([(42.4, 'Total')] + list(zip(X_VALORES, textos)))
    # paginação: quebra após `por_pagina` linhas, repetindo só o cabeçalho de colunas
    blocos = [corpo] if not por_pagina else [corpo[i:i + por_pagina] for i in range(0, len(corpo), por_pagina)]
    for i, bloco in enumerate(blocos):
        if i and bloco[0] != 'COLUNAS' and not (isinstance(bloco[0], tuple) and bloco[0][2].endswith(('PARK', 'DEVEDORA', 'OUTRA'))):
            bloco = ['COLUNAS'] + bloco
        itens, y = [], 794.0
        for linha in bloco:
            if linha == 'COLUNAS':
                itens += [(x, y, t) for x, t in COLUNAS]
            elif isinstance(linha, tuple):
                itens.append((linha[0], y, linha[2]))
            else:
                itens += [(x, y, t) for x, t in linha]
            y -= 12.6
        paginas.append(itens)
    return pdf([p + moldura(n, len(paginas), 'W002D', nome, codigo) for n, p in enumerate(paginas, 1)])


def contatos(registros, *, total=None):
    """registros: (unidade ou '', nome, papel, documento, fones, [e-mails], fração)."""
    itens = [(36.8, 547.0, 'Contatos das unidades'), (36.8, 533.5, 'Status da unidade: Inadimplente;')]
    itens += [(x, 508.0, t) for x, t in ((42.4, 'Unidade'), (127.1, 'Nome/Telefone/Celular'), (324.5, 'Tipo'),
                                         (374.6, 'Endereço'), (610.0, 'CPF/CNPJ'), (657.1, 'E-mail'), (795.5, 'Fração'))]
    y = 494.5
    for rotulo, nome, papel, doc, fones, emails, fracao in registros:
        linha = [(127.1, nome), (324.5, papel), (374.6, 'AVENIDA FICTICIA, 100'), (602.2, doc), (789.6, fracao)]
        if rotulo:
            linha.append((42.4, rotulo))
        if emails:
            linha.append((657.1, emails[0]))
        itens += [(x, y, t) for x, t in linha]
        y -= 7.5
        segunda = [(374.6, 'BAIRRO FICTICIO - SAO PAULO - SP - 01000000')]
        if fones:
            segunda.append((127.1, fones))
        if len(emails) > 1:
            segunda.append((657.1, emails[1]))
        itens += [(x, y, t) for x, t in segunda]
        y -= 13.5
    itens.append((36.8, y, f'Total de Contatos: {len(registros) if total is None else total}'))
    itens += [(391.4, 828.4, 'suporte@example.invalid'), (100.5, 30.4, 'ADMINISTRADORA FICTICIA LTDA'),
              (781.7, 28.0, 'Página 1 de 1'), (0.1, 29.0, 'W045A Reserva Marajoara Park (65)')]
    return pdf([itens])


def ctx():
    p = PERFIS[PERFIL]
    return ContextoLeitura(p['condominio_id'], p['administradora_id'], 'x', 'teste', PERFIL)


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


def test_perfil_prazo_60_da_regua():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['administradora_id'], p['nome_impresso'], p['codigo_relatorio'], p['dias']) == (
        'superlogica_pdf', 'adm_bervel', 'Reserva Marajoara Park', '65', 60)
    assert p['origem_regua']['linha'] == 233


def test_reconhece_relatorios_pelo_rodape_impresso():
    fin = financeiro([unidade('021 1 CASTANHEIRA', [lanc('900001', 90, 'Cota Condominial', 1000)])])
    assert identificar(fin) == ('W002D', 'Reserva Marajoara Park', '65')
    assert reconhecer(fin)[1:] == ('65', 'superlogica_w002d_pdf_v1')
    cad = contatos([('021 1 CASTANHEIRA', 'PESSOA FICTICIA DEVEDORA', 'Proprietário', '11144477735', '', [], '0,003000')])
    assert reconhecer(cad, cadastro=True)[1:] == ('65', 'superlogica_w045a_pdf_v1')
    with pytest.raises(ErroLeitura):
        reconhecer(cad)
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(financeiro([unidade('021 1 CASTANHEIRA', [lanc('900001', 90, 'Cota Condominial', 1000)])], codigo='66'))
    assert erro.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'


def test_cobranca_agrupa_lancamentos_separa_encargos_e_honorarios_do_acordo():
    fin = financeiro([unidade('031 3 PINHEIROS', [
        lanc('900001', 90, 'Cota Condominial', 900, (30, 18, 5, 0)), lanc('900001', 90, 'Fundo de Reserva', 45),
        lanc('900001', 90, 'Juros Moratórios', 20), lanc('900001', 90, 'Multas', 18), lanc('900001', 90, 'Atualização Monetária', 7),
        lanc('900002', 80, 'Acordos Extrajudiciais', 466.87), lanc('900002', 80, 'Honorário Administrativo Acordo Extrajudicial', 53.35),
        lanc('900002', 80, 'Custas Processuais', 16.30)])], total_cortado=True)
    lote = LeitorSuperlogicaW002D('Reserva Marajoara Park', '65').ler(fin, contexto=ctx())
    (u,) = lote.unidades
    assert (u.bloco_original, u.unidade_original) == ('3 PINHEIROS', '031')
    a, b = lote.boletos
    assert ([i.descricao_original for i in a.composicao.itens], str(a.composicao.total_original)) == (
        ['Cota Condominial', 'Fundo de Reserva'], '945.00')
    assert (str(a.juros), str(a.multa), str(a.correcao)) == ('50.00', '36.00', '12.00')
    assert ([i.descricao_original for i in b.composicao.itens], str(b.composicao.total_original)) == (
        ['Acordos Extrajudiciais'], '466.87')
    codigos = {r.codigo for r in lote.ressalvas}
    assert {'SL_PDF_HONORARIOS_E_CUSTAS_DO_ACORDO_FORA_DO_VALOR', 'SL_PDF_ENCARGO_LANCADO_SEPARADO_DO_ORIGINAL',
            'SL_PDF_TOTAL_CORTADO_NA_IMPRESSAO', 'SL_PDF_SEM_FECHAMENTO_GERAL'} <= codigos


def test_unidade_continua_na_pagina_seguinte_com_cabecalho_repetido():
    fin = financeiro([unidade('021 1 CASTANHEIRA', [lanc(f'90000{i}', 70 + i * 30, 'Cota Condominial', 1000) for i in range(4)])],
                     por_pagina=5)
    lote = LeitorSuperlogicaW002D('Reserva Marajoara Park', '65').ler(fin, contexto=ctx())
    assert len(lote.boletos) == 4


def test_total_da_unidade_divergente_bloqueia():
    fin = financeiro([unidade('021 1 CASTANHEIRA', [lanc('900001', 90, 'Cota Condominial', 1000)])])
    adulterado = fin.replace(b'(1.000,00) Tj ET\nBT /F1 7 Tf 1 0 0 1 407.2', b'(1.000,01) Tj ET\nBT /F1 7 Tf 1 0 0 1 407.2', 1)
    assert adulterado != fin
    with pytest.raises(ErroLeitura) as erro:
        LeitorSuperlogicaW002D('Reserva Marajoara Park', '65').ler(adulterado, contexto=ctx())
    assert erro.value.codigo in ('SL_PDF_TOTAL_DO_LANCAMENTO_DIVERGENTE', 'SL_PDF_TOTAL_UNIDADE_DIVERGENTE')


def test_contatos_so_proprietario_unico_e_associado():
    cad = contatos([
        ('021 1 CASTANHEIRA', 'PESSOA FICTICIA DEVEDORA', 'Proprietário', '11144477735', '+55 11 33334444 (+55 11999990001)',
         ['devedor@example.invalid', 'outro@example.invalid'], '0,003000'),
        ('', 'MORADORA FICTICIA', 'Residente', '52998224725', '+55 (+55 11988880002)', ['moradora@example.invalid'], '0,003000'),
        ('064 2 SERINGUEIRA', 'OUTRA PESSOA FICTICIA', 'Proprietário', '', '+55 (+55 )', [], '0,003000')])
    lote = LeitorSuperlogicaW045A('Reserva Marajoara Park', '65').ler(cad, contexto=ctx())
    a, b = lote.pessoas
    assert a.nome == 'PESSOA FICTICIA DEVEDORA' and a.evidencias_documentais[0].documento.valor == '11144477735'
    assert [(t.ddd, t.numero) for t in a.contato.telefones] == [('11', '33334444'), ('11', '999990001')]
    assert a.contato.emails == ('devedor@example.invalid', 'outro@example.invalid')
    assert (a.contato.endereco.logradouro, a.contato.endereco.numero, a.contato.endereco.cep) == ('AVENIDA FICTICIA', '100', '01000000')
    assert b.contato.telefones == () and not b.evidencias_documentais
    assert [r.codigo for r in lote.ressalvas].count('SL_CONTATO_NAO_ASSOCIAVEL') == 1
    with pytest.raises(ErroLeitura) as erro:
        LeitorSuperlogicaW045A('Reserva Marajoara Park', '65').ler(contatos([
            ('021 1 CASTANHEIRA', 'PESSOA FICTICIA DEVEDORA', 'Proprietário', '', '', [], '0,003000')], total=2), contexto=ctx())
    assert erro.value.codigo == 'SL_PDF_TOTAL_DIVERGENTE'


def test_conversao_prazo_60_codigos_rotulo_pelo_vencimento_e_cadastro(tmp_path):
    fin = financeiro([
        unidade('021 1 CASTANHEIRA', [lanc('900001', 61, 'Cota Condominial', 1000, comp='12/2099'),
                                      lanc('900002', 60, 'Cota Condominial', 1000)]),
        unidade('031 3 PINHEIROS', [lanc('900003', 90, 'Acordos Extrajudiciais', 466.87),
                                    lanc('900003', 90, 'Custas Processuais', 16.30)], nome='OUTRA PESSOA FICTICIA')])
    cad = contatos([('021 1 CASTANHEIRA', 'PESSOA FICTICIA DEVEDORA', 'Proprietário', '11144477735',
                     '+55 (+55 11999990001)', ['devedor@example.invalid'], '0,003000')])
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='mj_ficticio',
                 destino=tmp_path, cadastro=cad)
    assert r['perfil'] == PERFIL
    dividas = [l for l in linhas_xlsx(tmp_path) if l['VL_PARCELA']]
    venc = lambda d: REF - timedelta(days=d)
    # 60 dias exatos não passam (> 60); rótulo pelo vencimento, não pela competência impressa.
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], str(l['VL_PARCELA'])) for l in dividas] == [
        (f'BLOCAS-UNI0021-{SUFIXO}', f'COTA {venc(61):%m/%Y} - 1', '1000'),
        (f'BLOPIN-UNI0031-{SUFIXO}', f'COTA {venc(90):%m/%Y} - 1', '466.87')]
    a = dividas[0]
    assert (a['NM_CEDENTE_CEDENTE'], a['PRODUTO_CEDENTE'], a['CPF'], a['DDD1'], a['FONE1'], a['EMAIL1']) == (
        'BERVEL', SUFIXO, '11144477735', '11', '999990001', 'devedor@example.invalid')
