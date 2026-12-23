"""Cálculo de Débitos Atualizados (Basis Informática, gerador Rave) em PDF: uma unidade por arquivo.

Leitura geométrica e fechada. Cada página repete o título do condomínio, a paginação, a emissão, o
período e o cabeçalho de colunas; a primeira traz o nome completo do condomínio, o bloco (nome próprio,
ex.: "SERRA NEGRA") e a unidade (três dígitos) seguida do nome do responsável. Cada recibo é uma linha:
número "NNNNNN-N-L", vencimento, Principal, Multa, C.M., Juros, Sub-Total, Honorários, Total e Meses.
A última linha "N Tt. Unidade" fecha a contagem e as sete colunas monetárias; nada é inferido.

O relatório não imprime competência nem histórico: o boleto guarda o número do recibo como
identificador e o Principal como valor original; multa, correção (C.M.) e juros ficam separados.
"""
from collections import Counter
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
import re

from conversor.domain.canonical import Boleto, Composicao, ItemComposicao, LoteCanonico, Origem, Pessoa, RessalvaLeitura, Unidade
from conversor.domain.identity import chave_unidade
from .condominio21_pdf import _pontos
from .text_support import ContextoLeitura, ErroLeitura, dinheiro_brl, id_estavel

FORMATO = 'basis_calculo_debitos_pdf_v1'
TITULO = 'Cálculo de Débitos Atualizados'
CABECALHO = ('Recibo', 'Vencimento', 'Principal', 'Multa', 'C.M.', 'Juros', 'Sub-Total', 'Honorários', 'Total', 'Meses')
# (administradora_id, condominio_id) -> (título no topo, nome completo da primeira página)
CONDOMINIOS = {
    ('auto_gestao', 'cond_basis_residencial_buena_vista'): (
        'CONDOMÍNIO CONJ. RESID. BUENA VISTA', 'CONDOMÍNIO CONJ. RESIDENCIAL BUENA VISTA'),
}
TOPO_Y, CABECALHO_Y, RODAPE_Y = 810.0, (774.0, 780.0), 50.0
NOME_Y, BLOCO_Y, UNIDADE_Y = (762.0, 768.0), (751.0, 758.0), (739.0, 745.0)
COLUNAS = (('recibo', 15.0, 60.0), ('vencimento', 60.0, 130.0), ('principal', 130.0, 200.0),
           ('multa', 200.0, 250.0), ('correcao', 250.0, 300.0), ('juros', 300.0, 360.0),
           ('subtotal', 360.0, 430.0), ('honorarios', 430.0, 480.0), ('total', 480.0, 545.0),
           ('meses', 545.0, 590.0))
MONETARIAS = ('principal', 'multa', 'correcao', 'juros', 'subtotal', 'honorarios', 'total')
RECIBO = re.compile(r'[0-9]{5,6}-[0-9]-[A-Z]')
DINHEIRO = re.compile(r'[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')
BLOCO = re.compile(r'[A-ZÀ-Ý]+(?: [A-ZÀ-Ý]+){0,4}')
# Anotações impressas depois do nome (ex.: "*e-mail*", "(CJ)"): separadas do nome e preservadas
# sem interpretação; não alteram elegibilidade.
ANOTACAO = re.compile(r'\*e-mail\*|\([A-Z]{2}\)', re.IGNORECASE)


def separar_anotacoes(texto):
    """(nome, anotações finais) — só remove marcadores colados ao fim do nome."""
    anotacoes = []
    while True:
        m = re.search(r'(?:\s*(?:' + ANOTACAO.pattern + r'))$', texto, re.IGNORECASE)
        if not m:
            return ' '.join(texto.split()), tuple(reversed(anotacoes))
        anotacoes.append(m.group(0).strip())
        texto = texto[:m.start()]


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('BASIS_' + codigo, pagina=pagina, linha=linha)


