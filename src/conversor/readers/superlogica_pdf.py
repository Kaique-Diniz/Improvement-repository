"""Superlógica impresso em PDF: W002D "Inadimplência com composição para cobrança (detalhado)" e
W045A "Contatos das unidades" (BERVEL, Reserva Marajoara Park).

Identidade: rodapé da primeira página "W002D <nome> (<código>)" / "W045A <nome> (<código>)";
nome do arquivo não comprova nada. Todas as páginas trazem "Página n de N".

W002D: cabeçalho por unidade ("021 1 CASTANHEIRA - NOME": unidade, bloco impresso, nome),
cabeçalho de colunas (repetido no topo de cada página, sem repetir a unidade), um lançamento
por linha (vencimento, competência, código da cobrança, descrição, valor, juros, multa,
atualização, honorários e total) e total por unidade. Lançamentos com o mesmo código formam
uma cobrança (boleto); a descrição de cada lançamento é preservada como componente. Valor é o
original; encargos ficam separados; cada linha e cada total de unidade são conferidos.
Não há fechamento geral impresso: a completude é a paginação contínua e os totais por unidade.

W002C "Inadimplência com composição (detalhado)" (Litorânea Gestão, Parque Sun Valley): mesmas colunas do
W002D, sem "Página n de N" (completude pelos totais por unidade, pelo cabeçalho de colunas repetido e pela mesma
emissão "Emitido em" em todas as páginas), unidade "0303 01 - NOME" (número e bloco numéricos), filtro sem
"Cobranças vencidas até", e seção final "Acordos em andamento" (parcelas de acordo por unidade, total por unidade e
fechamento "N cobranças de N acordos de N unidades"), lida, reconciliada e preservada só na auditoria. Sem
vocabulário validado de encargos e acordos no W002C, cobrança com mais de uma descrição fica retida com alerta
crítico (valor original não separável de encargos com segurança); descrição única vale como valor original.
O W045A da mesma administradora também sai sem paginação e sem filtro; a unidade é "0303 01" ou "LOJA 01"
(primeiro termo = unidade, segundo = bloco, como no W002C), sem equivalência presumida.

W045A: uma linha por contato (unidade só no primeiro contato da unidade; telefones na linha
seguinte ao nome; endereço em duas linhas; vários e-mails); "Total de Contatos: N" confere a
contagem. Só o Proprietário com unidade comprovada vira contato da unidade (documento como
evidência da unidade, como no 045A em XLSX); demais papéis ficam preservados sem associação.

W045A da Euro Condomínios (Edifício Bougainville, variante "euro"): identidade "W045A <nome> (<código>)" no topo
da primeira página, sem linha de filtro, colunas sem "Fração", unidade de 4 dígitos sem bloco ("0101"; bloco
vazio, sem equivalência presumida), "n de N" no canto inferior e o mesmo bloco de rodapé (nome, endereço e
telefone impressos) em todas as páginas, conferido e preservado na auditoria. A inadimplência dessa variante vem
do portal da administradora (readers/euro_inadimplencia_pdf.py). Acqua Verano: mesma variante com a coluna final
"Entrada" (data, preservada na auditoria; não é fração nem identifica a unidade) e unidade "NNNN TNN" (número e torre
impressos), perfil com "euro_w045a_entrada".
"""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re

from pypdf import PdfReader

from conversor.adapters.document_probe import LimitesSondagem
from conversor.domain.canonical import (Boleto, Composicao, Contato, Endereco, EvidenciaDocumento, ItemComposicao,
                                        LoteCanonico, Origem, Pessoa, RessalvaLeitura, Telefone)
from conversor.domain.documents import CONTATO_UNIDADE
from conversor.domain.recognition import normalizar_assinatura
from .contact_segments import segmentar_emails
from .passaredo_cadastro import normalizar_documento
from .superlogica_xlsx import DINHEIRO, MONETARIOS, unidade_canonica
from .text_support import ErroLeitura, dinheiro_brl, id_estavel

FORMATO = 'superlogica_w002d_pdf_v1'
FORMATO_CONTATOS = 'superlogica_w045a_pdf_v1'
FORMATO_C = 'superlogica_w002c_pdf_v1'
FORMATO_CONTATOS_SEM_PAGINACAO = 'superlogica_w045a_sem_paginacao_pdf_v1'
FORMATO_CONTATOS_EURO = 'superlogica_w045a_euro_pdf_v1'
IDENTIDADE = re.compile(r'(W002D|W002C|W045A) (\S.*?) \(([0-9]+)\)')
TITULOS = {'W002D': 'Inadimplência com composição para cobrança (detalhado)', 'W045A': 'Contatos das unidades',
           'W002C': 'Inadimplência com composição (detalhado)'}
