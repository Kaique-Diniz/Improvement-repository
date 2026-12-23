"""CONDOFY (PDF): "Relatório de Devedores com Reajuste" de um condomínio.

Leitura geométrica e fechada. O topo imprime o título, o nome do condomínio, a "Data da atualização",
o endereço, o CNPJ do condomínio, os parâmetros (multa/juros) e o índice de correção; a administradora
não é impressa. A identidade vem do nome e do CNPJ impressos, nunca do nome do arquivo.

Duas seções, nesta ordem e cada uma opcional: "Cotas normais" (situação "Normal") e "Cotas em
negociação e/ou em processo judicial" ("Jurídico" ou "Em Acordo"). Cada seção repete o cabeçalho
(Unidade, Nome Cliente, Status, Vencimento, Valor Base, Multa, Juros, Correção, Total) e fecha com
"Total geral". Por unidade: a primeira linha traz "bloco-unidade" ("-NN", "-Casa NN" com bloco vazio, ou
"Bloco N-NNN", "Torre N-NNN") e o nome, que pode continuar na linha seguinte; cada linha é uma cota (situação, vencimento dd-mm-aaaa e os cinco valores,
correção podendo ser negativa); "NN Total" fecha a unidade (ou "Casa NN" com os valores e "Total" sozinho na linha seguinte). Só a primeira
página traz o topo; as seguintes continuam o corpo do alto da página (ou repetem o mesmo topo). O relatório não imprime competência nem
número do documento: o boleto é identificado pela unidade e pelo vencimento; Valor Base é o valor
original, multa/juros/correção ficam separados. Linha, unidade e seção são conferidas.
"""
from collections import Counter
from datetime import datetime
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

FORMATO = 'condofy_devedores_reajuste_pdf_v1'
TITULO = 'Relatório de Devedores com Reajuste'
CABECALHO = ('Unidade', 'Nome Cliente', 'Status', 'Vencimento', 'Valor Base', 'Multa', 'Juros', 'Correção', 'Total')
SECOES = {'Cotas normais': ('normal', ('Normal',)),
          'Cotas em negociação e/ou em processo judicial': ('negociacao_ou_judicial', ('Jurídico', 'Em Acordo'))}
TOPO_Y, CORPO_Y = (650.0, 720.0), 650.0
X_ESQUERDA, X_DIREITA = (20.0, 60.0), (380.0, 400.0)
X_NOME, X_STATUS, X_VENC = (60.0, 160.0), (160.0, 205.0), (205.0, 270.0)
X_VALORES = (('valor', 270.0, 335.0), ('multa', 335.0, 395.0), ('juros', 395.0, 450.0),
             ('correcao', 450.0, 505.0), ('total', 505.0, 580.0))
MONETARIOS = tuple(k for k, *_ in X_VALORES)
VALOR = re.compile(r'(-?)R\$ ([0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2})')
UNIDADE = re.compile(r'(|Bloco [0-9]{1,3}|Torre [0-9]{1,3})-([0-9]{1,4}|(?:Casa|Loja|Sala) [0-9]{1,4})')
TOTAL_UNIDADE = re.compile(r'([0-9]{1,4}|(?:Casa|Loja|Sala) [0-9]{1,4}) Total')
CNPJ = re.compile(r'CNPJ: ([0-9]{14})')
ATUALIZACAO = re.compile(r'Data da atualização: ([0-9]{2}/[0-9]{2}/[0-9]{4})')
# (administradora_id, condominio_id) -> (nome impresso, CNPJ impresso)
CONDOMINIOS = {('condofy', 'cond_condofy_imigrantes'): ('Imigrantes', '29205536000125'),
               ('condofy', 'cond_condofy_residencial_osorio_franco'): ('Osório Franco', '18472129000168'),
               ('condofy', 'cond_condofy_solar_dos_duques'): ('Solar dos Duques', '00120484000102'),
               ('condofy', 'cond_condofy_horizons_alto_da_lapa'): ('Horizons Alto da Lapa', '08385670000185'),
               ('condofy', 'cond_condofy_shopping_maria_paula'): ('Shopping Maria Paula', '05241769000115')}


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('CONDOFY_' + codigo, pagina=pagina, linha=linha)


