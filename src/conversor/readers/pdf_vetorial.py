"""Texto desenhado como contornos vetoriais ("Microsoft: Print To PDF" sem fontes nem camada de texto).

Alguns envios chegam reimpressos por "Microsoft: Print To PDF": cada caractere vira um contorno preenchido
(m/l/c/h + f), sem fontes, sem operadores de texto e sem imagens. A geometria da página é preservada 1:1,
então as posições continuam válidas para os leitores posicionais (Condomínio21).

Decodificação determinística por alfabeto rotulado (``glifos_print_to_pdf.json``): cada glifo (contornos que
se sobrepõem na horizontal) é comparado com protótipos de mesma estrutura de comandos, mesmas dimensões e
mesma posição relativa à linha de base, por grade rasterizada a 4 px/pt com tolerância de ±1 px. Só é aceito
quando todos os protótipos compatíveis têm o mesmo rótulo; glifo desconhecido ou ambíguo encerra a leitura
(sem palpite). "I" e "l" têm o mesmo desenho na fonte: o rótulo "Il" vira "l" dentro de palavra após letra
minúscula ou antes de minúscula, e "I" em início de palavra ou entre maiúsculas.

Não é OCR estatístico: o resultado é o mesmo para o mesmo arquivo e a mesma versão do alfabeto, e os
leitores continuam reconciliando totais, contagens e paginação sobre o texto decodificado.
"""
from collections import Counter
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
import re

from pypdf import PdfReader

from .text_support import ErroLeitura

ALFABETO_PATH = Path(__file__).with_name('glifos_print_to_pdf.json')
ESCALA = 4.0                 # pixels por ponto na grade de comparação
TOL_DIMENSAO, TOL_BASE = 0.5, 0.7
# Espaço entre glifos, em fração da altura de maiúscula, pelo glifo à esquerda: "1" tem recuo largo à direita
# (até 0,43 dentro de números); depois de ":" o texto impresso sempre tem espaço ("Pág: 2/2" chega a 0,30); nos
# demais, letras ficam abaixo de 0,25 e espaços acima de 0,39 (medido nos relatórios e cadastros Condomínio21).
ESPACO = {'': 0.36, '1': 0.45, ':': 0.2}
_TOKENS = re.compile(rb'[-+]?(?:\d+\.?\d*|\.\d+)|[A-Za-z*\'"]+|\[|\]|<[^>]*>|\(|\)|/[^\s/\[\]()<>]+')
_NUMERO = re.compile(rb'[-+]?(?:\d+\.?\d*|\.\d+)')


def falha(codigo, pagina=None):
    raise ErroLeitura('VETORIAL_' + codigo, pagina=pagina)


@lru_cache(maxsize=1)
def alfabeto():
    dados = json.loads(ALFABETO_PATH.read_text(encoding='utf-8'))
    protos = []
    for p in dados['prototipos']:
        grade = tuple(tuple(int(c) for c in linha) for linha in p['grade'])
        protos.append((tuple(p['estrutura']), p['largura'], p['altura'], p['base'], grade, p['rotulo']))
    por_estrutura = {}
    for proto in protos:
        por_estrutura.setdefault(proto[0], []).append(proto)
    return dados['versao'], por_estrutura


def _mul(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2],
            a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def _preenchimentos(conteudo_pagina):
    """[(cor, [contorno])] em coordenadas da página; contorno = [('m', p) | ('l', p) | ('c', p1, p2, p3)]."""
    pilha, ctm, args, pend, cur, cor, saida = [], (1, 0, 0, 1, 0, 0), [], [], None, (0.0, 0.0, 0.0), []
    tp = lambda x, y: (x * ctm[0] + y * ctm[2] + ctm[4], x * ctm[1] + y * ctm[3] + ctm[5])
    for t in _TOKENS.findall(conteudo_pagina):
        if _NUMERO.fullmatch(t):
            args.append(float(t))
            continue
        op = t.decode('latin-1')
        try:
            if op == 'cm':
                ctm = _mul(tuple(args[-6:]), ctm)
            elif op == 'q':
                pilha.append((ctm, cor))
            elif op == 'Q':
                ctm, cor = pilha.pop()
            elif op == 'rg':
                cor = tuple(args[-3:])
            elif op == 'g':
                cor = (args[-1],) * 3
            elif op == 'm':
                cur = [('m', tp(*args[-2:]))]
                pend.append(cur)
            elif op == 'l':
                cur.append(('l', tp(*args[-2:])))
            elif op == 'c':
                cur.append(('c', tp(*args[-6:-4]), tp(*args[-4:-2]), tp(*args[-2:])))
            elif op == 'v':
                ultimo = cur[-1][-1]
                cur.append(('c', ultimo, tp(*args[-4:-2]), tp(*args[-2:])))
            elif op == 'y':
                fim = tp(*args[-2:])
                cur.append(('c', tp(*args[-4:-2]), fim, fim))
            elif op == 're':
                x, y, w, h = args[-4:]
                pend.append([('m', tp(x, y)), ('l', tp(x + w, y)), ('l', tp(x + w, y + h)), ('l', tp(x, y + h))])
            elif op in ('f', 'f*', 'F', 'B', 'b', 'B*', 'b*'):
                saida.append((cor, pend))
                pend = []
            elif op in ('n', 'S', 's'):
                pend = []
            elif op in ('BT', 'Tj', 'TJ', 'Do', 'BI'):
                falha('PAGINA_COM_TEXTO_OU_IMAGEM')
        except (IndexError, TypeError):
            falha('CONTEUDO_INVALIDO')
        args = []
    return saida


