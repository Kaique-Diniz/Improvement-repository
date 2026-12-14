"""Vila Borghese (Concisa / Union Data: Cndr018 débito atualizado + Cndr033 condôminos simples).

Somente documentos fictícios, gerados aqui com a mesma geometria e as mesmas fontes de rótulo e
valor dos relatórios Union Data.
"""
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from conversor.application.uniondata_cadastro import associar
from conversor.domain.vila_borghese import complemento_unidade
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.readers.uniondata_cadastro_pdf import LeitorCadastroUnion
from conversor.readers.uniondata_identity import reconhecer as reconhecer_union
from conversor.readers.uniondata_pdf import RODAPE, LeitorUnionDebitos, papel_union
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer

PERFIL = 'vila_borghese'
REF = date(2026, 12, 14)
SUFIXO = 'CONDOMINIO EDIFICIO VILA BORGHESE'
NOME_IMPRESSO = 'COND.EDIF.VILA BORGHESE'


def venc(dias):
    return REF - timedelta(days=dias)


def brl(v):
    return f'{Decimal(str(v)):,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')


def pdf(paginas):
    """paginas: [[(x, y, texto, fonte)]] com fontes /F1../F4 (BaseFont "CIDFont+Fn", como o gerador)."""
    writer = PdfWriter()
    for itens in paginas:
        page = writer.add_blank_page(width=595, height=842)
        fontes = DictionaryObject({NameObject(f'/F{i}'): DictionaryObject({
            NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'),
            NameObject('/BaseFont'): NameObject(f'/CIDFont+F{i}'), NameObject('/Encoding'): NameObject('/WinAnsiEncoding')})
            for i in range(1, 5)})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): fontes})
        comandos = []
        for x, y, texto, fonte in itens:
            bruto = texto.encode('cp1252').replace(b'\\', b'\\\\').replace(b'(', b'\\(').replace(b')', b'\\)')
            comandos.append(f'BT /{fonte} 8 Tf 1 0 0 1 {x} {y} Tm '.encode() + b'(' + bruto + b') Tj ET')
        stream = DecodedStreamObject()
        stream.set_data(b'\n'.join(comandos))
        page[NameObject('/Contents')] = writer._add_object(stream)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


# ---------------------------------------------------------------- financeiro (Cndr018)

def verba(historico, principal, correcao=0, juros=0, continuacao=None):
    p = Decimal(str(principal))
    multa = (p * Decimal('0.02')).quantize(Decimal('0.01'))
    return dict(historico=historico, valores=(p, multa, Decimal(str(correcao)), Decimal(str(juros))), continuacao=continuacao)


def recibo(numero, dias, verbas):
    return dict(numero=numero, venc=venc(dias), verbas=verbas)


def unidade(bloco, codigo, nome, recibos, juridico=False):
    return dict(bloco=bloco, codigo=codigo, nome=nome, recibos=recibos, juridico=juridico)