# Variante sem paginação (Litorânea Gestão): inadimplência W002C e contatos W045A.
VARIANTE_SEM_PAGINACAO = 'w002c_sem_paginacao'
# Variante Euro Condomínios: inadimplência do portal da administradora e contatos W045A sem Fração.
VARIANTE_EURO = 'euro'
PAGINA_EURO = re.compile(r'([0-9]+) de ([0-9]+)')
RODAPE_EURO = 65.0
COLUNAS_CONTATOS_EURO = ('Unidade', 'Nome/Telefone/Celular', 'Tipo', 'Endereço', 'CPF/CNPJ', 'E-mail')
UNIDADE_CONTATO_EURO = re.compile(r'([0-9]{4})()')
UNIDADE_CONTATO_EURO_TORRE = re.compile(r'([0-9]{4}) ([A-Z][0-9]{2})')
EMISSAO = re.compile(r'Emitido em [0-9]{2}/[0-9]{2}/[0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2}')
FILTRO_C = re.compile(r'Valores atualizados até ([0-9]{2}/[0-9]{2}/[0-9]{4}); (.*)')
CABECA_C = re.compile(r'([0-9]{4}) ([0-9]{2}) - (\S.*)')
UNIDADE_CONTATO_C = re.compile(r'([0-9]{4}|LOJA) ([0-9]{2})')
COLUNAS_ACORDOS = ('Acordo', 'Cód', 'Vencimento', 'Descrição', 'Parcela', 'Valor')
FECHAMENTO_ACORDOS = re.compile(r'([0-9]+) Total ([0-9.]+,[0-9]{2}) cobranças de ([0-9]+) acordos de ([0-9]+) unidades')
COLUNAS = ('Venc.', 'Comp.', 'Cód.', 'Descrição', 'Valor', 'Juros', 'Multa', 'Atualiz.', 'Honor.', 'Total')
COLUNAS_CONTATOS = ('Unidade', 'Nome/Telefone/Celular', 'Tipo', 'Endereço', 'CPF/CNPJ', 'E-mail', 'Fração')
PAGINA = re.compile(r'Página ([0-9]+) de ([0-9]+)')
FILTRO = re.compile(r'Valores atualizados até ([0-9]{2}/[0-9]{2}/[0-9]{4}); Cobranças vencidas até ([0-9]{2}/[0-9]{2}/[0-9]{4}); (.*)')
CABECA = re.compile(r'([0-9]{1,4}) ([0-9]{1,2} [A-ZÀ-Ü]+(?: [A-ZÀ-Ü]+)*) - (\S.*)')
UNIDADE_CONTATO = re.compile(r'([0-9]{1,4}) ([0-9]{1,2} [A-ZÀ-Ü]+(?: [A-ZÀ-Ü]+)*)')
PAPEIS = frozenset({'Proprietário', 'Residente', 'Inquilino', 'Locatário', 'Responsável', 'Morador', 'Procurador',
                    'Cônjuge', 'Dependente', 'Imobiliária', 'Outro'})
MESMA_LINHA = 0.6
# Lançamentos de encargo cobrados como linha própria da cobrança (reemissão): o valor impresso
# na coluna Valor é juros/multa/atualização, não valor original. Só estas descrições exatas.
ENCARGOS_LANCADOS = {'Juros Moratórios': 'juros', 'Multas': 'multa', 'Atualização Monetária': 'atualizacao'}
# Parcela de acordo: o valor da dívida é só "Acordos Extrajudiciais"; honorários e custas lançados no
# mesmo boleto ficam fora do valor e preservados na auditoria (decisão do responsável, 14/12/2026,
# Reserva Marajoara Park, conforme o template de dezembro).
ACORDO = 'Acordos Extrajudiciais'
ACESSORIOS_DE_ACORDO = frozenset({'Honorário Administrativo Acordo Extrajudicial', 'Honorários Advocatícios',
                                  'Custas Processuais'})
RODAPE = 40.0


def falha(codigo, pagina=None):
    raise ErroLeitura('SL_PDF_' + codigo, pagina=pagina)


def _partes(conteudo):
    """[(página, ((texto, x, y), ...))]; limites de sondagem e geometria positiva."""
    limites = LimitesSondagem()
    if not conteudo.startswith(b'%PDF-') or len(conteudo) > limites.bytes_arquivo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        pdf = PdfReader(BytesIO(conteudo), strict=True)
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
                t = ' '.join(texto.replace('\r', ' ').replace('\n', ' ').split())
                if t:
                    x = tm[4]*cm[0]+tm[5]*cm[2]+cm[4]
                    y = tm[4]*cm[1]+tm[5]*cm[3]+cm[5]
                    if x < 0 or y < 0:
                        raise ErroLeitura('SL_PDF_GEOMETRIA_INCOMPATIVEL', pagina=pi)
                    partes.append((t, x, y))
            caracteres += len(pagina.extract_text(visitor_text=visitor) or '')
            if caracteres > limites.caracteres:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            paginas.append((tuple(partes), float(pagina.mediabox.height)))
        return paginas
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None


def identificar(conteudo):
    """(relatório, nome impresso, código) do rodapé da primeira página; nada além disso."""
    paginas = _partes(conteudo)
    achados = [(pi, m) for pi, (partes, _) in enumerate(paginas, 1) for t, _, _ in partes
               if (m := IDENTIDADE.fullmatch(t))]
    if len(achados) != 1 or achados[0][0] != 1:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    m = achados[0][1]
    if not any(t == TITULOS[m[1]] for t, _, _ in paginas[0][0]):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    return m[1], ' '.join(m[2].split()), m[3]