def _linhas(partes, faixa):
    """Agrupa por altura (tolerância de 2 pt: o vencimento fica ~0,8 pt abaixo do recibo)."""
    grupos = []
    for x, y, t in sorted((p for p in partes if faixa[0] < p[1] < faixa[1]), key=lambda p: (-p[1], p[0])):
        if grupos and abs(grupos[-1][0] - y) < 2.0:
            grupos[-1][1].append((x, y, t))
        else:
            grupos.append((y, [(x, y, t)]))
    return [sorted(itens) for _, itens in grupos]


def _texto(partes, faixa):
    return ' '.join(t for x, y, t in sorted((p for p in partes if faixa[0] < p[1] < faixa[1]), key=lambda p: p[0]))


def _cabecalho_pagina(partes, pi):
    """(título, emissão, início, fim) da página; FORMATO_DESCONHECIDO se não for este relatório."""
    titulo = _texto(partes, (TOPO_Y, 900.0))
    resto = [t for x, y, t in sorted(partes, key=lambda p: (-p[1], p[0])) if 780.0 < y < TOPO_Y]
    texto = ' '.join(resto)
    if TITULO not in texto or tuple(t for x, y, t in sorted(p for p in partes if CABECALHO_Y[0] < p[1] < CABECALHO_Y[1])) != CABECALHO:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    if not any(t.startswith('Pagina:') for t in resto):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    pagina = re.search(r'Pagina: ([0-9]+)', texto)
    periodo = re.search(r'Período de ([0-9]{2}/[0-9]{2}/[0-9]{4}) até ([0-9]{2}/[0-9]{2}/[0-9]{4})', texto)
    datas = [t for x, y, t in partes if 780.0 < y < TOPO_Y and x < 200 and re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}', t)]
    if not pagina or not periodo or len(datas) != 1:
        falha('CABECALHO_INVALIDO', pi)
    if int(pagina[1]) != pi:
        falha('PAGINACAO_INCOMPLETA', pi)
    try:
        emissao, inicio, fim = (datetime.strptime(d, '%d/%m/%Y').date() for d in (datas[0], periodo[1], periodo[2]))
    except ValueError:
        falha('CABECALHO_INVALIDO', pi)
    return titulo, emissao, inicio, fim


def identificar(conteudo):
    """(título, nome completo, bloco, unidade) da primeira página; não lê recibos."""
    for pi, total, partes in _pontos(conteudo):
        titulo, *_ = _cabecalho_pagina(partes, pi)
        nome = _texto(partes, NOME_Y)
        bloco = _texto(partes, BLOCO_Y)
        unidade = [t for x, y, t in sorted(partes) if UNIDADE_Y[0] < y < UNIDADE_Y[1]]
        if not nome or not BLOCO.fullmatch(bloco) or not unidade or not re.fullmatch(r'[0-9]{3}', unidade[0]):
            falha('IDENTIFICACAO_DA_UNIDADE_INVALIDA', pi)
        return titulo, nome, bloco, unidade[0]
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def codigo_unidade(conteudo):
    """Código de origem de um arquivo do envio: "BLOCO/UNIDADE" impressos."""
    _, _, bloco, unidade = identificar(conteudo)
    return f'{bloco}/{unidade}'


