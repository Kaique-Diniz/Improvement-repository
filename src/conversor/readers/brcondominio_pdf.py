"""BRCondomínio (Portal de Automação de Condomínios): "Lista de Débitos" e "Lista de Unidades Expandidas".

Identidade: título impresso no topo de cada página (nome do condomínio), subtítulo do relatório e
rodapé do BRCondomínio. Nome de arquivo nunca é usado.

Lista de Débitos (lida por posição, pois o texto corrido cola as colunas): uma linha por título,
com unidade, descrição (pode continuar nas linhas seguintes, inclusive na página seguinte),
número do título, vencimento, valor, meses, dias, multa, juros e devido. Não traz o nome do
devedor. Valor é o original; multa e juros ficam separados; devido é conferido como soma (o
sistema arredonda cada linha, então aceita 1 centavo). Totais por unidade e geral: quantidade e
valor exatos; multa, juros e devido com tolerância de meio centavo por título.

Título com pagamento (Juliana III): "Dt. Pagto." e as duas cifras de "V. Pago/Dev. no Pgto."
preenchidas e devido residual (devido no pagamento - pago + encargos). O valor original não é
dívida em aberto: o título é lido com auditoria completa e alerta crítico, ficando retido para
revisão (nenhuma regra de cobrança de resíduo foi validada).

Lista de Unidades Expandidas: por unidade, uma ou mais pessoas (tipo, documento, contatos e,
quando impresso, endereço de correspondência apenas auditado). Só
estrutura e preserva; a escolha do responsável fica na aplicação.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
from itertools import permutations
import json
import re

from pypdf import PdfReader

from conversor.adapters.document_probe import SondadorLocal
from conversor.domain.canonical import (Boleto, Composicao, ItemComposicao, LoteCanonico, Origem, RessalvaLeitura,
                                        Telefone, Unidade)
from conversor.domain.identity import chave_unidade
from .contact_segments import segmentar_emails
from .passaredo_cadastro import normalizar_documento
from .solaris_xlsx import telefones as telefones_texto
from .text_support import ErroLeitura, id_estavel

FORMATO = 'brcondominio_lista_debitos_pdf_v1'
FORMATO_CADASTRO = 'brcondominio_unidades_expandidas_pdf_v1'
RODAPE = 'BRCondomínio - Portal de Automação de Condomínios'
SUBTITULOS = {'Lista de Débitos': 'inadimplencia', 'Lista de Unidades Expandidas': 'cadastro'}
CABECALHO = (('Unidade', 'unidade'), ('Descrição', 'descricao'), ('Nº Título', 'titulo'), ('Dt. Pagto.', 'pagamento'),
             ('Dt. Venc.', 'vencimento'), ('Valor', 'valor'), ('V. Pago/Dev. no Pgto.', 'pago'), ('Meses', 'meses'),
             ('Dias', 'dias'), ('Multa', 'multa'), ('Juros', 'juros'), ('Devido', 'devido'))
# "T1302" (Parque dos Rios) ou "101 BL D" (Juliana III); sempre preservada como texto.
UNIDADE = re.compile(r'[A-Z]{1,3}[0-9]{1,5}|[0-9]{1,5} BL [A-Z0-9]{1,3}')
DINHEIRO = re.compile(r'[0-9]{1,3}(?:\.[0-9]{3})*,[0-9]{2}')
GERADO = re.compile(r'([0-9]{2}/[0-9]{2}/[0-9]{4}) [0-9]{2}:[0-9]{2}, Página [0-9]+ de')
MEIO_CENTAVO = Decimal('0.005')


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('BRC_' + codigo, pagina=pagina, linha=linha)


def _dinheiro(texto, pagina=None):
    if not DINHEIRO.fullmatch(texto):
        falha('VALOR_INVALIDO', pagina)
    return Decimal(texto.replace('.', '').replace(',', '.'))


def _paginas(conteudo):
    """[(página, total, [(y, [(x, texto), ...]), ...])] com linhas agrupadas por y (tolerância 1,5 pt)."""
    probe = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_brcondominio')
    if probe.tipo != 'pdf_texto' or probe.bloqueios or not probe.completo:
        falha('PDF_NAO_EXTRAIVEL')
    saida = []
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
                grupos = []
                for x, y, t in sorted(partes, key=lambda p: (-p[1], p[0])):
                    if grupos and grupos[-1][0] - y <= 1.5:
                        grupos[-1][1].append((x, t))
                    else:
                        grupos.append((y, [(x, t)]))
                saida.append((pi, total, [(y, sorted(frs)) for y, frs in grupos]))
    except ErroLeitura:
        raise
    except Exception:
        falha('PDF_INVALIDO')
    return saida


def _moldura(paginas, subtitulo):
    """Confere título, subtítulo e rodapé de todas as páginas; devolve (nome, data de geração, corpo por página)."""
    nome, gerado, corpos = None, None, []
    for pi, total, linhas in paginas:
        textos = [' '.join(t for _, t in frs) for _, frs in linhas]
        if len(textos) < 3 or textos[1] != subtitulo:
            falha('CABECALHO_INVALIDO', pi)
        if nome is None:
            nome = textos[0]
        elif textos[0] != nome:
            falha('TITULO_DIVERGENTE_ENTRE_PAGINAS', pi)
        rodape = linhas[-1][1]
        m = GERADO.fullmatch(' '.join(t for _, t in rodape[1:-1])) if len(rodape) >= 3 else None
        if rodape[0][1] != RODAPE or m is None or rodape[-1][1] != str(total):
            falha('RODAPE_INVALIDO', pi)
        data = datetime.strptime(m[1], '%d/%m/%Y').date()
        if gerado not in (None, data):
            falha('DATA_DE_GERACAO_DIVERGENTE', pi)
        gerado = data
        corpos.append((pi, linhas[2:-1]))
    return nome, gerado, corpos


def identificar(conteudo):
    """(nome impresso, papel) pela primeira página; não lê lançamentos."""
    pi, total, linhas = _paginas(conteudo)[0]
    textos = [' '.join(t for _, t in frs) for _, frs in linhas]
    if len(textos) < 3 or textos[1] not in SUBTITULOS or not linhas[-1][1] or linhas[-1][1][0][1] != RODAPE:
        falha('FORMATO_DESCONHECIDO')
    return textos[0], SUBTITULOS[textos[1]]


def unidade_canonica(texto, contexto, origem):
    chave = chave_unidade('', texto)
    return Unidade(id=id_estavel('uni_real', contexto.condominio_id, chave), condominio_id=contexto.condominio_id,
                   administradora_id=contexto.administradora_id, bloco_original='', unidade_original=texto,
                   chave_normalizada=chave, normalizador_versao='brcondominio_identidade_textual@1', origem=origem)


def _conferir_totais(valores, itens, qtd, pagina, rotulo):
    """valores: textos monetários das duas linhas de total;
    itens: [(valor, multa, juros, devido, pago, devido_no_pagamento)] (os dois últimos zero sem pagamento)."""
    if int(qtd) != len(itens):
        falha(rotulo + '_QUANTIDADE_DIVERGENTE', pagina)
    numeros = [_dinheiro(v, pagina) for v in valores]
    valor = sum(i[0] for i in itens)
    if valor not in numeros:
        falha(rotulo + '_VALOR_DIVERGENTE', pagina)
    numeros.remove(valor)
    esperados = [sum(i[k] for i in itens) for k in range(1, 6)]
    zeros = [n for n in numeros if n == 0]
    resto = [n for n in numeros if n != 0]
    alvo = [e for e in esperados if e]
    if len(numeros) != len(esperados) or len(resto) != len(alvo):
        falha(rotulo + '_LAYOUT_INVALIDO', pagina)
    tolerancia = MEIO_CENTAVO * len(itens)
    if not any(all(abs(a - b) <= tolerancia for a, b in zip(alvo, p)) for p in permutations(resto)):
        falha(rotulo + '_ENCARGOS_DIVERGENTES', pagina)


class LeitorBRCondominioDebitos:
    formato_id = FORMATO

    def __init__(self, nome_impresso):
        self.nome_impresso = nome_impresso

    def ler(self, conteudo, *, contexto):
        nome, gerado, corpos = _moldura(_paginas(conteudo), 'Lista de Débitos')
        if nome != self.nome_impresso:
            falha('IDENTIDADE_DIVERGENTE', 1)
        digest = sha256(conteudo).hexdigest()
        colunas = None
        unidades, itens, notas, titulos = {}, [], [], set()
        atual, por_unidade, fechado = None, [], False
        for pi, linhas in corpos:
            cab = linhas[0][1] if linhas else []
            marcas = [(x, t) for x, t in cab]
            if [t for _, t in marcas] != [c for c, _ in CABECALHO]:
                falha('CABECALHO_DE_COLUNAS_INVALIDO', pi)
            colunas = [(x, campo) for (x, _), (_, campo) in zip(marcas, CABECALHO)]
            # "V. Pago/Dev. no Pgto." tem duas cifras: a segunda fica entre esse rótulo e "Meses".
            xs = dict((campo, x) for x, campo in colunas)
            colunas.append(((xs['pago'] + xs['meses']) / 2, 'devido_pagamento'))
            for y, frs in linhas[1:]:
                if fechado:
                    falha('CONTEUDO_APOS_TOTAL_GERAL', pi)
                primeiro = frs[0][1]
                if primeiro in ('Totais da Unidade:', 'Totais:'):
                    if len(frs) < 2 or frs[1][1] != 'Qtd.:' or not re.fullmatch(r'[0-9]+', frs[2][1] if len(frs) > 2 else ''):
                        falha('TOTAL_INVALIDO', pi)
                    atual = {'rotulo': 'TOTAL_UNIDADE' if primeiro == 'Totais da Unidade:' else 'TOTAL_GERAL',
                             'qtd': frs[2][1], 'valores': [t for _, t in frs[3:]], 'pagina': pi, 'aberto': True}
                    continue
                if isinstance(atual, dict) and atual.get('aberto'):
                    # Segunda linha do total: só valores monetários.
                    if all(DINHEIRO.fullmatch(t) for _, t in frs):
                        atual['valores'] += [t for _, t in frs]
                        alvo = por_unidade if atual['rotulo'] == 'TOTAL_UNIDADE' else [
                            _somas(i) for i in itens]
                        if atual['rotulo'] == 'TOTAL_UNIDADE' and not por_unidade:
                            falha('TOTAL_UNIDADE_SEM_TITULOS', pi)
                        _conferir_totais(atual['valores'], alvo, atual['qtd'], pi, atual['rotulo'])
                        notas.append(RessalvaLeitura(codigo='BRC_' + atual['rotulo'] + '_RECONCILIADO', gravidade='informativo',
                            registro_id=itens[-1]['unidade'].id if atual['rotulo'] == 'TOTAL_UNIDADE' else None,
                            origens=(itens[-1]['origem'],), valores_originais=(json.dumps(
                                {'qtd': atual['qtd'], 'valores': atual['valores']}),)))
                        if atual['rotulo'] == 'TOTAL_GERAL':
                            fechado = True
                        por_unidade, atual = [], None
                        continue
                    falha('TOTAL_INCOMPLETO', pi)
                campos = {}
                for x, t in frs:
                    campo = min(colunas, key=lambda c: abs(c[0] - x))[1]
                    campos[campo] = (campos[campo] + ' ' + t) if campo in campos else t
                if UNIDADE.fullmatch(campos.get('unidade', '')):
                    n = len(itens) + 1
                    o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest, pagina=pi,
                               leitor_versao=contexto.leitor_versao or FORMATO + '@1', linha=n,
                               identificador=f'pagina{pi}_titulo{n}', data_fonte=gerado)
                    item = self._item(campos, pi, o)
                    if item['titulo'] in titulos:
                        falha('TITULO_REPETIDO', pi)
                    titulos.add(item['titulo'])
                    if itens and itens[-1]['unidade_texto'] != item['unidade_texto'] and por_unidade:
                        falha('UNIDADE_SEM_TOTAL', pi)
                    if item['unidade_texto'] in unidades and itens[-1]['unidade_texto'] != item['unidade_texto']:
                        falha('UNIDADE_FORA_DE_SEQUENCIA', pi)
                    u = unidades.setdefault(item['unidade_texto'], unidade_canonica(item['unidade_texto'], contexto, o))
                    item['unidade'] = u
                    itens.append(item)
                    por_unidade.append(_somas(item))
                    atual = item
                    continue
                if set(campos) == {'descricao'} and isinstance(atual, dict) and 'titulo' in atual:
                    atual['descricao'].append(campos['descricao'])
                    continue
                falha('LINHA_NAO_RECONHECIDA', pi)
        if not fechado:
            falha('TOTAL_GERAL_AUSENTE')
        boletos = []
        for item in itens:
            u, o = item['unidade'], item['origem']
            descricao = ' '.join(' '.join(item['descricao']).split())
            bid = id_estavel('boleto_brcondominio', contexto.condominio_id, item['titulo'])
            boletos.append(Boleto(id=bid, identificador=item['titulo'], condominio_id=contexto.condominio_id,
                unidade_id=u.id, vencimento=item['vencimento'], competencia=None, emissao=None,
                composicao=Composicao(total_original=item['valor'], itens=(ItemComposicao(
                    codigo='valor_original', valor=item['valor'], origem=o, descricao_original=descricao or 'Valor'),)),
                juros=item['juros'], multa=item['multa'], origens=(o,)))
            notas.append(RessalvaLeitura(codigo='BRC_TITULO_ORIGINAL', gravidade='informativo', registro_id=bid,
                origens=(o,), valores_originais=(json.dumps(dict(item['original'], descricao=descricao), ensure_ascii=False),)))
            if item['pagamento']:
                notas.append(RessalvaLeitura(codigo='BRC_TITULO_PAGO_COM_SALDO_RESIDUAL', gravidade='critico',
                    registro_id=bid, origens=(o,), valores_originais=(json.dumps({k: str(item[k]) for k in (
                        'valor', 'pago', 'devido_pagamento', 'multa', 'juros', 'devido')} | {
                        'pagamento': item['pagamento'].isoformat()}),)))
            soma = (item['devido_pagamento'] - item['pago'] if item['pagamento'] else item['valor']) + item['multa'] + item['juros']
            if soma != item['devido']:
                notas.append(RessalvaLeitura(codigo='BRC_DEVIDO_ARREDONDADO_PELA_FONTE', gravidade='informativo',
                    registro_id=bid, origens=(o,), valores_originais=(str(item['devido']), str(soma))))
            if int(item['original']['dias']) != (gerado - item['vencimento']).days:
                notas.append(RessalvaLeitura(codigo='BRC_DIAS_INFORMADOS_DIVERGEM_DA_GERACAO', gravidade='informativo',
                    registro_id=bid, origens=(o,), valores_originais=(item['original']['dias'],)))
        if not boletos:
            falha('SEM_TITULOS')
        return LoteCanonico(unidades=tuple(unidades.values()), boletos=tuple(boletos), ressalvas=tuple(notas))

    @staticmethod
    def _item(campos, pi, origem):
        obrigatorios = ('titulo', 'vencimento', 'valor', 'meses', 'dias', 'multa', 'juros', 'devido')
        if any(not campos.get(c) for c in obrigatorios):
            falha('TITULO_INCOMPLETO', pi)
        pagamento = pago = devido_pagamento = None
        if campos.get('pagamento') or campos.get('pago') or campos.get('devido_pagamento'):
            if not (campos.get('pagamento') and campos.get('pago') and campos.get('devido_pagamento')):
                falha('TITULO_COM_PAGAMENTO_NAO_SUPORTADO', pi)
            try:
                pagamento = datetime.strptime(campos['pagamento'], '%d/%m/%Y').date()
            except ValueError:
                falha('TITULO_COM_PAGAMENTO_NAO_SUPORTADO', pi)
            pago, devido_pagamento = _dinheiro(campos['pago'], pi), _dinheiro(campos['devido_pagamento'], pi)
        if not re.fullmatch(r'[0-9]{1,12}', campos['titulo']) or not re.fullmatch(r'[0-9]+', campos['meses'] + campos['dias']):
            falha('TITULO_INVALIDO', pi)
        try:
            vencimento = datetime.strptime(campos['vencimento'], '%d/%m/%Y').date()
        except ValueError:
            falha('VENCIMENTO_INVALIDO', pi)
        valor, multa, juros, devido = (_dinheiro(campos[c], pi) for c in ('valor', 'multa', 'juros', 'devido'))
        base = (devido_pagamento - pago) if pagamento else valor
        if valor <= 0 or abs(base + multa + juros - devido) > Decimal('0.01') or (pagamento and not 0 < pago < devido_pagamento):
            falha('DEVIDO_DIVERGENTE', pi)
        return {'unidade_texto': campos['unidade'], 'titulo': campos['titulo'], 'vencimento': vencimento,
                'valor': valor, 'multa': multa, 'juros': juros, 'devido': devido, 'origem': origem,
                'pagamento': pagamento, 'pago': pago or Decimal(0), 'devido_pagamento': devido_pagamento or Decimal(0),
                'descricao': [campos.get('descricao', '')], 'original': {k: campos.get(k, '') for k in (
                    *(c for _, c in CABECALHO if c != 'descricao'), *(('devido_pagamento',) if pagamento else ()))}}


def _somas(item):
    return (item['valor'], item['multa'], item['juros'], item['devido'], item['pago'], item['devido_pagamento'])


@dataclass(frozen=True)
class PessoaUnidade:
    unidade: str
    nome: str
    natureza: str  # F/J
    tipo: str
    documento: object
    telefones: tuple
    emails: tuple
    origem: Origem


@dataclass(frozen=True)
class CadastroBRCondominio:
    unidades_lidas: tuple
    pessoas: tuple
    ressalvas: tuple
    boletos: tuple = ()
    unidades: tuple = ()


def _fones(*textos):
    achados, pendentes = [], []
    for texto in textos:
        for parte in [p for p in re.split(r'[;,/]', texto) if p.strip()]:
            digitos = re.sub(r'\D', '', parte)
            if re.fullmatch(r'\s*[0-9]{10,11}\s*', parte):
                par = (digitos[:2], digitos[2:])
            elif re.fullmatch(r'\s*[0-9]{8,9}\s*', parte):
                par = ('', digitos)
            else:
                a, p = telefones_texto(parte)
                achados += [x for x in a if x not in achados]
                pendentes += p
                continue
            if par not in achados:
                achados.append(par)
    return achados, pendentes


class LeitorBRCondominioUnidades:
    formato_id = FORMATO_CADASTRO

    def __init__(self, nome_impresso):
        self.nome_impresso = nome_impresso

    def ler(self, conteudo, *, contexto):
        nome, gerado, corpos = _moldura(_paginas(conteudo), 'Lista de Unidades Expandidas')
        if nome != self.nome_impresso:
            falha('CADASTRO_IDENTIDADE_DIVERGENTE', 1)
        digest = sha256(conteudo).hexdigest()
        linhas = []
        for pi, ls in corpos:
            textos = [' '.join(t for _, t in frs) for _, frs in ls]
            if pi == 1:
                if not textos or not textos[0].startswith('Critérios:'):
                    falha('CRITERIOS_AUSENTES', pi)
            if textos and textos[0].startswith('Critérios:'):
                textos = textos[1:]
            linhas += [(pi, t) for t in textos]
        unidades, pessoas, notas, atual, pessoa = [], [], [], None, None
        for n, (pi, texto) in enumerate(linhas, 1):
            o = Origem(arquivo_id=contexto.arquivo_id, sha256=digest, pagina=pi,
                       leitor_versao=contexto.leitor_versao or FORMATO_CADASTRO + '@1', linha=n,
                       identificador=f'pagina{pi}_linha{n}', data_fonte=gerado)
            if m := re.fullmatch(r'Unidade: ?(.*?) ?Local: ?(.*?) ?Agregada à Unidade: ?(.*)', texto):
                atual = m[1].strip()
                if atual in unidades:
                    falha('CADASTRO_UNIDADE_REPETIDA', pi)
                unidades.append(atual)
                pessoa = None
                continue
            if atual is None:
                falha('CADASTRO_LINHA_FORA_DE_UNIDADE', pi)
            if texto.startswith('Tipo de Endereço:'):
                continue
            if m := re.fullmatch(r'Pessoa: ?(.*?) ([FJ]) Tp\.Pessoa: ?(.*)', texto):
                pessoa = {'nome': ' '.join(m[1].split()), 'natureza': m[2], 'tipo': m[3].strip(), 'origem': o,
                          'campos': {'Pessoa': m[1], 'Tp.Pessoa': m[3].strip()}}
                pessoas.append((atual, pessoa))
                continue
            if pessoa is None:
                falha('CADASTRO_DADO_SEM_PESSOA', pi)
            if m := re.fullmatch(r'Dt\.Aniv\./Fundação: ?(.*?) ?Dt\.Aquisição: ?(.*?) ?Contato: ?(.*?) ?RG: ?(.*)', texto):
                pessoa['campos']['Contato'] = m[3].strip()
            elif m := re.fullmatch(r'Telefone: ?(.*?) ?Comercial: ?(.*?) ?Celular: ?(.*?) ?Whats: ?(.*)', texto):
                pessoa['campos'].update(Telefone=m[1].strip(), Comercial=m[2].strip(), Celular=m[3].strip(),
                                        Whats=m[4].strip())
            elif m := re.fullmatch(r'CPF/CNPJ: ?(\S*) ?(.*?)Email: ?(.*)', texto):
                pessoa['campos'].update({'CPF/CNPJ': m[1].strip(), 'Email': m[3].strip()})
            elif texto.startswith('Endereço:') and 'CPF/CNPJ' in pessoa['campos'] and 'Endereço' not in pessoa['campos']:
                # Endereço de correspondência da pessoa: só preservado na auditoria, nunca substitui o do condomínio.
                pessoa['campos']['Endereço'] = texto[len('Endereço:'):].strip()
            else:
                falha('CADASTRO_LINHA_NAO_RECONHECIDA', pi)
        if not pessoas:
            falha('CADASTRO_VAZIO')
        saida = []
        for unidade, p in pessoas:
            c, o = p['campos'], p['origem']
            if 'CPF/CNPJ' not in c or 'Telefone' not in c or 'Contato' not in c:
                falha('CADASTRO_PESSOA_INCOMPLETA', o.pagina)
            documento = normalizar_documento(c['CPF/CNPJ']) if c['CPF/CNPJ'] else None
            if c['CPF/CNPJ'] and documento is None:
                notas.append(RessalvaLeitura(codigo='BRC_CADASTRO_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', origens=(o,),
                                             valores_originais=(c['CPF/CNPJ'],)))
            fones, pendentes = _fones(*(c[k] for k in ('Contato', 'Telefone', 'Comercial', 'Celular', 'Whats') if c[k]))
            if pendentes:
                notas.append(RessalvaLeitura(codigo='TELEFONE_INVALIDO_OU_SEM_DDD', origens=(o,),
                                             valores_originais=tuple(pendentes)))
            emails, invalidos = segmentar_emails([re.sub(r'\s+', ';', c['Email'])]) if c['Email'] else ([], [])
            if invalidos:
                notas.append(RessalvaLeitura(codigo='EMAIL_NAO_SEGMENTADO', origens=(o,), valores_originais=tuple(invalidos)))
            notas.append(RessalvaLeitura(codigo='BRC_CADASTRO_ORIGINAL', gravidade='informativo', origens=(o,),
                                         valores_originais=(json.dumps(dict(c, Unidade=unidade), ensure_ascii=False),)))
            saida.append(PessoaUnidade(unidade=unidade, nome=p['nome'], natureza=p['natureza'], tipo=p['tipo'],
                documento=documento, telefones=tuple(Telefone(ddd=d, numero=x) for d, x in fones[:5]),
                emails=tuple(e.lower() for e in emails[:3]), origem=o))
        return CadastroBRCondominio(unidades_lidas=tuple(unidades), pessoas=tuple(saida), ressalvas=tuple(notas))
