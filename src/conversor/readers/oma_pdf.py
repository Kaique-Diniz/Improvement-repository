"""OMA: o mesmo relatório "Inadimplência" do XLSX, impresso em PDF pelo navegador.

Cada página tem a linha do navegador (data/hora e título) no topo e "n / N" no rodapé; a primeira traz
"Inadimplência", "Posição em: dd/mm/aaaa", "Total de unidades inadimplentes: N", "Condomínio:" e "Endereço:";
todas repetem o cabeçalho de colunas (Recibo, Vencimento, Emissão, Conta, Histórico, Valor Original, Valor
Principal, Multa, Atualização Monetária, Juros, Total).

As linhas da planilha são reconstruídas pela geometria e lidas pela mesma máquina de estados do leitor XLSX
(componentes, recibos, unidades e total acumulado conferidos). Uma linha é a do cabeçalho de unidade ("Bloco") ou
a que tem os seis valores (sempre impressos, alinhados à direita, atribuídos pela ordem). Recibo, Histórico e o
rótulo "Total da unidade:" podem ocupar várias linhas de texto (espaçamento fixo) centradas na linha; célula sem
linha, valores fora de linha ou espaçamento ambíguo interrompem a leitura. A marca impressa sob o número do recibo
("J", "A") compõe o recibo ("12345678 J"), como no XLSX.
"""
from datetime import datetime
from hashlib import sha256
import re

from conversor.domain.canonical import Origem, RessalvaLeitura
from .superlogica_pdf import _partes
from .oma_xlsx import LeitorOMAXLSX, falha
from .text_support import ErroLeitura

FORMATO = 'oma_inadimplencia_pdf_v1'
CABECALHO = {'Recibo': 37, 'Vencimento': 75, 'Emissão': 137, 'Conta': 183, 'Histórico': 217, 'Multa': 384,
             'Juros': 502, 'Total': 537}
CABECALHO_ACIMA = {'Valor': (274, 322), 'Atualização': (418,)}
CABECALHO_ABAIXO = {'Original': (266,), 'Principal': (312,), 'Monetária': (421,)}
# Início (x) das colunas de texto alinhadas à esquerda; valores começam em x >= VALORES.
COLUNAS_TEXTO = ((0, 30), (1, 70), (2, 130), (3, 180), (4, 210))
VALORES = 280
ESPACO_LINHA = 13.4
DATA_HORA = re.compile(r'[0-9]{2}/[0-9]{2}/[0-9]{4}, [0-9]{2}:[0-9]{2}')
POSICAO = re.compile(r'Posição em: ([0-9]{2}/[0-9]{2}/[0-9]{4})')
TOTAL_UNIDADES = re.compile(r'Total de unidades inadimplentes: ([0-9]+)')
MOEDA = re.compile(r'(?:R\$ )?-?[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')
ROTULOS_UNIDADE = ('Total da unidade:',)


def _coluna(x):
    col = None
    for c, inicio in COLUNAS_TEXTO:
        if x >= inicio:
            col = c
    return col


def _cabecalho_colunas(partes, pi):
    """y da linha principal do cabeçalho de colunas, conferindo as três linhas."""
    linha = [(t, x, y) for t, x, y in partes if t in CABECALHO]
    ys = {round(y, 1) for _, _, y in linha}
    if len(ys) != 1 or sorted(t for t, _, _ in linha) != sorted(CABECALHO) or any(
            abs(x - CABECALHO[t]) > 3 for t, x, _ in linha):
        falha('PDF_CABECALHO_INVALIDO')
    hy = ys.pop()
    for rotulos, dy in ((CABECALHO_ACIMA, 6.7), (CABECALHO_ABAIXO, -6.7)):
        achados = sorted((t, round(x)) for t, x, y in partes if abs(y - (hy + dy)) < 0.3)
        esperados = sorted((t, x) for t, xs in rotulos.items() for x in xs)
        if len(achados) != len(esperados) or any(a[0] != e[0] or abs(a[1] - e[1]) > 3 for a, e in zip(achados, esperados)):
            falha('PDF_CABECALHO_INVALIDO')
    return hy


def _moldura(partes, pi, paginas):
    """Remove a linha do navegador (topo) e "n / N" (rodapé), conferindo a numeração."""
    topo = max(y for _, _, y in partes)
    linha_topo = [t for t, _, y in partes if abs(y - topo) < 0.3]
    if not any(DATA_HORA.fullmatch(t) for t in linha_topo):
        falha('PDF_MOLDURA_INVALIDA')
    base = min(y for _, _, y in partes)
    rodape = [(t, x) for t, x, y in partes if abs(y - base) < 0.3]
    numeracao = ' '.join(t for t, x in sorted(rodape, key=lambda p: p[1]) if re.fullmatch(r'[0-9]+|/', t))
    if not numeracao.endswith(f'{pi} / {paginas}'):
        falha('PDF_PAGINACAO_INVALIDA')
    return [(t, x, y) for t, x, y in partes if abs(y - topo) >= 0.3 and abs(y - base) >= 0.3]


