"""uCondo (PDF): "Relatório de Inadimplentes" de um condomínio.

Leitura geométrica e fechada. Cada página repete o topo (título, nome do condomínio, "Período dd/mm/aaaa à
dd/mm/aaaa") e o rodapé ("Gerado em dd/mm/aaaa hh:mm", "uCondo - Sistema de Gestão de Condomínios",
"Página N de M"). A identidade vem do nome impresso do condomínio, nunca do nome do arquivo; o relatório não
imprime CNPJ nem código.

Por unidade: "Quadra C1 lote 0001", "Bloco 01 apto 12", "Bloco BL 01 apto 1102" ou "Bloco 01 apto LOTE 07" (texto
preservado: bloco "C1"/"01"/"BL 01", unidade "0001"/"12"/"1102"/"LOTE 07"); a linha seguinte traz nome,
CPF/CNPJ, telefone(s) e e-mail impressos (cada campo opcional, exceto o nome; telefone fora do padrão
"(DD) NNNNN-NNNN" e e-mail fora do padrão ficam só na auditoria, com alerta; e-mails separados por ";" viram contatos separados); o cabeçalho (Pendência,
Vencimento, Valor Original, Correção, Multa, Juros, Honorários, Total); uma linha por pendência ("Ref. Julho de
2026", vencimento e os seis valores) e uma linha só com os seis valores, que fecha a unidade. Uma unidade pode
continuar na página seguinte. O relatório termina em "Totalizações Gerais" com a quantidade de unidades, de
atrasos e as seis somas. Cada linha (total = original + correção + multa + juros + honorários), cada unidade e o
fechamento geral são conferidos; colunas são conferidas pela posição dos rótulos do cabeçalho.

"Ref. Mês de AAAA" é a referência impressa da pendência: competência explícita (AAAA-MM). "Acordo N - Parcela
p/t" (ou "Acordo N - Entrada") é parcela de acordo, sem competência: retida com alerta crítico, salvo decisão explícita do perfil
("ucondo_parcelas_acordo": "incluir"). Qualquer outra descrição é recusada (nada é inferido). Valor Original é o valor original; correção, multa e juros ficam
separados; honorários ficam só na auditoria.
"""
from collections import Counter
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
import re

from conversor.domain.canonical import (Boleto, Composicao, Contato, ItemComposicao, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura, Unidade, documento_de_texto)
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .condominio21_pdf import _pontos
from .text_support import ContextoLeitura, ErroLeitura, dinheiro_brl, id_estavel, telefone

FORMATO = 'ucondo_inadimplentes_pdf_v1'
TITULO = 'Relatório de Inadimplentes'
SISTEMA = 'uCondo - Sistema de Gestão de Condomínios'
CABECALHO = ('Pendência', 'Vencimento', 'Valor Original', 'Correção', 'Multa', 'Juros', 'Honorários', 'Total')
CABECALHO_TOTAIS = ('Unidades com Atrasos', 'Quantidade de Atrasos', 'Valor Original', 'Correção', 'Multa', 'Juros',
                    'Honorários', 'Total')
MONETARIOS = ('valor', 'correcao', 'multa', 'juros', 'honorarios', 'total')
TOPO_Y, RODAPE_Y = 530.0, 40.0
X_ESQUERDA = 30.0
X_PESSOA = (('nome', 30.0, 240.0), ('documento', 240.0, 440.0), ('telefones', 440.0, 640.0), ('email', 640.0, 9999.0))
VALOR = re.compile(r'(-?)R\$ (-?)([0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2})')
UNIDADE = re.compile(r'(Quadra|Bloco) (\S+(?: \S+)?) (lote|apto) (\S+(?: \S+)?)')
ACORDO = re.compile(r'Acordo ([0-9]+) - (?:Parcela ([0-9]+)/([0-9]+)|(Entrada))')
REFERENCIA = re.compile(r'Ref\. (\w+) de ([0-9]{4})')
MESES = {m: i for i, m in enumerate(('Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto',
                                     'Setembro', 'Outubro', 'Novembro', 'Dezembro'), 1)}