def financeiro(unidades, *, linhas_por_pagina=40, codigo='172', nome=NOME_IMPRESSO, totais_errados=False,
               geral_errado=False):
    corpo, geral = [], Decimal(0)
    bloco = None
    for u in unidades:
        if u['bloco'] != bloco:
            bloco = u['bloco']
            corpo.append(('bloco', bloco))
        corpo.append(('linha', [(32.6, f"Condômino: {u['codigo']} - {u['nome']}", 'F1')]
                      + ([(532.0, '* Jurídico', 'F1')] if u['juridico'] else [])))
        corpo += [('linha', [(32.2, 'A/c.:', 'F2')]), ('linha', [(32.6, 'Endereço: RUA FICTICIA, 1 - SAO PAULO - SP - 01000-000', 'F2')]),
                  ('linha', [(32.2, 'Fone: 3333-0000', 'F2')]), ('linha', [(32.6, 'Endereço 2: RUA FICTICIA, 1 Fone:', 'F2')]),
                  ('linha', [(x, t, 'F1') for x, t in ((32.2, 'Recibo'), (92.4, 'Vencto'), (127.4, 'Histórico'), (335.3, 'Principal'),
                                                       (397.2, 'Multa'), (428.9, 'Correção*'), (490.9, 'Juros*'), (550.1, 'Total'))])]
        sub = [Decimal(0)] * 5
        for r in u['recibos']:
            tot = [Decimal(0)] * 5
            for i, v in enumerate(r['verbas']):
                p, m, c, j = v['valores']
                vals = (p, m, c, j, p + m + c + j)
                tot = [a + b for a, b in zip(tot, vals)]
                numeros = ' '.join(brl(x) for x in vals)
                if i == 0:
                    corpo.append(('linha', [(31.9, r['numero'], 'F2'), (82.2, f"{r['venc']:%d/%m/%Y} {numeros}", 'F2'),
                                            (127.2, v['historico'], 'F2')]))
                else:
                    corpo.append(('linha', [(127.2, f"{v['historico']} {numeros}", 'F2')]))
                if v['continuacao']:
                    corpo.append(('linha', [(127.2, v['continuacao'], 'F2')]))
            if totais_errados:
                tot[0] += 1
                tot[4] += 1  # linha coerente, mas diferente da soma das verbas
            corpo.append(('linha', [(242.5, 'Totais do Recibo:', 'F1'), (337.2, ' '.join(brl(x) for x in tot[:4]), 'F1'),
                                    (536.8, brl(tot[4]), 'F1')]))
            sub = [a + b for a, b in zip(sub, tot)]
        corpo.append(('linha', [(242.5, 'Subtotal:', 'F1'), (337.2, ' '.join(brl(x) for x in sub[:4]), 'F1'),
                                (536.8, brl(sub[4]), 'F1')]))
        geral += sub[4]
    corpo.append(('linha', [(242.5, 'Total Geral:', 'F1'), (536.8, brl(geral + (1 if geral_errado else 0)), 'F1')]))
    paginas, atual, bloco_pagina = [], None, None
    for tipo, conteudo in corpo:
        if atual is None or len(atual['linhas']) >= linhas_por_pagina or tipo == 'bloco':
            if tipo == 'bloco':
                bloco_pagina = conteudo
            if atual is None or len(atual['linhas']) >= linhas_por_pagina or atual['linhas']:
                atual = {'bloco': bloco_pagina, 'linhas': []}
                paginas.append(atual)
            if tipo == 'bloco':
                atual['bloco'] = conteudo
                continue
        atual['linhas'].append(conteudo)
    saida = []
    for n, pg in enumerate(paginas, 1):
        itens = [(523.9, 814, f'Página: {n:03d}', 'F1'), (207, 802.9, 'Relatório de Débito Atualizado Monetariamente', 'F1'),
                 (207, 790.4, f'Período de 01/01/1980 a {REF - timedelta(days=3):%d/%m/%Y}', 'F1'),
                 (207, 776.9, f'Cálculo até {REF - timedelta(days=3):%d/%m/%Y}', 'F1'),
                 (437.6, 764.5, f'Emitido em {REF - timedelta(days=3):%d/%m/%Y} às 15:38 hs', 'F1'),
                 (32.6, 747.5, f'Condomínio: {codigo} - {nome}', 'F1'), (31.9, 734.9, f"Bloco: {pg['bloco']}", 'F1'),
                 (21, 30, RODAPE, 'F4'), (539, 30, 'Cndr018', 'F4')]
        y = 721.0
        for linha in pg['linhas']:
            itens += [(x, y, t, f) for x, t, f in linha]
            y -= 11
        saida.append(itens)
    return pdf(saida)


def ctx(codigo='172'):
    return ContextoLeitura('cond_concisa_vila_borghese', 'adm_concisa', 'x', 't', codigo)


# ---------------------------------------------------------------- cadastro (Cndr033)

def ficha(unidade_, texto, *, continuacao=(), telefone='', celular=None, email=None, email_quebrado=None, extra=False):
    return dict(unidade=unidade_, texto=texto, continuacao=list(continuacao), telefone=telefone, celular=celular,
                email=email, email_quebrado=email_quebrado, extra=extra)


