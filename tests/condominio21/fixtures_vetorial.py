"""PDF "Microsoft: Print To PDF" sintético: o texto de uma fixture vira contornos preenchidos, sem fontes.

Cada caractere é um retângulo de 2 x 5 pt com o código do caractere na sequência de comandos do contorno
(segmentos de curva e de reta colineares): mesma aparência, estrutura única. O alfabeto de teste correspondente
substitui o alfabeto real durante o teste. Nenhum glifo real nem conteúdo de documento real.
"""
from io import BytesIO

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from conversor.readers import pdf_vetorial
from conversor.readers.condominio21_pdf import _pontos

LARGURA, ALTURA, PASSO = 2.0, 5.0, 2.6
VERSAO_TESTE = 'teste_sintetico@1'
CARACTERES = [chr(c) for c in range(33, 256) if not 127 <= c <= 160]


def _contorno(c, x, y):
    """[('m', p) | ('l', p) | ('c', p1, p2, p3)]: n // 16 curvas e n % 16 + 1 retas na base, depois os lados."""
    n = ord(c)
    curvas, retas = n // 16, n % 16 + 1
    segs, cx = [('m', (x, y))], x
    for i in range(curvas):
        nx = x + 1.0 * (i + 1) / curvas
        segs.append(('c', (cx + (nx - cx) / 3, y), (cx + 2 * (nx - cx) / 3, y), (nx, y)))
        cx = nx
    inicio = cx if curvas else x
    for i in range(retas):
        segs.append(('l', (inicio + (x + LARGURA - inicio) * (i + 1) / retas, y)))
    segs += [('l', (x + LARGURA, y + ALTURA)), ('l', (x, y + ALTURA))]
    return segs


def _ops(contorno):
    out = []
    for seg in contorno:
        pts = ' '.join(f'{v:.4f}' for p in seg[1:] for v in p)
        out.append(f'{pts} {seg[0]}')
    return '\n'.join(out) + '\nh'


def alfabeto_teste():
    por_estrutura = {}
    for c in CARACTERES:
        contorno = _contorno(c, 0.0, 0.0)
        est = pdf_vetorial.estrutura([contorno])
        grade = pdf_vetorial.grade([contorno], (0.0, 0.0, LARGURA, ALTURA))
        por_estrutura.setdefault(est, []).append((est, LARGURA, ALTURA, 0.0, grade, c))
    return VERSAO_TESTE, por_estrutura


def usar_alfabeto_teste(monkeypatch, alfabeto=None):
    fixo = alfabeto or alfabeto_teste()
    monkeypatch.setattr(pdf_vetorial, 'alfabeto', lambda: fixo)
    return fixo


def vetorizar(pdf_texto):
    """Mesmas páginas, posições e textos de um PDF de texto, desenhados como contornos (sem /Font)."""
    writer = PdfWriter()
    for pi, total, partes in _pontos(pdf_texto):
        page = writer.add_blank_page(width=1200, height=842)
        comandos, linhas = ['0 0 0 rg'], []
        for x, y, texto in partes:
            # Na impressão real, itens da mesma linha compartilham a linha de base; as fixtures de texto têm
            # pequenas diferenças (até ~1,5 pt) que o desenho alinha.
            y = next((b for b in linhas if abs(b - y) < 2.0), y)
            linhas.append(y)
            cx = x
            for c in texto:
                if c != ' ':
                    comandos.append(_ops(_contorno(c, cx, y)))
                cx += PASSO
            comandos.append('f')
        stream = DecodedStreamObject()
        stream.set_data('\n'.join(comandos).encode('ascii'))
        page[NameObject('/Contents')] = writer._add_object(stream)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()