def _primeira_pagina(partes, hy):
    acima = [(t, x, y) for t, x, y in partes if y > hy + 8]
    textos = [t for t, _, _ in acima]
    posicoes = [m for t in textos if (m := POSICAO.fullmatch(t))]
    totais = [m for t in textos if (m := TOTAL_UNIDADES.fullmatch(t))]
    def linha_rotulo(rotulo):
        ys = [y for t, _, y in acima if t == rotulo]
        if len(ys) != 1:
            falha('PDF_IDENTIDADE_AUSENTE')
        return ' '.join(t for t, _, y in sorted(acima, key=lambda p: p[1]) if abs(y - ys[0]) < 0.3 and t != rotulo)
    if textos.count('Inadimplência') != 1 or len(posicoes) != 1 or len(totais) != 1:
        falha('PDF_IDENTIDADE_AUSENTE')
    nome, endereco = linha_rotulo('Condomínio:'), linha_rotulo('Endereço:')
    linhas_rotulo = [y for t, _, y in acima if t in ('Condomínio:', 'Endereço:')]
    if not nome or any(not (t == 'Inadimplência' or POSICAO.fullmatch(t) or TOTAL_UNIDADES.fullmatch(t)
                            or any(abs(y - yr) < 0.3 for yr in linhas_rotulo)) for t, _, y in acima):
        falha('PDF_TEXTO_INESPERADO_NO_TOPO')
    posicao = datetime.strptime(posicoes[0][1], '%d/%m/%Y').date()
    return ' '.join(nome.split()), posicao, endereco, int(totais[0][1])


def _celulas(itens):
    celulas = []
    for t, x, y in sorted(itens, key=lambda p: (-p[2], p[1])):
        if celulas and abs(celulas[-1][-1][2] - y) < 0.3:
            celulas[-1][-1] = (celulas[-1][-1][0] + ' ' + t, celulas[-1][-1][1], celulas[-1][-1][2])
        elif celulas and abs((celulas[-1][-1][2] - y) - ESPACO_LINHA) <= 0.3:
            celulas[-1].append((t, x, y))
        elif celulas and celulas[-1][-1][2] - y < ESPACO_LINHA + 2:
            falha('PDF_ESPACAMENTO_AMBIGUO')
        else:
            celulas.append([(t, x, y)])
    return celulas


def _valor(t):
    return t[3:] if t.startswith('R$ ') else t