def cadastro(fichas, *, por_pagina=6, codigo='0172', nome=NOME_IMPRESSO):
    paginas = []
    for inicio in range(0, len(fichas), por_pagina):
        n = len(paginas) + 1
        itens = [(21, 800, 'Concisa Adm. e Neg. Imobiliarios Ltda', 'F1'), (525, 800, f'Página: {n:04d}', 'F1'),
                 (21, 788, 'Relatório de Condôminos Simples', 'F2'), (28.3, 774.8, 'Condomínio:', 'F2'),
                 (89.4, 774.8, f'{codigo} - {nome}', 'F1'), (21, 30, RODAPE, 'F4'), (539, 30, 'Cndr033', 'F4')]
        y = 764.5
        for f in fichas[inicio:inicio + por_pagina]:
            unidade_ = f['unidade'].split('\n')
            itens += [(21.5, y, 'Cód.', 'F2'), (44.0, y, unidade_[0], 'F3'), (82.0, y, f['texto'], 'F3')]
            if f['extra']:
                itens.append((69.5, y, 'End. Extra do Prop.:', 'F2'))
            for i, resto in enumerate(unidade_[1:] + f['continuacao'], 1):
                y -= 9.1
                if i <= len(unidade_) - 1:
                    itens.append((44.0, y, resto, 'F3'))
                else:
                    itens.append((82.0, y, resto, 'F3'))
            y -= 12
            itens.append((22.2, y, 'Telefone', 'F2'))
            if f['telefone']:
                itens.append((63.2, y, f['telefone'], 'F3'))
            if f['celular']:
                y -= 9
                itens.append((63.2, y, f"Cel.: {f['celular']}", 'F3'))
            if f['email'] is not None:
                y -= 9
                itens.append((63.2, y, f"e-mail: {f['email']}", 'F3'))
                if f['email_quebrado']:
                    y -= 9
                    itens.append((63.2, y, f['email_quebrado'], 'F3'))
            y -= 15
            itens += [(22.2, y, 'Endereço:', 'F2'), (69.2, y, 'RUA FICTICIA, 1 AP. 104', 'F3'),
                      (292.9, y, 'Cidade/Cep/Bairro:', 'F2'), (367.0, y, 'SAO PAULO - SP 01000-000 BAIRRO', 'F3')]
            y -= 12
        paginas.append(itens)
    return pdf(paginas)


def cenario():
    fin = financeiro([
        unidade('1', '0104', 'PESSOA FICTICIA UM', [
            recibo('900001', 31, [verba('CONDOMINIO NOV/2026', 1000, 5, 10), verba('FUNDO DE RESERVA NOV/2026', 100, 0.5, 1),
                                  verba('MODERNIZAÇÃO ELEVADORES', 50, 0, 0.5, continuacao='NOV/2026')]),
            recibo('900002', 30, [verba('CONDOMINIO DEZ/2026', 1000)]),
            recibo('900003', 400, [verba('CONDOMINIO OUT/2025', 900, 40, 120)])], juridico=True),
        unidade('1', '0203', 'PESSOA FICTICIA DOIS', [recibo('900004', 45, [verba('CONDOMINIO OUT/2026', 800, 2, 8)])]),
        unidade('3', '1111', 'EMPRESA FICTICIA LTDA', [recibo('900005', 90, [verba('CONDOMINIO SET/2026', 700, 6, 20)])]),
        unidade('3', '0912', 'NOME DIFERENTE', [recibo('900006', 60, [verba('CONDOMINIO SET/2026', 600)])])],
        linhas_por_pagina=14)
    cad = cadastro([
        ficha('01 / 0104', 'PESSOA FICTÍCIA UM CPF:', continuacao=['111.444.777-35 RG: 12.345.678-9'],
              telefone='3333-4444  99999-0001', celular='11 98888-0002 - RECADO', email='UM@EXAMPLE.INVALID;',
              email_quebrado='um2@example.invalid;invalido', extra=True),
        ficha('01 / 0203', 'PESSOA FICTICIA DOIS CPF: 529.982.247-25', celular='(11) 97777-0003'),
        ficha('03 / 1111', 'EMPRESA FICTICIA LTDA CPF: 11.222.333/0001-81', email='empresa@example.invalid'),
        ficha('03 / 0912', 'OUTRA PESSOA FICTICIA CPF: 390.533.447-05'),
        ficha('03 / GER.', 'GERENTE FICTICIO'),
        ficha('04 /\n209/10', 'VAGA FICTICIA CPF: 111.444.777-35')], por_pagina=4)
    return fin, cad


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


# ---------------------------------------------------------------- testes

def test_perfil_prazo_30_e_codificacao_documental():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['dias'], p['codigo_origem_documentado'], p['origem_regua']['linha']) == ('uniondata', 30, '172', 219)
    assert complemento_unidade('1', '0104') == 'BLA-UNI0104'
    assert complemento_unidade('02', '0406') == 'BLB-UNI0406'
    # Contratos existentes com cinco dígitos (lista fechada dos templates).
    assert [complemento_unidade(b, u) for b, u in (('1', '0203'), ('2', '0407'), ('3', '0910'), ('3', '1111'))] == [
        'BLA-UNI00203', 'BLB-UNI00407', 'BLC-UNI00910', 'BLC-UNI01111']
    assert complemento_unidade('1', '1111') == 'BLA-UNI1111'
    for bloco, numero in (('4', '0101'), ('03', 'GER.'), ('1', '104'), ('1', '0000')):
        with pytest.raises(ValueError):
            complemento_unidade(bloco, numero)