PERIODO = re.compile(r'Período ([0-9]{2}/[0-9]{2}/[0-9]{4}) à ([0-9]{2}/[0-9]{2}/[0-9]{4})')
GERADO = re.compile(r'Gerado em ([0-9]{2}/[0-9]{2}/[0-9]{4}) ([0-9]{2}:[0-9]{2})')
TELEFONE = re.compile(r'\(([0-9]{2})\) +([0-9]{4,5}-[0-9]{4})')
EMAIL = re.compile(r'[^\s@;,]+@[^\s@;,]+\.[^\s@;,]+')


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('UCONDO_' + codigo, pagina=pagina, linha=linha)


def _linhas(partes, *, minimo, maximo):
    grupos = []
    for x, y, t in sorted((p for p in partes if minimo < p[1] < maximo), key=lambda p: (-p[1], p[0])):
        if grupos and abs(grupos[-1][0] - y) < 1.5:
            grupos[-1][1].append((x, y, t))
        else:
            grupos.append((y, [(x, y, t)]))
    return [(y, sorted(itens)) for y, itens in grupos]


def _data(texto, pi=None, n=None):
    try:
        return datetime.strptime(texto, '%d/%m/%Y').date()
    except ValueError:
        falha('DATA_INVALIDA', pi, n)


def _topo_rodape(partes, pi, total):
    """(nome, período, gerado em) da página; FORMATO_DESCONHECIDO se não for este relatório."""
    topo = [t for _, itens in _linhas(partes, minimo=TOPO_Y, maximo=9999.0) for t in [' '.join(i[2] for i in itens)]]
    rodape = [i for _, itens in _linhas(partes, minimo=-1.0, maximo=RODAPE_Y) for i in itens]
    if len(topo) != 3 or topo[0] != TITULO or not PERIODO.fullmatch(topo[2]):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    textos = [t for _, _, t in rodape]
    gerado = [m for t in textos if (m := GERADO.fullmatch(t))]
    if SISTEMA not in textos or len(gerado) != 1:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    restantes = sorted(t for t in textos if t != SISTEMA and not GERADO.fullmatch(t))
    if restantes != sorted(['Página', 'de', str(pi), str(total)]):
        falha('PAGINACAO_INVALIDA', pi)
    periodo = PERIODO.fullmatch(topo[2])
    return topo[1], (_data(periodo[1], pi), _data(periodo[2], pi)), (_data(gerado[0][1], pi), gerado[0][2])


def identificar(conteudo):
    """Nome do condomínio impresso na primeira página; não lê as pendências."""
    for pi, total, partes in _pontos(conteudo):
        return _topo_rodape(partes, pi, total)[0]
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def _valores(itens, rotulos, pi, n):
    """Seis valores, cada um entre os rótulos vizinhos do cabeçalho vigente."""
    if len(itens) != 6:
        falha('LINHA_NAO_RECONHECIDA', pi, n)
    numeros = {}
    for i, (nome, (x, _, texto)) in enumerate(zip(MONETARIOS, itens)):
        esquerda = rotulos[i + 1] if i + 1 < len(rotulos) else rotulos[-1]
        direita = rotulos[i + 3] if i + 3 < len(rotulos) else 1e9
        m = VALOR.fullmatch(texto)
        if not m or not esquerda < x < direita:
            falha('VALOR_INVALIDO', pi, n)
        v = dinheiro_brl(m[3])
        numeros[nome] = -v if (m[1] or m[2]) else v
    if sum(numeros[k] for k in MONETARIOS[:-1]) != numeros['total']:
        falha('TOTAL_DA_LINHA_DIVERGENTE', pi, n)
    return numeros


def _soma(registros):
    return {k: sum((r[k] for r in registros), Decimal(0)) for k in MONETARIOS}


