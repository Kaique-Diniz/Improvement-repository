"""CIPA Participações e Administração (PDF): "Relatorio de Devedores com Reajuste".

Um relatório por condomínio/segmento ("Condominio: Soho Residence [ 2575 ]"); o código entre
colchetes é a identidade de origem e o nome do arquivo não comprova nada. Páginas numeradas
("Pagina : n", sem total impresso) com título, data/hora, período e cabeçalho de colunas.

Bloco por unidade: "Unidade : APT 1203 - 1A [123456]", "Condomino : NOME", "Telefone : ..."
(pode continuar em linhas sem rótulo) e um recibo por linha: número, vencimento, valor do
recibo, correção, multa %, valor da multa, atraso ("12 D" dias / "3 M" meses), juros ao dia, juros totais, taxa
de cobrança e valor total; depois "Total da Unidade". Valor do recibo é o original; correção,
multa, juros e taxa ficam separados. Cada linha (valor total = recibo + correção + multa +
juros + taxa), cada unidade e o "Total do Condominio" são conferidos.

Os números são alinhados à direita: a coluna é decidida pela borda direita calculada com a
métrica Helvetica dos dígitos/separadores (layout v1) e conferida pela aritmética.
"""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re

from pypdf import PdfReader

from conversor.adapters.document_probe import LimitesSondagem
from conversor.domain.canonical import (Boleto, Composicao, ItemComposicao, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura, Unidade)
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .text_support import ErroLeitura, dinheiro_brl, id_estavel

FORMATO = 'cipa_devedores_reajuste_pdf_v1'
EMPRESA = 'CIPA Participacoes e Administracao S/A'
TITULO = 'Relatorio de Devedores com Reajuste'
COLUNAS = ('Recibo', 'Vencto', 'Vl Recibo', 'Vl Correcao', 'Multa %', 'Vl. Multa', 'Atraso', 'V.Juros', 'T.Juros',
           'Tx Cobranca', 'Valor Total')
CONDOMINIO = re.compile(r'(\S.*?) \[ ([0-9]+) \]')
UNIDADE = re.compile(r'(\S.*?) \[([0-9]+)\]')
DINHEIRO = re.compile(r'-?[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')
# Borda direita (pt) de cada coluna numérica no layout v1; tolerância de 3 pt.
BORDAS = {'recibo': 189.5, 'correcao': 248.6, 'multa_pct': 282.6, 'multa': 331.3, 'juros_dia': 406.6,
          'juros': 450.4, 'taxa': 507.6, 'total': 564.5}
LARGURA = {**dict.fromkeys('0123456789', 0.556), '.': 0.278, ',': 0.278, '-': 0.333, '%': 0.889, ' ': 0.278}
X_ESCRITORIO = 400
MONETARIOS = ('recibo', 'correcao', 'multa', 'juros', 'taxa', 'total')
FECHAMENTO = 'Total do Condominio :'


def falha(codigo, pagina=None):
    raise ErroLeitura('CIPA_' + codigo, pagina=pagina)


def _paginas(conteudo):
    limites = LimitesSondagem()
    if not conteudo.startswith(b'%PDF-') or len(conteudo) > limites.bytes_arquivo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        # O gerador grava "startxref" deslocado; a leitura tolerante só reconstrói a tabela.
        pdf = PdfReader(BytesIO(conteudo), strict=False)
        if pdf.is_encrypted or not pdf.pages:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        if len(pdf.pages) > limites.paginas:
            raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
        paginas, caracteres = [], 0
        for pi, pagina in enumerate(pdf.pages, 1):
            stream = pagina.get_contents()
            if stream is not None and len(stream.get_data()) > limites.bytes_stream_pdf:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            partes = []

            def visitor(texto, cm, tm, font, size):
                t = ' '.join(texto.split())
                if t:
                    x = tm[4]*cm[0]+tm[5]*cm[2]+cm[4]
                    y = tm[4]*cm[1]+tm[5]*cm[3]+cm[5]
                    if x < 0 or y < 0:
                        raise ErroLeitura('CIPA_GEOMETRIA_INCOMPATIVEL', pagina=pi)
                    partes.append((t, round(x, 1), round(y, 1), round(size * cm[0], 1) if size else 0))
            caracteres += len(pagina.extract_text(visitor_text=visitor) or '')
            if caracteres > limites.caracteres:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            paginas.append(partes)
        return paginas
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None


