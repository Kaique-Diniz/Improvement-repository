"""BCF Consultoria Imobiliária (XLSX): "RelatorioDevedores".

Uma aba, sem nome do condomínio nem data-base: a identidade vem do hash homologado ou da
confirmação do usuário (``bcf_identity``) e é cruzada com o cadastro, que imprime o código.

Blocos ("BLOCO 1"); por unidade: número (célula numérica), "PROPRIETÁRIO: NOME", linha opcional
de contatos "(…, e-mail, telefone)", "Pagador: NOME" e o cabeçalho de colunas. Cada recibo
(número, cobrança "J", advogado, acordo, vencimento) tem uma ou mais verbas (histórico, valor,
multa, juros, correção, valor corrigido); valor do recibo = soma das verbas (original) e valor
corrigido = soma dos corrigidos. "Resumo Unidade", "Resumo Bloco" e "Resumo Geral" são
conferidos (quantidades, multa, juros, correção, total e total corrigido).
"""
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
import re
import unicodedata

from openpyxl import load_workbook

from conversor.adapters.document_probe import SondadorLocal
from conversor.domain.canonical import (Boleto, Composicao, Contato, ItemComposicao, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura, Unidade)
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .bbz_cadastro import _telefone, email_valido
from .oma_xlsx import moeda as moeda_base
from .text_support import ErroLeitura, id_estavel

FORMATO = 'bcf_relatorio_devedores_xlsx_v1'
CABECALHO = ('Recibo', 'Cobrança', 'Advogado', 'Acordo', None, 'Vencimento', None, 'Histórico', None, 'Vl. Verba', None,
             'Multa Verba', 'Juros Verba', 'Correção Verba', 'Vl. Corrigido Verba', 'Vl. Recibo', None,
             'Vl. Corrigido Recibo')
RESUMO_UNIDADE = {0: 'Resumo Unidade', 7: 'Qtd. Recibo', 12: 'Multa', 13: 'Juros', 14: 'Correção', 16: 'Total',
                  19: 'Total Corrigido'}
RESUMO_BLOCO = {0: 'Resumo Bloco', 6: 'Qtd. Unidade', 8: 'Qtd. Recibo', 10: 'Multa', 11: 'Juros', 12: 'Correcao',
                14: 'Total', 16: 'Valor Corrigido'}
RESUMO_GERAL = {0: 'Resumo Geral', 3: 'Qtd. Bloco', 5: 'Qtd. Unidade', 7: 'Qtd. Recibo', 10: 'Multa Total',
                11: 'Juros Total', 12: 'Correcao Total', 14: 'Total', 16: 'Valor Corrigido Total'}
# Colunas (índice 0) das verbas: histórico, valor, multa, juros, correção, valor corrigido.
VERBA = (7, 9, 11, 12, 13, 14)
CHAVES = ('multa', 'juros', 'correcao', 'total', 'corrigido')


def falha(codigo, linha=None):
    raise ErroLeitura('BCF_' + codigo, linha=linha)


def moeda(valor, linha):
    try:
        return moeda_base(valor, linha)
    except ErroLeitura:
        falha('VALOR_MONETARIO_INVALIDO', linha)


def quantidade(valor, linha):
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        falha('QUANTIDADE_INVALIDA', linha)
    return valor


def nome_normalizado(texto):
    sem_acento = unicodedata.normalize('NFKD', texto or '').encode('ascii', 'ignore').decode()
    return ''.join(sem_acento.split()).casefold()


def _vazias(linha, *indices_preenchidos):
    return all(v is None or (isinstance(v, str) and not v.strip())
               for i, v in enumerate(linha) if i not in indices_preenchidos)


def _rotulos(linha, esperado):
    return _vazias(linha, *esperado) and all(linha[i] == t for i, t in esperado.items())