def _bbox(contorno):
    pts = [p for seg in contorno for p in seg[1:]]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _regua(b):
    w, h = b[2] - b[0], b[3] - b[1]
    return ((h < 1.5 and w > 8.0) or (h < 0.8 and w > 4.0) or (w < 0.8 and h > 12.0)
            or (w < 0.5 and h > 3.0) or (h < 0.4 and w > 3.0))


def _glifos(preenchimentos):
    """Contornos em preto ou cinza-escuro (texto) que se sobrepõem na horizontal, dentro do mesmo
    preenchimento, formam um glifo. Cores e cinzas claros (fundos, sombreados) são ignorados."""
    res = []
    for cor, contornos in preenchimentos:
        if len(set(cor)) != 1 or cor[0] > 0.5:
            continue
        itens = sorted(((_bbox(c), c) for c in contornos if not _regua(_bbox(c))), key=lambda z: z[0][0])
        grupos = []
        for b, c in itens:
            if grupos and b[0] < grupos[-1][0][2] - 1e-6:
                g = grupos[-1]
                g[0] = (min(g[0][0], b[0]), min(g[0][1], b[1]), max(g[0][2], b[2]), max(g[0][3], b[3]))
                g[1].append(c)
            else:
                grupos.append([b, [c]])
        res += [(tuple(b), cs) for b, cs in grupos]
    return res


def _linhas(glifos):
    """Linhas pela sobreposição vertical com o glifo mais alto; linha de base = fundo mais frequente."""
    linhas = []
    for b, cs in sorted(glifos, key=lambda z: -(z[0][3] - z[0][1])):
        melhor, sobreposicao = None, 0.0
        for linha in linhas:
            o = min(b[3], linha['y1']) - max(b[1], linha['y0'])
            if o > sobreposicao:
                melhor, sobreposicao = linha, o
        if melhor is not None and sobreposicao > 0.25:
            melhor['g'].append((b, cs))
            if b[3] - b[1] >= 0.8 * melhor['altura']:
                # Glifos de altura cheia estendem a faixa (linha de base com pequenas oscilações), para que
                # pontuação baixa ("." e ",") encontre a própria linha.
                melhor['y0'], melhor['y1'] = min(melhor['y0'], b[1]), max(melhor['y1'], b[3])
        else:
            linhas.append({'y0': b[1], 'y1': b[3], 'altura': b[3] - b[1], 'g': [(b, cs)]})
    for linha in linhas:
        linha['g'].sort(key=lambda z: z[0][0])
        linha['base'] = Counter(round(b[1], 1) for b, cs in linha['g']).most_common(1)[0][0]
        alturas = sorted(b[3] - b[1] for b, cs in linha['g'] if abs(b[1] - linha['base']) < 0.3)
        linha['cap'] = alturas[int(0.9 * (len(alturas) - 1))] if alturas else linha['y1'] - linha['y0']
    return sorted(linhas, key=lambda linha: -linha['base'])


def _achatar(contorno, n=8):
    pts, cur = [], None
    for seg in contorno:
        if seg[0] in ('m', 'l'):
            cur = seg[1]
            pts.append(cur)
        else:
            p0, p1, p2, p3 = cur, seg[1], seg[2], seg[3]
            for i in range(1, n + 1):
                t = i / n
                u = 1 - t
                pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                            u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
            cur = p3
    return pts


def grade(contornos, b, escala=ESCALA):
    """Grade booleana (de cima para baixo), regra par-ímpar no centro de cada pixel."""
    poligonos = [_achatar(c) for c in contornos]
    w, h = b[2] - b[0], b[3] - b[1]
    largura, altura = max(1, int(w * escala + 0.999)), max(1, int(h * escala + 0.999))
    linhas = []
    for r in range(altura):
        y = b[1] + h - (r + 0.5) / escala
        cortes = []
        for pl in poligonos:
            for (x1, y1), (x2, y2) in zip(pl, pl[1:] + pl[:1]):
                if (y1 <= y < y2) or (y2 <= y < y1):
                    cortes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        cortes.sort()
        linha = [0] * largura
        for a, z in zip(cortes[::2], cortes[1::2]):
            for c in range(largura):
                if a <= b[0] + (c + 0.5) / escala < z:
                    linha[c] ^= 1
        linhas.append(tuple(linha))
    return tuple(linhas)


