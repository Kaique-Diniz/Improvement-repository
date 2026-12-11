"""Unidades Inadimplentes do Condomínio21 Corporate (Group Software) em PDF.

Leitura geométrica: cabeçalho e paginação por página, lançamentos por componente,
subtotal por sacado (quando a unidade tem mais de um), total por unidade, total geral
e resumo por natureza com contagens. Tudo é conferido; nada é inferido.

Um boleto é o conjunto de componentes do mesmo sacado, mês de referência e vencimento.
O valor do boleto é a soma do campo Valor (original); juros, multa e correção ficam
separados. Mês Ref comprova a competência.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re
import unicodedata

from pypdf import PdfReader

from conversor.adapters.document_probe import SondadorLocal
from conversor.domain.canonical import Boleto, Composicao, ItemComposicao, LoteCanonico, Origem, Pessoa, RessalvaLeitura, Unidade
from conversor.domain.identity import chave_unidade
from .text_support import ErroLeitura, id_estavel, dinheiro_brl

FORMATO = 'condominio21_inadimplentes_pdf_v1'
RODAPE = 'Condomínio21 Corporate'
TITULO = 'UNIDADES INADIMPLENTES'
CABECALHO = ('Unidade', 'Mês Ref', 'Vencimento', 'Valor', 'Juros', 'Multa', 'Correção', 'Proj. Rec.')
# Contexto (administradora, condomínio) -> (administradora impressa, nome impresso).
CONDOMINIOS = {
    ('otac', 'condominio_wish_passeio_castanheiras'): ('OTAC CONDOMÍNIOS', 'CONDOMINIO WISH PASSEIO CASTANHEIRAS'),
}
# Faixas horizontais em pontos (coordenadas já transformadas pela matriz da página).
X_UNIDADE, X_DESCRICAO = (44.0, 47.5), (47.5, 50.5)
X_MES, X_VENC = (235.0, 272.0), (278.0, 300.0)
VALORES = (('valor', 300.0, 385.0), ('juros', 385.0, 430.0), ('multa', 430.0, 468.0),
           ('correcao', 468.0, 515.0), ('projetado', 515.0, 580.0))
APARTAMENTO = re.compile(r'([0-9]{4}) ([A-Z])')
AVULSA = re.compile(r'VS [0-9]{4}|VD [0-9]{3} [A-Z]|ARM [0-9]{3}|ESC [0-9]{3}|V [0-9]{1,3}PCD')
DINHEIRO = re.compile(r'-?[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('C21_' + codigo, pagina=pagina, linha=linha)


def codigo_natureza(texto):
    base = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', '_', base).strip('_') or 'componente'


@dataclass(frozen=True)
class Linha:
    pagina: int
    numero: int
    partes: tuple  # (x, y, texto)

    def em(self, faixa):
        return [t for x, y, t in self.partes if faixa[0] <= x < faixa[1]]


def _pontos(conteudo):
    probe = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_condominio21')
    if probe.tipo != 'pdf_texto' or probe.bloqueios or not probe.completo:
        falha('PDF_NAO_EXTRAIVEL')
    try:
        with BytesIO(conteudo) as stream:
            pdf = PdfReader(stream, strict=True)
            total = len(pdf.pages)
            for pi, page in enumerate(pdf.pages, 1):
                largura, altura = float(page.mediabox.width), float(page.mediabox.height)
                partes = []

                def visitor(text, cm, tm, font, size):
                    valor = text.replace('\r', '').replace('\n', '').strip()
                    if valor:
                        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                        if not (0 <= x < largura and 0 <= y <= altura):
                            falha('GEOMETRIA_INCOMPATIVEL', pi)
                        partes.append((x, y, valor))
                page.extract_text(visitor_text=visitor)
                yield pi, total, partes
    except ErroLeitura:
        raise
    except Exception:
        falha('PDF_INVALIDO')


def identificar(conteudo):
    """(administradora impressa, condomínio impresso) da primeira página; não lê lançamentos."""
    for pi, total, partes in _pontos(conteudo):
        topo = [t for x, y, t in sorted(partes, key=lambda p: -p[1]) if y > 760 and x < 100]
        if TITULO not in topo or not any(t.startswith(RODAPE) for x, y, t in partes if y < 5):
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        indice = topo.index(TITULO)
        if indice == 0 or indice + 1 >= len(topo):
            falha('CABECALHO_INVALIDO', pi)
        return topo[indice - 1], topo[indice + 1]
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def paginas(conteudo, esperado):
    """Valida cabeçalho, paginação e rodapé; devolve emissão, data base e linhas do corpo."""
    emissoes, bases, resultado = set(), set(), []
    for pi, total, partes in _pontos(conteudo):
        topo = [t for x, y, t in sorted(partes, key=lambda p: -p[1]) if y > 760 and x < 100]
        if tuple(t for t in topo if t in (esperado[0], TITULO, esperado[1])) != (esperado[0], TITULO, esperado[1]):
            falha('IDENTIDADE_DIVERGENTE', pi)
        if [t for x, y, t in partes if y > 760 and t.startswith('Pág:')] != [f'Pág: {pi}/{total}']:
            falha('PAGINACAO_INCOMPLETA', pi)
        datas = [t for x, y, t in partes if y > 760 and re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}', t)]
        if len(datas) != 1:
            falha('EMISSAO_INVALIDA', pi)
        base = [m[1] for x, y, t in partes if 700 < y <= 760 for m in [re.search(r'Data Base: ([0-9]{2}/[0-9]{2}/[0-9]{4})', t)] if m]
        if len(base) != 1:
            falha('DATA_BASE_INVALIDA', pi)
        if not any(t.startswith(RODAPE) for x, y, t in partes if y < 5):
            falha('RODAPE_INVALIDO', pi)
        try:
            emissoes.add(datetime.strptime(datas[0], '%d/%m/%Y').date())
            bases.add(datetime.strptime(base[0], '%d/%m/%Y').date())
        except ValueError:
            falha('EMISSAO_INVALIDA', pi)
        itens_cabecalho = [p for p in partes if 684 < p[1] < 692 and p[2] in CABECALHO]
        cabecalho = sorted((x, t) for x, y, t in itens_cabecalho)
        if cabecalho and tuple(t for x, t in cabecalho) != CABECALHO:
            falha('CABECALHO_INVALIDO', pi)
        # Abaixo do bloco de filtros; só os itens do cabeçalho de colunas são descartados.
        corpo = sorted((p for p in partes if 5 < p[1] < 700 and p not in itens_cabecalho), key=lambda p: (-p[1], p[0]))
        grupos = []
        for parte in corpo:
            if grupos and abs(grupos[-1][0] - parte[1]) < 2.0:
                grupos[-1][1].append(parte)
            else:
                grupos.append((parte[1], [parte]))
        linhas = [Linha(pi, n, tuple(sorted(itens))) for n, (_, itens) in enumerate(grupos, 1)]
        resultado.append((bool(cabecalho), linhas))
    if len(emissoes) != 1 or len(bases) != 1:
        falha('EMISSAO_DIVERGENTE')
    return emissoes.pop(), bases.pop(), resultado


def _valores(linha, nomes):
    saida = {}
    for nome, a, b in VALORES:
        if nome not in nomes:
            continue
        achados = [t for t in linha.em((a, b)) if DINHEIRO.fullmatch(t)]
        if len(achados) != 1:
            falha('VALOR_AUSENTE_OU_AMBIGUO', linha.pagina, linha.numero)
        saida[nome] = dinheiro_brl(achados[0])
    return saida


def _unidade(texto, contexto, origem):
    principal, *vinculadas = [p.strip() for p in texto.split(',')]
    m = APARTAMENTO.fullmatch(principal)
    if m:
        bloco, numero = m[2], m[1]
    elif AVULSA.fullmatch(principal):
        bloco, numero = '', principal
    else:
        falha('UNIDADE_NAO_DOCUMENTADA', origem.pagina, origem.linha)
    if any(not (APARTAMENTO.fullmatch(v) or AVULSA.fullmatch(v)) for v in vinculadas):
        falha('VINCULADA_NAO_DOCUMENTADA', origem.pagina, origem.linha)
    chave = chave_unidade(bloco, numero) if bloco else '/' + numero
    u = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                administradora_id=contexto.administradora_id, bloco_original=bloco, unidade_original=numero,
                chave_normalizada=chave, normalizador_versao='condominio21_identidade_textual@1', origem=origem)
    return u, principal, tuple(vinculadas)


class LeitorCondominio21PDF:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        esperado = CONDOMINIOS.get((contexto.administradora_id, contexto.condominio_id))
        if esperado is None:
            falha('CONTEXTO_DIVERGENTE')
        digest = sha256(conteudo).hexdigest()
        emissao, data_base, paginas_lidas = paginas(conteudo, esperado)
        unidades, pessoas, notas = {}, {}, []
        boletos = {}  # chave -> dados acumulados (ordem de inserção preservada)
        sacados_por_unidade = defaultdict(list)
        vinculadas_total = 0
        lancamentos, natureza_valor, natureza_proj = 0, Counter(), Counter()
        geral = Counter()
        atual = None  # dict: unidade, principal, linhas, sacado, linhas_sacado, sacado_fechado
        fase, resumo, contagens = 'lancamentos', {}, {}

        def origem_de(linha):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=linha.pagina,
                          linha=linha.numero, identificador=f'p{linha.pagina}_l{linha.numero}', data_fonte=emissao)

        def soma(linhas):
            total = Counter()
            for item in linhas:
                for k in ('valor', 'juros', 'multa', 'correcao', 'projetado'):
                    total[k] += item[k]
            return total

        def confere(total, valores, linha, codigo):
            if any(total[k] != valores[k] for k in valores):
                falha(codigo, linha.pagina, linha.numero)

        for tem_cabecalho, linhas in paginas_lidas:
            if fase == 'lancamentos' and linhas and not tem_cabecalho:
                falha('CABECALHO_AUSENTE', linhas[0].pagina)
            for linha in linhas:
                textos = [t for x, y, t in linha.partes]
                rotulo = next((t for t in textos if t.startswith('Total')), None)
                if fase == 'resumo':
                    unico = linha.em(X_UNIDADE)
                    dinheiro = [t for t in textos if DINHEIRO.fullmatch(t)]
                    if len(unico) == 1 and len(dinheiro) == 2 and len(textos) == 3:
                        if unico[0] in resumo:
                            falha('RESUMO_REPETIDO', linha.pagina, linha.numero)
                        resumo[unico[0]] = (dinheiro_brl(dinheiro[0]), dinheiro_brl(dinheiro[1]))
                        continue
                    for chave in ('Total de Unidades Inadimplentes', 'Total Unid. Inadimplentes (separando vinculadas)',
                                  'Total de Sacados / Pessoas Inadimplentes'):
                        if chave in textos:
                            numeros = [t for t in textos if re.fullmatch(r'[0-9]+', t)]
                            if len(numeros) != 1:
                                falha('CONTAGEM_INVALIDA', linha.pagina, linha.numero)
                            contagens[chave] = int(numeros[0])
                    continue
                if rotulo == 'Total:':
                    if atual is not None:
                        falha('UNIDADE_SEM_TOTAL', linha.pagina, linha.numero)
                    confere(geral, _valores(linha, ('valor', 'juros', 'multa', 'correcao', 'projetado')),
                            linha, 'TOTAL_GERAL_DIVERGENTE')
                    fase, origem_total = 'resumo', origem_de(linha)
                    continue
                if rotulo is not None:
                    m = re.fullmatch(r"Total '(.+)':", rotulo)
                    if not m or atual is None:
                        falha('TOTAL_INESPERADO', linha.pagina, linha.numero)
                    valores = _valores(linha, ('valor', 'juros', 'multa', 'correcao', 'projetado'))
                    if len(textos) != 6:
                        falha('TOTAL_INESPERADO', linha.pagina, linha.numero)
                    if m[1] == atual['principal']:
                        if len(atual['sacados']) > 1 and not atual['sacado_fechado']:
                            falha('SUBTOTAL_SACADO_AUSENTE', linha.pagina, linha.numero)
                        if not atual['linhas']:
                            falha('UNIDADE_SEM_LANCAMENTOS', linha.pagina, linha.numero)
                        confere(soma(atual['linhas']), valores, linha, 'TOTAL_UNIDADE_DIVERGENTE')
                        notas.append(RessalvaLeitura(codigo='C21_TOTAL_UNIDADE_RECONCILIADO', gravidade='informativo',
                            registro_id=atual['unidade'].id, origens=(origem_de(linha),),
                            valores_originais=(atual['principal'], str(valores['valor']))))
                        atual = None
                    elif atual['sacado'] is not None and m[1] == atual['sacado'] and not atual['sacado_fechado']:
                        if not atual['linhas_sacado']:
                            falha('SACADO_SEM_LANCAMENTOS', linha.pagina, linha.numero)
                        confere(soma(atual['linhas_sacado']), valores, linha, 'SUBTOTAL_SACADO_DIVERGENTE')
                        atual['sacado_fechado'] = True
                    else:
                        falha('TOTAL_INESPERADO', linha.pagina, linha.numero)
                    continue
                cabeca = linha.em(X_UNIDADE)
                descricao = linha.em(X_DESCRICAO)
                if len(textos) == 1 and len(cabeca) == 1:
                    if atual is not None:
                        falha('UNIDADE_SEM_TOTAL', linha.pagina, linha.numero)
                    origem = origem_de(linha)
                    u, principal, vinculadas = _unidade(cabeca[0], contexto, origem)
                    if u.id in unidades:
                        falha('UNIDADE_REPETIDA', linha.pagina, linha.numero)
                    unidades[u.id] = u
                    vinculadas_total += len(vinculadas)
                    atual = {'unidade': u, 'principal': principal, 'linhas': [], 'sacado': None, 'sacados': [],
                             'linhas_sacado': [], 'sacado_fechado': True, 'cabecalho': cabeca[0]}
                    notas.append(RessalvaLeitura(codigo='C21_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                        origens=(origem,), valores_originais=(json.dumps({'cabecalho': cabeca[0], 'principal': principal,
                            'vinculadas': list(vinculadas)}, ensure_ascii=False),)))
                    continue
                if len(textos) == 1 and len(descricao) == 1:
                    if atual is None or not atual['sacado_fechado']:
                        falha('SACADO_FORA_DE_SEQUENCIA', linha.pagina, linha.numero)
                    nome = descricao[0]
                    if nome in atual['sacados']:
                        falha('SACADO_REPETIDO_NA_UNIDADE', linha.pagina, linha.numero)
                    atual.update(sacado=nome, linhas_sacado=[], sacado_fechado=False)
                    atual['sacados'].append(nome)
                    u = atual['unidade']
                    sacados_por_unidade[u.id].append(nome)
                    pessoas.setdefault(u.id, Pessoa(id=id_estavel('sacado_condominio21', u.id, nome), unidade_id=u.id,
                        nome=nome, origem=origem_de(linha), relacao_unidade='sacado_informado_na_inadimplencia'))
                    continue
                mes, venc = linha.em(X_MES), linha.em(X_VENC)
                if len(descricao) != 1 or len(mes) != 1 or len(venc) != 1 or len(textos) != 8:
                    falha('LINHA_NAO_RECONHECIDA', linha.pagina, linha.numero)
                if atual is None or atual['sacado'] is None or atual['sacado_fechado']:
                    falha('LANCAMENTO_FORA_DE_SEQUENCIA', linha.pagina, linha.numero)
                if not re.fullmatch(r'(0[1-9]|1[0-2])/[0-9]{4}', mes[0]):
                    falha('MES_REF_INVALIDO', linha.pagina, linha.numero)
                try:
                    vencimento = datetime.strptime(venc[0], '%d/%m/%Y').date()
                except ValueError:
                    falha('VENCIMENTO_INVALIDO', linha.pagina, linha.numero)
                valores = _valores(linha, ('valor', 'juros', 'multa', 'correcao', 'projetado'))
                origem = origem_de(linha)
                item = dict(valores, natureza=descricao[0], origem=origem)
                atual['linhas'].append(item)
                atual['linhas_sacado'].append(item)
                for k in ('valor', 'juros', 'multa', 'correcao', 'projetado'):
                    geral[k] += valores[k]
                natureza_valor[descricao[0]] += valores['valor']
                natureza_proj[descricao[0]] += valores['projetado']
                lancamentos += 1
                u = atual['unidade']
                chave = (u.id, atual['sacado'], mes[0], vencimento)
                dados = boletos.setdefault(chave, {'unidade': u, 'sacado': atual['sacado'], 'mes_ref': mes[0],
                                                   'vencimento': vencimento, 'itens': [], 'cabecalho': atual['cabecalho']})
                dados['itens'].append(item)
        if fase != 'resumo':
            falha('FECHAMENTO_GERAL_AUSENTE')
        if set(resumo) != set(natureza_valor) or any(
                resumo[n] != (natureza_valor[n], natureza_proj[n]) for n in resumo):
            falha('RESUMO_POR_NATUREZA_DIVERGENTE')
        if contagens.get('Total de Unidades Inadimplentes') != len(unidades):
            falha('CONTAGEM_DE_UNIDADES_DIVERGENTE')
        separadas = contagens.get('Total Unid. Inadimplentes (separando vinculadas)')
        sacados = contagens.get('Total de Sacados / Pessoas Inadimplentes')
        notas.append(RessalvaLeitura(codigo='C21_FECHAMENTO_RECONCILIADO', gravidade='informativo', origens=(origem_total,),
            valores_originais=(json.dumps({'lancamentos': lancamentos, 'unidades': len(unidades),
                'unidades_separando_vinculadas': separadas, 'vinculadas_lidas': vinculadas_total,
                'sacados_informados': sacados, 'sacados_distintos_lidos': len({n for v in sacados_por_unidade.values() for n in v}),
                'valor': str(geral['valor']), 'projetado': str(geral['projetado']),
                'emissao': emissao.isoformat(), 'data_base': data_base.isoformat()}, ensure_ascii=False),)))
        lista = []
        repeticoes = Counter()
        for (uid, sacado, mes_ref, vencimento), dados in boletos.items():
            itens = dados['itens']
            mm, aaaa = mes_ref.split('/')
            chave = (uid, sacado, mes_ref, vencimento.isoformat())
            repeticoes[chave] += 1
            rid = id_estavel('boleto_condominio21', *chave, repeticoes[chave])
            identificador = f'c21_{len(lista) + 1:06d}:{rid.split(":", 1)[1]}'
            origens = tuple(i['origem'] for i in itens)
            ocorrencia_codigo, codigos = Counter(), []
            for i in itens:
                base = codigo_natureza(i['natureza'])
                ocorrencia_codigo[base] += 1
                codigos.append(base if ocorrencia_codigo[base] == 1 else f'{base}_{ocorrencia_codigo[base]}')
            lista.append(Boleto(id=rid, identificador=identificador, condominio_id=contexto.condominio_id, unidade_id=uid,
                vencimento=vencimento, competencia=f'{aaaa}-{mm}', emissao=emissao,
                composicao=Composicao(total_original=sum((i['valor'] for i in itens), Decimal(0)), itens=tuple(
                    ItemComposicao(codigo=c, valor=i['valor'], origem=i['origem'],
                                   descricao_original=i['natureza']) for c, i in zip(codigos, itens))),
                juros=sum((i['juros'] for i in itens), Decimal(0)), multa=sum((i['multa'] for i in itens), Decimal(0)),
                correcao=sum((i['correcao'] for i in itens), Decimal(0)), origens=origens))
            original = {'unidade_cabecalho': dados['cabecalho'], 'sacado': sacado, 'mes_ref': mes_ref,
                        'vencimento': vencimento.isoformat(), 'ordem': len(lista),
                        'componentes': [{'natureza': i['natureza'], 'valor': str(i['valor']), 'juros': str(i['juros']),
                                         'multa': str(i['multa']), 'correcao': str(i['correcao']),
                                         'projetado': str(i['projetado'])} for i in itens]}
            if any(n > 1 for n in ocorrencia_codigo.values()):
                notas.append(RessalvaLeitura(codigo='C21_NATUREZA_REPETIDA_NO_BOLETO', gravidade='informativo', registro_id=rid,
                    origens=origens[:1], valores_originais=tuple(sorted(k for k, n in ocorrencia_codigo.items() if n > 1))))
            notas.append(RessalvaLeitura(codigo='C21_LANCAMENTO_ORIGINAL', gravidade='informativo', registro_id=rid,
                origens=origens[:1], valores_originais=(json.dumps(original, ensure_ascii=False),)))
        for uid, nomes in sacados_por_unidade.items():
            if len(nomes) > 1:
                notas.append(RessalvaLeitura(codigo='C21_SACADOS_DISTINTOS_NA_UNIDADE', gravidade='informativo',
                    registro_id=uid, origens=(pessoas[uid].origem,), valores_originais=tuple(nomes)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas.values()), boletos=tuple(lista),
                            ressalvas=tuple(notas))


def originais(lote):
    resultado = {r.registro_id: json.loads(r.valores_originais[0]) for r in lote.ressalvas
                 if r.codigo == 'C21_LANCAMENTO_ORIGINAL'}
    if set(resultado) != {b.id for b in lote.boletos}:
        falha('PROVENIENCIA_INCOMPLETA')
    return resultado
