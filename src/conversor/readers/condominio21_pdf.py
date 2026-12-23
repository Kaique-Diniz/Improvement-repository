"""Unidades Inadimplentes do Condomínio21 Corporate (Group Software) em PDF.

Leitura geométrica: cabeçalho e paginação por página, lançamentos por componente,
subtotal por sacado (quando a unidade tem mais de um), total por unidade, total geral
e resumo por natureza com contagens. Tudo é conferido; nada é inferido.

Um boleto é o conjunto de componentes do mesmo sacado, mês de referência e vencimento.
O valor do boleto é a soma do campo Valor (original); juros, multa e correção ficam
separados. Mês Ref comprova a competência.

Duas paginações conhecidas do mesmo relatório (`Layout`): a carta da OTAC, com a administradora
impressa acima do título e contagens no fechamento, e a A4 da AUTO GESTÃO, sem administradora
impressa e com o resumo por natureza fechado por um total geral sem rótulo. Cada condomínio declara
a sua; faixas, contagens e gramática de unidade nunca são trocadas entre elas.

A carta da OTAC do London Park traz, depois do resumo por natureza, a seção "ACORDOS" (cabeçalho
próprio: Acordo, Parcela, Mês Ref, Vencimento, Cobrança, Valor) com as parcelas a vencer de cada
acordo, totais por unidade e total geral; as parcelas vencidas aparecem no relatório principal como
naturezas com "(NN/MM)". Ambas são lidas, reconciliadas e retidas (ressalva crítica): acordo não é
cota e nunca vira dívida exportável sem validação.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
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
from . import pdf_vetorial
from .text_support import ErroLeitura, id_estavel, dinheiro_brl

FORMATO = 'condominio21_inadimplentes_pdf_v1'
RODAPE = 'Condomínio21 Corporate'
TITULO = 'UNIDADES INADIMPLENTES'
CABECALHO = ('Unidade', 'Mês Ref', 'Vencimento', 'Valor', 'Juros', 'Multa', 'Correção', 'Proj. Rec.')
CABECALHO_ACORDOS = ('Unidade', 'Acordo', 'Parcela', 'Mês Ref', 'Vencimento', 'Cobrança', 'Valor')
TITULO_ACORDOS = 'ACORDOS'
# Contexto (administradora, condomínio) -> (administradora impressa, nome impresso).
# Administradora impressa vazia: a paginação não imprime a administradora.
CONDOMINIOS = {
    ('otac', 'condominio_wish_passeio_castanheiras'): ('OTAC CONDOMÍNIOS', 'CONDOMINIO WISH PASSEIO CASTANHEIRAS'),
    ('otac', 'condominio_london_park'): ('OTAC CONDOMÍNIOS', 'CONDOMINIO LONDON PARK'),
    ('adm_logo', 'cond_logo_residencial_solar_dos_mares'): ('Logo Gestão Condominial', 'Residencial Solar dos Mares'),
    ('auto_gestao', 'cond_c21_doutor_boghos_boghossian_fase_i'): ('', 'Condomínio Edifício Dr. Boghos Boghossian - Fase I'),
    ('adm_domo', 'cond_domo_lotes_recanto_do_sabia'): ('DOMO GESTÃO DE CONDOMÍNIOS', 'CONDOMÍNIO DE LOTES RECANTO DO SABIÁ'),
    ('adm_domo', 'cond_domo_eco_residence_jardim_gibertoni'): ('DOMO GESTÃO DE CONDOMÍNIOS', 'ECO RESIDENCE JARDIM GIBERTONI'),
    ('adm_domo', 'cond_domo_parque_monte_olimpo'): ('DOMO GESTÃO DE CONDOMÍNIOS', 'PARQUE MONTE OLIMPO'),
    ('adm_domo', 'cond_domo_residencial_nova_estancia'): ('DOMO GESTÃO DE CONDOMÍNIOS', 'EDIFICIO RESIDENCIAL NOVA ESTANCIA'),
    ('adm_domo', 'cond_domo_residencial_vila_plenna'): ('DOMO GESTÃO DE CONDOMÍNIOS', 'RESIDENCIAL VILA PLENNA'),
}
DINHEIRO = re.compile(r'-?[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')


@dataclass(frozen=True)
class Layout:
    """Faixas em pontos (coordenadas já transformadas pela matriz da página)."""
    nome: str
    topo_y: float            # título, identidade, emissão e paginação acima disto
    base: tuple              # faixa vertical da linha com "Data Base:"
    cabecalho: tuple         # faixa vertical do cabeçalho de colunas
    corpo: tuple             # faixa vertical dos lançamentos
    rodape_y: float          # rodapé do sistema abaixo disto
    x_unidade: tuple
    x_descricao: tuple
    x_mes: tuple
    x_venc: tuple
    valores: tuple
    administradora_impressa: bool
    contagens: bool          # fechamento com contagens de unidades e sacados
    total_resumo: bool       # resumo por natureza fechado por total sem rótulo
    unidade: str             # gramática da unidade principal
    acordos: bool = False    # seção "ACORDOS" após o resumo; parcelas "(NN/MM)" no principal
    rotulo_base: str = 'Data Base: '  # rótulo impresso antes da data-base
    # Um boleto por natureza impressa no mesmo Mês Ref/vencimento (decisão do responsável por condomínio, como no
    # template); lançamentos repetidos da mesma natureza continuam somados no mesmo boleto.
    boleto_por_natureza: bool = False


CARTA_OTAC = Layout(
    nome='carta_otac', topo_y=760.0, base=(700.0, 760.0), cabecalho=(684.0, 692.0), corpo=(5.0, 700.0), rodape_y=5.0,
    x_unidade=(44.0, 47.5), x_descricao=(47.5, 50.5), x_mes=(235.0, 272.0), x_venc=(278.0, 300.0),
    valores=(('valor', 300.0, 385.0), ('juros', 385.0, 430.0), ('multa', 430.0, 468.0),
             ('correcao', 468.0, 515.0), ('projetado', 515.0, 580.0)),
    administradora_impressa=True, contagens=True, total_resumo=False, unidade='apartamento_letra_ou_avulsa')
A4_AUTO_GESTAO = Layout(
    nome='a4_auto_gestao', topo_y=740.0, base=(755.0, 770.0), cabecalho=(700.0, 712.0), corpo=(20.0, 745.0), rodape_y=20.0,
    x_unidade=(36.5, 39.0), x_descricao=(39.0, 42.0), x_mes=(230.0, 265.0), x_venc=(268.0, 300.0),
    valores=(('valor', 300.0, 375.0), ('juros', 375.0, 420.0), ('multa', 420.0, 462.0),
             ('correcao', 462.0, 505.0), ('projetado', 505.0, 580.0)),
    administradora_impressa=False, contagens=False, total_resumo=True, unidade='bloco_hifen_apartamento')
# Mesma carta da OTAC; unidade "A-108", total sem rótulo no resumo e seção de acordos.
CARTA_OTAC_ACORDOS = replace(CARTA_OTAC, unidade='bloco_letra_hifen_apartamento', total_resumo=True, acordos=True)
# Faixas x da seção de acordos (cabeçalho próprio).
X_ACORDO, X_PARCELA, X_MES_ACORDO, X_VENC_ACORDO, X_COBRANCA, X_VALOR_ACORDO = (
    (268.0, 300.0), (300.0, 340.0), (340.0, 395.0), (395.0, 440.0), (440.0, 505.0), (505.0, 580.0))
# Carta da LOGO GESTÃO CONDOMINIAL: mesma estrutura da OTAC deslocada ~19 pt para a esquerda, rodapé a ~19 pt,
# data-base impressa como "Inadimplência até dd/mm/aaaa", unidade "01-0101" e resumo fechado por total sem rótulo.
CARTA_LOGO = Layout(
    nome='carta_logo', topo_y=760.0, base=(700.0, 760.0), cabecalho=(684.0, 692.0), corpo=(25.0, 700.0), rodape_y=22.0,
    x_unidade=(25.5, 28.5), x_descricao=(28.5, 31.5), x_mes=(216.0, 253.0), x_venc=(259.0, 281.0),
    valores=(('valor', 281.0, 366.0), ('juros', 366.0, 411.0), ('multa', 411.0, 449.0),
             ('correcao', 449.0, 496.0), ('projetado', 496.0, 580.0)),
    administradora_impressa=True, contagens=True, total_resumo=True, unidade='bloco_hifen_apartamento4',
    rotulo_base='Inadimplência até ')
# Carta da DOMO GESTÃO DE CONDOMÍNIOS: colunas nas mesmas faixas da LOGO, mas lançamentos até a margem inferior
# (rodapé do sistema a ~1 pt) e unidade só com o número do lote ("214"), sem bloco nem vinculadas.
CARTA_DOMO = replace(CARTA_LOGO, nome='carta_domo', corpo=(5.0, 700.0), rodape_y=5.0, unidade='numero')
# Mesma carta da DOMO com unidade "02-202" (bloco de dois dígitos, hífen, apartamento de três); um boleto por
# natureza impressa, como no template do Parque Monte Olimpo (decisão do responsável em 21/12/2026).
CARTA_DOMO_BLOCOS = replace(CARTA_DOMO, nome='carta_domo_blocos', unidade='bloco_hifen_apartamento',
                            boleto_por_natureza=True)
# Carta da DOMO com unidade "01-14" (bloco de dois dígitos, apartamento de dois), boleto por Mês Ref/vencimento.
CARTA_DOMO_BLOCOS2 = replace(CARTA_DOMO, nome='carta_domo_blocos2', unidade='bloco_hifen_apartamento2')
LAYOUTS = {('otac', 'condominio_wish_passeio_castanheiras'): CARTA_OTAC,
           ('adm_logo', 'cond_logo_residencial_solar_dos_mares'): CARTA_LOGO,
           ('otac', 'condominio_london_park'): CARTA_OTAC_ACORDOS,
           ('auto_gestao', 'cond_c21_doutor_boghos_boghossian_fase_i'): A4_AUTO_GESTAO,
           ('adm_domo', 'cond_domo_lotes_recanto_do_sabia'): CARTA_DOMO,
           ('adm_domo', 'cond_domo_eco_residence_jardim_gibertoni'): CARTA_DOMO,
           ('adm_domo', 'cond_domo_parque_monte_olimpo'): CARTA_DOMO_BLOCOS,
           ('adm_domo', 'cond_domo_residencial_nova_estancia'): CARTA_DOMO,
           ('adm_domo', 'cond_domo_residencial_vila_plenna'): CARTA_DOMO_BLOCOS2}
# Compatibilidade: faixas da paginação original.
X_UNIDADE, X_DESCRICAO, X_MES, X_VENC, VALORES = (CARTA_OTAC.x_unidade, CARTA_OTAC.x_descricao, CARTA_OTAC.x_mes,
                                                  CARTA_OTAC.x_venc, CARTA_OTAC.valores)
APARTAMENTO = re.compile(r'([0-9]{4}) ([A-Z])')
AVULSA = re.compile(r'VS [0-9]{4}|VD [0-9]{3} [A-Z]|ARM [0-9]{3}|ESC [0-9]{3}|V [0-9]{1,3}PCD')
# "01-011": bloco de dois dígitos, hífen, apartamento de três; sem vinculadas.
BLOCO_HIFEN_APARTAMENTO = re.compile(r'([0-9]{2})-([0-9]{3})')
# "A-108": bloco de uma letra, hífen, apartamento de três dígitos; sem vinculadas.
BLOCO_LETRA_HIFEN_APARTAMENTO = re.compile(r'([A-Z])-([0-9]{3})')
# "01-0101": bloco de dois dígitos, hífen, apartamento de quatro; sem vinculadas.
BLOCO_HIFEN_APARTAMENTO4 = re.compile(r'([0-9]{2})-([0-9]{4})')
# Bloco de dois dígitos e apartamento de dois ("01-14", Residencial Vila Plenna, DOMO).
BLOCO_HIFEN_APARTAMENTO2 = re.compile(r'([0-9]{2})-([0-9]{2})')
# "214": só o número do lote, sem bloco nem vinculadas (DOMO).
NUMERO_LOTE = re.compile(r'[0-9]{1,4}')
PARCELA_NA_NATUREZA = re.compile(r'.+ \(([0-9]{2})/([0-9]{2})\)')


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


# Condomínios cujo relatório/cadastro chega impresso por "Microsoft: Print To PDF" (texto só em contornos) e cuja
# decodificação vetorial foi pedida pelo responsável. Os demais continuam recusando PDF sem camada de texto.
TEXTO_VETORIAL = frozenset({('adm_domo', 'cond_domo_parque_monte_olimpo'), ('adm_domo', 'cond_domo_residencial_nova_estancia'),
                            ('adm_domo', 'cond_domo_residencial_vila_plenna')})


def pontos(conteudo, *, vetorial=False):
    """Partes posicionadas do texto do PDF. Sem camada de texto e com `vetorial`, decodifica os contornos
    ("Microsoft: Print To PDF") pelo alfabeto rotulado, com a mesma geometria; senão, falha como antes."""
    if vetorial and pdf_vetorial.eh_texto_vetorial(conteudo):
        yield from pdf_vetorial.partes(conteudo)
        return
    yield from _pontos(conteudo)


def exigir_vetorial_autorizado(conteudo, identidade):
    """PDF vetorial só é aceito quando a identidade impressa é de um condomínio em TEXTO_VETORIAL."""
    if pdf_vetorial.eh_texto_vetorial(conteudo) and identidade not in {CONDOMINIOS[k] for k in TEXTO_VETORIAL}:
        falha('PDF_NAO_EXTRAIVEL')
    return identidade


def _identidade_layout(partes, layout, pi):
    """(administradora impressa, condomínio impresso) na paginação; None se for outra paginação."""
    topo = [t for x, y, t in sorted(partes, key=lambda p: -p[1]) if y > layout.topo_y and x < 100]
    if TITULO not in topo or not any(t.startswith(RODAPE) for x, y, t in partes if y < layout.rodape_y):
        return None
    if not layout.administradora_impressa:
        # A4: rodapé acima da margem da carta; título é o primeiro item, seguido do condomínio.
        if any(t.startswith(RODAPE) for x, y, t in partes if y < CARTA_OTAC.rodape_y) or topo.index(TITULO) != 0:
            return None
        if len(topo) < 2:
            falha('CABECALHO_INVALIDO', pi)
        return '', topo[1]
    indice = topo.index(TITULO)
    if indice == 0 or indice + 1 >= len(topo):
        falha('CABECALHO_INVALIDO', pi)
    return topo[indice - 1], topo[indice + 1]


def identificar(conteudo):
    """(administradora impressa, condomínio impresso) da primeira página; não lê lançamentos."""
    for pi, total, partes in pontos(conteudo, vetorial=True):
        for layout in (CARTA_OTAC, A4_AUTO_GESTAO, CARTA_LOGO):
            identidade = _identidade_layout(partes, layout, pi)
            if identidade is not None:
                return exigir_vetorial_autorizado(conteudo, identidade)
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def paginas(conteudo, esperado, layout=CARTA_OTAC, *, vetorial=False):
    """Valida cabeçalho, paginação e rodapé; devolve emissão, data base e linhas do corpo."""
    emissoes, bases, resultado = set(), set(), []
    for pi, total, partes in pontos(conteudo, vetorial=vetorial):
        topo = [t for x, y, t in sorted(partes, key=lambda p: -p[1]) if y > layout.topo_y and x < 100]
        if layout.administradora_impressa:
            if tuple(t for t in topo if t in (esperado[0], TITULO, esperado[1])) != (esperado[0], TITULO, esperado[1]):
                falha('IDENTIDADE_DIVERGENTE', pi)
        elif _identidade_layout(partes, layout, pi) != esperado:
            falha('IDENTIDADE_DIVERGENTE', pi)
        if [t for x, y, t in partes if y > layout.topo_y and t.startswith('Pág:')] != [f'Pág: {pi}/{total}']:
            falha('PAGINACAO_INCOMPLETA', pi)
        datas = [t for x, y, t in partes if y > layout.topo_y and re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}', t)]
        if len(datas) != 1:
            falha('EMISSAO_INVALIDA', pi)
        base = [m[1] for x, y, t in partes if layout.base[0] < y <= layout.base[1]
                for m in [re.search(re.escape(layout.rotulo_base) + r'([0-9]{2}/[0-9]{2}/[0-9]{4})', t)] if m]
        if len(base) != 1:
            falha('DATA_BASE_INVALIDA', pi)
        if not any(t.startswith(RODAPE) for x, y, t in partes if y < layout.rodape_y):
            falha('RODAPE_INVALIDO', pi)
        try:
            emissoes.add(datetime.strptime(datas[0], '%d/%m/%Y').date())
            bases.add(datetime.strptime(base[0], '%d/%m/%Y').date())
        except ValueError:
            falha('EMISSAO_INVALIDA', pi)
        rotulos = set(CABECALHO) | (set(CABECALHO_ACORDOS) if layout.acordos else set())
        itens_cabecalho = [p for p in partes if layout.cabecalho[0] < p[1] < layout.cabecalho[1] and p[2] in rotulos]
        cabecalho = tuple(t for x, t in sorted((x, t) for x, y, t in itens_cabecalho))
        if cabecalho and cabecalho not in (CABECALHO, CABECALHO_ACORDOS if layout.acordos else CABECALHO):
            falha('CABECALHO_INVALIDO', pi)
        tipo_cabecalho = 'lancamentos' if cabecalho == CABECALHO else 'acordos' if cabecalho else None
        # Abaixo do bloco de filtros; só os itens do cabeçalho de colunas são descartados.
        corpo = sorted((p for p in partes if layout.corpo[0] < p[1] < layout.corpo[1] and p not in itens_cabecalho),
                       key=lambda p: (-p[1], p[0]))
        grupos = []
        for parte in corpo:
            if grupos and abs(grupos[-1][0] - parte[1]) < 2.0:
                grupos[-1][1].append(parte)
            else:
                grupos.append((parte[1], [parte]))
        linhas = [Linha(pi, n, tuple(sorted(itens))) for n, (_, itens) in enumerate(grupos, 1)]
        resultado.append((tipo_cabecalho, linhas))
    if len(emissoes) != 1 or len(bases) != 1:
        falha('EMISSAO_DIVERGENTE')
    return emissoes.pop(), bases.pop(), resultado


def _valores(linha, nomes, layout=CARTA_OTAC):
    saida = {}
    for nome, a, b in layout.valores:
        if nome not in nomes:
            continue
        achados = [t for t in linha.em((a, b)) if DINHEIRO.fullmatch(t)]
        if len(achados) != 1:
            falha('VALOR_AUSENTE_OU_AMBIGUO', linha.pagina, linha.numero)
        saida[nome] = dinheiro_brl(achados[0])
    return saida


def _unidade(texto, contexto, origem, layout=CARTA_OTAC):
    principal, *vinculadas = [p.strip() for p in texto.split(',')]
    if layout.unidade in ('bloco_hifen_apartamento', 'bloco_letra_hifen_apartamento', 'bloco_hifen_apartamento4',
                          'bloco_hifen_apartamento2'):
        m = {'bloco_hifen_apartamento': BLOCO_HIFEN_APARTAMENTO, 'bloco_letra_hifen_apartamento': BLOCO_LETRA_HIFEN_APARTAMENTO,
             'bloco_hifen_apartamento4': BLOCO_HIFEN_APARTAMENTO4,
             'bloco_hifen_apartamento2': BLOCO_HIFEN_APARTAMENTO2}[layout.unidade].fullmatch(principal)
        if not m or vinculadas:
            falha('UNIDADE_NAO_DOCUMENTADA', origem.pagina, origem.linha)
        bloco, numero = m[1], m[2]
        chave = chave_unidade(bloco, numero)
        u = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                    administradora_id=contexto.administradora_id, bloco_original=bloco, unidade_original=numero,
                    chave_normalizada=chave, normalizador_versao='condominio21_identidade_textual@1', origem=origem)
        return u, principal, ()
    if layout.unidade == 'numero':
        if not NUMERO_LOTE.fullmatch(principal) or vinculadas:
            falha('UNIDADE_NAO_DOCUMENTADA', origem.pagina, origem.linha)
        chave = '/' + principal
        u = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                    administradora_id=contexto.administradora_id, bloco_original='', unidade_original=principal,
                    chave_normalizada=chave, normalizador_versao='condominio21_identidade_textual@1', origem=origem)
        return u, principal, ()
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
        layout = LAYOUTS.get((contexto.administradora_id, contexto.condominio_id))
        if esperado is None or layout is None:
            falha('CONTEXTO_DIVERGENTE')
        digest = sha256(conteudo).hexdigest()
        vetorial = (contexto.administradora_id, contexto.condominio_id) in TEXTO_VETORIAL
        emissao, data_base, paginas_lidas = paginas(conteudo, esperado, layout, vetorial=vetorial)
        total_resumo = None
        unidades, pessoas, notas = {}, {}, []
        boletos = {}  # chave -> dados acumulados (ordem de inserção preservada)
        sacados_por_unidade = defaultdict(list)
        vinculadas_total = 0
        lancamentos, natureza_valor, natureza_proj = 0, Counter(), Counter()
        geral = Counter()
        atual = None  # dict: unidade, principal, linhas, sacado, linhas_sacado, sacado_fechado
        fase, resumo, contagens = 'lancamentos', {}, {}
        # Seção de acordos (só layouts com acordos): chave -> dados; unidade -> [(acordo, parcela)].
        acordos, ac_atual, ac_geral, ac_unidades, quantidades = {}, None, Decimal(0), set(), {}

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

        def conta(linha, textos):
            for chave in ('Total de Unidades Inadimplentes', 'Total Unid. Inadimplentes (separando vinculadas)',
                          'Total de Sacados / Pessoas Inadimplentes'):
                if chave in textos:
                    numeros = [t for t in textos if re.fullmatch(r'[0-9]+', t)]
                    if len(numeros) != 1:
                        falha('CONTAGEM_INVALIDA', linha.pagina, linha.numero)
                    contagens[chave] = int(numeros[0])
                    return True
            return False

        def valor_acordo(linha):
            achados = [t for t in linha.em(X_VALOR_ACORDO) if DINHEIRO.fullmatch(t)]
            if len(achados) != 1:
                falha('VALOR_AUSENTE_OU_AMBIGUO', linha.pagina, linha.numero)
            return dinheiro_brl(achados[0])

        for tipo_cabecalho, linhas in paginas_lidas:
            if fase == 'acordos_cabecalho' and tipo_cabecalho == 'acordos':
                fase = 'acordos'
            elif fase in ('lancamentos', 'acordos') and linhas and tipo_cabecalho != fase:
                falha('CABECALHO_AUSENTE', linhas[0].pagina)
            elif tipo_cabecalho == 'acordos' and fase != 'acordos':
                falha('CABECALHO_INESPERADO', linhas[0].pagina if linhas else None)
            for linha in linhas:
                textos = [t for x, y, t in linha.partes]
                rotulo = next((t for t in textos if t.startswith('Total')), None)
                if fase == 'acordos_cabecalho':
                    if tuple(textos) != CABECALHO_ACORDOS:
                        falha('CABECALHO_AUSENTE', linha.pagina, linha.numero)
                    fase = 'acordos'
                    continue
                if fase == 'resumo' and layout.acordos and total_resumo is not None and textos != [TITULO_ACORDOS]:
                    fase = 'fechamento'  # sem seção de acordos: contagens logo após o total do resumo
                if fase == 'fechamento':
                    if any(DINHEIRO.fullmatch(t) for t in textos):
                        falha('CONTEUDO_APOS_FECHAMENTO', linha.pagina, linha.numero)
                    if not conta(linha, textos) and textos[0].startswith('Quantidade de '):
                        numeros = [t for t in textos if re.fullmatch(r'[0-9]+', t)]
                        if len(numeros) != 1 or textos[0] in quantidades:
                            falha('CONTAGEM_INVALIDA', linha.pagina, linha.numero)
                        quantidades[textos[0]] = int(numeros[0])
                    continue
                if fase == 'acordos':
                    if rotulo == 'Total:':
                        if ac_atual is not None:
                            falha('UNIDADE_SEM_TOTAL', linha.pagina, linha.numero)
                        if len(textos) != 2 or valor_acordo(linha) != ac_geral:
                            falha('TOTAL_ACORDOS_DIVERGENTE', linha.pagina, linha.numero)
                        fase, origem_acordos = 'fechamento', origem_de(linha)
                        continue
                    if rotulo is not None:
                        m = re.fullmatch(r"Total '(.+)':", rotulo)
                        if not m or ac_atual is None or len(textos) != 2:
                            falha('TOTAL_INESPERADO', linha.pagina, linha.numero)
                        valor = valor_acordo(linha)
                        if m[1] == ac_atual['principal']:
                            if len(ac_atual['sacados']) > 1 and not ac_atual['sacado_fechado']:
                                falha('SUBTOTAL_SACADO_AUSENTE', linha.pagina, linha.numero)
                            if not ac_atual['linhas']:
                                falha('UNIDADE_SEM_LANCAMENTOS', linha.pagina, linha.numero)
                            if sum((i['valor'] for i in ac_atual['linhas']), Decimal(0)) != valor:
                                falha('TOTAL_ACORDOS_UNIDADE_DIVERGENTE', linha.pagina, linha.numero)
                            ac_atual = None
                        elif m[1] == ac_atual['sacado'] and not ac_atual['sacado_fechado']:
                            if sum((i['valor'] for i in ac_atual['linhas_sacado']), Decimal(0)) != valor:
                                falha('SUBTOTAL_SACADO_DIVERGENTE', linha.pagina, linha.numero)
                            ac_atual['sacado_fechado'] = True
                        else:
                            falha('TOTAL_INESPERADO', linha.pagina, linha.numero)
                        continue
                    cabeca, descricao = linha.em(layout.x_unidade), linha.em(layout.x_descricao)
                    if len(textos) == 1 and len(cabeca) == 1:
                        if ac_atual is not None:
                            falha('UNIDADE_SEM_TOTAL', linha.pagina, linha.numero)
                        u, principal, _ = _unidade(cabeca[0], contexto, origem_de(linha), layout)
                        if u.id in ac_unidades:
                            falha('UNIDADE_REPETIDA', linha.pagina, linha.numero)
                        ac_unidades.add(u.id)
                        u = unidades.setdefault(u.id, u)
                        ac_atual = {'unidade': u, 'principal': principal, 'linhas': [], 'sacado': None, 'sacados': [],
                                    'linhas_sacado': [], 'sacado_fechado': True, 'cabecalho': cabeca[0]}
                        continue
                    if len(textos) == 1 and len(descricao) == 1:
                        if ac_atual is None or not ac_atual['sacado_fechado'] or descricao[0] in ac_atual['sacados']:
                            falha('SACADO_FORA_DE_SEQUENCIA', linha.pagina, linha.numero)
                        ac_atual.update(sacado=descricao[0], linhas_sacado=[], sacado_fechado=False)
                        ac_atual['sacados'].append(descricao[0])
                        u = ac_atual['unidade']
                        pessoas.setdefault(u.id, Pessoa(id=id_estavel('sacado_condominio21', u.id, descricao[0]),
                            unidade_id=u.id, nome=descricao[0], origem=origem_de(linha),
                            relacao_unidade='sacado_informado_na_inadimplencia'))
                        continue
                    campos = [linha.em(f) for f in (X_ACORDO, X_PARCELA, X_MES_ACORDO, X_VENC_ACORDO, X_COBRANCA)]
                    if len(descricao) != 1 or len(textos) != 7 or any(len(c) != 1 for c in campos):
                        falha('LINHA_NAO_RECONHECIDA', linha.pagina, linha.numero)
                    (acordo,), (parcela,), (mes,), (venc,), (cobranca,) = campos
                    if ac_atual is None or ac_atual['sacado'] is None or ac_atual['sacado_fechado']:
                        falha('LANCAMENTO_FORA_DE_SEQUENCIA', linha.pagina, linha.numero)
                    if not (re.fullmatch(r'[0-9]+', acordo) and re.fullmatch(r'[0-9]+', cobranca)
                            and re.fullmatch(r'([0-9]{2})/([0-9]{2})', parcela)
                            and re.fullmatch(r'(0[1-9]|1[0-2])/[0-9]{4}', mes)):
                        falha('ACORDO_INVALIDO', linha.pagina, linha.numero)
                    try:
                        vencimento = datetime.strptime(venc, '%d/%m/%Y').date()
                    except ValueError:
                        falha('VENCIMENTO_INVALIDO', linha.pagina, linha.numero)
                    item = {'valor': valor_acordo(linha), 'juros': Decimal(0), 'multa': Decimal(0),
                            'correcao': Decimal(0), 'projetado': Decimal(0), 'natureza': descricao[0],
                            'origem': origem_de(linha)}
                    ac_atual['linhas'].append(item)
                    ac_atual['linhas_sacado'].append(item)
                    ac_geral += item['valor']
                    u = ac_atual['unidade']
                    dados = acordos.setdefault((u.id, ac_atual['sacado'], acordo, parcela, vencimento), {
                        'unidade': u, 'sacado': ac_atual['sacado'], 'acordo': acordo, 'parcela': parcela,
                        'mes_ref': mes, 'cobranca': cobranca, 'vencimento': vencimento, 'itens': [],
                        'cabecalho': ac_atual['cabecalho']})
                    if (dados['mes_ref'], dados['cobranca']) != (mes, cobranca):
                        falha('ACORDO_INVALIDO', linha.pagina, linha.numero)
                    dados['itens'].append(item)
                    continue
                if fase == 'resumo' and layout.acordos and textos == [TITULO_ACORDOS]:
                    if total_resumo is None:
                        falha('RESUMO_SEM_TOTAL', linha.pagina, linha.numero)
                    fase = 'acordos_cabecalho'
                    continue
                if fase == 'resumo':
                    unico = linha.em(layout.x_unidade)
                    dinheiro = [t for t in textos if DINHEIRO.fullmatch(t)]
                    if layout.total_resumo and len(dinheiro) == 2 and len(textos) == 2:
                        # Total geral do resumo por natureza (sem rótulo): lançado e projetado.
                        if total_resumo is not None:
                            falha('RESUMO_REPETIDO', linha.pagina, linha.numero)
                        total_resumo = (dinheiro_brl(dinheiro[0]), dinheiro_brl(dinheiro[1]))
                        continue
                    if layout.total_resumo and total_resumo is not None and textos:
                        # Após o total do resumo, só as contagens (paginações que as imprimem).
                        if layout.contagens and conta(linha, textos):
                            continue
                        falha('CONTEUDO_APOS_RESUMO', linha.pagina, linha.numero)
                    if len(unico) == 1 and len(dinheiro) == 2 and len(textos) == 3:
                        if unico[0] in resumo:
                            falha('RESUMO_REPETIDO', linha.pagina, linha.numero)
                        resumo[unico[0]] = (dinheiro_brl(dinheiro[0]), dinheiro_brl(dinheiro[1]))
                        continue
                    conta(linha, textos)
                    continue
                if rotulo == 'Total:':
                    if atual is not None:
                        falha('UNIDADE_SEM_TOTAL', linha.pagina, linha.numero)
                    confere(geral, _valores(linha, ('valor', 'juros', 'multa', 'correcao', 'projetado'), layout),
                            linha, 'TOTAL_GERAL_DIVERGENTE')
                    fase, origem_total = 'resumo', origem_de(linha)
                    continue
                if rotulo is not None:
                    m = re.fullmatch(r"Total '(.+)':", rotulo)
                    if not m or atual is None:
                        falha('TOTAL_INESPERADO', linha.pagina, linha.numero)
                    valores = _valores(linha, ('valor', 'juros', 'multa', 'correcao', 'projetado'), layout)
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
                cabeca = linha.em(layout.x_unidade)
                descricao = linha.em(layout.x_descricao)
                if len(textos) == 1 and len(cabeca) == 1:
                    if atual is not None:
                        falha('UNIDADE_SEM_TOTAL', linha.pagina, linha.numero)
                    origem = origem_de(linha)
                    u, principal, vinculadas = _unidade(cabeca[0], contexto, origem, layout)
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
                mes, venc = linha.em(layout.x_mes), linha.em(layout.x_venc)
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
                valores = _valores(linha, ('valor', 'juros', 'multa', 'correcao', 'projetado'), layout)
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
                chave = (u.id, atual['sacado'], mes[0], vencimento) + (
                    (descricao[0],) if layout.boleto_por_natureza else ())
                dados = boletos.setdefault(chave, {'unidade': u, 'sacado': atual['sacado'], 'mes_ref': mes[0],
                                                   'vencimento': vencimento, 'itens': [], 'cabecalho': atual['cabecalho']})
                dados['itens'].append(item)
        if fase not in (('resumo', 'fechamento') if layout.acordos else ('resumo',)):
            falha('FECHAMENTO_GERAL_AUSENTE')
        if set(resumo) != set(natureza_valor) or any(
                resumo[n] != (natureza_valor[n], natureza_proj[n]) for n in resumo):
            falha('RESUMO_POR_NATUREZA_DIVERGENTE')
        if layout.contagens:
            if contagens.get('Total de Unidades Inadimplentes') != len(unidades):
                falha('CONTAGEM_DE_UNIDADES_DIVERGENTE')
        elif contagens:
            falha('CONTAGEM_INESPERADA')
        if quantidades.get('Quantidade de contas inadimplentes:', lancamentos) != lancamentos:
            falha('QUANTIDADE_DE_LANCAMENTOS_DIVERGENTE')
        if layout.total_resumo and total_resumo != (geral['valor'], geral['projetado']):
            falha('TOTAL_DO_RESUMO_DIVERGENTE')
        separadas = contagens.get('Total Unid. Inadimplentes (separando vinculadas)')
        sacados = contagens.get('Total de Sacados / Pessoas Inadimplentes')
        notas.append(RessalvaLeitura(codigo='C21_FECHAMENTO_RECONCILIADO', gravidade='informativo', origens=(origem_total,),
            valores_originais=(json.dumps({'lancamentos': lancamentos, 'unidades': len(unidades),
                'unidades_separando_vinculadas': separadas, 'vinculadas_lidas': vinculadas_total,
                'sacados_informados': sacados, 'sacados_distintos_lidos': len({n for v in sacados_por_unidade.values() for n in v}),
                'valor': str(geral['valor']), 'projetado': str(geral['projetado']),
                'emissao': emissao.isoformat(), 'data_base': data_base.isoformat(), 'paginacao': layout.nome}
                | ({'acordos': len({(k[0], k[2]) for k in acordos}), 'parcelas_de_acordo_a_vencer': len(acordos),
                    'unidades_com_acordo': len(ac_unidades), 'valor_acordos': str(ac_geral),
                    'quantidades_impressas': quantidades} if layout.acordos else {}),
                ensure_ascii=False),)))
        # Acordos por unidade: (número, total de parcelas) -> menor parcela a vencer impressa.
        acordos_unidade = defaultdict(dict)
        for (uid, _, acordo, parcela, _), dados in acordos.items():
            numero, total = parcela.split('/')
            atual_min = acordos_unidade[uid].get((acordo, total))
            acordos_unidade[uid][(acordo, total)] = min(numero, atual_min) if atual_min else numero
        lista = []
        repeticoes = Counter()
        for (uid, sacado, mes_ref, vencimento, *natureza), dados in boletos.items():
            itens = dados['itens']
            mm, aaaa = mes_ref.split('/')
            chave = (uid, sacado, mes_ref, vencimento.isoformat(), *natureza)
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
            marcas = [PARCELA_NA_NATUREZA.fullmatch(i['natureza']) for i in itens]
            if layout.acordos and any(marcas):
                # Parcela vencida de acordo: todos os componentes com a mesma "(NN/MM)" e um único acordo da
                # unidade, na seção ACORDOS, com MM parcelas e a vencer só depois de NN. Senão, sem comprovação.
                pares = {(m[1], m[2]) for m in marcas if m}
                candidatos = [(a, total) for (a, total), menor in acordos_unidade.get(uid, {}).items()
                              if len(pares) == 1 and total == next(iter(pares))[1] and menor > next(iter(pares))[0]]
                if all(marcas) and len(pares) == 1 and len(candidatos) == 1:
                    notas.append(RessalvaLeitura(codigo='C21_PARCELA_DE_ACORDO_VENCIDA_RETIDA', gravidade='critico',
                        registro_id=rid, origens=origens[:1],
                        valores_originais=(candidatos[0][0], '/'.join(next(iter(pares))))))
                else:
                    notas.append(RessalvaLeitura(codigo='C21_PARCELA_SEM_ACORDO_COMPROVADO_RETIDA', gravidade='critico',
                        registro_id=rid, origens=origens[:1], valores_originais=tuple(i['natureza'] for i in itens)))
        for (uid, sacado, acordo, parcela, vencimento), dados in acordos.items():
            itens = dados['itens']
            rid = id_estavel('boleto_condominio21_acordo', uid, sacado, acordo, parcela, vencimento.isoformat())
            identificador = f'c21_{len(lista) + 1:06d}:{rid.split(":", 1)[1]}'
            origens = tuple(i['origem'] for i in itens)
            ocorrencia_codigo, codigos = Counter(), []
            for i in itens:
                base = codigo_natureza(i['natureza'])
                ocorrencia_codigo[base] += 1
                codigos.append(base if ocorrencia_codigo[base] == 1 else f'{base}_{ocorrencia_codigo[base]}')
            # Mês Ref da parcela de acordo não comprova competência de cota: fica só na auditoria.
            lista.append(Boleto(id=rid, identificador=identificador, condominio_id=contexto.condominio_id, unidade_id=uid,
                vencimento=vencimento, competencia=None, emissao=emissao,
                composicao=Composicao(total_original=sum((i['valor'] for i in itens), Decimal(0)), itens=tuple(
                    ItemComposicao(codigo=c, valor=i['valor'], origem=i['origem'],
                                   descricao_original=i['natureza']) for c, i in zip(codigos, itens))),
                juros=Decimal(0), multa=Decimal(0), correcao=Decimal(0), origens=origens))
            original = {'unidade_cabecalho': dados['cabecalho'], 'sacado': sacado, 'mes_ref': dados['mes_ref'],
                        'vencimento': vencimento.isoformat(), 'ordem': len(lista), 'secao': 'acordos',
                        'acordo': acordo, 'parcela': parcela, 'cobranca': dados['cobranca'],
                        'componentes': [{'natureza': i['natureza'], 'valor': str(i['valor'])} for i in itens]}
            notas.append(RessalvaLeitura(codigo='C21_LANCAMENTO_ORIGINAL', gravidade='informativo', registro_id=rid,
                origens=origens[:1], valores_originais=(json.dumps(original, ensure_ascii=False),)))
            notas.append(RessalvaLeitura(codigo='C21_PARCELA_DE_ACORDO_RETIDA', gravidade='critico', registro_id=rid,
                origens=origens[:1], valores_originais=(acordo, parcela)))
        for uid, nomes in sacados_por_unidade.items():
            if len(nomes) > 1:
                notas.append(RessalvaLeitura(codigo='C21_SACADOS_DISTINTOS_NA_UNIDADE', gravidade='informativo',
                    registro_id=uid, origens=(pessoas[uid].origem,), valores_originais=tuple(nomes)))
        if vetorial and pdf_vetorial.eh_texto_vetorial(conteudo):
            notas.append(RessalvaLeitura(codigo='C21_TEXTO_VETORIAL_DECODIFICADO', gravidade='informativo',
                origens=(lista[0].origens[0],) if lista else (), valores_originais=(pdf_vetorial.alfabeto()[0],)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas.values()), boletos=tuple(lista),
                            ressalvas=tuple(notas))


def originais(lote):
    resultado = {r.registro_id: json.loads(r.valores_originais[0]) for r in lote.ressalvas
                 if r.codigo == 'C21_LANCAMENTO_ORIGINAL'}
    if set(resultado) != {b.id for b in lote.boletos}:
        falha('PROVENIENCIA_INCOMPLETA')
    return resultado