class _Documento:
    """Corpo das páginas em linhas (y decrescente), sem moldura; paginação e identidade conferidas."""

    def __init__(self, conteudo, relatorio, nome_impresso, codigo_relatorio, paginado=True, euro=False):
        self.digest = sha256(conteudo).hexdigest()
        paginas = _partes(conteudo)
        rel, nome, codigo = identificar(conteudo)
        if rel != relatorio:
            falha('RELATORIO_DE_OUTRO_PAPEL')
        if (' '.join(nome.split()).casefold(), codigo) != (' '.join(nome_impresso.split()).casefold(), codigo_relatorio):
            falha('IDENTIDADE_DIVERGENTE', 1)
        self.linhas = []
        total = len(paginas)
        emissoes, rodapes = set(), set()
        for pi, (partes, altura) in enumerate(paginas, 1):
            rodape = [p for p in partes if p[2] < (RODAPE_EURO if euro else RODAPE)]
            topo = [p for p in partes if p[2] > altura - 20]
            numeros = [m for t, _, _ in rodape if (m := (PAGINA_EURO if euro else PAGINA).fullmatch(t))]
            if euro:
                # "n de N" e o mesmo bloco impresso em todas as páginas; a identidade só no topo da primeira.
                if len(numeros) != 1 or (int(numeros[0][1]), int(numeros[0][2])) != (pi, total):
                    falha('PAGINACAO_INCOMPLETA', pi)
                rodapes.add(tuple(t for t, _, _ in sorted(rodape, key=lambda p: (-p[2], p[1])) if not PAGINA_EURO.fullmatch(t)))
                identidades = [p for p in partes if IDENTIDADE.fullmatch(p[0])]
                if len(identidades) != (pi == 1):
                    falha('IDENTIDADE_FORA_DO_TOPO', pi)
                topo = identidades
            elif paginado and (len(numeros) != 1 or (int(numeros[0][1]), int(numeros[0][2])) != (pi, total)):
                falha('PAGINACAO_INCOMPLETA', pi)
            if not paginado:
                # Sem "Página n de N": cada página traz a mesma emissão no topo (mesma impressão), nada mais.
                if numeros or any(PAGINA.search(t) for t, _, _ in partes):
                    falha('PAGINACAO_INESPERADA', pi)
                if len(topo) != 1 or not EMISSAO.fullmatch(topo[0][0]):
                    falha('EMISSAO_AUSENTE', pi)
                emissoes.add(topo[0][0])
            corpo = sorted((p for p in partes if p not in rodape and p not in topo), key=lambda p: (-p[2], p[1]))
            if not corpo:
                falha('PAGINA_SEM_CONTEUDO', pi)
            grupo = []
            for p in corpo:
                if grupo and abs(grupo[0][2] - p[2]) > MESMA_LINHA:
                    self.linhas.append((pi, grupo[0][2], tuple(sorted(grupo, key=lambda q: q[1]))))
                    grupo = []
                grupo.append(p)
            self.linhas.append((pi, grupo[0][2], tuple(sorted(grupo, key=lambda q: q[1]))))
        if len(emissoes) > 1:
            falha('EMISSOES_DIVERGENTES')
        if euro and (len(rodapes) != 1 or not next(iter(rodapes))):
            falha('RODAPE_DIVERGENTE')
        self.rodape = next(iter(rodapes)) if euro else ()
        self.emissao = next(iter(emissoes), None)
        if not self.linhas or self.linhas[0][2][0][0] != TITULOS[relatorio]:
            falha('TITULO_INVALIDO', 1)

    def origem(self, contexto, formato, pagina, y, data_base=None):
        return Origem(arquivo_id=contexto.arquivo_id, sha256=self.digest, leitor_versao=contexto.leitor_versao or formato + '@1',
                      pagina=pagina, identificador=f'p{pagina}_y{int(round(y))}', data_fonte=data_base)


def _brl(valor):
    return f'{valor:,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')


def _bandas(cabecalho):
    """Limites entre colunas pelos pontos médios do início dos títulos."""
    xs = [p[1] for p in cabecalho]
    return [(a + b) / 2 for a, b in zip(xs, xs[1:])]


def _coluna(x, limites):
    return sum(x >= v for v in limites)


