"""Relatório de Inadimplentes do portal da Euro Condomínios em PDF (Edifício Bougainville).

Título "Relatório de Inadimplentes - <nome>" só no topo da primeira página; identidade pelo nome impresso (o
relatório não imprime código; o W045A da mesma administradora confirma o código quando enviado), nunca pelo nome
do arquivo. Por unidade: "NNNN - NOME" (4 dígitos, sem bloco; bloco vazio, sem equivalência presumida; Edifício
Bougainville) ou, com "euro_formato_unidade": "numero_bloco_curto" no perfil, "NNN BB - NOME" (número e bloco
impressos, Liv Parque dos Poderes) ou "numero_bloco_letra", "NNNN TNN - NOME" (Acqua Verano); outro formato
falha, cabeçalho de colunas "Venc. Compet. Atraso Código Principal Juros Multa Atualiz. Honorários Total", um
lançamento por cobrança (código único) e total da unidade com os seis valores. Fechamento: Principal e Total
gerais e "Unidades Inadimplentes: N". Valores com ponto decimal, sem milhar.

Principal é o valor original; juros, multa, atualização e honorários ficam separados; cada linha, cada unidade e
o fechamento são conferidos. Compet. comprova a competência. O relatório não imprime data-base: ela é derivada
de vencimento + atraso e só é aceita se for a mesma em todas as linhas (ressalva informativa com a data).
"""
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re

from pypdf import PdfReader

from conversor.domain.canonical import (Boleto, Composicao, ItemComposicao, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura)
from conversor.domain.recognition import normalizar_assinatura
from .superlogica_pdf import _partes
from .superlogica_xlsx import MONETARIOS, unidade_canonica
from .text_support import ErroLeitura, id_estavel

FORMATO = 'euro_inadimplencia_pdf_v1'
TITULO = re.compile(r'Relatório de Inadimplentes - (\S.*)')
COLUNAS = ('Venc.', 'Compet.', 'Atraso', 'Código', 'Principal', 'Juros', 'Multa', 'Atualiz.', 'Honorários', 'Total')
CAMPOS = ('principal', 'juros', 'multa', 'atualizacao', 'honorarios', 'total')
VALOR = r'-?[0-9]+\.[0-9]{2}'
CABECA = re.compile(r'([0-9]{4})()\s+-\s+(\S.*)')
# formato -> cabeçalho da unidade com grupos (número, bloco, nome).
CABECAS = {'numero_sem_bloco': CABECA, 'numero_bloco_curto': re.compile(r'([0-9]{3}) ([0-9]{2})\s+-\s+(\S.*)'),
           'numero_bloco_letra': re.compile(r'([0-9]{4}) ([A-Z][0-9]{2})\s+-\s+(\S.*)')}
LANCAMENTO = re.compile(r'([0-9]{2}/[0-9]{2}/[0-9]{4})\s+((?:0[1-9]|1[0-2])/[0-9]{4})\s+([0-9]+)\s+([0-9]+)'
                        + (r'\s+(' + VALOR + r')') * 6)
TOTAL_UNIDADE = re.compile(r'\s+'.join([r'(' + VALOR + r')'] * 6))
TOTAL_GERAL = re.compile(r'(' + VALOR + r')\s+(' + VALOR + r')')
FECHAMENTO = re.compile(r'Unidades Inadimplentes: ([0-9]+)')


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('EURO_' + codigo, pagina=pagina, linha=linha)


def _linhas(conteudo):
    _partes(conteudo)  # limites de sondagem, PDF íntegro e não cifrado
    pdf = PdfReader(BytesIO(conteudo), strict=True)
    return [(pi, n, ' '.join(l.split()))
            for pi, pagina in enumerate(pdf.pages, 1)
            for n, l in enumerate((pagina.extract_text(extraction_mode='layout') or '').splitlines(), 1) if l.strip()]


def identificar(conteudo):
    """Nome impresso no título da primeira página; nada além disso."""
    if not conteudo.startswith(b'%PDF-'):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        # Triagem barata (só a primeira página) antes da leitura completa: outros PDFs passam por aqui.
        pdf = PdfReader(BytesIO(conteudo), strict=False)
        if pdf.is_encrypted or not pdf.pages or 'Relatório de Inadimplentes - ' not in (pdf.pages[0].extract_text() or ''):
            raise ErroLeitura('FORMATO_DESCONHECIDO')
    except ErroLeitura:
        raise
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    try:
        linhas = _linhas(conteudo)
    except ErroLeitura:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    titulos = [(pi, m) for pi, _, t in linhas if (m := TITULO.fullmatch(t))]
    if len(titulos) != 1 or titulos[0][0] != 1 or linhas[0][2] != titulos[0][1][0]:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    if not any(tuple(t.split()) == COLUNAS for _, _, t in linhas):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    return titulos[0][1][1]


