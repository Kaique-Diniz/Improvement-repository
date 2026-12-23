"""META CONTABILIDADE (PDF): relatório "INADIMPLENTES" de um condomínio (JasperReports, páginas giradas /Rotate 90).

Leitura geométrica e fechada. No sistema de coordenadas do conteúdo, as linhas impressas são valores de x e as
colunas, valores de y. Cada página repete o topo ("INADIMPLENTES" e o nome do condomínio; "Situação de
inadimplência até dd/mm/aaaa" e o CNPJ do condomínio) e o cabeçalho (Bloco, Und., Devedor, Doc., Boleto, Situação,
Comp., Vencimento, Valor, Juro, Multa, Total); a primeira página traz ainda uma nota sobre encargos. O rodapé traz a
data/hora de emissão e "N/T". A identidade vem do nome e do CNPJ impressos, nunca do nome do arquivo.

Cada linha é uma cota: bloco e unidade só na primeira linha da unidade; devedor (repetido em cada linha; nome longo
continua 9 pontos abaixo, ou no alto da página seguinte); Doc. (número do documento, "NNNN" ou "NNNNN - p/t") 4 pontos
abaixo; Boleto (opcional, na própria linha da cota); Situação ("Em aberto" ou "Judicial"); competência ("AGO 2026"); vencimento;
valor, juro, multa e total (total = valor + juro + multa). Unidade com mais de uma cota fecha com uma linha só de
valores (soma das cotas). O relatório termina em "NN und. (P%)" com as quatro somas gerais. Linha, unidade e
fechamento são conferidos; nada é inferido.

Competência impressa é a competência da cota; "Judicial" fica na auditoria (informativo), sem alterar a seleção.
Valor é o valor original; juro e multa ficam separados.
"""
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json
import re

from conversor.domain.canonical import (Boleto, Composicao, ItemComposicao, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura, Unidade)
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .condominio21_pdf import _pontos
from .text_support import ContextoLeitura, ErroLeitura, dinheiro_brl, id_estavel

FORMATO = 'meta_inadimplentes_pdf_v1'
TITULO = 'INADIMPLENTES'
NOTA = '*Os valores de encargos financeiros e suas metodologias de cálculo podem sofrer alteração durante o processo de renegociação de dívida.'
CABECALHO = ('Bloco', 'Und.', 'Devedor', 'Doc.', 'Boleto', 'Situação', 'Comp.', 'Vencimento', 'Valor', 'Juro', 'Multa',
             'Total')
SITUACOES = ('Em aberto', 'Judicial')
MESES = {m: i for i, m in enumerate(('JAN', 'FEV', 'MAR', 'ABR', 'MAI', 'JUN', 'JUL', 'AGO', 'SET', 'OUT', 'NOV', 'DEZ'), 1)}
# Colunas (y do conteúdo).
Y_BLOCO, Y_UND, Y_NOME, Y_DOC, Y_BOLETO = (15.0, 60.0), (60.0, 130.0), (130.0, 270.0), (270.0, 340.0), (340.0, 430.0)
Y_SITUACAO, Y_COMP, Y_VENC, Y_VALORES = (430.0, 500.0), (500.0, 545.0), (545.0, 600.0), 600.0
X_RODAPE = 570.0
DX_DOC, DX_NOME = (2.5, 6.0), (7.5, 11.0)
MONETARIOS = ('valor', 'juro', 'multa', 'total')
DINHEIRO = re.compile(r'-?[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')
DOC = re.compile(r'[0-9]{3,8}(?: - [0-9]{1,3}/[0-9]{1,3})?')
BOLETO = re.compile(r'[0-9]{8,20}')
COMP = re.compile(r'(' + '|'.join(MESES) + r') ([0-9]{4})')
POSICAO = re.compile(r'Situação de inadimplência até ([0-9]{2}/[0-9]{2}/[0-9]{4})')
CNPJ = re.compile(r'([0-9]{2})\.([0-9]{3})\.([0-9]{3})/([0-9]{4})-([0-9]{2})')
FINAL = re.compile(r'([0-9]+) und\. \(([0-9]+)%\)')
EMISSAO = re.compile(r'([0-9]{2}/[0-9]{2}/[0-9]{4}) ([0-9]{2}:[0-9]{2}:[0-9]{2})')


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('META_' + codigo, pagina=pagina, linha=linha)


