"""Planilha de inadimplência montada pela administradora a partir do AlmahCondos (Itaquera, 18/12/2026).

Uma aba; linha 1 "<NOME> INADIMPLENCIA ATÉ dd/mm/aaaa" (célula mesclada) e linha 2 com o cabeçalho exato
PROPRIETÁRIO | Unidade | Doc | Complemento | Venc | Vlr Original | Multa | Juros | Vlr Total. Cada linha não vazia é
um boleto: unidade "BLOCO A 01", documento "BL nnnn" (ou "BC nnnn"), complemento em texto livre, vencimento e
valores como texto "1.234,56". Não há totais impressos: cada boleto é conferido (Vlr Total = Original + Multa +
Juros) e os documentos não podem repetir; a ausência de fechamento fica registrada na auditoria.

Natureza: só o complemento exato "REF. MÊS MM/AAAA" é lido como cota com competência. Qualquer outro texto (acordo,
multa descrita, taxa, referência a vencimentos) e documento BC ficam retidos com alerta crítico, preservando o texto
original; nenhuma natureza é inferida do texto livre. O nome do proprietário (às vezes com "*", sem legenda) só vai
para a auditoria: o responsável vem do cadastro AlmahCondos.
"""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re

from openpyxl import load_workbook

from conversor.adapters.document_probe import LimitesSondagem
from conversor.domain.canonical import (Boleto, Composicao, ItemComposicao, LoteCanonico, Origem, RessalvaLeitura,
                                        Unidade)
from conversor.domain.identity import chave_unidade
from .text_support import ErroLeitura, id_estavel

FORMATO_PLANILHA = 'almah_planilha_inadimplencia_xlsx_v1'
TITULO = re.compile(r'(.+?) INADIMPLENCIA ATÉ ([0-9]{2}/[0-9]{2}/[0-9]{4})')
CABECALHO = ('PROPRIETÁRIO', 'Unidade', 'Doc', 'Complemento', 'Venc', 'Vlr Original', 'Multa', 'Juros', 'Vlr Total')
DINHEIRO = re.compile(r'[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')
COTA = re.compile(r'REF\. MÊS (0[1-9]|1[0-2])/([0-9]{4})')


def falha(codigo, linha=None):
    raise ErroLeitura('ALMAH_PLANILHA_' + codigo, linha=linha)


def _linhas(conteudo):
    limites = LimitesSondagem()
    if not conteudo.startswith(b'PK') or len(conteudo) > limites.bytes_arquivo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        wb = load_workbook(BytesIO(conteudo), read_only=True, data_only=True)
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    try:
        if len(wb.worksheets) != 1:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        ws = wb.worksheets[0]
        if (ws.max_row or 0) > limites.linhas_planilha or (ws.max_column or 0) > limites.colunas_planilha:
            raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
        return [(n, tuple(row)) for n, row in enumerate(ws.iter_rows(values_only=True), 1)]
    finally:
        wb.close()


def identificar_planilha(conteudo):
    """(nome impresso, data de corte) pela linha 1 e cabeçalho exato; não lê lançamentos."""
    linhas = _linhas(conteudo)
    if len(linhas) < 3:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    titulo = [v for v in linhas[0][1] if v is not None]
    cabecalho = tuple(str(v).strip() for v in linhas[1][1] if v is not None)
    m = TITULO.fullmatch(str(titulo[0]).strip()) if len(titulo) == 1 and isinstance(titulo[0], str) else None
    if not m or cabecalho != CABECALHO:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        corte = datetime.strptime(m[2], '%d/%m/%Y').date()
    except ValueError:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    return m[1], corte


def eh_almah_planilha(conteudo):
    if not conteudo.startswith(b'PK'):
        return None
    try:
        return identificar_planilha(conteudo)
    except ErroLeitura:
        return None


def _dinheiro(texto, linha):
    if not isinstance(texto, str) or not DINHEIRO.fullmatch(texto.strip()):
        falha('VALOR_INVALIDO', linha)
    return Decimal(texto.strip().replace('.', '').replace(',', '.'))


