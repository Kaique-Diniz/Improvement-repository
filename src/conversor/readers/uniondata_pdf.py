"""Union Data (Sistemas Union Data, Cndr018): "Relatório de Débito Atualizado Monetariamente".

Um relatório por condomínio ("Condomínio: 172 - COND.EDIF.VILA BORGHESE"): código e nome
impressos são a identidade de origem; o nome do arquivo não comprova nada. Moldura de cada
página: "Página: n" (sequencial, sem total), título, "Período de ... a ...", "Cálculo até
dd/mm/aaaa" (data-base), "Emitido em ...", condomínio e o rodapé "Sistemas Union Data ... Cndr018".

Corpo: "Bloco: n"; por unidade "Condômino: 0104 - NOME" (com "* Jurídico" à direita quando a
unidade está em cobrança judicial), "A/c.:", "Endereço:", "Fone:", "Endereço 2: ... Fone:"
(correspondência: só auditoria) e o cabeçalho "Recibo Vencto Histórico Principal Multa
Correção* Juros* Total". Recibo: número, vencimento e a primeira verba (histórico + cinco
valores) na mesma linha; demais verbas uma por linha (histórico longo continua na linha
seguinte, sem valores); "Totais do Recibo:"; por unidade "Subtotal:"; no fim "Total Geral:".

Valor da dívida = soma dos "Principal" das verbas (original); multa, correção e juros ficam
separados. Cada verba (Principal + Multa + Correção + Juros = Total), cada recibo, cada
unidade e o total geral são conferidos. A ordem das colunas de encargos é a do cabeçalho
(os cinco valores vêm num único trecho de texto, da esquerda para a direita).
"""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re
import unicodedata

from pypdf import PdfReader

from conversor.adapters.document_probe import LimitesSondagem
from conversor.domain.canonical import (Boleto, Composicao, ItemComposicao, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura, Unidade)
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .text_support import ErroLeitura, dinheiro_brl, id_estavel

FORMATO = 'uniondata_debito_atualizado_pdf_v1'
FORMATO_CADASTRO = 'uniondata_condominos_simples_pdf_v1'
RODAPE = 'Sistemas Union Data - www.uniondata.com.br'
TITULO = 'Relatório de Débito Atualizado Monetariamente'
RELATORIO = 'Cndr018'
TITULO_CADASTRO = 'Relatório de Condôminos Simples'
RELATORIO_CADASTRO = 'Cndr033'
COLUNAS = ('Recibo', 'Vencto', 'Histórico', 'Principal', 'Multa', 'Correção*', 'Juros*', 'Total')
CONDOMINIO = re.compile(r'Condomínio: ([0-9]+) - (\S.*)')
DINHEIRO = r'-?[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}'
CINCO = re.compile(rf'((?:{DINHEIRO} ){{4}}{DINHEIRO})')
DATA = r'[0-9]{2}/[0-9]{2}/[0-9]{4}'
VALORES = ('principal', 'multa', 'correcao', 'juros', 'total')
X_RECIBO, X_HISTORICO, Y_CORPO = 45, 120, 742


def falha(codigo, pagina=None):
    raise ErroLeitura('UNION_' + codigo, pagina=pagina)


def paginas(conteudo, ate=None):
    """[[(texto, x, y, fonte)]] por página (só as primeiras ``ate``), com as barreiras de tamanho da sondagem."""
    limites = LimitesSondagem()
    if not conteudo.startswith(b'%PDF-') or len(conteudo) > limites.bytes_arquivo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        pdf = PdfReader(BytesIO(conteudo), strict=False)
        if pdf.is_encrypted or not pdf.pages:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        if len(pdf.pages) > limites.paginas:
            raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
        saida, caracteres = [], 0
        for pi, pagina in enumerate(pdf.pages[:ate], 1):
            stream = pagina.get_contents()
            if stream is not None and len(stream.get_data()) > limites.bytes_stream_pdf:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            partes = []

            def visitor(texto, cm, tm, fonte, tamanho):
                t = ' '.join(texto.split())
                if t:
                    x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                    y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
                    if x < 0 or y < 0:
                        raise ErroLeitura('UNION_GEOMETRIA_INCOMPATIVEL', pagina=pi)
                    nome = str((fonte or {}).get('/BaseFont', ''))
                    partes.append((t, round(x, 1), round(y, 1), nome.rsplit('+', 1)[-1]))
            caracteres += len(pagina.extract_text(visitor_text=visitor) or '')
            if caracteres > limites.caracteres:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            saida.append(partes)
        return saida
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None