class LeitorSuperlogicaW002D:
    formato_id = FORMATO
    RELATORIO = 'W002D'
    CABECA = CABECA
    PAGINADO = True

    def __init__(self, nome_impresso, codigo_relatorio):
        self.nome_impresso, self.codigo_relatorio = nome_impresso, codigo_relatorio

    def _data_base(self, filtro):
        m = FILTRO.fullmatch(filtro)
        if m is None:
            falha('DATA_BASE_INVALIDA', 1)
        data_base = datetime.strptime(m[1], '%d/%m/%Y').date()
        if datetime.strptime(m[2], '%d/%m/%Y').date() != data_base:
            falha('DATA_BASE_INVALIDA', 1)
        return data_base

    def ler(self, conteudo, *, contexto):
        doc = _Documento(conteudo, self.RELATORIO, self.nome_impresso, self.codigo_relatorio, self.PAGINADO)
        linhas = doc.linhas
        if len(linhas) < 2 or len(linhas[1][2]) != 1:
            falha('DATA_BASE_INVALIDA', 1)
        filtro = linhas[1][2][0][0]
        data_base = self._data_base(filtro)
        FORMATO = self.formato_id

        def origem(pi, y):
            return doc.origem(contexto, FORMATO, pi, y, data_base)

        unidades, pessoas, notas, cobrancas = {}, {}, [], {}
        notas.append(RessalvaLeitura(codigo='SL_PDF_FILTRO_DO_RELATORIO', gravidade='informativo',
                                     origens=(origem(1, linhas[1][1]),), valores_originais=(filtro,)))
        limites, atual, acordos = None, None, None
        for i, (pi, y, partes) in enumerate(linhas[2:], 2):
            textos = tuple(p[0] for p in partes)
            if self.RELATORIO == 'W002C' and textos == ('Acordos em andamento',):
                if atual is not None:
                    falha('UNIDADE_SEM_TOTAL', pi)
                acordos = (pi, y, linhas[i + 1:])
                break
            if textos == COLUNAS:
                if limites is None:
                    limites = _bandas(partes)
                elif any(abs(a - b) > 2 for a, b in zip(limites, _bandas(partes))):
                    falha('COLUNAS_DESLOCADAS', pi)
                if atual is None or atual['estado'] not in ('cabecalho', 'lancamentos'):
                    falha('CABECALHO_FORA_DE_SEQUENCIA', pi)
                if atual['estado'] == 'lancamentos' and atual['pagina'] == pi:
                    falha('CABECALHO_FORA_DE_SEQUENCIA', pi)
                atual['estado'], atual['pagina'] = 'lancamentos', pi
                continue
            cab = self.CABECA.fullmatch(textos[0]) if len(partes) == 1 else None
            if cab:
                if atual is not None:
                    falha('UNIDADE_SEM_TOTAL', pi)
                o = origem(pi, y)
                numero, bloco, nome = cab[1], cab[2], ' '.join(cab[3].split())
                u = unidade_canonica(bloco, numero, contexto, o)
                if u.id in unidades:
                    falha('UNIDADE_REPETIDA', pi)
                unidades[u.id] = u
                pessoas[u.id] = Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(nome)), unidade_id=u.id,
                                       nome=nome, relacao_unidade='titular_informado_na_fonte', origem=o)
                notas.append(RessalvaLeitura(codigo='SL_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                                             origens=(o,), valores_originais=(textos[0],)))
                atual = {'unidade': u, 'estado': 'cabecalho', 'pagina': pi,
                         'soma': dict.fromkeys(MONETARIOS, Decimal(0)), 'qtd': 0}
                continue
            if limites is None or atual is None or atual['estado'] != 'lancamentos':
                falha('LANCAMENTO_FORA_DE_SEQUENCIA', pi)
            celulas = {}
            for p in partes:
                c = _coluna(p[1], limites)
                if c in celulas:
                    falha('CELULAS_SOBREPOSTAS', pi)
                celulas[c] = p[0]
            valores = tuple(celulas.get(i, '') for i in range(10))
            if not all(DINHEIRO.fullmatch(v) for v in valores[4:9]):
                falha('VALOR_INVALIDO', pi)
            v = dict(zip(MONETARIOS, map(dinheiro_brl, valores[4:9])))
            v['total'] = v['principal'] + v['juros'] + v['multa'] + v['atualizacao'] + v['honorarios']
            if DINHEIRO.fullmatch(valores[9]):
                if dinheiro_brl(valores[9]) != v['total']:
                    falha('TOTAL_DO_LANCAMENTO_DIVERGENTE', pi)
            elif re.fullmatch(r'[0-9][0-9.]*,[0-9]?', valores[9]) and _brl(v['total']).startswith(valores[9]):
                # A coluna Total sai cortada na impressão quando o número não cabe na célula
                # ("123.456,7"): só é aceita se for prefixo exato da soma das colunas conferidas.
                notas.append(RessalvaLeitura(codigo='SL_PDF_TOTAL_CORTADO_NA_IMPRESSAO', gravidade='informativo',
                    origens=(origem(pi, y),), valores_originais=(valores[9], _brl(v['total']))))
            else:
                falha('VALOR_INVALIDO', pi)
            if valores[:4] == ('Total', '', '', ''):
                if not atual['qtd'] or v != atual['soma']:
                    falha('TOTAL_UNIDADE_DIVERGENTE', pi)
                notas.append(RessalvaLeitura(codigo='SL_TOTAL_UNIDADE_RECONCILIADO', gravidade='informativo',
                    registro_id=atual['unidade'].id, origens=(origem(pi, y),), valores_originais=(valores[4], valores[9])))
                atual = None
                continue
            try:
                vencimento = datetime.strptime(valores[0], '%d/%m/%y').date()
            except ValueError:
                falha('VENCIMENTO_INVALIDO', pi)
            if not re.fullmatch(r'(0[1-9]|1[0-2])/[0-9]{4}', valores[1]):
                falha('COMPETENCIA_INVALIDA', pi)
            if not re.fullmatch(r'[0-9]{1,12}', valores[2]) or not valores[3]:
                falha('CODIGO_OU_DESCRICAO_INVALIDO', pi)
            for k in MONETARIOS:
                atual['soma'][k] += v[k]
            atual['qtd'] += 1
            codigo = valores[2]
            c = cobrancas.setdefault(codigo, {'unidade': atual['unidade'].id, 'vencimento': vencimento, 'lancamentos': []})
            if c['unidade'] != atual['unidade'].id or c['vencimento'] != vencimento:
                falha('CODIGO_DE_COBRANCA_INCONSISTENTE', pi)
            c['lancamentos'].append((valores, v, origem(pi, y)))
        if atual is not None:
            falha('UNIDADE_SEM_TOTAL', len({l[0] for l in linhas}))
        if not cobrancas:
            falha('SEM_LANCAMENTOS')
        boletos = []
        for codigo, c in cobrancas.items():
            lanc = c['lancamentos']
            soma = {k: sum((v[k] for _, v, _ in lanc), Decimal(0)) for k in MONETARIOS}
            if self.RELATORIO == 'W002C' and len({valores[3] for valores, _, _ in lanc}) > 1:
                # Sem vocabulário validado de encargos/acordos no W002C: não separa original de encargo.
                notas.append(RessalvaLeitura(codigo='SL_PDF_W002C_COMPOSICAO_MISTA_NAO_VALIDADA', gravidade='critico',
                    registro_id=id_estavel('boleto_superlogica', contexto.condominio_id, codigo),
                    origens=tuple(o for _, _, o in lanc), valores_originais=tuple(valores[3] for valores, _, _ in lanc)))
            de_acordo = self.RELATORIO == 'W002D' and any(valores[3] == ACORDO for valores, _, _ in lanc)
            acessorios = [(valores, v, o) for valores, v, o in lanc if de_acordo and valores[3] in ACESSORIOS_DE_ACORDO]
            encargos = ENCARGOS_LANCADOS if self.RELATORIO == 'W002D' else {}
            originais = [(valores, v, o) for valores, v, o in lanc
                         if valores[3] not in encargos and (valores, v, o) not in acessorios]
            if not originais:
                falha('COBRANCA_SEM_VALOR_ORIGINAL', lanc[0][2].pagina)
            soma['principal'] = sum((v['principal'] for _, v, _ in originais), Decimal(0))
            for valores, v, _ in lanc:
                if valores[3] in encargos:
                    soma[encargos[valores[3]]] += v['principal']
            competencias = {valores[1] for valores, _, _ in originais}
            bid = id_estavel('boleto_superlogica', contexto.condominio_id, codigo)
            itens = tuple(ItemComposicao(codigo=f'lancamento_{i}', valor=v['principal'], origem=o,
                                         descricao_original=valores[3]) for i, (valores, v, o) in enumerate(originais, 1))
            if acessorios:
                notas.append(RessalvaLeitura(codigo='SL_PDF_HONORARIOS_E_CUSTAS_DO_ACORDO_FORA_DO_VALOR', gravidade='informativo',
                    registro_id=bid, origens=tuple(o for _, _, o in acessorios),
                    valores_originais=tuple(f'{valores[3]}: {valores[4]}' for valores, _, _ in acessorios)))
            avulsos = [valores for valores, _, _ in originais if self.RELATORIO == 'W002D' and valores[3] in ACESSORIOS_DE_ACORDO]
            if avulsos:
                notas.append(RessalvaLeitura(codigo='SL_PDF_HONORARIO_OU_CUSTA_FORA_DE_ACORDO', registro_id=bid,
                    origens=tuple(o for valores, _, o in originais if valores[3] in ACESSORIOS_DE_ACORDO),
                    valores_originais=tuple(f'{v[3]}: {v[4]}' for v in avulsos)))
            if any(valores[3] in encargos for valores, _, _ in lanc):
                notas.append(RessalvaLeitura(codigo='SL_PDF_ENCARGO_LANCADO_SEPARADO_DO_ORIGINAL', gravidade='informativo',
                    registro_id=bid, origens=tuple(o for valores, _, o in lanc if valores[3] in ENCARGOS_LANCADOS),
                    valores_originais=tuple(f'{valores[3]}: {valores[4]}' for valores, _, _ in lanc if valores[3] in ENCARGOS_LANCADOS)))
            competencia = None
            if len(competencias) == 1:
                mm, aaaa = next(iter(competencias)).split('/')
                competencia = f'{aaaa}-{mm}'
            else:
                notas.append(RessalvaLeitura(codigo='SL_PDF_COMPETENCIAS_DIVERGENTES_NA_COBRANCA', registro_id=bid,
                                             origens=tuple(o for _, _, o in lanc), valores_originais=tuple(sorted(competencias))))
            boletos.append(Boleto(id=bid, identificador=codigo, condominio_id=contexto.condominio_id, unidade_id=c['unidade'],
                vencimento=c['vencimento'], competencia=competencia, emissao=data_base,
                composicao=Composicao(total_original=soma['principal'], itens=itens),
                juros=soma['juros'], multa=soma['multa'], correcao=soma['atualizacao'],
                origens=tuple(o for _, _, o in lanc)))
            notas.append(RessalvaLeitura(codigo='SL_LANCAMENTO_ORIGINAL', gravidade='informativo', registro_id=bid,
                origens=tuple(o for _, _, o in lanc), valores_originais=tuple(
                    json.dumps(dict(zip(COLUNAS, valores)), ensure_ascii=False) for valores, _, _ in lanc)))
        notas.append(RessalvaLeitura(codigo='SL_PDF_SEM_FECHAMENTO_GERAL', gravidade='informativo', origens=(origem(1, linhas[0][1]),),
            valores_originais=(json.dumps({'unidades': len(unidades), 'cobrancas': len(boletos), 'data_base': data_base.isoformat(),
                                           'principal': str(sum((b.composicao.total_original for b in boletos), Decimal(0)))}),)))
        if self.RELATORIO == 'W002C':
            notas.append(RessalvaLeitura(codigo='SL_PDF_SEM_PAGINACAO', gravidade='informativo', origens=(origem(1, linhas[0][1]),),
                valores_originais=(doc.emissao,)))
            if acordos is None:
                falha('SECAO_DE_ACORDOS_AUSENTE')
            self._acordos(acordos, unidades, pessoas, notas, contexto, origem)
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas.values()), boletos=tuple(boletos),
                            ressalvas=tuple(notas))


