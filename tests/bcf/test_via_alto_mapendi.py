"""Via Alto Mapendi 2 (BCF: RelatorioDevedores XLSX + RELATÓRIO DE UNIDADES em PDF Type3).

Somente documentos fictícios: o PDF usa glifos inventados e uma tabela de formas própria do
teste (a tabela real só é exercitada com os arquivos privados, fora do Git).
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import re

import pytest
from openpyxl import Workbook, load_workbook

import conversor.readers.pdf_type3 as pdf_type3
from conversor.adapters.document_probe import SondadorLocal
from conversor.application.bcf_cadastro import associar
from conversor.domain.via_alto_mapendi import complemento_unidade
from conversor.readers.bcf_cadastro_pdf import LeitorCadastroBCF, identificar, pdf_bcf_aceito
from conversor.readers.bcf_identity import IdentidadeBCFNaoComprovada, papel_bcf, reconhecer as reconhecer_bcf
from conversor.readers.bcf_xlsx import CABECALHO, RESUMO_BLOCO, RESUMO_GERAL, RESUMO_UNIDADE, LeitorDevedoresBCF
from conversor.readers.text_support import ContextoLeitura, ErroLeitura
from conversor.web.service import PERFIS, PedidoDiagnostico, analisar, reconhecer

PERFIL = 'via_alto_mapendi_2'
REF = date(2026, 12, 14)
SUFIXO = 'VIA ALTO MAPENDI 2'


def venc(dias):
    return REF - timedelta(days=dias)


# ---------------------------------------------------------------- financeiro (XLSX)

def verba(historico, valor, multa=0, juros=0, correcao=0):
    return dict(historico=historico, valor=Decimal(str(valor)), multa=Decimal(str(multa)), juros=Decimal(str(juros)),
                correcao=Decimal(str(correcao)))


def recibo(numero, dias, verbas, cobranca=None, acordo=None):
    return dict(numero=numero, venc=venc(dias), verbas=verbas, cobranca=cobranca, acordo=acordo)


def unidade_fin(numero, nome, recibos, contatos=None, pagador=None):
    return dict(numero=numero, nome=nome, recibos=recibos, contatos=contatos, pagador=pagador or nome)


def financeiro(blocos, *, quebrar_resumo=False):
    wb = Workbook()
    ws = wb.active
    ws.title = 'RelatorioDevedores (1)'
    linhas = [[], [], []]

    def linha(valores):
        linhas.append(list(valores) + [None] * (20 - len(valores)))

    def f(v):
        return float(v)

    geral = dict(b=0, u=0, q=0, m=Decimal(0), j=Decimal(0), c=Decimal(0), t=Decimal(0), tc=Decimal(0))
    for bloco, unidades in blocos:
        linha([f'BLOCO {bloco}'])
        sb = dict(u=0, q=0, m=Decimal(0), j=Decimal(0), c=Decimal(0), t=Decimal(0), tc=Decimal(0))
        for u in unidades:
            linha([u['numero'], f"PROPRIETÁRIO: {u['nome']}"])
            if u['contatos'] is not None:
                linha([None, u['contatos']])
            linha([f"Pagador: {u['pagador']}"])
            linha(CABECALHO)
            su = dict(q=0, m=Decimal(0), j=Decimal(0), c=Decimal(0), t=Decimal(0), tc=Decimal(0))
            for r in u['recibos']:
                total = sum(v['valor'] for v in r['verbas'])
                corr = sum(v['valor'] + v['multa'] + v['juros'] + v['correcao'] for v in r['verbas'])
                for i, v in enumerate(r['verbas']):
                    vc = v['valor'] + v['multa'] + v['juros'] + v['correcao']
                    comp = [v['historico'], None, f(v['valor']), None, f(v['multa']), f(v['juros']), f(v['correcao']), f(vc)]
                    if i == 0:
                        linha([int(r['numero']), r['cobranca'], None, r['acordo'], None,
                               datetime.combine(r['venc'], datetime.min.time()), None, *comp, f(total), None, f(corr)])
                    else:
                        linha([None] * 7 + comp)
                    su['m'] += v['multa']; su['j'] += v['juros']; su['c'] += v['correcao']
                su['q'] += 1; su['t'] += total; su['tc'] += corr
            rotulos = [None] * 20
            for k, t in RESUMO_UNIDADE.items():
                rotulos[k] = t
            linha(rotulos)
            valores = [None] * 20
            valores[7], valores[12], valores[13], valores[14] = su['q'], f(su['m']), f(su['j']), f(su['c'])
            valores[16], valores[19] = f(su['t'] + (1 if quebrar_resumo else 0)), f(su['tc'])
            linha(valores)
            sb['u'] += 1
            for k in ('q', 'm', 'j', 'c', 't', 'tc'):
                sb[k] += su[k]
        rotulos = [None] * 20
        for k, t in RESUMO_BLOCO.items():
            rotulos[k] = t
        linha(rotulos)
        linha([None] * 6 + [sb['u'], None, sb['q'], None, f(sb['m']), f(sb['j']), f(sb['c']), None, f(sb['t']), None, f(sb['tc'])])
        geral['b'] += 1
        for k in sb:
            geral[k] += sb[k]
    rotulos = [None] * 20
    for k, t in RESUMO_GERAL.items():
        rotulos[k] = t
    linha(rotulos)
    linha([None] * 3 + [geral['b'], None, geral['u'], None, geral['q'], None, None, f(geral['m']), f(geral['j']), f(geral['c']),
                        None, f(geral['t']), None, f(geral['tc'])])
    for valores in linhas:
        ws.append(valores)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


def ctx(codigo='1100'):
    return ContextoLeitura('cond_bcf_via_alto_mapendi_2', 'adm_bcf', 'x', 't', codigo)


# ---------------------------------------------------------------- cadastro (PDF Type3 fictício)

CARACTERES = sorted(set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .,:/-()@#%²_&ÁÃÇÉÍÓÕÚÊÀ"))
LARGURA = 0.5


def _proc(c, negrito):
    # Forma fictícia única por caractere (não é fonte real).
    return f'{LARGURA} 0 d0\n0 0 0.4 0.6 re f\n% {"b" if negrito else "r"}{ord(c)}\n'.encode()


TABELA_TESTE = {sha256(_proc(c, n)).hexdigest(): (c, n) for c in CARACTERES for n in (False, True)}
CODIGOS = {(c, n): i + (len(CARACTERES) if n else 0) for i, c in enumerate(CARACTERES) for n in (False, True)}


@pytest.fixture
def glifos(monkeypatch):
    monkeypatch.setattr(pdf_type3, 'GLIFOS_BCF', TABELA_TESTE)


def _pdf_type3(paginas, *, glifo_estranho=False):
    """paginas: [[(x, y, texto, negrito)]]; texto regular desenhado duas vezes (como o gerador)."""
    objetos = {}
    n_fonte = 3
    procs, nomes = {}, []
    for (c, negrito), codigo in sorted(CODIGOS.items(), key=lambda kv: kv[1]):
        corpo = _proc(c, negrito)
        if glifo_estranho and c == 'Z' and not negrito:
            corpo = b'0.5 0 d0\n0 0 0.1 0.1 re f\n% estranho\n'
        procs[f'g{codigo}'] = corpo
        nomes.append(f'/g{codigo}')
    proximo = 4
    refs_proc = {}
    for nome, corpo in procs.items():
        objetos[proximo] = b'<< /Length %d >>\nstream\n' % len(corpo) + corpo + b'\nendstream'
        refs_proc[nome] = proximo
        proximo += 1
    total = len(CODIGOS)
    objetos[n_fonte] = ('<< /Type /Font /Subtype /Type3 /FontBBox [0 0 1 1] /FontMatrix [1 0 0 1 0 0] /CharProcs << '
                        + ' '.join(f'/{n} {r} 0 R' for n, r in refs_proc.items())
                        + f' >> /Encoding << /Type /Encoding /Differences [0 {" ".join(nomes)}] >> /FirstChar 0'
                        f' /LastChar {total - 1} /Widths [{" ".join([str(LARGURA)] * total)}] /Resources << >> >>').encode()
    kids = []
    for itens in paginas:
        conteudo = []
        for x, y, texto, negrito in itens:
            hexa = ''.join(f'{CODIGOS[(c, negrito)]:02x}' for c in texto)
            copias = [(x, y)] if negrito else [(x, y), (x, y - 0.7)]
            for cx, cy in copias:
                conteudo.append(f'BT /R1 8.2 Tf 1 0 0 1 {cx:.2f} {cy:.2f} Tm <{hexa}> Tj ET')
        corpo = '\n'.join(conteudo).encode()
        objetos[proximo] = b'<< /Length %d >>\nstream\n' % len(corpo) + corpo + b'\nendstream'
        objetos[proximo + 1] = (f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /R1 {n_fonte} 0 R >> >>'
                                f' /Contents {proximo} 0 R >>').encode()
        kids.append(proximo + 1)
        proximo += 2
    objetos[1] = b'<< /Type /Catalog /Pages 2 0 R >>'
    objetos[2] = f'<< /Type /Pages /Kids [{" ".join(f"{k} 0 R" for k in kids)}] /Count {len(kids)} >>'.encode()
    saida = bytearray(b'%PDF-1.4\n')
    posicoes = {}
    for numero in sorted(objetos):
        posicoes[numero] = len(saida)
        saida += b'%d 0 obj\n' % numero + objetos[numero] + b'\nendobj\n'
    xref = len(saida)
    saida += b'xref\n0 %d\n0000000000 65535 f \n' % (max(objetos) + 1)
    for numero in range(1, max(objetos) + 1):
        saida += b'%010d 00000 n \n' % posicoes[numero]
    saida += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (max(objetos) + 1, xref)
    return bytes(saida)


def pessoa(nome, papel='PROPRIETÁRIO / OWNER', tipo='FÍSICA', documento=('CPF', ['111.444.777-35']), telefones=(),
           emails=(), codigo='#12345'):
    return dict(nome=nome if isinstance(nome, list) else [nome], papel=papel, tipo=tipo, documento=documento,
                telefones=list(telefones), emails=list(emails), codigo=codigo)


def cadastro(blocos, *, total=None, por_pagina=4, glifo_estranho=False):
    """blocos: [(bloco, [(unidade, [pessoa...])])]."""
    paginas, itens = [], []
    y = [700.0]

    def celula(x, linhas_, centro, negrito=False):
        for i, t in enumerate(linhas_):
            itens.append((x, centro + 5.25 * (len(linhas_) - 1) - 10.5 * i, t, negrito))

    def linha_tabela(celulas):
        altura = max(len(c[1]) for c in celulas)
        centro = y[0] - 5.25 * (altura - 1)
        for x, linhas_, negrito in celulas:
            celula(x, linhas_, centro, negrito)
        y[0] = centro - 5.25 * (altura - 1) - 31.5

    unidades = sum(len(us) for _, us in blocos)
    itens += [(245.8, 812.0, 'RELATÓRIO DE UNIDADES', True), (223.7, 793.2, 'PROCESSADO EM 01/12/2026 ÀS 10:00', False),
              (220.5, 782.7, 'SISTEMA FICTICIO', False)]
    y[0] = 746.0
    linha_tabela([(25.5, ['1100'], True), (109.0, ['VIA ALTO MAPENDI 2'], True), (281.7, [f'BLOCOS: {len(blocos)}'], True),
                  (380.5, [f'UNIDADES: {total if total is not None else unidades}'], True), (476.9, ['FRAÇÕES: 100,0000%'], True)])
    contador = 0
    for bloco, us in blocos:
        linha_tabela([(25.5, [f'BL.{bloco}'], True), (109.0, [f'BLOCO {bloco}'], True), (380.5, [f'UNIDADES: {len(us)}'], True),
                      (476.9, ['FRAÇÕES: 50,0000%'], True)])
        for numero, pessoas_ in us:
            if contador and contador % por_pagina == 0:
                paginas.append(itens)
                itens = []
                y[0] = 800.0
            contador += 1
            linha_tabela([(25.5, [numero], True), (109.0, [f'BLOCO {bloco}'], True),
                          (476.9, ['FRAÇÃO: 0,5000%', 'METRAGEM: 50,00M²'], True)])
            for p in pessoas_:
                linha_tabela([(109.0, p['nome'], False), (476.9, p['papel'].replace(' / ', ' /\n').split('\n'), False)])
                rotulo, valor = p['documento']
                linha_tabela([(109.0, [f"TIPO PESSOA: {p['tipo']}"], False), (281.7, ['RG:'], False),
                              (380.5, ['NASC.: 01/01/1980'], False), (476.9, [f'{rotulo}: {valor[0]}', *valor[1:]], False),
                              (25.5, [p['codigo']], False)])
                linha_tabela([(109.0, ['ENDEREÇO: RUA FICTICIA, 1'], False), (281.7, ['22000-000'], False),
                              (380.5, ['BAIRRO'], False), (476.9, ['RIO DE JANEIRO/RJ'], False)])
                contatos = []
                if p['telefones']:
                    contatos.append((109.0, p['telefones'], False))
                if p['emails']:
                    contatos.append((281.7, p['emails'], False))
                if contatos:
                    linha_tabela(contatos)
    paginas.append(itens)
    return _pdf_type3(paginas, glifo_estranho=glifo_estranho)


def deslocar(conteudo):
    return re.sub(rb'startxref\s+([0-9]+)', lambda m: b'startxref\n' + str(int(m[1]) * 2).encode(), conteudo)


def cenario():
    fin = financeiro([
        ('1', [unidade_fin(101, 'PESSOA FICTICIA UM', [
                   recibo('9000001', 31, [verba('CONDOMINIO 11/2026', 400), verba('FUNDO DE RESERVA 11/2026', 100)], cobranca='J'),
                   recibo('9000002', 30, [verba('CONDOMINIO 12/2026', 450)]),
                   recibo('9000003', 60, [verba('CONDOMÍNIO', 200, multa=-5, juros=-2.5)], acordo=123456)],
                   contatos='(, UM.FIN@EXAMPLE.INVALID, (21) 3333-4444) '),
               unidade_fin(102, 'PESSOA FICTICIA DOIS', [recibo('9000004', 45, [verba('CONDOMINIO 10/2026', 100)])],
                           contatos='(, DOIS@EXAMPLE.INVALID) ', pagador='OUTRA PESSOA FICTICIA')]),
        ('2', [unidade_fin(1203, 'EMPRESA FICTICIA LTDA', [recibo('9000005', 90, [verba('CONDOMINIO 09/2026', 300)])])])])
    cad = cadastro([
        ('1', [('0101', [pessoa('PESSOA FICTICIA UM', telefones=['TELEFONE CELULAR: (21) 9 9999-0001'],
                                emails=['E-MAIL PESSOAL: UM@EXAMPLE.INVALID']),
                         pessoa('INQUILINO FICTICIO', papel='INQUILINO / TENANT', documento=('CPF', ['529.982.247-25']),
                                emails=['E-MAIL PESSOAL: INQ@EXAMPLE.INVALID'], codigo='#777')]),
               ('0102', [pessoa('NOME DIFERENTE', documento=('CPF', ['']))])]),
        ('2', [('1203', [pessoa(['EMPRESA FICTICIA', 'LTDA'], tipo='JURÍDICA', documento=('CNPJ', ['11.222.333/0001-', '81']),
                                telefones=['TELEFONE COMERCIAL: (21) 2222-', '3333'])])])])
    return fin, cad


def linhas_xlsx(tmp_path):
    ws = load_workbook(tmp_path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx').active
    cab = [c.value for c in ws[1]]
    return [dict(zip(cab, [c.value for c in r])) for r in ws.iter_rows(min_row=2)]


# ---------------------------------------------------------------- testes

def test_perfil_prazo_30_da_regua_e_codificacao():
    p = PERFIS[PERFIL]
    assert (p['familia'], p['dias'], p['codigo_origem_documentado'], p['origem_regua']['linha']) == ('bcf', 30, '1100', 121)
    assert complemento_unidade('1', '101') == 'BL01-UNI0101'
    assert complemento_unidade('4', '1203') == 'BL04-UNI1203'
    for bloco, numero in (('0', 'VIA CONSTRUTORA'), ('5', '101'), ('1', '12345'), ('1', '0')):
        with pytest.raises(ValueError):
            complemento_unidade(bloco, numero)


def test_financeiro_valor_original_verbas_e_resumos():
    fin, _ = cenario()
    lote = LeitorDevedoresBCF().ler(fin, contexto=ctx())
    assert len(lote.unidades) == 3 and len(lote.boletos) == 5
    b = {x.identificador: x for x in lote.boletos}
    assert b['9000001'].composicao.total_original == Decimal('500.00')
    assert [i.descricao_original for i in b['9000001'].composicao.itens] == ['CONDOMINIO 11/2026', 'FUNDO DE RESERVA 11/2026']
    # Acordo com desconto: valor do recibo é o original; encargos negativos ficam separados.
    assert (b['9000003'].composicao.total_original, b['9000003'].multa, b['9000003'].juros) == (
        Decimal('200.00'), Decimal('-5.00'), Decimal('-2.50'))
    codigos = [r.codigo for r in lote.ressalvas]
    for codigo in ('BCF_COBRANCA_INFORMADA_NO_RECIBO', 'BCF_RECIBO_DE_ACORDO_OU_ADVOGADO', 'BCF_RESUMO_GERAL_RECONCILIADO',
                   'BCF_PAGADOR_DIVERGE_DO_PROPRIETARIO', 'BCF_RELATORIO_SEM_DATA_BASE'):
        assert codigo in codigos
    # Contatos do financeiro só com pagador = proprietário.
    contatos = {p.nome: p.contato for p in lote.pessoas}
    assert contatos['PESSOA FICTICIA UM'].emails == ('um.fin@example.invalid',)
    assert contatos['PESSOA FICTICIA DOIS'].emails == ()


def test_resumo_divergente_bloqueia():
    fin = financeiro([('1', [unidade_fin(101, 'PESSOA FICTICIA', [recibo('1', 40, [verba('CONDOMINIO 10/2026', 10)])])])],
                     quebrar_resumo=True)
    with pytest.raises(ErroLeitura) as erro:
        LeitorDevedoresBCF().ler(fin, contexto=ctx())
    assert erro.value.codigo == 'BCF_RESUMO_DIVERGENTE'


def test_cadastro_type3_papeis_quebras_e_auditoria_sem_rg(glifos):
    _, cad = cenario()
    assert identificar(cad) == ('1100', 'VIA ALTO MAPENDI 2')
    lote = LeitorCadastroBCF().ler(cad, contexto=ctx())
    pessoas = {p.nome: p for p in lote.pessoas}
    assert set(pessoas) == {'PESSOA FICTICIA UM', 'INQUILINO FICTICIO', 'NOME DIFERENTE', 'EMPRESA FICTICIA LTDA'}
    um = pessoas['PESSOA FICTICIA UM']
    assert (um.documento.valor, um.relacao_unidade, um.contato.emails) == ('111.444.777-35', 'bcf_proprietario', ('um@example.invalid',))
    assert [(t.ddd, t.numero) for t in um.contato.telefones] == [('21', '999990001')]
    empresa = pessoas['EMPRESA FICTICIA LTDA']
    # CNPJ e telefone quebrados na célula são unidos sem espaço; nome quebrado com espaço.
    assert (empresa.documento.tipo, empresa.documento.valor) == ('cnpj', '11.222.333/0001-81')
    assert [(t.ddd, t.numero) for t in empresa.contato.telefones] == [('21', '22223333')]
    assert pessoas['INQUILINO FICTICIO'].relacao_unidade == 'bcf_inquilino'
    auditoria = ' '.join(v for r in lote.ressalvas for v in r.valores_originais)
    assert 'NASC' not in auditoria and '01/01/1980' not in auditoria and 'RUA FICTICIA' not in auditoria


def test_cadastro_incompleto_ou_glifo_desconhecido_bloqueia(glifos):
    unidade = ('0101', [pessoa('PESSOA FICTICIA UM')])
    with pytest.raises(ErroLeitura) as erro:
        LeitorCadastroBCF().ler(cadastro([('1', [unidade])], total=2), contexto=ctx())
    assert erro.value.codigo == 'BCF_CADASTRO_UNIDADES_INCOMPLETAS'
    with pytest.raises(ErroLeitura) as erro:
        LeitorCadastroBCF().ler(cadastro([('1', [('0101', [pessoa('PESSOA FICTICIA ZETA')])])], glifo_estranho=True),
                                contexto=ctx())
    assert erro.value.codigo == 'PDF_TYPE3_GLIFO_DESCONHECIDO'
    with pytest.raises(ErroLeitura) as erro:
        LeitorCadastroBCF().ler(cadastro([('1', [unidade])]), contexto=ctx('9999'))
    assert erro.value.codigo == 'BCF_CADASTRO_IDENTIDADE_DIVERGENTE'


def test_reconhecimento_hash_confirmacao_e_campo_errado(glifos):
    fin, cad = cenario()
    assert papel_bcf(fin) == 'inadimplencia' and papel_bcf(cad) == 'cadastro'
    # Financeiro sem nome do condomínio: hash desconhecido exige confirmação entre os perfis BCF.
    with pytest.raises(IdentidadeBCFNaoComprovada) as erro:
        reconhecer(fin)
    assert erro.value.candidatos == (PERFIL,)
    assert reconhecer(fin, perfil_informado=PERFIL)[0]['identificacao_diagnostica'] == 'condominio_informado_pelo_usuario'
    with pytest.raises(ErroLeitura) as erro:
        reconhecer(fin, perfil_informado='soho_residence')
    assert erro.value.codigo == 'IDENTIDADE_DOCUMENTAL_CONFLITANTE'
    perfil, codigo, formato = reconhecer(cad, cadastro=True)
    assert (perfil['id'], codigo) == (PERFIL, '1100')
    for conteudo, como_cadastro, esperado in ((cad, False, 'CADASTRO_NO_CAMPO_DE_INADIMPLENCIA'),
                                              (fin, True, 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')):
        with pytest.raises(ErroLeitura) as erro:
            reconhecer(conteudo, cadastro=como_cadastro)
        assert erro.value.codigo == esperado
    perfis = {k: dict(v, codigo_origem_documentado='2222') if k == PERFIL else v for k, v in PERFIS.items()}
    with pytest.raises(ErroLeitura) as erro:
        reconhecer_bcf(cad, perfis, cadastro=True)
    assert erro.value.codigo == 'CONDOMINIO_DESCONHECIDO_OU_AMBIGUO'


def test_associacao_mesmo_nome_mesma_unidade_sem_inquilino(glifos):
    fin, cad = cenario()
    lote, pessoas, resumo, detalhes = associar(LeitorDevedoresBCF().ler(fin, contexto=ctx()),
                                               LeitorCadastroBCF().ler(cad, contexto=ctx()))
    por_nome = {p.nome: p for p in lote.pessoas}
    um = por_nome['PESSOA FICTICIA UM']
    # E-mail do financeiro primeiro; telefones da ficha antes dos do financeiro; inquilino nunca.
    assert um.contato.emails == ('um.fin@example.invalid', 'um@example.invalid')
    assert [(t.ddd, t.numero) for t in um.contato.telefones] == [('21', '999990001'), ('21', '33334444')]
    assert um.documento.valor == '111.444.777-35'
    assert por_nome['PESSOA FICTICIA DOIS'].documento is None
    assert [d['motivo'] for d in detalhes] == ['BCF_CADASTRO_SEM_FICHA_DO_CONDOMINO']
    assert resumo['unidades_associadas'] == 2 and resumo['unidades_com_outros_condominos_nao_transferidos'] == 1


def test_conversao_completa_prazo_30_e_campos(glifos, tmp_path):
    fin, cad = cenario()
    r = analisar(fin, PedidoDiagnostico(data_ref=REF, modo='A', condominio=PERFIL), processamento_id='via_alto_ficticio',
                 destino=tmp_path, cadastro=cad)
    assert r['perfil'] == PERFIL
    dividas = sorted((l for l in linhas_xlsx(tmp_path) if l['VL_PARCELA']), key=lambda l: (l['CEDENTE'], l['NM_DIVIDA_CEDENTE']))
    assert [(l['CEDENTE'], l['NM_DIVIDA_CEDENTE'], str(l['VL_PARCELA'])) for l in dividas] == [
        (f'BL01-UNI0101-{SUFIXO}', f'COTA {venc(60):%m/%Y} - 1', '200'),
        (f'BL01-UNI0101-{SUFIXO}', f'COTA {venc(31):%m/%Y} - 2', '500'),
        (f'BL01-UNI0102-{SUFIXO}', f'COTA {venc(45):%m/%Y} - 1', '100'),
        (f'BL02-UNI1203-{SUFIXO}', f'COTA {venc(90):%m/%Y} - 1', '300')]
    _, um, dois, empresa = dividas
    assert (um['NM_CEDENTE_CEDENTE'], um['PRODUTO_CEDENTE'], um['NM_CONTRATO_CEDENTE']) == (
        'BCF CONSULTORIA IMOBILIARIA', 'COND. DO GRUPAMENTO RESIDENCIAL VIA ALTO MAPENDI 2', f'BL01-UNI0101-{SUFIXO}')
    assert (um['NOME'], um['CPF'], um['DDD1'], um['FONE1'], um['EMAIL1'], um['EMAIL2']) == (
        'PESSOA FICTICIA UM', '11144477735', '21', '999990001', 'um.fin@example.invalid', 'um@example.invalid')
    assert (dois['NOME'], dois['CPF'], dois['EMAIL1']) == ('PESSOA FICTICIA DOIS', None, None)
    assert (empresa['NOME'], empresa['CPF']) == ('EMPRESA FICTICIA LTDA', '11222333000181')


def test_upload_aceita_xref_quebrada_somente_do_cadastro_bcf(glifos):
    _, cad = cenario()
    quebrado = deslocar(cad)
    assert tuple(SondadorLocal().sondar(quebrado, arquivo_id='x').bloqueios) == ('DOCUMENTO_INVALIDO',)
    assert pdf_bcf_aceito(quebrado)
    assert LeitorCadastroBCF().ler(quebrado, contexto=ctx()).pessoas
    from conversor.web.demo import pdf
    assert not pdf_bcf_aceito(deslocar(pdf([[(31, 800, 'RELATORIO QUALQUER')]])))


def test_http_confirmacao_do_condominio_e_cadastro_com_xref_deslocada(glifos, tmp_path):
    from fastapi.testclient import TestClient
    from conversor.web.ephemeral import criar_app_efemero
    from tests.web.test_classic_local import ORIGIN, boot

    fin, cad = cenario()
    with TestClient(criar_app_efemero(area_temporaria=tmp_path), base_url=ORIGIN) as c:
        boot(c)
        r = c.post('/api/identificar', files={'inadimplencia': ('a.xlsx', fin)})
        assert r.status_code == 409 and r.json()['confirmacao_necessaria'] is True
        assert [x['id'] for x in r.json()['candidatos']] == [PERFIL]
        r = c.post('/api/conversoes', data={'data_ref': REF.isoformat(), 'modo': 'A', 'condominio': PERFIL},
                   files={'inadimplencia': ('a.xlsx', fin), 'cadastro': ('c.pdf', deslocar(cad))})
        assert r.status_code == 200, r.text
        ws = load_workbook(BytesIO(c.get('/api/conversoes/' + r.json()['id'] + '/excel').content)).active
        assert sorted({row[6] for row in ws.iter_rows(min_row=2, values_only=True)}) == ['BL01-UNI0101', 'BL01-UNI0102',
                                                                                         'BL02-UNI1203']
    assert not list(tmp_path.iterdir())