class LeitorBasisDebitosPDF:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        esperado = CONDOMINIOS.get((contexto.administradora_id, contexto.condominio_id))
        if esperado is None:
            falha('CONTEXTO_DIVERGENTE')
        digest = sha256(conteudo).hexdigest()
        cabecalhos, registros, fechamento, identificacao = set(), [], None, None
        for pi, total_paginas, partes in _pontos(conteudo):
            titulo, emissao, inicio, fim = _cabecalho_pagina(partes, pi)
            if titulo != esperado[0]:
                falha('IDENTIDADE_DIVERGENTE', pi)
            cabecalhos.add((emissao, inicio, fim))
            rodape = [t for x, y, t in partes if y < RODAPE_Y]
            if not rodape:
                falha('RODAPE_INVALIDO', pi)
            corpo_topo = UNIDADE_Y[0] if pi == 1 else CABECALHO_Y[0]
            if pi == 1:
                nome = _texto(partes, NOME_Y)
                bloco = _texto(partes, BLOCO_Y)
                linha_unidade = [t for x, y, t in sorted(partes) if UNIDADE_Y[0] < y < UNIDADE_Y[1]]
                if nome != esperado[1]:
                    falha('IDENTIDADE_DIVERGENTE', pi)
                if not BLOCO.fullmatch(bloco) or len(linha_unidade) < 2 or not re.fullmatch(r'[0-9]{3}', linha_unidade[0]):
                    falha('IDENTIFICACAO_DA_UNIDADE_INVALIDA', pi)
                identificacao = (bloco, linha_unidade[0], ' '.join(' '.join(linha_unidade[1:]).split()))
            for n, itens in enumerate(_linhas(partes, (RODAPE_Y, corpo_topo)), 1):
                if fechamento is not None:
                    falha('CONTEUDO_APOS_TOTAL', pi, n)
                textos = [t for x, y, t in itens]
                campos = {nome: [t for x, y, t in itens if a <= x < b] for nome, a, b in COLUNAS}
                if 'Tt.' in textos:
                    contagem = [t for x, y, t in itens if x < 50 and re.fullmatch(r'[0-9]+', t)]
                    valores = [t for x, y, t in itens if x >= 130]
                    resto = [t for x, y, t in itens if x < 130 and t not in ('Tt.', 'Unidade') and t not in contagem]
                    if (len(contagem) != 1 or len(valores) != 7 or not all(DINHEIRO.fullmatch(v) for v in valores)
                            or sorted(resto) != ['(', ')']):
                        falha('TOTAL_INVALIDO', pi, n)
                    fechamento = (int(contagem[0]), dict(zip(MONETARIAS, map(dinheiro_brl, valores))), pi, n)
                    continue
                if sum(map(len, campos.values())) != len(itens) or any(len(v) != 1 for v in campos.values()):
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
                valor = {k: v[0] for k, v in campos.items()}
                if (not RECIBO.fullmatch(valor['recibo']) or not re.fullmatch(r'[0-9]{1,4}', valor['meses'])
                        or not all(DINHEIRO.fullmatch(valor[k]) for k in MONETARIAS)):
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
                try:
                    vencimento = datetime.strptime(valor['vencimento'], '%d/%m/%Y').date()
                except ValueError:
                    falha('VENCIMENTO_INVALIDO', pi, n)
                numeros = {k: dinheiro_brl(valor[k]) for k in MONETARIAS}
                if numeros['principal'] + numeros['multa'] + numeros['correcao'] + numeros['juros'] != numeros['subtotal']:
                    falha('SUBTOTAL_DO_RECIBO_DIVERGENTE', pi, n)
                if numeros['subtotal'] + numeros['honorarios'] != numeros['total']:
                    falha('TOTAL_DO_RECIBO_DIVERGENTE', pi, n)
                registros.append({'recibo': valor['recibo'], 'vencimento': vencimento, 'meses': int(valor['meses']),
                                  'pagina': pi, 'linha': n, **numeros})
        if identificacao is None or len(cabecalhos) != 1:
            falha('EMISSAO_DIVERGENTE')
        if fechamento is None:
            falha('TOTAL_AUSENTE')
        contagem, totais, pagina_total, linha_total = fechamento
        if contagem != len(registros):
            falha('CONTAGEM_DE_RECIBOS_DIVERGENTE')
        if any(sum((r[k] for r in registros), Decimal(0)) != totais[k] for k in MONETARIAS):
            falha('TOTAL_DA_UNIDADE_DIVERGENTE')
        repetidos = [k for k, q in Counter(r['recibo'] for r in registros).items() if q > 1]
        if repetidos:
            falha('RECIBO_REPETIDO')
        (emissao, inicio, fim), = cabecalhos
        bloco, numero, nome_impresso = identificacao
        responsavel, anotacoes = separar_anotacoes(nome_impresso)
        if not responsavel:
            falha('RESPONSAVEL_AUSENTE', 1)

        def origem(pagina, linha, identificador):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=pagina, linha=linha,
                          identificador=identificador, data_fonte=emissao)

        origem_unidade = origem(1, None, 'p1_unidade')
        chave = chave_unidade(bloco, numero)
        u = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                    administradora_id=contexto.administradora_id, bloco_original=bloco, unidade_original=numero,
                    chave_normalizada=chave, normalizador_versao='basis_identidade_textual@1', origem=origem_unidade)
        pessoa = Pessoa(id=id_estavel('responsavel_basis', u.id, responsavel), unidade_id=u.id, nome=responsavel,
                        origem=origem_unidade, relacao_unidade='responsavel_informado_no_calculo_de_debitos')
        notas = [RessalvaLeitura(codigo='BASIS_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                                 origens=(origem_unidade,), valores_originais=(json.dumps(
                                     {'bloco': bloco, 'unidade': numero, 'linha_impressa': nome_impresso},
                                     ensure_ascii=False),)),
                 RessalvaLeitura(codigo='BASIS_FECHAMENTO_RECONCILIADO', gravidade='informativo', registro_id=u.id,
                                 origens=(origem(pagina_total, linha_total, f'p{pagina_total}_l{linha_total}'),),
                                 valores_originais=(json.dumps({'recibos': contagem, 'emissao': emissao.isoformat(),
                                     'periodo_inicio': inicio.isoformat(), 'periodo_fim': fim.isoformat(),
                                     **{k: str(v) for k, v in totais.items()}}, ensure_ascii=False),))]
        if anotacoes:
            notas.append(RessalvaLeitura(codigo='BASIS_ANOTACAO_APOS_NOME_NAO_INTERPRETADA', registro_id=u.id,
                                         origens=(origem_unidade,), valores_originais=anotacoes))
        boletos = []
        for r in registros:
            o = origem(r['pagina'], r['linha'], f"p{r['pagina']}_l{r['linha']}")
            rid = id_estavel('boleto_basis', contexto.condominio_id, u.id, r['recibo'])
            boletos.append(Boleto(id=rid, identificador=r['recibo'], condominio_id=contexto.condominio_id, unidade_id=u.id,
                vencimento=r['vencimento'], competencia=None, emissao=emissao,
                composicao=Composicao(total_original=r['principal'], itens=(ItemComposicao(
                    codigo='principal', valor=r['principal'], origem=o, descricao_original='Principal'),)),
                juros=r['juros'], multa=r['multa'], correcao=r['correcao'], origens=(o,)))
            original = {'recibo': r['recibo'], 'vencimento': r['vencimento'].isoformat(), 'meses': r['meses'],
                        **{k: str(r[k]) for k in MONETARIAS}}
            notas.append(RessalvaLeitura(codigo='BASIS_RECIBO_ORIGINAL', gravidade='informativo', registro_id=rid,
                                         origens=(o,), valores_originais=(json.dumps(original, ensure_ascii=False),)))
            if r['honorarios']:
                notas.append(RessalvaLeitura(codigo='BASIS_HONORARIOS_FORA_DO_VALOR_ORIGINAL', gravidade='informativo',
                                             registro_id=rid, origens=(o,), valores_originais=(str(r['honorarios']),)))
        return LoteCanonico(unidades=(u,), pessoas=(pessoa,), boletos=tuple(boletos), ressalvas=tuple(notas))


def _normal(texto):
    return ' '.join(texto.split()).casefold()


def reconhecer_basis(conteudo, perfis, *, cadastro=False, escolha=None):
    """Perfil pelo título e pelo nome completo impressos; o código é "BLOCO/UNIDADE" do arquivo."""
    if cadastro:
        raise ErroLeitura('BASIS_CALCULO_NAO_E_CADASTRO')
    titulo, nome, bloco, unidade = identificar(conteudo)
    candidatos = [p for p in perfis.values() if p.get('familia') == 'basis_debitos'
                  and {_normal(titulo), _normal(nome)} <= {_normal(a) for a in p['aliases']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    LeitorBasisDebitosPDF().ler(conteudo, contexto=ContextoLeitura(perfil['condominio_id'], perfil['administradora_id'],
                                                                  FORMATO, 'identificacao', perfil['id']))
    return (dict(perfil, identificacao_diagnostica='condominio_impresso_no_documento'), f'{bloco}/{unidade}', FORMATO)
