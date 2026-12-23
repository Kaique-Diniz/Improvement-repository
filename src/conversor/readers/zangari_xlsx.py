"""ZANGARI em XLSX: a mesma "Relação Analítica de Pendentes" exportada em planilha (aba única "Page 1").

Mesmo conteúdo do PDF (``zangari_pdf``): por unidade, cabeçalho do devedor (nome, CPF/CNPJ), endereço de
correspondência, recibos com componentes (só valores originais), total do recibo e da unidade, contatos e o
resumo final (quantidade de unidades, total geral e total por tipo de pendência). Cada linha da planilha é
projetada no texto equivalente da linha impressa (células na ordem das colunas; valores numéricos com duas
casas) e passa pelas mesmas regras e conferências do leitor PDF. A planilha não traz o rodapé "Recibo do
Inadimplência Zero": a identidade é o título, o código e o nome impressos (uma única linha "Condomínio:").
Origem: linha da planilha (página 1).
"""
from decimal import Decimal, ROUND_HALF_UP
from io import BytesIO

from openpyxl import load_workbook

from conversor.adapters.document_probe import SondadorLocal
from .text_support import ErroLeitura
from .zangari_pdf import CONDOMINIO, TITULO, LeitorZangariPendentes, falha

FORMATO = 'zangari_pendentes_xlsx_v1'
CABECALHO = ('Recibo', None, 'Vencimento', 'Emissão', 'Conta', 'Histórico', None, 'Valor', 'Total recibo', 'Total')
LIMITE_LINHAS = 200_000


def _dinheiro(valor, linha):
    d = Decimal(str(valor))
    if d != d.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):
        falha('VALOR_COM_MAIS_DE_DUAS_CASAS', 1, linha)
    sinal, d = ('-' if d < 0 else ''), abs(d).quantize(Decimal('0.01'))
    inteiro, centavos = f'{d:.2f}'.split('.')
    return sinal + f'{int(inteiro):,}'.replace(',', '.') + ',' + centavos


def _celula(valor, linha):
    if isinstance(valor, bool):
        falha('CELULA_NAO_RECONHECIDA', 1, linha)
    if isinstance(valor, (int, float, Decimal)):
        return _dinheiro(valor, linha)
    return ' '.join(str(valor).replace('\xa0', ' ').split())


def _carregar(conteudo):
    sonda = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_zangari_xlsx')
    if sonda.tipo != 'xlsx' or sonda.bloqueios or not sonda.completo:
        falha('XLSX_NAO_EXTRAIVEL')
    try:
        livro = load_workbook(BytesIO(conteudo), read_only=True, data_only=True)
    except Exception:
        falha('XLSX_INVALIDO')
    try:
        if len(livro.worksheets) != 1:
            falha('ABAS_INESPERADAS')
        return [tuple(r) for r in livro.worksheets[0].iter_rows(values_only=True)][:LIMITE_LINHAS + 1]
    finally:
        livro.close()


def _projetar(linhas_xlsx):
    """[(1, linha, texto)]: células não vazias na ordem das colunas, separadas por dois espaços."""
    if len(linhas_xlsx) > LIMITE_LINHAS:
        falha('XLSX_GRANDE_DEMAIS')
    saida = []
    for n, linha in enumerate(linhas_xlsx, 1):
        partes = [_celula(v, n) for v in linha if v is not None and str(v).strip() != '']
        if partes:
            saida.append((1, n, '  '.join(partes)))
    return saida


def _identidade(linhas_xlsx, projetadas):
    titulo = next(iter(projetadas), (None, None, ''))[2]
    cabecalho = next((tuple(c if c is None else str(c).strip() for c in l[:10]) for l in linhas_xlsx
                      if l and l[0] == 'Recibo'), None)
    if titulo != TITULO or cabecalho is None or tuple(x or None for x in cabecalho) != CABECALHO:
        falha('FORMATO_DESCONHECIDO')
    identidades = [(m[1], ' '.join(m[2].split())) for _, _, t in projetadas if (m := CONDOMINIO.search(t))]
    if len(identidades) != 1:
        falha('IDENTIDADE_AUSENTE_OU_MULTIPLA')
    return identidades[0]


def eh_relatorio_xlsx(conteudo):
    if not conteudo.startswith(b'PK'):
        return False
    # Só a primeira linha: o reconhecimento passa por toda planilha enviada.
    try:
        livro = load_workbook(BytesIO(conteudo), read_only=True, data_only=True)
    except Exception:
        return False
    try:
        if len(livro.worksheets) != 1:
            return False
        primeira = next(livro.worksheets[0].iter_rows(max_row=1, values_only=True), ())
        textos = [' '.join(str(v).split()) for v in primeira if v is not None and str(v).strip()]
        return textos == [TITULO]
    except Exception:
        return False
    finally:
        livro.close()


def identificar_xlsx(conteudo):
    linhas = _carregar(conteudo)
    return _identidade(linhas, _projetar(linhas))


class LeitorZangariPendentesXLSX(LeitorZangariPendentes):
    formato_id = FORMATO

    def _documento(self, conteudo):
        linhas = _carregar(conteudo)
        projetadas = _projetar(linhas)
        return projetadas, _identidade(linhas, projetadas)[0]