def _linhas(partes, tolerancia=1.5):
    linhas, grupo = [], []
    for p in sorted(partes, key=lambda p: (-p[2], p[1])):
        if grupo and grupo[0][2] - p[2] > tolerancia:
            linhas.append(sorted(grupo, key=lambda q: q[1]))
            grupo = []
        grupo.append(p)
    if grupo:
        linhas.append(sorted(grupo, key=lambda q: q[1]))
    return linhas


def identificar(conteudo):
    """(nome, código) do condomínio no cabeçalho da primeira página; FORMATO_DESCONHECIDO se outro relatório."""
    paginas = _paginas(conteudo)
    primeira = {p[0] for p in paginas[0]}
    if EMPRESA not in primeira or TITULO not in primeira:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    linhas = _linhas(paginas[0])
    achados = [CONDOMINIO.fullmatch(l[1][0]) for l in linhas if len(l) == 2 and l[0][0] == 'Condominio:']
    if len(achados) != 1 or achados[0] is None:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    return ' '.join(achados[0][1].split()), achados[0][2]


def _borda(texto, x, tamanho):
    return x + sum(LARGURA.get(c, 0.556) for c in texto) * tamanho


def _numericos(linha, pagina):
    """{coluna: texto} pelas bordas direitas; atraso ("12 d") pela posição."""
    celulas = {}
    for t, x, _, tamanho in linha:
        if re.fullmatch(r'[0-9]+ [DM]', t) and 340 <= x <= 372:
            nome = 'atraso'
        else:
            borda = _borda(t, x, tamanho or 7.0)
            candidatos = [k for k, b in BORDAS.items() if abs(b - borda) <= 3]
            if len(candidatos) != 1:
                falha('COLUNA_NAO_RECONHECIDA', pagina)
            nome = candidatos[0]
        if nome in celulas:
            falha('CELULAS_SOBREPOSTAS', pagina)
        celulas[nome] = t
    return celulas


def _valores(celulas, pagina, exigidos):
    if set(celulas) - set(BORDAS) - {'atraso'} or any(k not in celulas for k in exigidos):
        falha('VALORES_INCOMPLETOS', pagina)
    if any(not DINHEIRO.fullmatch(v) for k, v in celulas.items() if k in MONETARIOS):
        falha('VALOR_INVALIDO', pagina)
    v = {k: dinheiro_brl(celulas[k]) if k in celulas else Decimal(0) for k in MONETARIOS}
    if v['recibo'] + v['correcao'] + v['multa'] + v['juros'] + v['taxa'] != v['total']:
        falha('TOTAL_DIVERGENTE_DA_SOMA', pagina)
    return v