def _pessoa(itens, pi, n):
    campos = {}
    for x, _, texto in itens:
        nome = next((c for c, a, b in X_PESSOA if a <= x < b), None)
        if nome is None or nome in campos:
            falha('DADOS_DA_PESSOA_NAO_RECONHECIDOS', pi, n)
        campos[nome] = texto
    if not campos.get('nome'):
        falha('NOME_AUSENTE', pi, n)
    telefones = TELEFONE.findall(campos.get('telefones', ''))
    # Telefone fora do padrão "(DD) NNNNN-NNNN" (ex.: DDD com um dígito) não é corrigido: fica só na auditoria.
    campos['telefone_nao_reconhecido'] = TELEFONE.sub('', campos.get('telefones', '')).strip(' /;,')
    # Campo de e-mail separado por ";": cada endereço válido vira contato; e-mail fora do padrão (ex.: sem ponto depois
    # do "@") ou fragmento que não é e-mail não é corrigido: fica só na auditoria, com o texto impresso inteiro.
    partes = [x.strip() for x in campos.get('email', '').split(';') if x.strip()]
    campos['emails'] = [x for x in partes if EMAIL.fullmatch(x)]
    campos['email_nao_reconhecido'] = campos['email'] if len(campos['emails']) != len(partes) else ''
    return campos, [(ddd, numero.replace('-', '')) for ddd, numero in telefones]