def eh_euro_inadimplencia(conteudo):
    try:
        return identificar(conteudo)
    except ErroLeitura:
        return None


class LeitorEuroInadimplenciaPDF:
    formato_id = FORMATO
    RELATORIO = 'EURO'

    def __init__(self, nome_impresso, formato_unidade='numero_sem_bloco'):
        if formato_unidade not in CABECAS:
            raise ValueError('EURO_FORMATO_UNIDADE_DESCONHECIDO')
        self.nome_impresso, self.cabeca = nome_impresso, CABECAS[formato_unidade]

    def ler(self, conteudo, *, contexto):
        digest = sha256(conteudo).hexdigest()
        if ' '.join(identificar(conteudo).split()).casefold() != ' '.join(self.nome_impresso.split()).casefold():
            falha('IDENTIDADE_DIVERGENTE', 1)
        linhas = _linhas(conteudo)

        def origem(pi, n, data_base=None):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=contexto.leitor_versao or FORMATO + '@1',
                          pagina=pi, linha=n, identificador=f'pdf_p{pi}_l{n}', data_fonte=data_base)

        unidades, pessoas, lidos, notas, codigos = {}, {}, [], [], set()
        atual, geral, total_geral, fechado = None, dict.fromkeys(MONETARIOS, Decimal(0)), None, False
        for pi, n, t in linhas[1:]:
            if fechado:
                falha('CONTEUDO_APOS_FECHAMENTO', pi, n)
            if m := FECHAMENTO.fullmatch(t):
                if atual is not None or total_geral is None:
                    falha('FECHAMENTO_FORA_DE_SEQUENCIA', pi, n)
                if int(m[1]) != len(unidades):
                    falha('CONTAGEM_DE_UNIDADES_DIVERGENTE', pi, n)
                fechado = True
                continue
            if tuple(t.split()) == COLUNAS:
                if atual is None or atual['estado'] != 'cabecalho':
                    falha('CABECALHO_FORA_DE_SEQUENCIA', pi, n)
                atual['estado'] = 'lancamentos'
                continue
            if m := LANCAMENTO.fullmatch(t):
                if atual is None or atual['estado'] != 'lancamentos':
                    falha('LANCAMENTO_FORA_DE_SEQUENCIA', pi, n)
                v = dict(zip(CAMPOS, map(Decimal, m.groups()[4:])))
                if sum(v[k] for k in CAMPOS[:-1]) != v['total']:
                    falha('TOTAL_DO_LANCAMENTO_DIVERGENTE', pi, n)
                if m[4] in codigos:
                    falha('CODIGO_REPETIDO', pi, n)
                codigos.add(m[4])
                try:
                    vencimento = datetime.strptime(m[1], '%d/%m/%Y').date()
                except ValueError:
                    falha('VENCIMENTO_INVALIDO', pi, n)
                for k in MONETARIOS:
                    atual['soma'][k] += v[k]
                    geral[k] += v[k]
                atual['qtd'] += 1
                lidos.append((pi, n, t, atual['unidade'], vencimento, m[2], int(m[3]), m[4], v))
                continue
            if m := TOTAL_UNIDADE.fullmatch(t):
                if atual is None or atual['estado'] != 'lancamentos' or not atual['qtd']:
                    falha('TOTAL_FORA_DE_SEQUENCIA', pi, n)
                if dict(zip(CAMPOS, map(Decimal, m.groups()))) != atual['soma']:
                    falha('TOTAL_UNIDADE_DIVERGENTE', pi, n)
                notas.append(RessalvaLeitura(codigo='EURO_TOTAL_UNIDADE_RECONCILIADO', gravidade='informativo',
                    registro_id=atual['unidade'].id, origens=(origem(pi, n),), valores_originais=(t,)))
                atual = None
                continue
            if m := TOTAL_GERAL.fullmatch(t):
                if atual is not None or total_geral is not None or not unidades:
                    falha('TOTAL_GERAL_FORA_DE_SEQUENCIA', pi, n)
                if (Decimal(m[1]), Decimal(m[2])) != (geral['principal'], geral['total']):
                    falha('TOTAL_GERAL_DIVERGENTE', pi, n)
                total_geral = (pi, n, t)
                continue
            if m := self.cabeca.fullmatch(t):
                if atual is not None or total_geral is not None:
                    falha('UNIDADE_SEM_TOTAL', pi, n)
                o = origem(pi, n)
                u = unidade_canonica(m[2], m[1], contexto, o)
                if u.id in unidades:
                    falha('UNIDADE_REPETIDA', pi, n)
                unidades[u.id] = u
                nome = m[3]
                pessoas[u.id] = Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(nome)), unidade_id=u.id,
                                       nome=nome, relacao_unidade='titular_informado_na_fonte', origem=o)
                notas.append(RessalvaLeitura(codigo='EURO_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                                             origens=(o,), valores_originais=(t.split(' - ', 1)[0],)))
                atual = {'unidade': u, 'estado': 'cabecalho', 'soma': dict.fromkeys(MONETARIOS, Decimal(0)), 'qtd': 0}
                continue
            falha('LINHA_NAO_RECONHECIDA', pi, n)
        if not fechado:
            falha('FECHAMENTO_AUSENTE')
        if not lidos:
            falha('SEM_LANCAMENTOS')
        bases = {venc + timedelta(days=atraso) for *_, venc, _, atraso, _, _ in lidos}
        if len(bases) != 1:
            falha('DATA_BASE_INCONSISTENTE')
        data_base: date = bases.pop()
        boletos = []
        for pi, n, t, u, vencimento, compet, _, codigo, v in lidos:
            o = origem(pi, n, data_base)
            mm, aaaa = compet.split('/')
            bid = id_estavel('boleto_euro', contexto.condominio_id, codigo)
            boletos.append(Boleto(id=bid, identificador=codigo, condominio_id=contexto.condominio_id, unidade_id=u.id,
                vencimento=vencimento, competencia=f'{aaaa}-{mm}', emissao=data_base,
                composicao=Composicao(total_original=v['principal'], itens=(ItemComposicao(
                    codigo='principal', valor=v['principal'], origem=o, descricao_original='Principal'),)),
                juros=v['juros'], multa=v['multa'], correcao=v['atualizacao'], origens=(o,)))
            notas.append(RessalvaLeitura(codigo='EURO_LANCAMENTO_ORIGINAL', gravidade='informativo', registro_id=bid,
                origens=(o,), valores_originais=(json.dumps(dict(zip(COLUNAS, t.split())), ensure_ascii=False),)))
        pi, n, t = total_geral
        notas.append(RessalvaLeitura(codigo='EURO_FECHAMENTO_RECONCILIADO', gravidade='informativo',
            origens=(origem(pi, n, data_base),), valores_originais=(json.dumps({
                'unidades': len(unidades), 'boletos': len(boletos), 'principal': str(geral['principal']),
                'total_atualizado': str(geral['total'])}),)))
        notas.append(RessalvaLeitura(codigo='EURO_DATA_BASE_DERIVADA_DO_ATRASO', gravidade='informativo',
            origens=(origem(1, linhas[0][1], data_base),), valores_originais=(data_base.isoformat(),)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas.values()), boletos=tuple(boletos),
                            ressalvas=tuple(notas))


def reconhecer(conteudo, perfis, *, cadastro=False, escolha=None):
    """Perfil Superlógica PDF da variante Euro com o mesmo nome impresso no título; o documento é lido inteiro
    antes do aceite. O relatório não imprime código: o contexto usa o código do W045A documentado no perfil."""
    from .text_support import ContextoLeitura
    nome = ' '.join(identificar(conteudo).split()).casefold()
    if cadastro:
        raise ErroLeitura('INADIMPLENCIA_NO_CAMPO_DE_CADASTRO')
    candidatos = [p for p in perfis.values() if p.get('familia') == 'superlogica_pdf'
                  and p.get('superlogica_pdf_variante') == 'euro'
                  and ' '.join(p['euro_nome_impresso'].split()).casefold() == nome]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    LeitorEuroInadimplenciaPDF(perfil['euro_nome_impresso'], perfil.get('euro_formato_unidade', 'numero_sem_bloco')).ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], FORMATO, 'identificacao', perfil['id']))
    return (dict(perfil, identificacao_diagnostica='nome_impresso_no_titulo_do_relatorio'), perfil['codigo_relatorio'], FORMATO)