class LeitorCipaDevedores:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        nome_condominio, codigo = identificar(conteudo)
        if contexto.codigo_condominio and codigo != str(contexto.codigo_condominio):
            falha('IDENTIDADE_DIVERGENTE', 1)
        digest = sha256(conteudo).hexdigest()
        paginas = _paginas(conteudo)
        data_base = None
        unidades, pessoas, boletos, notas, recibos = {}, {}, [], [], set()
        atual, soma_geral, fechamento = None, dict.fromkeys(MONETARIOS, Decimal(0)), None

        def origem(pi, y):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=contexto.leitor_versao or FORMATO + '@1',
                          pagina=pi, identificador=f'p{pi}_y{int(round(y))}', data_fonte=data_base)

        for pi, partes in enumerate(paginas, 1):
            linhas = _linhas(partes)
            textos = [[p[0] for p in l] for l in linhas]
            periodo = [m for t in textos for s in t if (m := re.fullmatch(r'Periodo ate ([0-9]{2}/[0-9]{2}/[0-9]{4})', s))]
            if len(periodo) != 1:
                falha('PERIODO_AUSENTE', pi)
            d = datetime.strptime(periodo[0][1], '%d/%m/%Y').date()
            if data_base not in (None, d):
                falha('PERIODO_DIVERGENTE', pi)
            data_base = d
            try:
                inicio = textos.index(list(COLUNAS)) + 1
            except ValueError:
                falha('COLUNAS_AUSENTES', pi)
            # Moldura antes das colunas: "Pagina : n" (sequencial), empresa, título e data/hora.
            moldura = [s for linha_t in textos[:inicio] for s in linha_t]
            if not any(linha_t[-2:] == ['Pagina :', str(pi)] or linha_t[:2] == ['Pagina :', str(pi)]
                       for linha_t in textos[:inicio]):
                falha('PAGINACAO_INCOMPLETA', pi)
            if EMPRESA not in moldura or TITULO not in moldura or 'Data/Hora :' not in moldura:
                falha('MOLDURA_INCOMPLETA', pi)
            if any(s in (EMPRESA, TITULO) or s.startswith(('Pagina', 'Data/Hora')) for t in textos[inicio:] for s in t):
                falha('MOLDURA_FORA_DE_POSICAO', pi)
            for linha, t in zip(linhas[inicio:], textos[inicio:]):
                y = linha[0][2]
                if fechamento is not None:
                    continue  # bloco de totais finais: conferido abaixo pela linha do condomínio
                if t[0] in ('Filial :', 'Gerente :') or t == ['Totais']:
                    continue
                if t[0] == 'Condominio:':
                    if len(t) != 2 or CONDOMINIO.fullmatch(t[1]) is None or CONDOMINIO.fullmatch(t[1])[2] != codigo:
                        falha('CONDOMINIO_DIVERGENTE', pi)
                    continue
                if t[0] == 'Unidade :':
                    m = UNIDADE.fullmatch(t[1]) if len(t) >= 2 else None
                    if m is None or any(s != 'Escritorio de Cobranca :' for s in t[2:3]):
                        falha('UNIDADE_INVALIDA', pi)
                    rotulo = ' '.join(m[1].split())
                    if atual is not None and atual['estado'] != 'fechada':
                        # Unidade que continua na página seguinte: o cabeçalho da unidade é repetido.
                        if (atual['estado'] in ('telefone', 'recibos') and pi == atual['ultima_pagina'] + 1
                                and (rotulo, m[2]) == atual['rotulo']):
                            atual['estado'], atual['ultima_pagina'] = 'continuacao', pi
                            continue
                        falha('UNIDADE_SEM_TOTAL', pi)
                    o = origem(pi, y)
                    bloco, numero = _bloco_numero(rotulo)
                    chave = chave_unidade(bloco, numero)
                    u = Unidade(id=id_estavel('uni_real', contexto.condominio_id, codigo, chave), condominio_id=contexto.condominio_id,
                                administradora_id=contexto.administradora_id, bloco_original=bloco, unidade_original=numero,
                                chave_normalizada=chave, normalizador_versao='cipa_identidade_textual@1', origem=o)
                    if u.id in unidades:
                        falha('UNIDADE_REPETIDA', pi)
                    unidades[u.id] = u
                    notas.append(RessalvaLeitura(codigo='CIPA_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                        origens=(o,), valores_originais=(json.dumps({'unidade': rotulo, 'codigo_interno': m[2],
                                                                     'escritorio': ' '.join(t[3:])}, ensure_ascii=False),)))
                    atual = {'unidade': u, 'estado': 'cabecalho', 'nome': None, 'telefones': [], 'pagina': pi, 'y': y,
                             'rotulo': (rotulo, m[2]), 'ultima_pagina': pi,
                             'soma': dict.fromkeys(MONETARIOS, Decimal(0)), 'qtd': 0}
                    continue
                if t[0] == 'Condomino :' and atual is not None and atual['estado'] == 'continuacao':
                    if not atual['nome'].startswith(_nome_condomino(linha)):
                        falha('CONTINUACAO_DE_OUTRO_CONDOMINO', pi)
                    continue
                if t[0] == 'Telefone :' and atual is not None and atual['estado'] == 'continuacao':
                    atual['estado'] = 'continuacao_telefone'
                    continue
                if (atual is not None and atual['estado'] in ('continuacao', 'continuacao_telefone')
                        and not re.fullmatch(r'[0-9]{3,12}', t[0]) and linha[0][1] >= 70):
                    continue  # repetição do nome/telefone já lidos na página anterior
                if t[0] == 'Condomino :':
                    if atual is None or atual['estado'] != 'cabecalho' or atual['nome'] is not None:
                        falha('CONDOMINO_FORA_DE_SEQUENCIA', pi)
                    atual['nome'] = _nome_condomino(linha)
                    escritorio = ' '.join(p[0] for p in linha[1:] if p[1] >= X_ESCRITORIO)
                    if escritorio:
                        # Valor de "Escritorio de Cobranca" meia linha abaixo do rótulo: nunca faz parte do nome.
                        notas.append(RessalvaLeitura(codigo='CIPA_ESCRITORIO_DE_COBRANCA', gravidade='informativo',
                            registro_id=atual['unidade'].id, origens=(origem(pi, y),), valores_originais=(escritorio,)))
                    continue
                if t[0] == 'Telefone :':
                    if atual is None or atual['estado'] != 'cabecalho' or atual['nome'] is None:
                        falha('TELEFONE_FORA_DE_SEQUENCIA', pi)
                    atual['estado'] = 'telefone'
                    atual['telefones'] += t[1:]
                    continue
                if t[0] == 'Total da Unidade :':
                    if atual is None or atual['estado'] != 'recibos' or not atual['qtd']:
                        falha('TOTAL_FORA_DE_SEQUENCIA', pi)
                    v = _valores(_numericos(linha[1:], pi), pi, ('recibo', 'total'))
                    if any(v[k] != atual['soma'][k] for k in MONETARIOS):
                        falha('TOTAL_UNIDADE_DIVERGENTE', pi)
                    for k in MONETARIOS:
                        soma_geral[k] += v[k]
                    _fechar_unidade(atual, contexto, pessoas, notas, origem)
                    atual['estado'] = 'fechada'
                    continue
                if t[0] == FECHAMENTO:
                    if atual is not None and atual['estado'] != 'fechada':
                        falha('UNIDADE_SEM_TOTAL', pi)
                    v = _valores(_numericos(linha[1:], pi), pi, ('recibo', 'total'))
                    if any(v[k] != soma_geral[k] for k in MONETARIOS):
                        falha('FECHAMENTO_DIVERGENTE', pi)
                    fechamento = v
                    notas.append(RessalvaLeitura(codigo='CIPA_FECHAMENTO_RECONCILIADO', gravidade='informativo', origens=(origem(pi, y),),
                        valores_originais=(json.dumps({'codigo': codigo, 'condominio': nome_condominio, 'unidades': len(unidades),
                                                       'recibos': len(boletos), 'valor_recibos': str(v['recibo']),
                                                       'total': str(v['total']), 'data_base': data_base.isoformat()}),)))
                    continue
                if t[0].startswith('Total d') and t[0].endswith(':'):
                    continue  # "Total do Gerente": mesma conferência do fechamento do condomínio
                if re.fullmatch(r'[0-9]{3,12}', t[0]) and len(t) > 2 and re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}', t[1]):
                    if atual is None or atual['estado'] not in ('telefone', 'recibos', 'cabecalho', 'continuacao',
                                                                  'continuacao_telefone'):
                        falha('RECIBO_FORA_DE_SEQUENCIA', pi)
                    atual['ultima_pagina'] = pi
                    if atual['estado'] == 'cabecalho' and atual['nome'] is None:
                        falha('RECIBO_SEM_CONDOMINO', pi)
                    atual['estado'] = 'recibos'
                    numero_recibo = t[0]
                    if numero_recibo in recibos:
                        falha('RECIBO_REPETIDO', pi)
                    recibos.add(numero_recibo)
                    celulas = _numericos(linha[2:], pi)
                    v = _valores(celulas, pi, ('recibo', 'total', 'atraso'))
                    for k in MONETARIOS:
                        atual['soma'][k] += v[k]
                    atual['qtd'] += 1
                    vencimento = datetime.strptime(t[1], '%d/%m/%Y').date()
                    o = origem(pi, y)
                    u = atual['unidade']
                    bid = id_estavel('boleto_cipa', contexto.condominio_id, codigo, numero_recibo)
                    boletos.append(Boleto(id=bid, identificador=numero_recibo, condominio_id=contexto.condominio_id, unidade_id=u.id,
                        vencimento=vencimento, emissao=data_base,
                        composicao=Composicao(total_original=v['recibo'], itens=(ItemComposicao(
                            codigo='recibo', valor=v['recibo'], origem=o, descricao_original='Vl Recibo'),)),
                        juros=v['juros'], multa=v['multa'], correcao=v['correcao'], origens=(o,)))
                    notas.append(RessalvaLeitura(codigo='CIPA_RECIBO_ORIGINAL', gravidade='informativo', registro_id=bid,
                        origens=(o,), valores_originais=(json.dumps({'Recibo': numero_recibo, 'Vencto': t[1], **celulas}, ensure_ascii=False),)))
                    atraso, unidade_atraso = celulas['atraso'].split()
                    # "D" = dias (conferido com o período); "M" = meses, só preservado.
                    if unidade_atraso == 'D' and int(atraso) != (data_base - vencimento).days:
                        notas.append(RessalvaLeitura(codigo='CIPA_ATRASO_INFORMADO_DIVERGE_DO_PERIODO', gravidade='informativo',
                            registro_id=bid, origens=(o,), valores_originais=(celulas['atraso'],)))
                    continue
                if (atual is not None and atual['estado'] == 'cabecalho' and atual['nome'] is None and len(linha) == 1
                        and linha[0][1] >= X_ESCRITORIO):
                    # Valor de "Escritorio de Cobranca" impresso meia linha abaixo do rótulo: auditoria.
                    notas.append(RessalvaLeitura(codigo='CIPA_ESCRITORIO_DE_COBRANCA', gravidade='informativo',
                        registro_id=atual['unidade'].id, origens=(origem(pi, y),), valores_originais=(t[0],)))
                    continue
                if atual is not None and atual['estado'] == 'telefone' and linha[0][1] >= 70:
                    atual['telefones'] += t  # continuação do campo Telefone
                    continue
                if atual is not None and atual['estado'] == 'cabecalho' and atual['nome'] is not None and linha[0][1] >= 70:
                    atual['nome'] = f"{atual['nome']} {' '.join(t)}"  # nome quebrado em duas linhas
                    continue
                falha('LINHA_NAO_RECONHECIDA', pi)
        if atual is not None and atual['estado'] != 'fechada':
            falha('UNIDADE_SEM_TOTAL', len(paginas))
        if fechamento is None:
            falha('FECHAMENTO_AUSENTE', len(paginas))
        if not boletos:
            falha('SEM_RECIBOS')
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas.values()), boletos=tuple(boletos),
                            ressalvas=tuple(notas))