class LeitorOMAPDF:
    formato_id = FORMATO

    def __init__(self, configuracao=None):
        self.configuracao = configuracao

    def linhas(self, conteudo):
        """(nome, posição, endereço, total impresso de unidades, [(página, y, 12 valores)])."""
        paginas = _partes(conteudo)
        linhas, acumulado, inicio = [], None, None
        for pi, (partes, _) in enumerate(paginas, 1):
            corpo = _moldura(partes, pi, len(paginas))
            hy = _cabecalho_colunas(corpo, pi)
            if pi == 1:
                inicio = _primeira_pagina(corpo, hy)
            elif any(y > hy + 8 for _, _, y in corpo):
                falha('PDF_TEXTO_INESPERADO_NO_TOPO')
            dados = [(t, x, y) for t, x, y in corpo if y < hy - 8]
            if acumulado is not None and dados:
                falha('CONTEUDO_APOS_FECHAMENTO')
            rotulo_acumulado = [y for t, x, y in dados if t == 'Total acumulado:']
            if rotulo_acumulado:
                if len(rotulo_acumulado) != 1 or pi != len(paginas):
                    falha('FECHAMENTO_GERAL_INVALIDO')
                ya = rotulo_acumulado[0]
                bloco = [(t, x, y) for t, x, y in dados if abs(y - ya) <= 8]
                valores = [_valor(t) for t, x, y in sorted(bloco, key=lambda p: p[1])
                           if x >= VALORES and t != 'R$' and MOEDA.fullmatch(t)]
                sobras = [t for t, x, y in bloco if t not in ('Total acumulado:', 'R$') and not MOEDA.fullmatch(t)]
                if len(valores) != 6 or sobras:
                    falha('FECHAMENTO_GERAL_INVALIDO')
                if any(y < ya - 8 for _, _, y in dados):
                    falha('CONTEUDO_APOS_FECHAMENTO')
                acumulado = (pi, ya, ('', '', '', '', '', 'Total acumulado:') + tuple(valores))
                dados = [p for p in dados if p not in bloco]
            ancoras = sorted({round(y, 1) for t, x, y in dados if (x >= VALORES and MOEDA.fullmatch(t))
                              or (t == 'Bloco' and x < 70)}, reverse=True)
            por_linha = {a: [None] * 12 for a in ancoras}
            valores = {a: [] for a in ancoras}
            texto = {}
            for t, x, y in dados:
                if x >= VALORES:
                    a = next((a for a in ancoras if abs(a - y) < 0.3), None)
                    if a is None or not MOEDA.fullmatch(t):
                        falha('PDF_VALOR_FORA_DE_LINHA')
                    valores[a].append((x, t))
                    continue
                a = next((a for a in ancoras if abs(a - y) < 0.3), None)
                if a is not None and any(tt == 'Bloco' and xx < 70 and abs(yy - a) < 0.3 for tt, xx, yy in dados):
                    texto.setdefault(('unidade', a), []).append((x, t))
                    continue
                texto.setdefault(_coluna(x), []).append((t, x, y))
            for (chave, a), itens in [(k, v) for k, v in texto.items() if isinstance(k, tuple)]:
                por_linha[a][0] = ' '.join(t for _, t in sorted(itens))
            for coluna, itens in [(k, v) for k, v in texto.items() if not isinstance(k, tuple)]:
                if coluna is None:
                    falha('PDF_TEXTO_FORA_DE_COLUNA')
                for celula in _celulas(itens):
                    centro = (celula[0][2] + celula[-1][2]) / 2
                    a = next((a for a in ancoras if abs(a - centro) <= 0.5), None)
                    if a is None:
                        falha('PDF_CELULA_SEM_LINHA')
                    conteudo_celula = ' '.join(t for t, _, _ in celula)
                    destino = 5 if coluna == 3 and conteudo_celula in ROTULOS_UNIDADE else coluna
                    if por_linha[a][destino] is not None:
                        falha('PDF_CELULA_REPETIDA')
                    por_linha[a][destino] = conteudo_celula
            for a in ancoras:
                vals = [t for _, t in sorted(valores[a])]
                if por_linha[a][0] and por_linha[a][0].startswith('Bloco '):
                    if vals or any(por_linha[a][1:]):
                        falha('UNIDADE_AMBIGUA_OU_NAO_FECHADA')
                elif len(vals) != 6:
                    falha('PDF_VALORES_INCOMPLETOS')
                por_linha[a][6:] = vals or [None] * 6
                linhas.append((pi, a, tuple(por_linha[a])))
        if acumulado is None:
            falha('RELATORIO_INCOMPLETO')
        linhas.append(acumulado)
        return (*inicio, linhas)

    def ler(self, conteudo, *, contexto):
        nome, posicao, endereco, total_unidades, linhas = self.linhas(conteudo)
        digest = sha256(conteudo).hexdigest()
        mapa = {n: (pi, y) for n, (pi, y, _) in enumerate(linhas, 1)}

        def origem(n, cols='A_L'):
            pi, y = mapa.get(n, (1, 0))
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=contexto.leitor_versao or FORMATO + '@1',
                          pagina=pi, linha=n, identificador=f'p{pi}_y{int(round(y))}_{cols}', data_fonte=posicao)

        lote = LeitorOMAXLSX(self.configuracao).ler_linhas(
            ((n, valores) for n, (_, _, valores) in enumerate(linhas, 1)), nome=nome, contexto=contexto, origem=origem,
            cabecalho=(Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=contexto.leitor_versao or FORMATO + '@1',
                              pagina=1, identificador='p1_cabecalho', data_fonte=posicao),
                       {'endereco': endereco, 'posicao': posicao}))
        if len(lote.unidades) != total_unidades:
            falha('PDF_TOTAL_DE_UNIDADES_DIVERGENTE')
        return lote.model_copy(update={'ressalvas': lote.ressalvas + (RessalvaLeitura(
            codigo='OMA_PDF_TOTAL_DE_UNIDADES_CONFERIDO', gravidade='informativo', origens=(origem(1),),
            valores_originais=(str(total_unidades),)),)})


def eh_oma_pdf(conteudo):
    if not conteudo.startswith(b'%PDF-'):
        return False
    try:
        partes = _partes(conteudo)[0][0]
    except ErroLeitura:
        return False
    textos = {t for t, _, _ in partes}
    return {'Inadimplência', 'Condomínio:', 'Endereço:', 'Histórico', 'Total'} <= textos and any(
        POSICAO.fullmatch(t) for t in textos) and any(TOTAL_UNIDADES.fullmatch(t) for t in textos)


def nome_impresso_pdf(conteudo):
    """Nome em "Condomínio:" após validar a moldura e o cabeçalho da primeira página; não lê lançamentos."""
    paginas = _partes(conteudo)
    corpo = _moldura(paginas[0][0], 1, len(paginas))
    return _primeira_pagina(corpo, _cabecalho_colunas(corpo, 1))[0]