class LeitorUcondoInadimplentesPDF:
    formato_id = FORMATO

    def __init__(self, nome_impresso, parcelas_acordo='reter'):
        if parcelas_acordo not in ('reter', 'incluir'):
            raise ValueError('UCONDO_POLITICA_DE_ACORDO_INVALIDA')
        self.nome_impresso = nome_impresso
        self.parcelas_acordo = parcelas_acordo

    def ler(self, conteudo, *, contexto):
        digest = sha256(conteudo).hexdigest()
        cabecalho_pagina, unidades, registros, estado, atual, rotulos = None, {}, [], 'inicio', None, None
        fechamento = None
        for pi, total_paginas, partes in _pontos(conteudo):
            pagina = _topo_rodape(partes, pi, total_paginas)
            if cabecalho_pagina is None:
                cabecalho_pagina = pagina
                if normalizar_assinatura(pagina[0]) != normalizar_assinatura(self.nome_impresso):
                    falha('IDENTIDADE_DIVERGENTE', pi)
            elif pagina != cabecalho_pagina:
                falha('CABECALHO_DIVERGENTE', pi)
            for n, (y, itens) in enumerate(_linhas(partes, minimo=RODAPE_Y, maximo=TOPO_Y), 1):
                textos = tuple(t for _, _, t in itens)
                primeiro = itens[0]
                if estado == 'final':
                    falha('CONTEUDO_APOS_FECHAMENTO', pi, n)
                if textos in (CABECALHO, CABECALHO_TOTAIS):
                    if (textos == CABECALHO) != (estado == 'pessoa') or (textos == CABECALHO_TOTAIS and estado != 'totalizacoes'):
                        falha('CABECALHO_FORA_DE_LUGAR', pi, n)
                    rotulos = [x for x, _, _ in itens]
                    estado = 'cabecalho' if textos == CABECALHO else 'cabecalho_totais'
                    continue
                if textos == ('Totalizações Gerais',):
                    if estado != 'fechada':
                        falha('TOTALIZACAO_FORA_DE_LUGAR', pi, n)
                    estado = 'totalizacoes'
                    continue
                if len(itens) == 1 and primeiro[0] < X_ESQUERDA and (m := UNIDADE.fullmatch(primeiro[2])):
                    if estado not in ('inicio', 'fechada'):
                        falha('UNIDADE_FORA_DE_LUGAR', pi, n)
                    if (m[2], m[4]) in unidades:
                        falha('UNIDADE_REPETIDA', pi, n)
                    atual = {'bloco': m[2], 'unidade': m[4], 'impressa': primeiro[2], 'cotas': [], 'origem': (pi, n)}
                    unidades[(m[2], m[4])] = atual
                    estado = 'unidade'
                    continue
                if estado == 'unidade':
                    atual['pessoa'], atual['telefones'] = _pessoa(itens, pi, n)
                    atual['origem_pessoa'] = (pi, n)
                    estado = 'pessoa'
                    continue
                if estado == 'cabecalho_totais':
                    if len(itens) != 8 or not all(re.fullmatch(r'[0-9]+', t) for t in textos[:2]):
                        falha('TOTALIZACAO_INVALIDA', pi, n)
                    numeros = _valores(itens[2:], rotulos, pi, n)
                    if (int(textos[0]), int(textos[1])) != (len(unidades), len(registros)) or _soma(registros) != numeros:
                        falha('TOTALIZACAO_DIVERGENTE', pi, n)
                    fechamento = {'unidades': int(textos[0]), 'atrasos': int(textos[1]), **{k: str(v) for k, v in numeros.items()}}
                    estado = 'final'
                    continue
                if estado in ('cabecalho', 'cotas') and primeiro[0] < X_ESQUERDA and len(itens) == 8:
                    m, acordo = REFERENCIA.fullmatch(primeiro[2]), ACORDO.fullmatch(primeiro[2])
                    if not acordo and (not m or m[1] not in MESES):
                        falha('PENDENCIA_NAO_RECONHECIDA', pi, n)
                    r = {'unidade': (atual['bloco'], atual['unidade']), 'descricao': primeiro[2],
                         'competencia': None if acordo else f'{m[2]}-{MESES[m[1]]:02d}',
                         'acordo': acordo.groups() if acordo else None, 'vencimento': _data(itens[1][2], pi, n),
                         'vencimento_impresso': itens[1][2], 'pagina': pi, 'linha': n, **_valores(itens[2:], rotulos, pi, n)}
                    atual['cotas'].append(r)
                    registros.append(r)
                    estado = 'cotas'
                    continue
                if estado == 'cotas' and len(itens) == 6 and all(VALOR.fullmatch(t) for t in textos):
                    if _soma(atual['cotas']) != _valores(itens, rotulos, pi, n):
                        falha('TOTAL_DA_UNIDADE_DIVERGENTE', pi, n)
                    estado, atual = 'fechada', None
                    continue
                falha('LINHA_NAO_RECONHECIDA', pi, n)
        if cabecalho_pagina is None:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        if estado != 'final' or not registros:
            falha('FECHAMENTO_AUSENTE')
        chaves = Counter((r['unidade'], r['descricao'], r['vencimento']) for r in registros)
        if any(q > 1 for q in chaves.values()):
            falha('PENDENCIA_REPETIDA')
        gerado = cabecalho_pagina[2][0]

        def origem(pagina, linha, identificador):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=contexto.leitor_versao or FORMATO + '@1',
                          pagina=pagina, linha=linha, identificador=identificador, data_fonte=gerado)

        lista, pessoas, boletos, notas = [], [], [], []
        for (bloco, numero), a in unidades.items():
            pagina, linha = a['origem']
            o = origem(pagina, linha, f'p{pagina}_l{linha}_unidade')
            chave = chave_unidade(bloco, numero)
            u = Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                        administradora_id=contexto.administradora_id, bloco_original=bloco, unidade_original=numero,
                        chave_normalizada=chave, normalizador_versao='ucondo_identidade_textual@1', origem=o)
            lista.append(u)
            campos = a['pessoa']
            op = origem(*a['origem_pessoa'], f"p{a['origem_pessoa'][0]}_l{a['origem_pessoa'][1]}_pessoa")
            nome = ' '.join(campos['nome'].split())
            documento = documento_de_texto(campos['documento']) if campos.get('documento') else None
            contato = Contato(telefones=tuple(dict.fromkeys(telefone(ddd + num) for ddd, num in a['telefones']))[:5],
                              emails=tuple(dict.fromkeys(campos['emails'])), origem=op)
            pessoas.append(Pessoa(id=id_estavel('pes_real', u.id, normalizar_assinatura(nome)), unidade_id=u.id, nome=nome,
                                  documento=documento, documento_origem=op if documento else None, contato=contato,
                                  relacao_unidade='titular_informado_na_fonte', origem=op))
            notas.append(RessalvaLeitura(codigo='UCONDO_UNIDADE_ORIGINAL', gravidade='informativo', registro_id=u.id,
                                         origens=(o,), valores_originais=(a['impressa'],)))
            if campos['email_nao_reconhecido']:
                notas.append(RessalvaLeitura(codigo='UCONDO_EMAIL_NAO_RECONHECIDO', gravidade='alerta', registro_id=u.id,
                                             origens=(op,), valores_originais=(campos['email_nao_reconhecido'],)))
            if campos['telefone_nao_reconhecido']:
                notas.append(RessalvaLeitura(codigo='UCONDO_TELEFONE_NAO_RECONHECIDO', gravidade='alerta', registro_id=u.id,
                                             origens=(op,), valores_originais=(campos['telefones'],)))
            for r in a['cotas']:
                oc = origem(r['pagina'], r['linha'], f"p{r['pagina']}_l{r['linha']}")
                chave_cota = r['competencia'] or ('acordo{}_entrada'.format(r['acordo'][0]) if r['acordo'][3]
                                                  else 'acordo{}_parcela{}de{}'.format(*r['acordo'][:3]))
                identificador = f"{bloco}-{numero}_{chave_cota}_{r['vencimento'].isoformat()}".replace(' ', '')
                rid = id_estavel('boleto_ucondo', contexto.condominio_id, u.id, chave_cota, r['vencimento'].isoformat())
                boletos.append(Boleto(id=rid, identificador=identificador, condominio_id=contexto.condominio_id,
                    unidade_id=u.id, vencimento=r['vencimento'], competencia=r['competencia'],
                    composicao=Composicao(total_original=r['valor'], itens=(ItemComposicao(
                        codigo='principal', valor=r['valor'], origem=oc, descricao_original=r['descricao']),)),
                    juros=r['juros'], multa=r['multa'], correcao=r['correcao'], origens=(oc,)))
                original = {'unidade': a['impressa'], 'pendencia': r['descricao'], 'vencimento': r['vencimento_impresso'],
                            **{k: str(r[k]) for k in MONETARIOS}}
                notas.append(RessalvaLeitura(codigo='UCONDO_PENDENCIA_ORIGINAL', gravidade='informativo', registro_id=rid,
                                             origens=(oc,), valores_originais=(json.dumps(original, ensure_ascii=False),)))
                if r['acordo']:
                    # Parcela de acordo: sem competência. Retida para revisão, salvo decisão explícita no perfil.
                    incluir = self.parcelas_acordo == 'incluir'
                    notas.append(RessalvaLeitura(
                        codigo='UCONDO_PARCELA_DE_ACORDO_INCLUIDA' if incluir else 'UCONDO_PARCELA_DE_ACORDO_NAO_VALIDADA',
                        gravidade='informativo' if incluir else 'critico', registro_id=rid, origens=(oc,),
                        valores_originais=(r['descricao'],)))
                if r['honorarios']:
                    notas.append(RessalvaLeitura(codigo='UCONDO_HONORARIOS_FORA_DO_VALOR_ORIGINAL', gravidade='informativo',
                                                 registro_id=rid, origens=(oc,), valores_originais=(str(r['honorarios']),)))
        notas.append(RessalvaLeitura(codigo='UCONDO_FECHAMENTO_RECONCILIADO', gravidade='informativo',
            origens=(origem(1, None, 'p1_topo'),), valores_originais=(json.dumps({
                'periodo': [d.isoformat() for d in cabecalho_pagina[1]], 'gerado_em': [gerado.isoformat(), cabecalho_pagina[2][1]],
                **fechamento}, ensure_ascii=False),)))
        return LoteCanonico(unidades=tuple(lista), pessoas=tuple(pessoas), boletos=tuple(boletos), ressalvas=tuple(notas))


def reconhecer_ucondo(conteudo, perfis, *, cadastro=False, escolha=None):
    """Perfil pelo nome impresso do condomínio; o código de origem é o id do perfil."""
    if cadastro:
        raise ErroLeitura('UCONDO_RELATORIO_NAO_E_CADASTRO')
    nome = normalizar_assinatura(identificar(conteudo))
    candidatos = [p for p in perfis.values() if p.get('familia') == 'ucondo_pdf'
                  and nome in {normalizar_assinatura(a) for a in p['aliases']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    LeitorUcondoInadimplentesPDF(perfil['aliases'][0]).ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], FORMATO, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica='condominio_impresso_no_documento'), perfil['id'], FORMATO