class LeitorSuperlogicaW002C(LeitorSuperlogicaW002D):
    formato_id = FORMATO_C
    RELATORIO = 'W002C'
    CABECA = CABECA_C
    PAGINADO = False

    def _data_base(self, filtro):
        m = FILTRO_C.fullmatch(filtro)
        if m is None or 'Cobranças vencidas até' in filtro:
            falha('DATA_BASE_INVALIDA', 1)
        return datetime.strptime(m[1], '%d/%m/%Y').date()

    def _acordos(self, acordos, unidades, pessoas, notas, contexto, origem):
        """Parcelas de acordo em andamento: lidas, reconciliadas e preservadas; nunca viram dívida."""
        pi0, y0, linhas = acordos
        limites, atual, grupos, fechamento = None, None, [], []
        for pi, y, partes in linhas:
            textos = tuple(p[0] for p in partes)
            if fechamento or (atual is None and grupos and textos[0] != 'Total' and not self.CABECA.fullmatch(textos[0])):
                fechamento.append(' '.join(textos))
                continue
            if textos == COLUNAS_ACORDOS:
                if atual is None or atual['estado'] not in ('cabecalho', 'parcelas'):
                    falha('CABECALHO_FORA_DE_SEQUENCIA', pi)
                if limites is None:
                    limites = _bandas(partes)
                elif any(abs(a - b) > 2 for a, b in zip(limites, _bandas(partes))):
                    falha('COLUNAS_DESLOCADAS', pi)
                atual['estado'] = 'parcelas'
                continue
            cab = self.CABECA.fullmatch(textos[0]) if len(partes) == 1 else None
            if cab:
                if atual is not None:
                    falha('UNIDADE_SEM_TOTAL', pi)
                atual = {'cab': cab, 'texto': textos[0], 'o': origem(pi, y), 'estado': 'cabecalho', 'linhas': [], 'soma': Decimal(0)}
                continue
            if atual is None or atual['estado'] != 'parcelas':
                falha('ACORDO_FORA_DE_SEQUENCIA', pi)
            if textos[0] == 'Total':
                if len(partes) != 2 or not DINHEIRO.fullmatch(textos[1]) or dinheiro_brl(textos[1]) != atual['soma'] or not atual['linhas']:
                    falha('TOTAL_DE_ACORDO_DIVERGENTE', pi)
                atual['total'] = textos[1]
                grupos.append(atual)
                atual = None
                continue
            celulas = {}
            for p in partes:
                c = _coluna(p[1], limites)
                if c in celulas:
                    falha('CELULAS_SOBREPOSTAS', pi)
                celulas[c] = p[0]
            valores = tuple(celulas.get(i, '') for i in range(6))
            if (not re.fullmatch(r'[0-9]{1,8}', valores[0]) or not re.fullmatch(r'[0-9]{1,12}', valores[1])
                    or not re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}', valores[2]) or not valores[3]
                    or not re.fullmatch(r'Parcela [0-9]+ de [0-9]+', valores[4]) or not DINHEIRO.fullmatch(valores[5])):
                falha('PARCELA_DE_ACORDO_INVALIDA', pi)
            atual['soma'] += dinheiro_brl(valores[5])
            atual['linhas'].append(valores)
        if atual is not None or not grupos:
            falha('ACORDO_SEM_TOTAL', pi0)
        m = FECHAMENTO_ACORDOS.fullmatch(' '.join(fechamento))
        cobrancas = {l[1] for g in grupos for l in g['linhas']}
        numeros = {l[0] for g in grupos for l in g['linhas']}
        if (m is None or int(m[1]) != len(cobrancas) or int(m[3]) != len(numeros) or int(m[4]) != len(grupos)
                or dinheiro_brl(m[2]) != sum((g['soma'] for g in grupos), Decimal(0))):
            falha('FECHAMENTO_DE_ACORDOS_DIVERGENTE', pi0)
        for g in grupos:
            cab, o = g['cab'], g['o']
            u = unidade_canonica(cab[2], cab[1], contexto, o)
            unidades.setdefault(u.id, u)
            nome = ' '.join(cab[3].split())
            pessoas.setdefault(u.id, Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(nome)), unidade_id=u.id,
                                            nome=nome, relacao_unidade='titular_informado_na_fonte', origem=o))
            notas.append(RessalvaLeitura(codigo='SL_PDF_ACORDO_EM_ANDAMENTO_PRESERVADO', gravidade='informativo',
                registro_id=u.id, origens=(o,), valores_originais=(g['texto'],) + tuple(
                    json.dumps(dict(zip(COLUNAS_ACORDOS, l)), ensure_ascii=False) for l in g['linhas']) + ('Total ' + g['total'],)))
        notas.append(RessalvaLeitura(codigo='SL_PDF_FECHAMENTO_DE_ACORDOS_RECONCILIADO', gravidade='informativo',
                                     origens=(origem(pi0, y0),), valores_originais=(m[0],)))