def _identificador(doc):
    """Doc. impresso como identificador estável: "12345 - 1/2" -> "12345-1.2" (texto original na auditoria)."""
    return doc.replace(' ', '').replace('/', '.')


def _em(item, faixa):
    return faixa[0] <= item[1] < faixa[1]


def _linhas(partes):
    """[(x, [(x, y, texto)...])] agrupando itens da mesma linha impressa (mesmo x), em ordem de leitura."""
    grupos = []
    for x, y, t in sorted(partes, key=lambda p: (p[0], p[1])):
        if grupos and abs(grupos[-1][0] - x) < 1.5:
            grupos[-1][1].append((x, y, t))
        else:
            grupos.append((x, [(x, y, t)]))
    return [(x, sorted(itens, key=lambda p: p[1])) for x, itens in grupos]


def _topo(linhas, pi):
    """(nome, cnpj, posição, índice da primeira linha do corpo); FORMATO_DESCONHECIDO se não for este relatório."""
    textos = [[t for _, _, t in itens] for _, itens in linhas[:4]]
    if len(textos) < 3 or len(textos[0]) != 2 or textos[0][0] != TITULO or len(textos[1]) != 2:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    posicao, cnpj = POSICAO.fullmatch(textos[1][0]), CNPJ.fullmatch(textos[1][1])
    if not posicao or not cnpj:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    i = 2
    if textos[i] == [NOTA]:
        i += 1
    if len(textos) <= i or tuple(textos[i]) != CABECALHO:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        data = datetime.strptime(posicao[1], '%d/%m/%Y').date()
    except ValueError:
        falha('DATA_DE_POSICAO_INVALIDA', pi)
    return ' '.join(textos[0][1].split()), ''.join(cnpj.groups()), data, i + 1, i == 3


def identificar(conteudo):
    """(nome, CNPJ) impressos na primeira página; não lê as cotas."""
    for pi, total, partes in _pontos(conteudo):
        nome, cnpj, *_ = _topo(_linhas([p for p in partes if p[0] < X_RODAPE]), pi)
        return nome, cnpj
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def _valores(itens, pi, n):
    textos = [t for x, y, t in itens if y >= Y_VALORES]
    if len(textos) != 4 or not all(DINHEIRO.fullmatch(t) for t in textos):
        falha('VALORES_INVALIDOS', pi, n)
    numeros = dict(zip(MONETARIOS, (dinheiro_brl(t) for t in textos)))
    if numeros['valor'] + numeros['juro'] + numeros['multa'] != numeros['total']:
        falha('TOTAL_DA_LINHA_DIVERGENTE', pi, n)
    return numeros


def _soma(cotas):
    return {k: sum((c[k] for c in cotas), Decimal(0)) for k in MONETARIOS}