def _linhas(partes, topo):
    grupos = []
    for x, y, t in sorted((p for p in partes if p[1] < topo), key=lambda p: (-p[1], p[0])):
        if grupos and abs(grupos[-1][0] - y) < 1.5:
            grupos[-1][1].append((x, y, t))
        else:
            grupos.append((y, [(x, y, t)]))
    return [(y, sorted(itens)) for y, itens in grupos]


def _topo(partes):
    """{rotulo: texto} do cabeçalho do relatório; FORMATO_DESCONHECIDO se não for este relatório."""
    itens = sorted((p for p in partes if TOPO_Y[0] < p[1] < TOPO_Y[1]), key=lambda p: (-p[1], p[0]))
    esquerda = [t for x, y, t in itens if X_ESQUERDA[0] <= x < X_ESQUERDA[1]]
    direita = [t for x, y, t in itens if X_DIREITA[0] <= x < X_DIREITA[1]]
    if len(esquerda) != 5 or esquerda[0] != TITULO or len(direita) != 3 or len(esquerda) + len(direita) != len(itens):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    atualizacao, cnpj = ATUALIZACAO.fullmatch(direita[0]), CNPJ.fullmatch(esquerda[4])
    if not atualizacao or not cnpj or not direita[1].startswith('Parâmetros: ') or not direita[2].startswith('Correção: '):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        data = datetime.strptime(atualizacao[1], '%d/%m/%Y').date()
    except ValueError:
        falha('DATA_DE_ATUALIZACAO_INVALIDA', 1)
    return {'nome': esquerda[1], 'endereco': (esquerda[2], esquerda[3]), 'cnpj': cnpj[1], 'atualizacao': data,
            'parametros': direita[1], 'correcao_indice': direita[2]}


def identificar(conteudo):
    """(nome, CNPJ) impressos na primeira página; não lê as cotas."""
    for pi, total, partes in _pontos(conteudo):
        topo = _topo(partes)
        return topo['nome'], topo['cnpj']
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def _valores(itens, pi, n):
    numeros = {}
    for nome, a, b in X_VALORES:
        textos = [t for x, y, t in itens if a <= x < b]
        m = VALOR.fullmatch(textos[0]) if len(textos) == 1 else None
        if not m:
            falha('VALOR_INVALIDO', pi, n)
        numeros[nome] = -dinheiro_brl(m[2]) if m[1] else dinheiro_brl(m[2])
    if numeros['valor'] + numeros['multa'] + numeros['juros'] + numeros['correcao'] != numeros['total']:
        falha('TOTAL_DA_LINHA_DIVERGENTE', pi, n)
    return numeros


def _soma(registros):
    return {k: sum((r[k] for r in registros), Decimal(0)) for k in MONETARIOS}