def distancia(g1, g2):
    """Pixels diferentes, no melhor deslocamento de até 1 px em cada eixo."""
    melhor = None
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            d = 0
            for r in range(-1, max(len(g1), len(g2)) + 2):
                for c in range(-1, max(len(g1[0]), len(g2[0])) + 2):
                    a = g1[r][c] if 0 <= r < len(g1) and 0 <= c < len(g1[0]) else 0
                    rr, cc = r - dr, c - dc
                    v = g2[rr][cc] if 0 <= rr < len(g2) and 0 <= cc < len(g2[0]) else 0
                    d += a != v
            melhor = d if melhor is None else min(melhor, d)
    return melhor


def estrutura(contornos):
    return tuple(sorted(''.join(seg[0] for seg in c) for c in contornos))


def classificar(b, contornos, base):
    """Rótulo único entre os protótipos compatíveis; None se desconhecido ou ambíguo."""
    _, por_estrutura = alfabeto()
    w, h, dy = b[2] - b[0], b[3] - b[1], b[1] - base
    g = None
    rotulos = set()
    for est, pw, ph, pdy, pg, rotulo in por_estrutura.get(estrutura(contornos), ()):
        if abs(pw - w) < TOL_DIMENSAO and abs(ph - h) < TOL_DIMENSAO and abs(pdy - dy) < TOL_BASE:
            g = g or grade(contornos, b)
            area = max(1, sum(map(sum, g)))
            if distancia(pg, g) <= max(3, 0.2 * area):
                rotulos.add(rotulo)
    return rotulos.pop() if len(rotulos) == 1 else None


def _resolver(texto):
    """'Il' -> 'l' após minúscula ou antes de minúscula dentro da palavra; senão 'I'."""
    saida, i = '', 0
    while i < len(texto):
        if texto.startswith('Il', i):
            anterior = saida[-1] if saida else ''
            seguinte = texto[i + 2] if i + 2 < len(texto) else ''
            meio = anterior.isalpha()
            saida += 'l' if meio and (anterior.islower() or seguinte.islower()) else 'I'
            i += 2
        else:
            saida += texto[i]
            i += 1
    return saida


def eh_texto_vetorial(conteudo):
    """PDF sem fontes, sem texto e sem imagens, com contornos preenchidos em todas as páginas."""
    try:
        with BytesIO(conteudo) as stream:
            pdf = PdfReader(stream, strict=False)
            if not pdf.pages:
                return False
            for page in pdf.pages:
                recursos = page.get('/Resources')
                recursos = recursos.get_object() if recursos is not None else {}
                if recursos.get('/Font') or recursos.get('/XObject'):
                    return False
                conteudo_pagina = page.get_contents()
                dados = conteudo_pagina.get_data() if conteudo_pagina is not None else b''
                if re.search(rb'(?<![A-Za-z])(BT|Tj|TJ|Do)(?![A-Za-z])', dados) or not re.search(rb'(?<![A-Za-z])f\*?(?![A-Za-z])', dados):
                    return False
    except Exception:
        return False
    return True


def partes(conteudo, *, separacao=0.72):
    """(página, total, [(x, y, texto)]) como o visitante de texto do pypdf: x à esquerda do primeiro glifo,
    y na linha de base. Espaço entre glifos conforme ESPACO (fração da altura de maiúscula); nova parte acima de
    `separacao` x altura, ou logo após dois-pontos seguidos de espaço (rótulo e valor separados), exceto
    "Pág:", que fica com a paginação como no texto original."""
    if not eh_texto_vetorial(conteudo):
        falha('NAO_E_TEXTO_VETORIAL')
    try:
        with BytesIO(conteudo) as stream:
            pdf = PdfReader(stream, strict=False)
            paginas = [p.get_contents().get_data() for p in pdf.pages]
    except Exception:
        falha('PDF_INVALIDO')
    for pi, dados in enumerate(paginas, 1):
        itens = []
        for linha in _linhas(_glifos(_preenchimentos(dados))):
            atual, anterior = None, None
            for b, cs in linha['g']:
                rotulo = classificar(b, cs, linha['base'])
                if rotulo is None:
                    falha('GLIFO_NAO_RECONHECIDO', pi)
                if anterior is None or b[0] - anterior[2] > separacao * linha['cap'] or (
                    atual[2].endswith(':') and atual[2] != 'Pág:' and b[0] - anterior[2] > 1.0):
                    atual = [b[0], linha['base'], '']
                    itens.append(atual)
                elif b[0] - anterior[2] > ESPACO.get(atual[2][-1:], ESPACO['']) * linha['cap']:
                    atual[2] += ' '
                atual[2] += rotulo
                anterior = b
        yield pi, len(paginas), [(x, y, _resolver(t)) for x, y, t in itens]