class LeitorMetaInadimplentesPDF:
    formato_id = FORMATO

    def __init__(self, nome_impresso, cnpj_impresso):
        self.esperado = (normalizar_assinatura(nome_impresso), cnpj_impresso)

    def ler(self, conteudo, *, contexto):
        digest = sha256(conteudo).hexdigest()
        topo, emissao, unidades, cotas, final, atual, ultima = None, None, [], [], None, None, None
        paginas_vistas = 0
        for pi, total_paginas, partes in _pontos(conteudo):
            paginas_vistas += 1
            corpo = [p for p in partes if p[0] < X_RODAPE]
            rodape = sorted((p for p in partes if p[0] >= X_RODAPE), key=lambda p: p[1])
            textos_rodape = [t for _, _, t in rodape]
            if (len(textos_rodape) != 3 or not EMISSAO.fullmatch(textos_rodape[0])
                    or textos_rodape[1:] != [str(pi), f'/{total_paginas}']):
                falha('RODAPE_INVALIDO', pi)
            if emissao not in (None, textos_rodape[0]):
                falha('EMISSAO_DIVERGENTE', pi)
            emissao = textos_rodape[0]
            linhas = _linhas(corpo)
            nome, cnpj, posicao, inicio, com_nota = _topo(linhas, pi)
            if com_nota != (pi == 1):
                falha('CABECALHO_DIVERGENTE', pi)
            if topo is None:
                if (normalizar_assinatura(nome), cnpj) != self.esperado:
                    falha('IDENTIDADE_DIVERGENTE', pi)
                topo = (nome, cnpj, posicao)
            elif (nome, cnpj, posicao) != topo:
                falha('CABECALHO_DIVERGENTE', pi)
            ancora = None  # linha de cota desta página (x) para Doc./continuação do nome
            for n, (x, itens) in enumerate(linhas[inicio:], inicio + 1):
                if final is not None:
                    falha('CONTEUDO_APOS_FECHAMENTO', pi, n)
                venc = [i for i in itens if _em(i, Y_VENC)]
                valores = [i for i in itens if i[1] >= Y_VALORES]
                resto = [i for i in itens if i[1] < Y_VALORES and not _em(i, Y_VENC)]
                if venc:
                    # Linha de cota.
                    bloco = [t for i in resto if _em(i, Y_BLOCO) for t in [i[2]]]
                    und = [t for i in resto if _em(i, Y_UND) for t in [i[2]]]
                    nomes = [t for i in resto if _em(i, Y_NOME) for t in [i[2]]]
                    sit = [t for i in resto if _em(i, Y_SITUACAO) for t in [i[2]]]
                    comp = [t for i in resto if _em(i, Y_COMP) for t in [i[2]]]
                    boleto = [t for i in resto if _em(i, Y_BOLETO) for t in [i[2]]]
                    if (len(venc) != 1 or len(nomes) != 1 or len(sit) != 1 or len(comp) != 1 or len(bloco) != len(und)
                            or len(bloco) > 1 or len(boleto) > 1
                            or len(resto) != len(bloco) + len(und) + len(boleto) + 3):
                        falha('LINHA_NAO_RECONHECIDA', pi, n)
                    if boleto and not BOLETO.fullmatch(boleto[0]):
                        falha('BOLETO_INVALIDO', pi, n)
                    if sit[0] not in SITUACOES:
                        falha('SITUACAO_NAO_RECONHECIDA', pi, n)
                    mc = COMP.fullmatch(comp[0])
                    if not mc:
                        falha('COMPETENCIA_INVALIDA', pi, n)
                    try:
                        vencimento = datetime.strptime(venc[0][2], '%d/%m/%Y').date()
                    except ValueError:
                        falha('VENCIMENTO_INVALIDO', pi, n)
                    if bloco:
                        if not re.fullmatch(r'[0-9A-Z]{1,4}', bloco[0]) or not re.fullmatch(r'[0-9A-Z]{1,6}', und[0]):
                            falha('UNIDADE_NAO_RECONHECIDA', pi, n)
                        if atual is not None:
                            self._fechar(atual, pi, n)
                        atual = {'bloco': bloco[0], 'unidade': und[0], 'cotas': [], 'subtotal': None,
                                 'origem': (pi, n)}
                        unidades.append(atual)
                    elif atual is None or atual['subtotal'] is not None:
                        falha('COTA_FORA_DE_UNIDADE', pi, n)
                    cota = {'nome': nomes[0], 'situacao': sit[0], 'competencia': f'{mc[2]}-{MESES[mc[1]]:02d}',
                            'competencia_impressa': comp[0], 'vencimento': vencimento, 'vencimento_impresso': venc[0][2],
                            'doc': None, 'boleto': boleto[0] if boleto else None, 'pagina': pi, 'linha': n, **_valores(itens, pi, n)}
                    atual['cotas'].append(cota)
                    cotas.append(cota)
                    ancora, ultima = x, cota
                    continue
                if any(_em(i, Y_BLOCO) and FINAL.fullmatch(i[2]) for i in itens):
                    m = FINAL.fullmatch(resto[0][2]) if len(resto) == 1 else None
                    if not m or atual is None:
                        falha('FECHAMENTO_INVALIDO', pi, n)
                    self._fechar(atual, pi, n)
                    final = {'unidades': int(m[1]), 'percentual': m[2], 'pagina': pi, 'linha': n, **_valores(itens, pi, n)}
                    atual = None
                    continue
                if valores and not resto:
                    # Total da unidade.
                    if atual is None or atual['subtotal'] is not None or not atual['cotas']:
                        falha('TOTAL_DA_UNIDADE_FORA_DE_LUGAR', pi, n)
                    numeros = _valores(itens, pi, n)
                    if _soma(atual['cotas']) != numeros:
                        falha('TOTAL_DA_UNIDADE_DIVERGENTE', pi, n)
                    atual['subtotal'] = numeros
                    ancora = None
                    continue
                if valores:
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
                if ancora is None and pi > 1 and ultima is not None and len(resto) == 1 and _em(resto[0], Y_NOME) \
                        and not ultima.get('continuado_na_pagina') and ultima['pagina'] == pi - 1 and atual is not None \
                        and atual['subtotal'] is None:
                    # Nome longo partido na quebra de página: continua no alto da página seguinte.
                    ultima['nome'] += ' ' + resto[0][2]
                    ultima['continuado_na_pagina'] = True
                    continue
                if ancora is None:
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
                dx = x - ancora
                docs = [i for i in resto if _em(i, Y_DOC)]
                nomes = [i for i in resto if _em(i, Y_NOME)]
                if DX_DOC[0] <= dx < DX_DOC[1] and len(docs) == 1 and len(resto) == 1 and ultima['doc'] is None:
                    if not DOC.fullmatch(docs[0][2]):
                        falha('DOCUMENTO_INVALIDO', pi, n)
                    ultima['doc'] = docs[0][2]
                    continue
                if DX_NOME[0] <= dx < DX_NOME[1] and len(resto) == 1 and nomes and not ultima.get('continuacao'):
                    ultima['nome'] += ' ' + nomes[0][2]
                    ultima['continuacao'] = True
                    continue
                falha('LINHA_NAO_RECONHECIDA', pi, n)
        if topo is None:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        if final is None or not cotas:
            falha('FECHAMENTO_AUSENTE')
        if final['unidades'] != len(unidades) or _soma(cotas) != {k: final[k] for k in MONETARIOS}:
            falha('FECHAMENTO_DIVERGENTE', final['pagina'], final['linha'])
        if any(c['doc'] is None for c in cotas):
            falha('DOCUMENTO_AUSENTE')
        if [k for k, q in Counter(_identificador(c['doc']) for c in cotas).items() if q > 1]:
            falha('DOCUMENTO_REPETIDO')
        if [k for k, q in Counter((u['bloco'], u['unidade']) for u in unidades).items() if q > 1]:
            falha('UNIDADE_REPETIDA')
        nome, cnpj, posicao = topo

        def origem(pagina, linha, identificador):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=pagina, linha=linha,
                          identificador=identificador, data_fonte=posicao)

        lista, pessoas, boletos, notas = [], [], [], []
        for u in unidades:
            pagina, linha = u['origem']
            o = origem(pagina, linha, f'p{pagina}_l{linha}_unidade')
            chave = chave_unidade(u['bloco'], u['unidade'])
            un = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                         administradora_id=contexto.administradora_id, bloco_original=u['bloco'],
                         unidade_original=u['unidade'], chave_normalizada=chave,
                         normalizador_versao='meta_identidade_textual@1', origem=o)
            nomes = list(dict.fromkeys(' '.join(c['nome'].split()) for c in u['cotas']))
            lista.append(un)
            pessoas.append(Pessoa(id=id_estavel('devedor_meta', un.id, normalizar_assinatura(nomes[0])),
                                  unidade_id=un.id, nome=nomes[0], origem=o,
                                  relacao_unidade='devedor_informado_no_relatorio_de_inadimplentes'))
            distintos = len({normalizar_assinatura(n) for n in nomes}) > 1
            notas.append(RessalvaLeitura(codigo='META_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=un.id,
                origens=(o,), valores_originais=(json.dumps({'bloco': u['bloco'], 'unidade': u['unidade'],
                    'devedores': nomes, 'cotas': len(u['cotas']),
                    'total_unidade': {k: str(v) for k, v in _soma(u['cotas']).items()}}, ensure_ascii=False),)))
            for c in u['cotas']:
                oc = origem(c['pagina'], c['linha'], f"p{c['pagina']}_l{c['linha']}_doc_{_identificador(c['doc'])}")
                bid = id_estavel('boleto_meta', contexto.condominio_id, c['doc'])
                boletos.append(Boleto(id=bid, identificador=_identificador(c['doc']), condominio_id=contexto.condominio_id,
                    unidade_id=un.id, vencimento=c['vencimento'], competencia=c['competencia'],
                    composicao=Composicao(total_original=c['valor'], itens=(ItemComposicao(
                        codigo='principal', valor=c['valor'], origem=oc, descricao_original='Valor'),)),
                    juros=c['juro'], multa=c['multa'], origens=(oc,)))
                notas.append(RessalvaLeitura(codigo='META_COTA_ORIGINAL', gravidade='informativo', registro_id=bid,
                    origens=(oc,), valores_originais=(json.dumps({
                        'doc': c['doc'], 'boleto': c['boleto'], 'devedor': ' '.join(c['nome'].split()),
                        'situacao': c['situacao'], 'competencia': c['competencia_impressa'],
                        'vencimento': c['vencimento_impresso'], **{k: str(c[k]) for k in MONETARIOS}},
                        ensure_ascii=False),)))
                if c['situacao'] == 'Judicial':
                    # Marca preservada sem alterar a seleção pelo prazo.
                    notas.append(RessalvaLeitura(codigo='META_COTA_EM_COBRANCA_JUDICIAL', gravidade='informativo',
                                                 registro_id=bid, origens=(oc,), valores_originais=(c['situacao'],)))
                if distintos:
                    # Devedores diferentes na mesma unidade: titular ambíguo, cota retida para revisão.
                    notas.append(RessalvaLeitura(codigo='META_DEVEDORES_DISTINTOS_NA_UNIDADE', gravidade='critico',
                        registro_id=bid, origens=(oc,), valores_originais=(f"{u['bloco']}-{u['unidade']}",)))
        notas.append(RessalvaLeitura(codigo='META_FECHAMENTO_RECONCILIADO', gravidade='informativo',
            origens=(origem(final['pagina'], final['linha'], 'fechamento'),), valores_originais=(json.dumps({
                'posicao': posicao.isoformat(), 'cnpj': cnpj, 'emissao': emissao, 'paginas': paginas_vistas,
                'unidades': len(lista), 'cotas': len(cotas), 'percentual_impresso': final['percentual'],
                'situacoes': dict(Counter(c['situacao'] for c in cotas)),
                **{k: str(final[k]) for k in MONETARIOS}}, ensure_ascii=False),)))
        return LoteCanonico(unidades=tuple(lista), pessoas=tuple(pessoas), boletos=tuple(boletos), ressalvas=tuple(notas))

    @staticmethod
    def _fechar(unidade, pi, n):
        if len(unidade['cotas']) > 1 and unidade['subtotal'] is None:
            falha('UNIDADE_SEM_TOTAL', pi, n)


def reconhecer_meta(conteudo, perfis, *, cadastro=False, escolha=None):
    """Perfil pelo nome e pelo CNPJ impressos."""
    if cadastro:
        raise ErroLeitura('META_RELATORIO_NAO_E_CADASTRO')
    nome, cnpj = identificar(conteudo)
    candidatos = [p for p in perfis.values() if p.get('familia') == 'meta_pdf' and p.get('cnpj_impresso') == cnpj
                  and normalizar_assinatura(nome) in {normalizar_assinatura(a) for a in p['aliases']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    LeitorMetaInadimplentesPDF(perfil['aliases'][0], perfil['cnpj_impresso']).ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], FORMATO, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica='condominio_e_cnpj_impressos_no_documento'), perfil['id'], FORMATO