def _contatos(texto):
    """"(, a@b.com, (21) 9999-9999)": e-mails e telefones válidos; itens não reconhecidos à parte."""
    corpo = texto.strip()
    if not (corpo.startswith('(') and corpo.endswith(')')):
        return None
    emails, telefones, outros = [], [], []
    for item in (i.strip() for i in corpo[1:-1].split(',')):
        if not item:
            continue
        if '@' in item:
            (emails if email_valido(item) else outros).append(item.lower() if email_valido(item) else item)
            continue
        lidos, valido = _telefone(item)
        if valido:
            telefones += lidos
        else:
            outros.append(item)
    return list(dict.fromkeys(emails)), list(dict.fromkeys(telefones)), outros


def carregar(conteudo):
    probe = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_bcf')
    if probe.tipo != 'xlsx' or probe.bloqueios or not probe.completo:
        falha('XLSX_NAO_EXTRAIVEL')
    book = load_workbook(BytesIO(conteudo), data_only=False, keep_links=False)
    if len(book.worksheets) != 1:
        falha('ABAS_INVALIDAS')
    sheet = book.worksheets[0]
    if any(c.data_type == 'f' for row in sheet.iter_rows() for c in row):
        falha('FORMULA_NAO_PERMITIDA')
    linhas = []
    for row in sheet.iter_rows(values_only=True):
        valores = list(row[:20]) + [None] * (20 - len(row))
        if any(v not in (None, '') for v in row[20:]):
            falha('COLUNAS_INVALIDAS', len(linhas) + 1)
        linhas.append(valores)
    return linhas


def eh_devedores_bcf(conteudo):
    """Cabeçalho de colunas exato do RelatorioDevedores (sem abrir o restante)."""
    if not conteudo.startswith(b'PK'):
        return False
    try:
        probe = SondadorLocal().sondar(conteudo, arquivo_id='sondagem_bcf')
    except Exception:
        return False
    if probe.tipo != 'xlsx' or not probe.fragmentos:
        return False
    esperado = [c or '' for c in CABECALHO]
    return any([c.strip() for c in linha.split('\t')][:len(esperado)] == esperado
               for f in probe.fragmentos for linha in f.texto.splitlines())