def _nome_condomino(linha):
    """Nome à esquerda da coluna do escritório de cobrança (x < 400)."""
    return ' '.join(' '.join(p[0] for p in linha[1:] if p[1] < X_ESCRITORIO).split())


def _bloco_numero(rotulo):
    """Rótulo impresso preservado: "APT 1203 - 1A" -> ("1A", "APT 1203"); "Loja AB" -> ("", "Loja AB")."""
    m = re.fullmatch(r'(.+?) - (\S+)', rotulo)
    return (m[2], m[1]) if m else ('', rotulo)


def _fechar_unidade(atual, contexto, pessoas, notas, origem):
    u = atual['unidade']
    o = origem(atual['pagina'], atual['y'])
    nome = atual['nome'] or ''
    if nome:
        pessoas[u.id] = Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(nome)), unidade_id=u.id, nome=nome,
                               relacao_unidade='titular_informado_na_fonte', origem=o)
    telefones = ' '.join(atual['telefones']).strip()
    if telefones:
        # Telefones do financeiro ficam só na auditoria; contatos vêm do cadastro.
        notas.append(RessalvaLeitura(codigo='CIPA_TELEFONES_DO_FINANCEIRO', gravidade='informativo', registro_id=u.id,
                                     origens=(o,), valores_originais=(telefones,)))