def test_financeiro_principal_original_encargos_separados_e_quebra_de_pagina():
    fin, _ = cenario()
    lote = LeitorUnionDebitos().ler(fin, contexto=ctx())
    assert len(lote.unidades) == 4 and len(lote.boletos) == 6
    b = {x.identificador: x for x in lote.boletos}
    r1 = b['900001']
    assert r1.composicao.total_original == Decimal('1150.00')
    assert [i.descricao_original for i in r1.composicao.itens] == [
        'CONDOMINIO NOV/2026', 'FUNDO DE RESERVA NOV/2026', 'MODERNIZAÇÃO ELEVADORES NOV/2026']
    assert (r1.multa, r1.correcao, r1.juros) == (Decimal('23.00'), Decimal('5.50'), Decimal('11.50'))
    assert {(u.bloco_original, u.unidade_original) for u in lote.unidades} == {('1', '0104'), ('1', '0203'), ('3', '1111'),
                                                                               ('3', '0912')}
    codigos = [r.codigo for r in lote.ressalvas]
    assert codigos.count('UNION_UNIDADE_EM_COBRANCA_JURIDICA') == 1
    assert 'UNION_TOTAL_GERAL_RECONCILIADO' in codigos and codigos.count('UNION_CONTATOS_DO_FINANCEIRO') == 4


@pytest.mark.parametrize('kwargs, codigo', [({'totais_errados': True}, 'UNION_RECIBO_TOTAL_DIVERGENTE'),
                                            ({'geral_errado': True}, 'UNION_TOTAL_GERAL_DIVERGENTE')])
def test_conferencias_bloqueiam(kwargs, codigo):
    fin = financeiro([unidade('1', '0104', 'PESSOA FICTICIA', [recibo('9000001', 40, [verba('CONDOMINIO OUT/2026', 10)])])], **kwargs)
    with pytest.raises(ErroLeitura) as erro:
        LeitorUnionDebitos().ler(fin, contexto=ctx())
    assert erro.value.codigo == codigo


def test_cadastro_quebras_telefones_emails_e_unidades_textuais():
    _, cad = cenario()
    lote = LeitorCadastroUnion().ler(cad, contexto=ctx())
    pessoas = {p.nome: p for p in lote.pessoas}
    um = pessoas['PESSOA FICTÍCIA UM']
    assert um.documento.valor == '111.444.777-35'
    # Espaços duplos entre números colapsam na extração: cada número é reconhecido pelo padrão.
    assert [(t.ddd, t.numero) for t in um.contato.telefones] == [('', '33334444'), ('', '999990001'), ('11', '988880002')]
    assert um.contato.emails == ('um@example.invalid', 'um2@example.invalid')
    assert [(t.ddd, t.numero) for t in pessoas['PESSOA FICTICIA DOIS'].contato.telefones] == [('11', '977770003')]
    assert pessoas['EMPRESA FICTICIA LTDA'].documento.tipo == 'cnpj'
    assert pessoas['GERENTE FICTICIO'].documento is None
    assert {(u.bloco_original, u.unidade_original) for u in lote.unidades} >= {('03', 'GER.'), ('04', '209/10')}
    codigos = [r.codigo for r in lote.ressalvas]
    assert codigos.count('UNION_CADASTRO_EMAIL_INVALIDO') == 1
    auditoria = ' '.join(v for r in lote.ressalvas for v in r.valores_originais)
    assert '12.345.678-9' not in auditoria and 'RUA FICTICIA' not in auditoria