class LeitorDevedoresBCF:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        linhas = carregar(conteudo)
        digest = sha256(conteudo).hexdigest()
        codigo = str(contexto.codigo_condominio or '')
        if not codigo:
            falha('CODIGO_DO_CONDOMINIO_AUSENTE')

        def origem(n):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=contexto.leitor_versao or FORMATO + '@1',
                          linha=n, identificador=f'linha{n}')

        unidades, pessoas, boletos, notas = {}, [], [], []
        recibos_vistos = set()
        bloco = unidade = recibo = None
        estado = 'inicio'
        soma_unidade = soma_bloco = soma_geral = None
        blocos_lidos = 0

        def zerar(**extra):
            return dict(dict.fromkeys(CHAVES, Decimal(0)), recibos=0, **extra)

        def fechar_recibo():
            nonlocal recibo
            if recibo is None:
                return
            n = recibo['linha']
            verbas = recibo['verbas']
            if sum(v['valor'] for v in verbas) != recibo['valor'] or sum(v['corrigido'] for v in verbas) != recibo['corrigido']:
                falha('RECIBO_DIVERGENTE_DAS_VERBAS', n)
            u = unidade['unidade']
            o = origem(n)
            bid = id_estavel('boleto_bcf', contexto.condominio_id, codigo, recibo['numero'])
            multa, juros, correcao = (sum(v[k] for v in verbas) for k in ('multa', 'juros', 'correcao'))
            boletos.append(Boleto(id=bid, identificador=recibo['numero'], condominio_id=contexto.condominio_id,
                unidade_id=u.id, vencimento=recibo['vencimento'],
                composicao=Composicao(total_original=recibo['valor'], itens=tuple(
                    ItemComposicao(codigo=f'verba_{i}', valor=v['valor'], origem=origem(v['linha']),
                                   descricao_original=v['historico']) for i, v in enumerate(verbas, 1))),
                multa=multa, juros=juros, correcao=correcao, origens=(o,)))
            notas.append(RessalvaLeitura(codigo='BCF_RECIBO_ORIGINAL', gravidade='informativo', registro_id=bid, origens=(o,),
                valores_originais=(json.dumps({'Recibo': recibo['numero'], 'Cobrança': recibo['cobranca'],
                    'Advogado': recibo['advogado'], 'Acordo': recibo['acordo'], 'Vencimento': recibo['vencimento'].isoformat(),
                    'Vl. Recibo': str(recibo['valor']), 'Vl. Corrigido Recibo': str(recibo['corrigido']),
                    'verbas': [[v['historico'], str(v['valor']), str(v['multa']), str(v['juros']), str(v['correcao']),
                                str(v['corrigido'])] for v in verbas]}, ensure_ascii=False),)))
            if recibo['cobranca']:
                notas.append(RessalvaLeitura(codigo='BCF_COBRANCA_INFORMADA_NO_RECIBO', gravidade='informativo',
                                             registro_id=bid, origens=(o,), valores_originais=(recibo['cobranca'],)))
            if recibo['acordo'] or recibo['advogado']:
                notas.append(RessalvaLeitura(codigo='BCF_RECIBO_DE_ACORDO_OU_ADVOGADO', gravidade='informativo',
                    registro_id=bid, origens=(o,), valores_originais=(json.dumps(
                        {'acordo': recibo['acordo'], 'advogado': recibo['advogado']}, ensure_ascii=False),)))
            soma_unidade['recibos'] += 1
            for k, v in (('multa', multa), ('juros', juros), ('correcao', correcao), ('total', recibo['valor']),
                         ('corrigido', recibo['corrigido'])):
                soma_unidade[k] += v
            recibo = None

        def verba(linha, n):
            historico = linha[7]
            if not isinstance(historico, str) or not historico.strip():
                falha('HISTORICO_AUSENTE', n)
            valor, multa, juros, correcao, corrigido = (moeda(linha[i], n) for i in VERBA[1:])
            if valor + multa + juros + correcao != corrigido:
                falha('VERBA_CORRIGIDA_DIVERGENTE', n)
            return {'historico': ' '.join(historico.split()), 'valor': valor, 'multa': multa, 'juros': juros,
                    'correcao': correcao, 'corrigido': corrigido, 'linha': n}

        def conferir(linha, n, campos, soma):
            for i, chave in campos.items():
                valor = quantidade(linha[i], n) if chave in ('recibos', 'unidades', 'blocos') else moeda(linha[i], n)
                if valor != soma[chave]:
                    falha('RESUMO_DIVERGENTE', n)
            if not _vazias(linha, *campos):
                falha('RESUMO_INVALIDO', n)

        i = 0
        while i < len(linhas):
            linha, n = linhas[i], i + 1
            a = linha[0]
            i += 1
            if _vazias(linha):
                if estado not in ('inicio', 'fim'):
                    falha('LINHA_VAZIA_NO_BLOCO', n)
                continue
            if estado == 'fim':
                falha('CONTEUDO_APOS_RESUMO_GERAL', n)
            if isinstance(a, str) and re.fullmatch(r'BLOCO [0-9]+', a.strip()) and _vazias(linha, 0):
                if estado not in ('inicio', 'bloco_fechado'):
                    falha('BLOCO_FORA_DE_SEQUENCIA', n)
                bloco = a.strip()[6:]
                soma_bloco, estado = zerar(unidades=0), 'bloco'
                if soma_geral is None:
                    soma_geral = zerar(unidades=0, blocos=0)
                continue
            if isinstance(a, int) and not isinstance(a, bool) and isinstance(linha[1], str) \
                    and linha[1].startswith('PROPRIETÁRIO:') and _vazias(linha, 0, 1):
                if estado not in ('bloco', 'unidade_fechada'):
                    falha('UNIDADE_FORA_DE_SEQUENCIA', n)
                numero = str(a)
                chave = chave_unidade(bloco, numero)
                uid = id_estavel('uni_real', contexto.condominio_id, codigo, chave)
                if uid in unidades:
                    falha('UNIDADE_REPETIDA', n)
                o = origem(n)
                unidades[uid] = Unidade(id=uid, condominio_id=contexto.condominio_id, administradora_id=contexto.administradora_id,
                                        bloco_original=bloco, unidade_original=numero, chave_normalizada=chave,
                                        normalizador_versao='bcf_identidade_textual@1', origem=o)
                nome = ' '.join(linha[1][len('PROPRIETÁRIO:'):].split())
                if not nome:
                    falha('PROPRIETARIO_AUSENTE', n)
                unidade = {'unidade': unidades[uid], 'nome': nome, 'contatos': None, 'pagador': None, 'linha': n}
                soma_unidade, estado = zerar(), 'proprietario'
                continue
            if estado == 'proprietario' and a is None and isinstance(linha[1], str) and _vazias(linha, 1):
                if unidade['contatos'] is not None:
                    falha('CONTATOS_REPETIDOS', n)
                lidos = _contatos(linha[1])
                if lidos is None:
                    falha('CONTATOS_INVALIDOS', n)
                unidade['contatos'] = (lidos, n)
                continue
            if estado == 'proprietario' and isinstance(a, str) and a.startswith('Pagador:') and _vazias(linha, 0):
                unidade['pagador'] = ' '.join(a[len('Pagador:'):].split())
                estado = 'pagador'
                continue
            if tuple(linha[:18]) == CABECALHO and _vazias(linha, *range(18)):
                if estado != 'pagador':
                    falha('CABECALHO_FORA_DE_SEQUENCIA', n)
                estado = 'recibos'
                self._fechar_pessoa(unidade, pessoas, notas, origem)
                continue
            if estado == 'recibos' and isinstance(a, int) and not isinstance(a, bool):
                fechar_recibo()
                numero = str(a)
                if numero in recibos_vistos:
                    falha('RECIBO_REPETIDO', n)
                recibos_vistos.add(numero)
                if not isinstance(linha[5], datetime) or linha[5].time() != datetime.min.time():
                    falha('VENCIMENTO_INVALIDO', n)
                cobranca, advogado, acordo = linha[1], linha[2], linha[3]
                if cobranca not in (None, 'J') or (advogado is not None and not isinstance(advogado, str)) \
                        or (acordo is not None and (isinstance(acordo, bool) or not isinstance(acordo, int))):
                    falha('RECIBO_INVALIDO', n)
                if not _vazias(linha, 0, 1, 2, 3, 5, *VERBA, 15, 17):
                    falha('RECIBO_INVALIDO', n)
                recibo = {'numero': numero, 'cobranca': cobranca or '', 'advogado': advogado or '',
                          'acordo': '' if acordo is None else str(acordo), 'vencimento': linha[5].date(),
                          'valor': moeda(linha[15], n), 'corrigido': moeda(linha[17], n), 'linha': n,
                          'verbas': [verba(linha, n)]}
                continue
            if estado == 'recibos' and a is None and isinstance(linha[7], str) and _vazias(linha, *VERBA):
                if recibo is None:
                    falha('VERBA_SEM_RECIBO', n)
                recibo['verbas'].append(verba(linha, n))
                continue
            if estado == 'recibos' and _rotulos(linha, RESUMO_UNIDADE):
                fechar_recibo()
                if not soma_unidade['recibos'] or i >= len(linhas):
                    falha('RESUMO_UNIDADE_INVALIDO', n)
                conferir(linhas[i], i + 1, {7: 'recibos', 12: 'multa', 13: 'juros', 14: 'correcao', 16: 'total',
                                            19: 'corrigido'}, soma_unidade)
                i += 1
                for k in (*CHAVES, 'recibos'):
                    soma_bloco[k] += soma_unidade[k]
                soma_bloco['unidades'] += 1
                estado = 'unidade_fechada'
                continue
            if estado == 'unidade_fechada' and _rotulos(linha, RESUMO_BLOCO):
                if i >= len(linhas):
                    falha('RESUMO_BLOCO_INVALIDO', n)
                conferir(linhas[i], i + 1, {6: 'unidades', 8: 'recibos', 10: 'multa', 11: 'juros', 12: 'correcao',
                                            14: 'total', 16: 'corrigido'}, soma_bloco)
                i += 1
                for k in (*CHAVES, 'recibos', 'unidades'):
                    soma_geral[k] += soma_bloco[k]
                soma_geral['blocos'] += 1
                blocos_lidos += 1
                estado = 'bloco_fechado'
                continue
            if estado == 'bloco_fechado' and _rotulos(linha, RESUMO_GERAL):
                if i >= len(linhas):
                    falha('RESUMO_GERAL_INVALIDO', n)
                conferir(linhas[i], i + 1, {3: 'blocos', 5: 'unidades', 7: 'recibos', 10: 'multa', 11: 'juros',
                                            12: 'correcao', 14: 'total', 16: 'corrigido'}, soma_geral)
                i += 1
                notas.append(RessalvaLeitura(codigo='BCF_RESUMO_GERAL_RECONCILIADO', gravidade='informativo',
                    origens=(origem(n),), valores_originais=(json.dumps({
                        'codigo': codigo, 'blocos': soma_geral['blocos'], 'unidades': soma_geral['unidades'],
                        'recibos': soma_geral['recibos'], 'total': str(soma_geral['total']),
                        'total_corrigido': str(soma_geral['corrigido'])}),)))
                estado = 'fim'
                continue
            falha('LINHA_NAO_RECONHECIDA', n)
        if estado != 'fim':
            falha('RESUMO_GERAL_AUSENTE', len(linhas))
        if not boletos:
            falha('SEM_RECIBOS')
        notas.append(RessalvaLeitura(codigo='BCF_RELATORIO_SEM_DATA_BASE', gravidade='informativo', origens=(origem(1),),
                                     valores_originais=('O relatório não imprime data-base nem identificação do condomínio.',)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas), boletos=tuple(boletos),
                            ressalvas=tuple(notas))

    @staticmethod
    def _fechar_pessoa(unidade, pessoas, notas, origem):
        u = unidade['unidade']
        o = origem(unidade['linha'])
        contato = None
        if unidade['contatos'] is not None:
            (emails, telefones, outros), n = unidade['contatos']
            oc = origem(n)
            notas.append(RessalvaLeitura(codigo='BCF_CONTATOS_DO_FINANCEIRO', gravidade='informativo', registro_id=u.id,
                origens=(oc,), valores_originais=(json.dumps({'emails': emails, 'telefones': [t.ddd + t.numero for t in telefones],
                                                              'nao_reconhecidos': outros}, ensure_ascii=False),)))
            if outros:
                notas.append(RessalvaLeitura(codigo='BCF_CONTATO_FINANCEIRO_NAO_RECONHECIDO', gravidade='informativo',
                                             registro_id=u.id, origens=(oc,)))
            if nome_normalizado(unidade['pagador']) == nome_normalizado(unidade['nome']):
                contato = Contato(telefones=tuple(telefones[:5]), emails=tuple(emails[:3]), origem=oc)
        if nome_normalizado(unidade['pagador']) != nome_normalizado(unidade['nome']):
            # Pagador distinto: nome financeiro mantido; contatos da linha não são atribuídos a ninguém.
            notas.append(RessalvaLeitura(codigo='BCF_PAGADOR_DIVERGE_DO_PROPRIETARIO', registro_id=u.id, origens=(o,),
                                         valores_originais=(unidade['pagador'] or '',)))
        pessoas.append(Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(unidade['nome'])), unidade_id=u.id,
                              nome=unidade['nome'], relacao_unidade='titular_informado_na_fonte', origem=o,
                              **({'contato': contato} if contato is not None else {})))