class LeitorCondofyDevedoresPDF:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        esperado = CONDOMINIOS.get((contexto.administradora_id, contexto.condominio_id))
        if esperado is None:
            falha('CONTEXTO_DIVERGENTE')
        digest = sha256(conteudo).hexdigest()
        topo, registros, unidades, fechamentos = None, [], {}, []
        secao, estado, atual, ordem_secoes = None, 'inicio', None, []
        for pi, total_paginas, partes in _pontos(conteudo):
            corpo_topo = CORPO_Y
            if pi == 1:
                topo = _topo(partes)
                if (topo['nome'], topo['cnpj']) != esperado:
                    falha('IDENTIDADE_DIVERGENTE', pi)
            elif any(t == TITULO for x, y, t in partes):
                # Página seguinte com topo: só o mesmo topo da primeira.
                if _topo(partes) != topo:
                    falha('CABECALHO_DIVERGENTE', pi)
            else:
                # Páginas seguintes sem topo (Osório Franco): o corpo continua do alto da página.
                corpo_topo = 900.0
            for n, (y, itens) in enumerate(_linhas(partes, corpo_topo), 1):
                textos = [t for x, y_, t in itens]
                primeiro = itens[0]
                if len(itens) == 1 and primeiro[2] in SECOES:
                    nome_secao = primeiro[2]
                    if estado not in ('inicio', 'fechada') or nome_secao in ordem_secoes or (
                            ordem_secoes and list(SECOES).index(nome_secao) < list(SECOES).index(ordem_secoes[-1])):
                        falha('SECAO_FORA_DE_ORDEM', pi, n)
                    ordem_secoes.append(nome_secao)
                    secao, estado = nome_secao, 'titulo'
                    continue
                if tuple(textos) == CABECALHO:
                    if estado not in ('titulo', 'cotas', 'unidade_fechada'):
                        falha('CABECALHO_FORA_DE_LUGAR', pi, n)
                    estado = 'cabecalho' if estado == 'titulo' else estado
                    continue
                if estado == 'inicio' or estado == 'fechada':
                    falha('CONTEUDO_FORA_DE_SECAO', pi, n)
                if estado == 'total_partido':
                    # "Casa 20" + valores e, na linha seguinte, só "Total" (rótulo quebrado).
                    if textos != ['Total'] or not X_ESQUERDA[0] <= primeiro[0] < X_ESQUERDA[1]:
                        falha('TOTAL_DA_UNIDADE_INCOMPLETO', pi, n)
                    estado = 'unidade_fechada'
                    continue
                if primeiro[2] == 'Total geral' and len(itens) == 6:
                    if estado != 'unidade_fechada':
                        falha('TOTAL_GERAL_FORA_DE_LUGAR', pi, n)
                    numeros = _valores(itens, pi, n)
                    da_secao = [r for r in registros if r['secao'] == SECOES[secao][0]]
                    if _soma(da_secao) != {k: numeros[k] for k in MONETARIOS}:
                        falha('TOTAL_GERAL_DIVERGENTE', pi, n)
                    fechamentos.append({'secao': SECOES[secao][0], 'cotas': len(da_secao), 'pagina': pi, 'linha': n,
                                        **{k: str(v) for k, v in numeros.items()}})
                    estado, atual = 'fechada', None
                    continue
                na_esquerda = X_ESQUERDA[0] <= primeiro[0] < X_ESQUERDA[1]
                m_total = TOTAL_UNIDADE.fullmatch(primeiro[2]) if na_esquerda else None
                partido = (na_esquerda and len(itens) == 6 and atual is not None and primeiro[2] == atual['unidade']
                           and not primeiro[2].startswith('-'))
                if (m_total or partido) and len(itens) == 6:
                    if atual is None or estado != 'cotas' or (m_total and m_total[1] != atual['unidade']):
                        falha('TOTAL_DA_UNIDADE_FORA_DE_LUGAR', pi, n)
                    numeros = _valores(itens, pi, n)
                    if _soma(atual['cotas']) != {k: numeros[k] for k in MONETARIOS}:
                        falha('TOTAL_DA_UNIDADE_DIVERGENTE', pi, n)
                    estado, atual = ('unidade_fechada' if m_total else 'total_partido'), None
                    continue
                if len(itens) == 1 and X_NOME[0] <= primeiro[0] < X_NOME[1]:
                    # Continuação do nome do cliente, só logo depois da primeira cota desse cliente.
                    cliente = atual['clientes'][-1] if atual is not None else None
                    if cliente is None or cliente['cotas'] != 1 or cliente['continuacao'] >= 2:
                        falha('LINHA_NAO_RECONHECIDA', pi, n)
                    cliente['nome'] += ' ' + primeiro[2]
                    cliente['continuacao'] += 1
                    continue
                esquerda = [t for x, y_, t in itens if X_ESQUERDA[0] <= x < X_ESQUERDA[1]]
                nome = [t for x, y_, t in itens if X_NOME[0] <= x < X_NOME[1]]
                status = [t for x, y_, t in itens if X_STATUS[0] <= x < X_STATUS[1]]
                venc = [t for x, y_, t in itens if X_VENC[0] <= x < X_VENC[1]]
                if len(itens) != len(esquerda) + len(nome) + len(status) + len(venc) + 5 or len(status) != 1 or len(venc) != 1:
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
                if esquerda:
                    m = UNIDADE.fullmatch(esquerda[0]) if len(esquerda) == 1 and len(nome) == 1 else None
                    if not m or estado not in ('cabecalho', 'unidade_fechada'):
                        falha('UNIDADE_NAO_RECONHECIDA', pi, n)
                    atual = {'bloco': m[1], 'unidade': m[2], 'cotas': [], 'origem': (pi, n), 'secao': SECOES[secao][0],
                             'clientes': [{'nome': nome[0], 'continuacao': 0, 'cotas': 0, 'origem': (pi, n)}]}
                    unidades.setdefault((m[1], m[2]), []).append(atual)
                elif atual is None or estado != 'cotas' or len(nome) > 1:
                    falha('LINHA_NAO_RECONHECIDA', pi, n)
                elif nome:
                    # Outro "Nome Cliente" no meio da mesma unidade: preservado por cota, nunca escolhido.
                    atual['clientes'].append({'nome': nome[0], 'continuacao': 0, 'cotas': 0, 'origem': (pi, n)})
                if status[0] not in SECOES[secao][1]:
                    falha('SITUACAO_NAO_RECONHECIDA', pi, n)
                try:
                    vencimento = datetime.strptime(venc[0], '%d-%m-%Y').date()
                except ValueError:
                    falha('VENCIMENTO_INVALIDO', pi, n)
                r = {'unidade': (atual['bloco'], atual['unidade']), 'secao': SECOES[secao][0], 'situacao': status[0],
                     'vencimento': vencimento, 'vencimento_impresso': venc[0], 'pagina': pi, 'linha': n,
                     'cliente': atual['clientes'][-1], **_valores(itens, pi, n)}
                atual['clientes'][-1]['cotas'] += 1
                atual['cotas'].append(r)
                registros.append(r)
                estado = 'cotas'
        if topo is None:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        if estado != 'fechada' or not registros:
            falha('FECHAMENTO_AUSENTE')
        repetidos = [k for k, q in Counter((r['unidade'], r['vencimento']) for r in registros).items() if q > 1]
        if repetidos:
            falha('COTA_REPETIDA')
        atualizacao = topo['atualizacao']

        def origem(pagina, linha, identificador):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=pagina, linha=linha,
                          identificador=identificador, data_fonte=atualizacao)

        lista_unidades, pessoas, boletos, notas = [], [], [], []
        for (bloco, numero), blocos in unidades.items():
            clientes = [c for b in blocos for c in b['clientes']]
            distintos = len({normalizar_assinatura(c['nome']) for c in clientes}) > 1
            pagina, linha = blocos[0]['origem']
            o = origem(pagina, linha, f'p{pagina}_l{linha}_unidade')
            chave = chave_unidade(bloco, numero)
            u = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                        administradora_id=contexto.administradora_id, bloco_original=bloco, unidade_original=numero,
                        chave_normalizada=chave, normalizador_versao='condofy_identidade_textual@1', origem=o)
            nome = ' '.join(clientes[0]['nome'].split())
            lista_unidades.append(u)
            pessoas.append(Pessoa(id=id_estavel('cliente_condofy', u.id, nome), unidade_id=u.id, nome=nome, origem=o,
                                  relacao_unidade='cliente_informado_no_relatorio_de_devedores'))
            notas.append(RessalvaLeitura(codigo='CONDOFY_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                origens=(o,), valores_originais=(json.dumps({'unidade_impressa': f'{bloco}-{numero}', 'nome': nome,
                    'clientes': [' '.join(c['nome'].split()) for c in clientes],
                    'secoes': [b['secao'] for b in blocos]}, ensure_ascii=False),)))
            for r in (c for b in blocos for c in b['cotas']):
                oc = origem(r['pagina'], r['linha'], f"p{r['pagina']}_l{r['linha']}")
                identificador = f"{(bloco + '-' if bloco else '') + numero}_{r['vencimento_impresso']}".replace(' ', '')
                rid = id_estavel('boleto_condofy', contexto.condominio_id, u.id, r['vencimento'].isoformat())
                boletos.append(Boleto(id=rid, identificador=identificador, condominio_id=contexto.condominio_id,
                    unidade_id=u.id, vencimento=r['vencimento'], competencia=None,
                    composicao=Composicao(total_original=r['valor'], itens=(ItemComposicao(
                        codigo='principal', valor=r['valor'], origem=oc, descricao_original='Valor Base'),)),
                    juros=r['juros'], multa=r['multa'], correcao=r['correcao'], origens=(oc,)))
                if distintos:
                    # Clientes diferentes na mesma unidade: titular ambíguo, cota retida para revisão.
                    notas.append(RessalvaLeitura(codigo='CONDOFY_CLIENTES_DISTINTOS_NA_UNIDADE', gravidade='critico',
                        registro_id=rid, origens=(oc,), valores_originais=(f'{bloco}-{numero}',)))
                original = {'bloco': bloco, 'unidade': numero, 'cliente': ' '.join(r['cliente']['nome'].split()), 'secao': r['secao'], 'situacao': r['situacao'],
                            'vencimento': r['vencimento_impresso'], **{k: str(r[k]) for k in MONETARIOS}}
                notas.append(RessalvaLeitura(codigo='CONDOFY_COTA_ORIGINAL', gravidade='informativo', registro_id=rid,
                                             origens=(oc,), valores_originais=(json.dumps(original, ensure_ascii=False),)))
                if r['situacao'] != 'Normal':
                    # Marca preservada sem alterar a seleção pelo prazo (precedente de 11/12/2026, a validar).
                    codigo = 'CONDOFY_COTA_EM_ACORDO' if r['situacao'] == 'Em Acordo' else 'CONDOFY_COTA_EM_COBRANCA_JURIDICA'
                    notas.append(RessalvaLeitura(codigo=codigo, gravidade='informativo', registro_id=rid,
                                                 origens=(oc,), valores_originais=(r['situacao'],)))
        notas.append(RessalvaLeitura(codigo='CONDOFY_FECHAMENTO_RECONCILIADO', gravidade='informativo',
            origens=(origem(1, None, 'p1_topo'),), valores_originais=(json.dumps({
                'data_atualizacao': atualizacao.isoformat(), 'cnpj': topo['cnpj'], 'parametros': topo['parametros'],
                'correcao': topo['correcao_indice'], 'unidades': len(lista_unidades), 'cotas': len(registros),
                'secoes': fechamentos}, ensure_ascii=False),)))
        return LoteCanonico(unidades=tuple(lista_unidades), pessoas=tuple(pessoas), boletos=tuple(boletos),
                            ressalvas=tuple(notas))


def reconhecer_condofy(conteudo, perfis, *, cadastro=False, escolha=None):
    """Perfil pelo nome e pelo CNPJ impressos; o código de origem é o id do perfil."""
    if cadastro:
        raise ErroLeitura('CONDOFY_RELATORIO_NAO_E_CADASTRO')
    nome, cnpj = identificar(conteudo)
    candidatos = [p for p in perfis.values() if p.get('familia') == 'condofy_pdf' and p.get('cnpj_impresso') == cnpj
                  and normalizar_assinatura(nome) in {normalizar_assinatura(a) for a in p['aliases']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    LeitorCondofyDevedoresPDF().ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], FORMATO, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica='condominio_e_cnpj_impressos_no_documento'), perfil['id'], FORMATO