def linhas(partes, tolerancia=1.5):
    saida, grupo = [], []
    for p in sorted(partes, key=lambda p: (-p[2], p[1])):
        if grupo and grupo[0][2] - p[2] > tolerancia:
            saida.append(sorted(grupo, key=lambda q: q[1]))
            grupo = []
        grupo.append(p)
    if grupo:
        saida.append(sorted(grupo, key=lambda q: q[1]))
    return saida


def nome_condominio(texto):
    """Comparação de nomes impressos: só letras e dígitos, sem acentos, maiúsculas."""
    return re.sub(r'[^A-Z0-9]', '', unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().upper())


def _textos(partes):
    return {p[0] for p in partes}


def papel_union(conteudo):
    """'inadimplencia' / 'cadastro' pela moldura da primeira página; None se não for relatório Union Data conhecido."""
    if not conteudo.startswith(b'%PDF-'):
        return None
    try:
        primeira = paginas(conteudo, ate=1)[0]
    except ErroLeitura:
        return None
    textos = _textos(primeira)
    if RODAPE not in textos:
        return None
    if TITULO in textos and RELATORIO in textos:
        return 'inadimplencia'
    if TITULO_CADASTRO in textos and RELATORIO_CADASTRO in textos:
        return 'cadastro'
    return None


def identificar(conteudo):
    """(código, nome) do condomínio no cabeçalho da primeira página do relatório de débito."""
    primeira = paginas(conteudo, ate=1)[0]
    textos = _textos(primeira)
    if not {TITULO, RELATORIO, RODAPE} <= textos:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    achados = [m for t in textos if (m := CONDOMINIO.fullmatch(t))]
    if len(achados) != 1:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    return achados[0][1], ' '.join(achados[0][2].split())


def _cinco(texto, pagina):
    valores = dict(zip(VALORES, (dinheiro_brl(v) for v in texto.split())))
    if valores['principal'] + valores['multa'] + valores['correcao'] + valores['juros'] != valores['total']:
        falha('VERBA_TOTAL_DIVERGENTE', pagina)
    return valores


def _soma(itens):
    return {k: sum((i[k] for i in itens), Decimal(0)) for k in VALORES}