def test_reconhecimento_pelo_codigo_e_nome_impressos():
    fin, cad = cenario()
    assert (papel_union(fin), papel_union(cad)) == ('inadimplencia', 'cadastro')
    perfil, codigo, _ = reconhecer(fin)
    assert (perfil['id'], codigo, perfil['identificacao_diagnostica']) == (PERFIL, '172', 'codigo_e_nome_do_condominio_impressos')
    assert reconhecer(cad, cadastro=True)[0]['id'] == PERFIL
    for conteudo, como_cadastro, esperado in ((cad, False, 'CADASTRO_NO_CAMPO_DE_INADIMPLENCIA'),
                                              (fin, True, 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')):
        with pytest.raises(ErroLeitura) as erro:
            reconhecer(conteudo, cadastro=como_cadastro)
        assert erro.value.codigo == esperado
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(fin, perfil_informado='soho_residence')
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'
    outro = financeiro([unidade('1', '0104', 'X', [recibo('9000001', 40, [verba('C', 1)])])], codigo='173')
    with pytest.raises(ErroLeitura) as erro:
        reconhecer_union(outro, PERFIS)
    assert erro.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'
    with pytest.raises(ErroLeitura) as erro:
        LeitorCadastroUnion().ler(cad, contexto=ctx('999'))
    assert erro.value.codigo == 'UNION_CADASTRO_IDENTIDADE_DIVERGENTE'


def test_associacao_exige_mesmo_nome_na_mesma_unidade():
    fin, cad = cenario()
    lote, _, resumo, detalhes = associar(ler_financeiro(fin), LeitorCadastroUnion().ler(cad, contexto=ctx()))
    por_nome = {p.nome: p for p in lote.pessoas}
    # Nome do financeiro mantido; acentos e caixa não impedem a associação.
    assert por_nome['PESSOA FICTICIA UM'].documento.valor == '111.444.777-35'
    assert por_nome['NOME DIFERENTE'].documento is None
    assert [d['motivo'] for d in detalhes] == ['UNION_CADASTRO_SEM_FICHA_DO_CONDOMINO']
    assert resumo['unidades_associadas'] == 3


def ler_financeiro(conteudo):
    return LeitorUnionDebitos().ler(conteudo, contexto=ctx())


def test_conversao_prazo_30_codigos_e_contatos(tmp_path):
    fin, cad = cenario()
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A'), processamento_id='vila_borghese_ficticio',
                 destino=tmp_path, cadastro=cad)
    assert r['perfil'] == PERFIL
    dividas = sorted((l for l in linhas_xlsx(tmp_path) if l['VL_PARCELA']), key=lambda l: (l['CEDENTE'], l['VENCIMENTO']))
    # 30 dias exatos não passam (> 30); valor = Principal; rótulo pelo mês do vencimento.
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], str(l['VL_PARCELA'])) for l in dividas] == [
        (f'BLA-UNI00203-{SUFIXO}', f'COTA {venc(45):%m/%Y} - 1', '800'),
        (f'BLA-UNI0104-{SUFIXO}', f'COTA {venc(400):%m/%Y} - 1', '900'),
        (f'BLA-UNI0104-{SUFIXO}', f'COTA {venc(31):%m/%Y} - 2', '1150'),
        (f'BLC-UNI01111-{SUFIXO}', f'COTA {venc(90):%m/%Y} - 1', '700'),
        (f'BLC-UNI0912-{SUFIXO}', f'COTA {venc(60):%m/%Y} - 1', '600')]
    um = dividas[1]
    assert (um['NM_CEDENTE_CEDENTE'], um['PRODUTO_CEDENTE'], um['COMPLEMENTO'], um['NM_CONTRATO_CEDENTE']) == (
        'CONCISA', SUFIXO, 'BLA-UNI0104', f'BLA-UNI0104-{SUFIXO}')
    assert (um['NOME'], um['CPF'], um['DDD1'], um['FONE1'], um['FONE2'], um['DDD3'], um['FONE3'], um['EMAIL1'], um['EMAIL2']) == (
        'PESSOA FICTICIA UM', '11144477735', None, '33334444', '999990001', '11', '988880002',
        'um@example.invalid', 'um2@example.invalid')
    assert (dividas[3]['NOME'], dividas[3]['CPF']) == ('EMPRESA FICTICIA LTDA', '11222333000181')
    assert (dividas[4]['NOME'], dividas[4]['CPF']) == ('NOME DIFERENTE', None)


def test_http_identifica_e_converte(tmp_path):
    from fastapi.testclient import TestClient
    from conversor.web.ephemeral import criar_app_efemero
    from tests.web.test_classic_local import ORIGIN, boot

    fin, cad = cenario()
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        assert c.post('/api/identificar', files={'inadimplencia': ('a.pdf', fin)}).json()['perfil'] == PERFIL
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('a.pdf', fin), 'cadastro': ('c.pdf', cad)})
        assert r.status_code == 200, r.text
        ws = load_workbook(BytesIO(c.get('/api/conversoes/' + r.json()['id'] + '/excel').content)).active
        assert sorted({row[6] for row in ws.iter_rows(min_row=2, values_only=True)}) == [
            'BLA-UNI00203', 'BLA-UNI0104', 'BLC-UNI01111', 'BLC-UNI0912']
    assert not list(tmp_path.iterdir())