def _telefones(texto, separados=False):
    """"+55 11 12345678 (+55 11987654321;+55 11 912345678)": fixo e celulares; "+55" sozinho é vazio.
    ``separados`` (variante Euro): fora dos parênteses, ";" também separa números ("+55 67...;+55 67...")."""
    m = re.fullmatch(r'(.*?)\s*\((.*)\)', texto)
    brutos = ([m[1]] + m[2].split(';')) if m else [texto]
    if separados:
        brutos = [b for bruto in ([m[1]] if m else [texto]) for b in bruto.split(';')] + (m[2].split(';') if m else [])
    lidos, invalidos = [], []
    for b in brutos:
        d = re.sub(r'\D', '', b)
        if re.fullmatch(r'\+55[0-9 ]*', b.strip()) and d.startswith('55'):
            d = d[2:]
        if not d:
            continue
        if len(d) in (10, 11) and d[0] != '0':
            lidos.append((d[:2], d[2:]))
        elif len(d) in (8, 9):
            lidos.append(('', d))
        else:
            invalidos.append(b.strip())
    return lidos, invalidos


def _endereco(linhas, cep_com_hifen=False):
    """Logradouro e "BAIRRO - CIDADE - UF - CEP" (a segunda parte pode quebrar em mais uma linha na variante sem
    paginação; as linhas são unidas por espaço); nada é completado. Variante Euro: CEP "00000-000" e espaços
    duplos antes do traço; o CEP sai só com dígitos."""
    if not linhas:
        return None
    logradouro = linhas[0]
    m = re.fullmatch(r'(.+?),\s*([0-9]+[A-Za-z]?|S/N)(?:\s*-\s*(.*))?', logradouro, re.I)
    resto = ' '.join(linhas[1:])
    if cep_com_hifen:
        resto = ' '.join(resto.split())
        c = re.fullmatch(r'(.*? - [A-Z]{2} - )([0-9]{5})-([0-9]{3})', resto)
        resto = f'{c[1]}{c[2]}{c[3]}' if c else resto
    r = re.fullmatch(r'(.*?) - (.*?) - ([A-Z]{2}) - ([0-9]{8})', resto)
    return Endereco(logradouro=m[1] if m else logradouro, numero=m[2] if m else '', complemento=(m[3] or '') if m else '',
                    bairro=r[1] if r else '', cidade=r[2] if r else '', uf=r[3] if r else '', cep=r[4] if r else '')