class LeitorUnionDebitos:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        codigo, nome = identificar(conteudo)
        if contexto.codigo_condominio and str(int(codigo)) != str(int(str(contexto.codigo_condominio))):
            falha('IDENTIDADE_DIVERGENTE', 1)
        digest = sha256(conteudo).hexdigest()
        data_base = None
        unidades, pessoas, boletos, notas = {}, {}, [], []
        recibos, atual, recibo, geral, bloco = set(), None, None, None, None
        fechadas = []

        def origem(pi, y):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=contexto.leitor_versao or FORMATO + '@1',
                          pagina=pi, identificador=f'p{pi}_y{int(round(y))}', data_fonte=data_base)

        def fechar_recibo(pi):
            nonlocal recibo
            if recibo is not None and recibo['totais'] is None:
                falha('RECIBO_SEM_TOTAIS', pi)
            recibo = None

        todas = paginas(conteudo)
        for pi, partes in enumerate(todas, 1):
            moldura = [p for p in partes if p[2] > Y_CORPO]
            textos = _textos(moldura)
            if f'Página: {pi:03d}' not in textos and f'Página: {pi}' not in textos:
                falha('PAGINACAO_INCOMPLETA', pi)
            if TITULO not in textos or not any(CONDOMINIO.fullmatch(t) for t in textos):
                falha('MOLDURA_INCOMPLETA', pi)
            if [CONDOMINIO.fullmatch(t).groups() for t in textos if CONDOMINIO.fullmatch(t)] != [(codigo, nome)]:
                falha('CONDOMINIO_DIVERGENTE', pi)
            calculo = [m[1] for t in textos if (m := re.fullmatch(rf'Cálculo até ({DATA})', t))]
            if len(calculo) != 1:
                falha('DATA_BASE_AUSENTE', pi)
            d = datetime.strptime(calculo[0], '%d/%m/%Y').date()
            if data_base not in (None, d):
                falha('DATA_BASE_DIVERGENTE', pi)
            data_base = d
            rodape = [p for p in partes if p[0] in (RODAPE, RELATORIO)]
            if {p[0] for p in rodape} != {RODAPE, RELATORIO}:
                falha('MOLDURA_INCOMPLETA', pi)
            limite_rodape = max(p[2] for p in rodape) + 1.5
            corpo = [p for p in partes if p[2] <= Y_CORPO and p[2] > limite_rodape]
            for linha in linhas(corpo):
                y = linha[0][2]
                t = ' '.join(p[0] for p in linha)
                if m := re.fullmatch(r'Bloco: (\S+)', t):
                    # Repetido no topo de cada página; só muda com a unidade anterior fechada.
                    if m[1] != bloco and atual is not None and atual['estado'] != 'fechada':
                        falha('BLOCO_FORA_DE_SEQUENCIA', pi)
                    bloco = m[1]
                    continue
                if m := re.fullmatch(r'Condômino: ([0-9]+) - (.+?)(?: \* (\S.*))?', t):
                    if bloco is None or (atual is not None and atual['estado'] != 'fechada'):
                        falha('UNIDADE_SEM_SUBTOTAL', pi)
                    o = origem(pi, y)
                    numero = m[1]
                    chave = chave_unidade(bloco, numero)
                    u = Unidade(id=id_estavel('uni_real', contexto.condominio_id, str(int(codigo)), chave),
                                condominio_id=contexto.condominio_id, administradora_id=contexto.administradora_id,
                                bloco_original=bloco, unidade_original=numero, chave_normalizada=chave,
                                normalizador_versao='union_identidade_textual@1', origem=o)
                    if u.id in unidades:
                        falha('UNIDADE_REPETIDA', pi)
                    unidades[u.id] = u
                    situacao = m[3] or ''
                    if situacao not in ('', 'Jurídico'):
                        falha('SITUACAO_DA_UNIDADE_DESCONHECIDA', pi)
                    nome_condomino = ' '.join(m[2].split())
                    pessoas[u.id] = Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(nome_condomino)), unidade_id=u.id,
                                           nome=nome_condomino, relacao_unidade='titular_informado_na_fonte', origem=o)
                    notas.append(RessalvaLeitura(codigo='UNION_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                        origens=(o,), valores_originais=(json.dumps({'bloco': bloco, 'condomino': numero,
                                                                     'situacao': situacao}, ensure_ascii=False),)))
                    if situacao:
                        notas.append(RessalvaLeitura(codigo='UNION_UNIDADE_EM_COBRANCA_JURIDICA', gravidade='informativo',
                                                     registro_id=u.id, origens=(o,), valores_originais=(situacao,)))
                    atual = {'unidade': u, 'estado': 'cabecalho', 'recibos': [], 'contatos': [], 'origem': o}
                    continue
                if atual is not None and atual['estado'] == 'cabecalho' and re.match(r'(A/c\.:|Endereço(?: 2)?:|Fone:)', t):
                    atual['contatos'].append(t)
                    continue
                if atual is not None and atual['estado'] == 'cabecalho' and tuple(p[0] for p in linha) == COLUNAS:
                    if atual['contatos']:
                        # Correspondência e telefones do financeiro: só auditoria (contatos vêm do cadastro).
                        notas.append(RessalvaLeitura(codigo='UNION_CONTATOS_DO_FINANCEIRO', gravidade='informativo',
                            registro_id=atual['unidade'].id, origens=(atual['origem'],),
                            valores_originais=tuple(atual['contatos'])))
                    atual['estado'] = 'recibos'
                    continue
                if m := re.fullmatch(rf'Totais do Recibo: {CINCO.pattern}', t):
                    if recibo is None or recibo['totais'] is not None:
                        falha('TOTAIS_FORA_DE_SEQUENCIA', pi)
                    totais = _cinco(m[1], pi)
                    if totais != _soma(recibo['verbas']):
                        falha('RECIBO_TOTAL_DIVERGENTE', pi)
                    recibo['totais'] = totais
                    self._boleto(recibo, atual, contexto, codigo, boletos, notas)
                    continue
                if m := re.fullmatch(rf'Subtotal: {CINCO.pattern}', t):
                    fechar_recibo(pi)
                    if atual is None or atual['estado'] != 'recibos' or not atual['recibos']:
                        falha('SUBTOTAL_FORA_DE_SEQUENCIA', pi)
                    if _cinco(m[1], pi) != _soma([r['totais'] for r in atual['recibos']]):
                        falha('SUBTOTAL_DIVERGENTE', pi)
                    atual['estado'] = 'fechada'
                    fechadas.append(atual)
                    continue
                if m := re.fullmatch(rf'Total Geral: ({DINHEIRO})', t):
                    if atual is None or atual['estado'] != 'fechada' or geral is not None:
                        falha('TOTAL_GERAL_FORA_DE_SEQUENCIA', pi)
                    geral = dinheiro_brl(m[1])
                    soma = sum((r['totais']['total'] for a in fechadas for r in a['recibos']), Decimal(0))
                    if geral != soma:
                        falha('TOTAL_GERAL_DIVERGENTE', pi)
                    notas.append(RessalvaLeitura(codigo='UNION_TOTAL_GERAL_RECONCILIADO', gravidade='informativo',
                        origens=(origem(pi, y),), valores_originais=(json.dumps({
                            'codigo': codigo, 'condominio': nome, 'unidades': len(unidades), 'recibos': len(boletos),
                            'principal': str(sum((b.composicao.total_original for b in boletos), Decimal(0))),
                            'total_geral': str(geral), 'data_base': data_base.isoformat()}),)))
                    continue
                if geral is not None:
                    falha('LINHA_APOS_TOTAL_GERAL', pi)
                if linha[0][1] < X_RECIBO and (m := re.fullmatch(rf'([0-9]{{4,10}}) ({DATA}) {CINCO.pattern}(?: (\S.*))?', t)):
                    if atual is None or atual['estado'] != 'recibos':
                        falha('RECIBO_FORA_DE_SEQUENCIA', pi)
                    fechar_recibo(pi)
                    if m[1] in recibos:
                        falha('RECIBO_REPETIDO', pi)
                    recibos.add(m[1])
                    recibo = {'numero': m[1], 'vencimento': datetime.strptime(m[2], '%d/%m/%Y').date(), 'venc_texto': m[2],
                              'verbas': [], 'totais': None, 'origem': origem(pi, y)}
                    recibo['verbas'].append({**_cinco(m[3], pi), 'historico': m[4] or '', 'origem': origem(pi, y)})
                    atual['recibos'].append(recibo)
                    continue
                if recibo is not None and recibo['totais'] is None and linha[0][1] >= X_HISTORICO:
                    if m := re.fullmatch(rf'(.*?) ?{CINCO.pattern}', t):
                        recibo['verbas'].append({**_cinco(m[2], pi), 'historico': m[1], 'origem': origem(pi, y)})
                        continue
                    if not re.search(DINHEIRO, t):
                        v = recibo['verbas'][-1]
                        v['historico'] = f"{v['historico']} {t}".strip()  # histórico continua na linha seguinte
                        continue
                falha('LINHA_NAO_RECONHECIDA', pi)
        if atual is None or atual['estado'] != 'fechada':
            falha('UNIDADE_SEM_SUBTOTAL', len(todas))
        if geral is None:
            falha('TOTAL_GERAL_AUSENTE', len(todas))
        notas.append(RessalvaLeitura(codigo='UNION_DATA_BASE_DO_CALCULO', gravidade='informativo',
                                     origens=(origem(1, 0),), valores_originais=(data_base.isoformat(),)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas.values()), boletos=tuple(boletos),
                            ressalvas=tuple(notas))

    @staticmethod
    def _boleto(recibo, atual, contexto, codigo, boletos, notas):
        u = atual['unidade']
        o = recibo['origem']
        bid = id_estavel('boleto_union', contexto.condominio_id, str(int(codigo)), recibo['numero'])
        t = recibo['totais']
        boletos.append(Boleto(id=bid, identificador=recibo['numero'], condominio_id=contexto.condominio_id, unidade_id=u.id,
            vencimento=recibo['vencimento'],
            composicao=Composicao(total_original=t['principal'], itens=tuple(
                ItemComposicao(codigo=f'verba_{i}', valor=v['principal'], origem=v['origem'], descricao_original=v['historico'])
                for i, v in enumerate(recibo['verbas'], 1))),
            juros=t['juros'], multa=t['multa'], correcao=t['correcao'], origens=(o,)))
        notas.append(RessalvaLeitura(codigo='UNION_RECIBO_ORIGINAL', gravidade='informativo', registro_id=bid, origens=(o,),
            valores_originais=(json.dumps({'Recibo': recibo['numero'], 'Vencto': recibo['venc_texto'],
                                           'verbas': [{'historico': v['historico'], **{k: str(v[k]) for k in VALORES}}
                                                      for v in recibo['verbas']],
                                           'totais': {k: str(t[k]) for k in VALORES}}, ensure_ascii=False),)))
