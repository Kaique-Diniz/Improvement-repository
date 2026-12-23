"""BBZ "Relação Analítica de Pendentes Atualizado Monetariamente" desenhada do zero.

Colunas em caracteres de Courier 7 (4,2 pt): o texto ``layout`` do pypdf devolve as mesmas posições.
Nenhum recibo, unidade, nome ou documento real.
"""
from io import BytesIO

from pypdf import PdfReader, PdfWriter
from pypdf.constants import UserAccessPermissions

from conversor.web.demo import pdf

LARGURA = 4.2
CABECALHO = ((2, 'Recibo'), (24, 'Vencimento'), (42, 'Emissão'), (61, 'Conta'), (70, 'Histórico'), (141, 'Moeda'),
             (160, 'Valor'), (182, 'Valor'), (204, 'Multa'), (220, 'Atualização'), (240, 'Juros'), (258, 'Total'))
COLUNAS_VALORES = (160, 182, 204, 220, 240, 258)


def valores(original, multa='0,00', atualizacao='0,00', juros='0,00', total=None):
    return (original, original, multa, atualizacao, juros, total or original)


def recibo(numero, venc, conta, historico, vals, *, marcador=None, emissao='123456'):
    linha = [(2, numero), (24, venc), (42, emissao), (67 - len(conta), conta), (70, historico), (141, 'R$')]
    if marcador:
        linha.insert(1, (16, marcador))
    return linha + list(zip(COLUNAS_VALORES, vals))


def componente(conta, historico, vals):
    return [(67 - len(conta), conta), (70, historico), (141, 'R$')] + list(zip(COLUNAS_VALORES, vals))


def total_recibo(vals):
    return [(71, 'Total do recibo:'), (141, 'R$')] + list(zip(COLUNAS_VALORES, vals))


def total_unidade(vals):
    return [(71, 'Total da Unidade:'), (141, 'R$')] + list(zip(COLUNAS_VALORES, vals))


def unidade(bloco='01', numero='000101', nome='TITULAR INTEGRALMENTE FICTICIO', documento='000.000.001-91'):
    return [(1, f'Bloco: {bloco} Unidade: {numero} {nome} CPF: {documento}')]


def fechamento(quantidade, vals, processos=(('Acordo', '1', '100,00'),)):
    linhas = [[(2, f'Quantidade de Unidades inadimplentes do Condominio: {quantidade}'), (135, 'Total:')]
              + list(zip(COLUNAS_VALORES, vals))]
    if processos:
        linhas.append([(93, 'Tipo do processo'), (126, 'Qtde de unidades'), (162, 'Valor total')])
        linhas += [[(92, tipo), (132, qtde), (160, valor)] for tipo, qtde, valor in processos]
    return linhas


def para_associacao(paginas):
    """Mesmo relatório com os rótulos de associação de loteamento (QUADRA/LOTE)."""
    trocas = (('Bloco: ', 'QUADRA: '), (' Unidade: ', ' LOTE: '), ('Total da Unidade:', 'Total da LOTE:'),
              ('Quantidade de Unidades inadimplentes do Condominio:', 'Quantidade de LOTEs inadimplentes do ASSOCIACAO:'))
    def trocar(texto):
        for a, b in trocas:
            texto = texto.replace(a, b)
        return texto
    return [[[(c, trocar(s)) for c, s in linha] for linha in pagina] for pagina in paginas]


def relatorio(paginas, *, codigo='9999', nome='CONDOMINIO SINTETICO ANALITICO', protecao=None, rotulo_identidade='Condominio'):
    """``paginas``: listas de linhas; cada linha é uma lista de (coluna, texto)."""
    desenhadas = []
    for i, linhas in enumerate(paginas, 1):
        moldura = [[(62, 'Relação Analítica de Pendentes Atualizado Monetariamente até 30/11/2026')],
                   [(101, 'Período de: 01/01/1901 até 30/11/2026 Posição em: 30/11/2026')],
                   list(CABECALHO), [(160, 'original'), (182, 'principal'), (220, 'monetária')],
                   [(2, f'{rotulo_identidade}: {codigo} - {nome}'), (200, 'Gestor Carteira: 0001 - XXXX')]]
        rodape = [[(2, 'Legenda:  (A) - Acordo  (AJ) - Acordo Judicial  (J) - Jurídico')],
                  [(150, f'Emitido em 30/11/2026 16:20:15 - Página {i} de {len(paginas)}')]]
        registros = []
        for n, linha in enumerate(moldura + list(linhas) + rodape):
            registros += [(round(coluna * LARGURA, 2), 800 - n * 12, texto) for coluna, texto in linha]
        desenhadas.append(registros)
    conteudo = pdf(desenhadas)
    if not protecao:
        return conteudo
    writer = PdfWriter()
    for page in PdfReader(BytesIO(conteudo)).pages:
        writer.add_page(page)
    writer.encrypt('' if protecao != 'senha' else 'abertura_apenas_sintetica',
                   permissions_flag=UserAccessPermissions.EXTRACT if protecao == 'permitida' else UserAccessPermissions.PRINT)
    out = BytesIO(); writer.write(out); return out.getvalue()


def relatorio_padrao(**kwargs):
    """Duas unidades; a primeira continua na página 2 com o recibo de acordo partido entre as páginas."""
    v = valores
    pagina1 = [unidade('01', '000101'),
               recibo('12345678', '10/08/2026', '1', 'COND. AGO/26', v('300,00'), marcador='A'),
               componente('10', 'FUNDO RESERVA', v('30,00'))]
    pagina2 = [unidade('01', '000101'),
               recibo('12345678', '10/08/2026', '2001', 'CONSUMO AGUA', v('20,00'), marcador='A'),
               total_recibo(v('350,00')),
               recibo('12345679', '10/09/2026', '1', 'COND. SET/26', v('300,00', '6,00', '1,00', '2,00', '309,00')),
               total_recibo(v('300,00', '6,00', '1,00', '2,00', '309,00')),
               total_unidade(v('650,00', '6,00', '1,00', '2,00', '659,00')),
               unidade('02', '000203', 'OUTRO TITULAR FICTICIO', '000.000.002-72'),
               recibo('22345678', '10/10/2026', '1', 'COND. OUT/26', v('300,00')),
               total_recibo(v('300,00')),
               total_unidade(v('300,00')),
               *fechamento(2, v('950,00', '6,00', '1,00', '2,00', '959,00'), (('Acordo', '1', '350,00'),))]
    return relatorio([pagina1, pagina2], **kwargs)