class LeitorSuperlogicaW045A:
    formato_id = FORMATO_CONTATOS
    PAGINADO = True
    EURO = False
    FRACAO = True
    # Unidade fora do padrão: falha (padrão) ou contato preservado sem associação (variante Euro com Entrada).
    PRESERVA_UNIDADE_FORA_DO_PADRAO = False
    # Telefones em mais de uma linha sob o nome: falha (padrão) ou unidos por ";" (variante Euro com Entrada).
    TELEFONES_MULTILINHA = False
    # E-mail quebrado na coluna (linha terminada em "." ou "-"/"_"): unido à linha seguinte sem separador (variante
    # Euro com Entrada); o texto impresso continua na auditoria.
    EMAILS_QUEBRADOS = False
    COLUNAS = COLUNAS_CONTATOS
    UNIDADE = UNIDADE_CONTATO
    LINHAS_ENDERECO = 2

    def __init__(self, nome_impresso, codigo_relatorio):
        self.nome_impresso, self.codigo_relatorio = nome_impresso, codigo_relatorio

    def ler(self, conteudo, *, contexto):
        FORMATO_CONTATOS = self.formato_id
        doc = _Documento(conteudo, 'W045A', self.nome_impresso, self.codigo_relatorio, self.PAGINADO, self.EURO)
        linhas = doc.linhas
        if self.EURO:
            # Sem linha de filtro: o cabeçalho de colunas (sem Fração) segue o título.
            if len(linhas) < 3 or tuple(p[0] for p in linhas[1][2]) != self.COLUNAS:
                falha('FILTRO_INVALIDO', 1)
            inicio = 1
        elif self.PAGINADO:
            if len(linhas) < 3 or tuple(p[0] for p in linhas[1][2]) != ('Status da unidade: Inadimplente;',):
                falha('FILTRO_INVALIDO', 1)
            inicio = 2
        else:
            # Variante sem paginação: sem linha de filtro; o cabeçalho de colunas segue o título.
            if len(linhas) < 3 or tuple(p[0] for p in linhas[1][2]) != COLUNAS_CONTATOS:
                falha('FILTRO_INVALIDO', 1)
            inicio = 1
        limites, registros, total, atual_unidade = None, [], None, None
        for pi, y, partes in linhas[inicio:]:
            textos = tuple(p[0] for p in partes)
            if textos == self.COLUNAS:
                if limites is None:
                    limites = _bandas(partes)
                elif any(abs(a - b) > 2 for a, b in zip(limites, _bandas(partes))):
                    falha('COLUNAS_DESLOCADAS', pi)
                continue
            if total is not None:
                falha('CONTEUDO_APOS_TOTAL', pi)
            if len(partes) == 1 and (m := re.fullmatch(r'Total de Contatos: ([0-9]+)', textos[0])):
                total = int(m[1])
                continue
            if limites is None:
                falha('CONTEUDO_ANTES_DO_CABECALHO', pi)
            celulas = {}
            for p in partes:
                c = _coluna(p[1], limites)
                if c in celulas:
                    falha('CELULAS_SOBREPOSTAS', pi)
                celulas[c] = p[0]
            if 2 in celulas:
                # Linha principal do contato: nome e papel sempre presentes.
                if celulas[2] not in PAPEIS or 1 not in celulas:
                    falha('CONTATO_INVALIDO', pi)
                if 0 in celulas:
                    u = self.UNIDADE.fullmatch(celulas[0])
                    if u is None and not self.PRESERVA_UNIDADE_FORA_DO_PADRAO:
                        falha('UNIDADE_INVALIDA', pi)
                    atual_unidade = ((u[2], u[1]) if u else (None, None)) + (
                        celulas[0], celulas.get(6, '') if self.FRACAO else '')
                elif atual_unidade is None or (self.FRACAO and celulas.get(6, atual_unidade[3]) != atual_unidade[3]):
                    # Demais contatos da unidade: sem rótulo de unidade, mesma fração.
                    falha('CONTATO_SEM_UNIDADE', pi)
                registros.append({'unidade': atual_unidade, 'nome': ' '.join(celulas[1].split()), 'papel': celulas[2],
                                  'endereco': [celulas[3]] if 3 in celulas else [], 'documento': celulas.get(4, ''),
                                  'emails': [celulas[5]] if 5 in celulas else [], 'telefones': [],
                                  'pagina': pi, 'y': y, 'linhas': [dict(celulas)]})
                continue
            # Continuação: telefones (sob o nome), segunda linha do endereço, e-mails adicionais.
            if not registros or set(celulas) - {1, 3, 5}:
                falha('CONTINUACAO_INVALIDA', pi)
            r = registros[-1]
            r['linhas'].append(dict(celulas))
            if 1 in celulas:
                if r['telefones'] and not self.TELEFONES_MULTILINHA:
                    falha('TELEFONES_REPETIDOS', pi)
                r['telefones'].append(celulas[1])
            if 3 in celulas:
                r['endereco'].append(celulas[3])
                if len(r['endereco']) > self.LINHAS_ENDERECO:
                    falha('ENDERECO_INESPERADO', pi)
            if 5 in celulas:
                r['emails'].append(celulas[5])
        if total is None:
            falha('TOTAL_AUSENTE')
        if total != len(registros):
            falha('TOTAL_DIVERGENTE')
        unidades, pessoas, notas, proprietarios = {}, [], [], {}
        for r in registros:
            proprietarios.setdefault(r['unidade'][:2], []).append(r) if r['papel'] == 'Proprietário' else None
        for r in registros:
            o = doc.origem(contexto, FORMATO_CONTATOS, r['pagina'], r['y'])
            bloco, numero, rotulo, fracao = r['unidade']
            if numero is None:
                notas.append(RessalvaLeitura(codigo='SL_CONTATO_NAO_ASSOCIAVEL', gravidade='informativo', origens=(o,),
                    valores_originais=(json.dumps({'unidade': rotulo, 'linhas': r['linhas']}, ensure_ascii=False),)))
                continue
            u = unidade_canonica(bloco, numero, contexto, o)
            unidades.setdefault(u.id, u)
            original = json.dumps({'unidade': rotulo, 'fracao': fracao, 'linhas': r['linhas']}, ensure_ascii=False)
            donos = proprietarios.get((bloco, numero), [])
            if r['papel'] != 'Proprietário' or len(donos) != 1:
                # Papel diferente de Proprietário, ou unidade com mais de um: preservado e não associado.
                notas.append(RessalvaLeitura(codigo='SL_CONTATO_NAO_ASSOCIAVEL', gravidade='informativo', registro_id=u.id,
                                             origens=(o,), valores_originais=(original,)))
                continue
            documento = normalizar_documento(r['documento']) if r['documento'] else None
            if r['documento'] and documento is None:
                notas.append(RessalvaLeitura(codigo='SL_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', registro_id=u.id,
                                             origens=(o,), valores_originais=(r['documento'],)))
            telefones, invalidos = _telefones(';'.join(r['telefones']), self.EURO) if r['telefones'] else ([], [])
            if invalidos:
                notas.append(RessalvaLeitura(codigo='TELEFONE_INVALIDO_OU_SEM_DDD', registro_id=u.id, origens=(o,),
                                             valores_originais=tuple(invalidos)))
            telefones = list(dict.fromkeys(telefones))
            partes_email = r['emails']
            if self.EMAILS_QUEBRADOS:
                unidas = []
                for e in partes_email:
                    if unidas and re.search(r'[.\-_]$', unidas[-1]):
                        unidas[-1] += e
                    else:
                        unidas.append(e)
                partes_email = unidas
            emails, emails_invalidos = segmentar_emails([';'.join(partes_email)]) if partes_email else ([], [])
            if emails_invalidos:
                notas.append(RessalvaLeitura(codigo='EMAIL_NAO_SEGMENTADO', registro_id=u.id, origens=(o,),
                                             valores_originais=tuple(emails_invalidos)))
            if len(telefones) > 5 or len(emails) > 3:
                notas.append(RessalvaLeitura(codigo='SL_CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                    registro_id=u.id, origens=(o,), valores_originais=tuple(f'{d}{n}' for d, n in telefones[5:]) + tuple(emails[3:])))
            pessoas.append(Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(r['nome'])), unidade_id=u.id,
                nome=r['nome'], relacao_unidade=CONTATO_UNIDADE, origem=o,
                evidencias_documentais=(EvidenciaDocumento(documento=documento, origem=o),) if documento else (),
                contato=Contato(telefones=tuple(Telefone(ddd=d, numero=n) for d, n in telefones[:5]),
                                emails=tuple(e.lower() for e in emails[:3]), origem=o,
                                **({'endereco': _endereco(r['endereco'], self.EURO)} if r['endereco'] else {}))))
            notas.append(RessalvaLeitura(codigo='SL_CONTATO_ORIGINAL', gravidade='informativo', registro_id=u.id,
                                         origens=(o,), valores_originais=(original,)))
        if not pessoas:
            falha('CADASTRO_VAZIO')
        if self.EURO:
            notas.append(RessalvaLeitura(codigo='SL_PDF_RODAPE_IMPRESSO', gravidade='informativo',
                origens=(doc.origem(contexto, FORMATO_CONTATOS, 1, linhas[0][1]),), valores_originais=doc.rodape))
        elif not self.PAGINADO:
            notas.append(RessalvaLeitura(codigo='SL_PDF_SEM_PAGINACAO', gravidade='informativo',
                origens=(doc.origem(contexto, FORMATO_CONTATOS, 1, linhas[0][1]),), valores_originais=(doc.emissao,)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(notas))


class LeitorSuperlogicaW045ASemPaginacao(LeitorSuperlogicaW045A):
    formato_id = FORMATO_CONTATOS_SEM_PAGINACAO
    PAGINADO = False
    UNIDADE = UNIDADE_CONTATO_C
    LINHAS_ENDERECO = 3


class LeitorSuperlogicaW045AEuro(LeitorSuperlogicaW045A):
    formato_id = FORMATO_CONTATOS_EURO
    EURO = True
    COLUNAS = COLUNAS_CONTATOS_EURO
    UNIDADE = UNIDADE_CONTATO_EURO
    LINHAS_ENDERECO = 3


class LeitorSuperlogicaW045AEuroEntrada(LeitorSuperlogicaW045AEuro):
    formato_id = 'superlogica_w045a_euro_entrada_pdf_v1'
    FRACAO = False
    PRESERVA_UNIDADE_FORA_DO_PADRAO = True
    TELEFONES_MULTILINHA = True
    EMAILS_QUEBRADOS = True
    COLUNAS = COLUNAS_CONTATOS_EURO + ('Entrada',)
    LINHAS_ENDERECO = 6
    UNIDADE = UNIDADE_CONTATO_EURO_TORRE


def eh_superlogica_pdf(conteudo):
    try:
        return identificar(conteudo)[0]
    except ErroLeitura:
        return None


def leitor(perfil, cadastro):
    if perfil.get('superlogica_pdf_variante') == VARIANTE_EURO:
        if cadastro:
            classe = LeitorSuperlogicaW045AEuroEntrada if perfil.get('euro_w045a_entrada') else LeitorSuperlogicaW045AEuro
            return classe(perfil['nome_impresso'], perfil['codigo_relatorio'])
        from .euro_inadimplencia_pdf import LeitorEuroInadimplenciaPDF
        return LeitorEuroInadimplenciaPDF(perfil['euro_nome_impresso'], perfil.get('euro_formato_unidade', 'numero_sem_bloco'))
    if perfil.get('superlogica_pdf_variante') == VARIANTE_SEM_PAGINACAO:
        classe = LeitorSuperlogicaW045ASemPaginacao if cadastro else LeitorSuperlogicaW002C
    else:
        classe = LeitorSuperlogicaW045A if cadastro else LeitorSuperlogicaW002D
    return classe(perfil['nome_impresso'], perfil['codigo_relatorio'])


def reconhecer(conteudo, perfis, *, cadastro=False, escolha=None):
    """Relatório, nome e código impressos; o documento é lido inteiro antes do aceite."""
    from .text_support import ContextoLeitura
    relatorio, nome, codigo = identificar(conteudo)
    if (relatorio == 'W045A') != cadastro:
        raise ErroLeitura('CADASTRO_NO_CAMPO_DE_INADIMPLENCIA' if relatorio == 'W045A' else 'INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    candidatos = [p for p in perfis.values() if p.get('familia') == 'superlogica_pdf'
                  and ' '.join(p['nome_impresso'].split()).casefold() == nome.casefold() and p['codigo_relatorio'] == codigo]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    parser = leitor(perfil, cadastro)
    if not cadastro and relatorio != parser.RELATORIO:
        raise ErroLeitura('SL_PDF_RELATORIO_DE_OUTRA_VARIANTE')
    formato = parser.formato_id
    parser.ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], formato, 'identificacao', perfil['id']))
    return (dict(perfil, identificacao_diagnostica='relatorio_nome_e_codigo_impressos_no_documento'), codigo, formato)