TITULO_CADASTRO = 'Relatorio de Condomino'


def _primeira_pagina(conteudo):
    try:
        pdf = PdfReader(BytesIO(conteudo), strict=False)
        if pdf.is_encrypted or not pdf.pages:
            return ''
        return pdf.pages[0].extract_text() or ''
    except Exception:
        return ''


def papel_cipa(conteudo):
    """'inadimplencia' / 'cadastro' pela primeira página; None se não for relatório CIPA conhecido."""
    if not conteudo.startswith(b'%PDF-'):
        return None
    texto = _primeira_pagina(conteudo)
    if EMPRESA in texto and TITULO in texto:
        return 'inadimplencia'
    linhas = [l.strip() for l in texto.splitlines() if l.strip()]
    if TITULO_CADASTRO in texto and any(re.search(r' - \[[0-9]+\]', l) for l in linhas[:8]) and 'Pagina :' in texto:
        return 'cadastro'
    return None


def pdf_cipa_aceito(conteudo):
    """Sondagem do upload para o gerador CIPA, que grava "startxref" deslocado (xref quebrada).

    Mesmas barreiras do SondadorLocal (proteção, limites, página sem texto), com leitura
    tolerante da tabela xref, e somente para relatório CIPA reconhecido; a leitura completa
    e as conferências do leitor continuam obrigatórias na conversão.
    """
    limites = LimitesSondagem()
    if papel_cipa(conteudo) is None or len(conteudo) > limites.bytes_arquivo:
        return False
    try:
        pdf = PdfReader(BytesIO(conteudo), strict=False)
        if pdf.is_encrypted or not pdf.pages or len(pdf.pages) > limites.paginas:
            return False
        total = 0
        for pagina in pdf.pages:
            stream = pagina.get_contents()
            if stream is not None and len(stream.get_data()) > limites.bytes_stream_pdf:
                return False
            texto = pagina.extract_text() or ''
            total += len(texto)
            if total > limites.caracteres or not texto.strip():
                return False
        return True
    except Exception:
        return False


def reconhecer(conteudo, perfis, *, cadastro=False, escolha=None):
    """(perfil, código do segmento, formato); o segmento precisa estar declarado no perfil."""
    papel = papel_cipa(conteudo)
    if papel == 'cadastro' and not cadastro:
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA')
    if papel == 'inadimplencia' and cadastro:
        raise ErroLeitura('INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    if cadastro:
        from .cipa_cadastro_pdf import reconhecer as reconhecer_cadastro
        return reconhecer_cadastro(conteudo, perfis, escolha=escolha)
    nome, codigo = identificar(conteudo)
    achados = [(p, s) for p in perfis.values() if p.get('familia') == 'cipa_pdf'
               for s in p.get('fontes_compostas', {}).get('segmentos', ())
               if s['codigo_origem'] == codigo and ' '.join(s['nome_documentado'].split()).casefold() == nome.casefold()]
    if len(achados) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = achados[0][0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    return dict(perfil, identificacao_diagnostica='nome_e_codigo_do_condominio_impressos'), codigo, FORMATO


def leitor(cadastro):
    if cadastro:
        from .cipa_cadastro_pdf import LeitorCadastroCipa
        return LeitorCadastroCipa()
    return LeitorCipaDevedores()