class LeitorAlmahPlanilhaInadimplencia:
    formato_id = FORMATO_PLANILHA

    def __init__(self, nome_impresso):
        self.nome_impresso = nome_impresso

    def ler(self, conteudo, *, contexto):
        nome, corte = identificar_planilha(conteudo)
        if nome != self.nome_impresso:
            falha('IDENTIDADE_DIVERGENTE', 1)
        digest = sha256(conteudo).hexdigest()
        unidades, boletos, notas, documentos = {}, [], [], set()
        soma = {k: Decimal(0) for k in ('orig', 'multa', 'juros', 'total')}
        for n, row in _linhas(conteudo)[2:]:
            valores = [v for v in row]
            if all(v is None or (isinstance(v, str) and not v.strip()) for v in valores):
                continue
            if len(valores) > 9 and any(v is not None for v in valores[9:]):
                falha('COLUNA_INESPERADA', n)
            valores = (valores + [None] * 9)[:9]
            if any(not isinstance(v, str) or not v.strip() for v in valores):
                falha('CELULA_VAZIA_OU_NAO_TEXTUAL', n)
            proprietario, unidade_txt, doc, complemento, venc_txt, *monetarios = (v.strip() for v in valores)
            mu = re.fullmatch(r'BLOCO ([A-Z]{1,2}) ([0-9]{1,4})', unidade_txt)
            md = re.fullmatch(r'(BL|BC) ([0-9]{4,10})', doc)
            if not mu or not md:
                falha('UNIDADE_OU_DOCUMENTO_INVALIDO', n)
            if md[2] in documentos:
                falha('DOCUMENTO_REPETIDO', n)
            documentos.add(md[2])
            try:
                vencimento = datetime.strptime(venc_txt, '%d/%m/%Y').date()
            except ValueError:
                falha('VENCIMENTO_INVALIDO', n)
            orig, multa, juros, total = (_dinheiro(v, n) for v in monetarios)
            if orig <= 0 or orig + multa + juros != total:
                falha('TOTAL_DO_BOLETO_DIVERGENTE', n)
            for k, v in zip(('orig', 'multa', 'juros', 'total'), (orig, multa, juros, total)):
                soma[k] += v
            o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=contexto.leitor_versao or
                       FORMATO_PLANILHA + '@1', linha=n, identificador=f'linha{n}', data_fonte=corte)
            bloco, numero = mu[1], mu[2]
            if (bloco, numero) not in unidades:
                chave = chave_unidade(bloco, numero)
                unidades[(bloco, numero)] = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave),
                    condominio_id=contexto.condominio_id, administradora_id=contexto.administradora_id,
                    bloco_original=bloco, unidade_original=numero, chave_normalizada=chave,
                    normalizador_versao='almah_planilha_identidade_textual@1', origem=o)
            u = unidades[(bloco, numero)]
            mc = COTA.fullmatch(complemento)
            bid = id_estavel('boleto_almah', contexto.condominio_id, md[2])
            boletos.append(Boleto(id=bid, identificador=md[2], condominio_id=contexto.condominio_id, unidade_id=u.id,
                vencimento=vencimento, competencia=f'{mc[2]}-{mc[1]}' if mc else None, emissao=None,
                composicao=Composicao(total_original=orig, itens=(ItemComposicao(
                    codigo='valor_original', valor=orig, origem=o, descricao_original='Vlr Original'),)),
                multa=multa, juros=juros, origens=(o,)))
            original = {'proprietario': proprietario, 'unidade': unidade_txt, 'documento': doc,
                        'complemento': complemento, 'vencimento': venc_txt, 'vlr_original': monetarios[0],
                        'multa': monetarios[1], 'juros': monetarios[2], 'vlr_total': monetarios[3]}
            notas.append(RessalvaLeitura(codigo='ALMAH_PLANILHA_LINHA_ORIGINAL', gravidade='informativo',
                                         registro_id=bid, origens=(o,),
                                         valores_originais=(json.dumps(original, ensure_ascii=False),)))
            if proprietario.endswith('*'):
                notas.append(RessalvaLeitura(codigo='ALMAH_PLANILHA_MARCA_SEM_LEGENDA_NO_NOME', gravidade='informativo',
                                             registro_id=bid, origens=(o,), valores_originais=('*',)))
            if md[1] == 'BC' or not mc:
                notas.append(RessalvaLeitura(codigo='ALMAH_PLANILHA_NATUREZA_NAO_VALIDADA_RETIDA', gravidade='critico',
                                             registro_id=bid, origens=(o,),
                                             valores_originais=(md[1], complemento)))
        if not boletos:
            falha('SEM_BOLETOS')
        notas.append(RessalvaLeitura(codigo='ALMAH_PLANILHA_SEM_TOTAIS_IMPRESSOS', gravidade='informativo',
                                     origens=(boletos[-1].origens[0],), valores_originais=(json.dumps(
                                         {'boletos': len(boletos), 'ate': corte.isoformat(),
                                          **{k: str(v) for k, v in soma.items()}}),)))
        return LoteCanonico(unidades=tuple(unidades.values()), boletos=tuple(boletos), ressalvas=tuple(notas))
