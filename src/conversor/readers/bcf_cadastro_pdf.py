"""BCF Consultoria Imobiliária (PDF): "RELATÓRIO DE UNIDADES" (cadastro).

Impressão Ghostscript com fonte Type3 sem ToUnicode: o texto vem de ``pdf_type3`` (forma do
glifo, tabela fechada). Só a primeira página tem moldura: título, "PROCESSADO EM dd/mm/aaaa ÀS
hh:mm" e a linha do condomínio ("1100 | VIA ALTO MAPENDI 2 | BLOCOS: n | UNIDADES: n | FRAÇÕES").
Não há numeração de páginas: a completude é conferida pelas contagens impressas (unidades por
bloco, total de unidades e de blocos).

Tabela em cinco colunas (x 25,5 / 109 / 281,7 / 380,5 / 476,9). Uma célula pode ter várias
linhas (entrelinha 10,5 pt; células distintas ficam a 26 pt ou mais) e é centrada na linha da
tabela. Linhas da tabela: resumo do bloco ("BL.1 | BLOCO 1 | UNIDADES: k"), unidade (número em
negrito, "BLOCO n", fração/metragem), pessoa (nome | papel: "PROPRIETÁRIO / OWNER",
"CO-PROPRIETÁRIO" ou "INQUILINO / TENANT") e campos rotulados da pessoa (tipo, RG, nascimento,
CPF/CNPJ; endereço; telefones e e-mails). Valor quebrado continua o campo anterior; documento,
telefone e e-mail quebrados são unidos sem espaço. "#código" da pessoa só é aceito.

RG, nascimento e endereço da ficha não são usados nem copiados para a auditoria.
"""
from hashlib import sha256
import json
import re

from conversor.domain.canonical import (Contato, Documento, EvidenciaDocumento, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura, Unidade, documento_validado)
from conversor.domain.identity import chave_unidade
from .bbz_cadastro import _telefone, email_valido
from .pdf_type3 import abrir, caracteres, linhas
from .text_support import ErroLeitura, id_estavel

FORMATO = 'bcf_relatorio_unidades_pdf_v1'
TITULO = 'RELATÓRIO DE UNIDADES'
COLUNAS = (25.5, 109.0, 281.7, 380.5, 476.9)
PAPEIS = {'PROPRIETÁRIO / OWNER': 'proprietario', 'CO-PROPRIETÁRIO': 'coproprietario', 'INQUILINO / TENANT': 'inquilino'}
ROTULO = re.compile(r'(TIPO PESSOA|ENDEREÇO|RG|CPF|CNPJ|NASC\.|TELEFONE (?:CELULAR|RESIDENCIAL|COMERCIAL)(?: [0-9])?'
                    r'|E-MAIL (?:PESSOAL|COMERCIAL)(?: [0-9])?):\s*')
SEM_ESPACO = ('CPF', 'CNPJ', 'TELEFONE', 'E-MAIL')
# Telefones: celulares antes de residencial/comercial (o template usa o celular); e-mails na ordem impressa.
ORDEM_TELEFONE = ('TELEFONE CELULAR', 'TELEFONE RESIDENCIAL', 'TELEFONE COMERCIAL')


def falha(codigo, pagina=None):
    raise ErroLeitura('BCF_CADASTRO_' + codigo, pagina=pagina)


def _coluna(x):
    achadas = [c for c in COLUNAS if abs(c - x) <= 1.0]
    return achadas[0] if achadas else None


def _celulas(linhas_pagina, pagina, primeira):
    """[(y_centro, {coluna: {'linhas': [...], 'negrito': bool}})] e a moldura (só na 1ª página)."""
    colunas, moldura = {}, []
    for y, segmentos in linhas_pagina:
        for x, texto, negrito in segmentos:
            coluna = _coluna(x)
            if coluna is None:
                if not primeira or y < 770:
                    falha('COLUNA_NAO_RECONHECIDA', pagina)
                moldura.append((y, texto, negrito))
                continue
            colunas.setdefault(coluna, []).append((y, texto, negrito))
    celulas = []
    for coluna, itens in colunas.items():
        atual = None
        for y, texto, negrito in itens:
            if atual is not None and atual['ys'][-1] - y <= 11:
                atual['ys'].append(y)
                atual['linhas'].append(texto)
                atual['negrito'] = atual['negrito'] and negrito
            else:
                atual = {'coluna': coluna, 'ys': [y], 'linhas': [texto], 'negrito': negrito}
                celulas.append(atual)
    linhas_tabela = []
    for c in sorted(celulas, key=lambda c: -sum(c['ys']) / len(c['ys'])):
        centro = sum(c['ys']) / len(c['ys'])
        if linhas_tabela and abs(linhas_tabela[-1][0] - centro) < 3:
            if c['coluna'] in linhas_tabela[-1][1]:
                falha('CELULAS_SOBREPOSTAS', pagina)
            linhas_tabela[-1][1][c['coluna']] = c
        else:
            linhas_tabela.append([centro, {c['coluna']: c}])
    return linhas_tabela, moldura


def _campos(linhas_celula):
    campos = []
    for texto in linhas_celula:
        achados = list(ROTULO.finditer(texto))
        if not achados or achados[0].start() != 0:
            if not campos:
                return None
            resto = texto[:achados[0].start()] if achados else texto
            rotulo, valor = campos[-1]
            junta = '' if rotulo.startswith(SEM_ESPACO) else ' '
            campos[-1] = (rotulo, (valor + junta + resto.strip()).strip())
        for i, m in enumerate(achados):
            fim = achados[i + 1].start() if i + 1 < len(achados) else len(texto)
            campos.append((m[1], texto[m.end():fim].strip()))
    return campos


class FonteCadastroBCF:
    def __init__(self, conteudo):
        self.digest = sha256(conteudo).hexdigest()
        pdf = abrir(conteudo)
        self.paginas = len(pdf.pages)
        self.condominio = None
        self.processado = None
        self.blocos, self.unidades = [], []
        pessoa = unidade = bloco = None
        for pi, pagina in enumerate(pdf.pages, 1):
            tabela, moldura = _celulas(linhas(caracteres(pdf, pagina)), pi, pi == 1)
            if pi == 1:
                textos = [t for _, t, _ in sorted(moldura, key=lambda m: -m[0])]
                if len(textos) != 3 or textos[0] != TITULO or not moldura[0][2] \
                        or not re.fullmatch(r'PROCESSADO EM [0-9]{2}/[0-9]{2}/[0-9]{4} ÀS [0-9]{2}:[0-9]{2}', textos[1]):
                    falha('MOLDURA_INCOMPLETA', pi)
                self.processado = textos[1][14:]
            for y, linha in tabela:
                c = {k: v for k, v in linha.items()}
                codigo_pessoa = c.get(25.5)
                if codigo_pessoa and not codigo_pessoa['negrito'] and len(codigo_pessoa['linhas']) == 1 \
                        and re.fullmatch(r'#[0-9]{1,12}', codigo_pessoa['linhas'][0]):
                    del c[25.5]  # "#código" da pessoa: aceito e não usado
                    if not c:
                        continue
                texto = {k: ' '.join(v['linhas']) for k, v in c.items()}
                negrito = {k: v['negrito'] for k, v in c.items()}
                if self.condominio is None:
                    m = [re.fullmatch(r, texto.get(k, '')) for k, r in (
                        (25.5, r'[0-9]{1,6}'), (109.0, r'\S.*'), (281.7, r'BLOCOS: ([0-9]+)'), (380.5, r'UNIDADES: ([0-9]+)'),
                        (476.9, r'FRAÇÕES: [0-9.,]+%'))]
                    if pi != 1 or not all(m) or len(c) != 5 or not all(negrito.values()):
                        falha('CONDOMINIO_AUSENTE', pi)
                    self.condominio = {'codigo': texto[25.5], 'nome': texto[109.0], 'blocos': int(m[2][1]),
                                       'unidades': int(m[3][1])}
                    continue
                if (negrito.get(25.5) and negrito.get(109.0) and re.fullmatch(r'BL\.[0-9]+', texto.get(25.5, ''))
                        and set(c) == {25.5, 109.0, 380.5, 476.9}):
                    m = re.fullmatch(r'UNIDADES: ([0-9]+)', texto[380.5])
                    if m is None or texto[109.0] != 'BLOCO ' + texto[25.5][3:]:
                        falha('RESUMO_BLOCO_INVALIDO', pi)
                    bloco = {'bloco': texto[25.5][3:], 'unidades_impressas': int(m[1]), 'unidades': 0}
                    self.blocos.append(bloco)
                    pessoa = unidade = None
                    continue
                if negrito.get(25.5) and negrito.get(109.0) and texto.get(109.0, '').startswith('BLOCO ') \
                        and set(c) <= {25.5, 109.0, 476.9}:
                    if bloco is None or texto[109.0] != 'BLOCO ' + bloco['bloco']:
                        falha('UNIDADE_FORA_DO_BLOCO', pi)
                    unidade = {'unidade': texto[25.5], 'bloco': bloco['bloco'], 'pessoas': [], 'pagina': pi, 'y': y}
                    self.unidades.append(unidade)
                    bloco['unidades'] += 1
                    pessoa = None
                    continue
                if 476.9 in c and not negrito[476.9] and texto[476.9] in PAPEIS and set(c) == {109.0, 476.9}:
                    if unidade is None or negrito[109.0]:
                        falha('PESSOA_FORA_DE_UNIDADE', pi)
                    pessoa = {'papel': PAPEIS[texto[476.9]], 'nome': texto[109.0], 'campos': [], 'pagina': pi, 'y': y}
                    unidade['pessoas'].append(pessoa)
                    continue
                if pessoa is None or any(negrito.values()):
                    falha('LINHA_NAO_RECONHECIDA', pi)
                endereco = texto.get(109.0, '').startswith('ENDEREÇO:')
                for coluna in sorted(c):
                    campos = _campos(c[coluna]['linhas'])
                    if campos is None:
                        if not endereco:
                            falha('LINHA_NAO_RECONHECIDA', pi)
                        continue  # CEP, bairro e cidade/UF do endereço: não usados
                    pessoa['campos'] += campos
        if self.condominio is None or not self.unidades:
            falha('SEM_UNIDADES', self.paginas)
        # Sem numeração de páginas: completude pelas contagens impressas (blocos, unidades por bloco e total).
        if len(self.blocos) != self.condominio['blocos']:
            falha('BLOCOS_INCOMPLETOS', self.paginas)
        if any(b['unidades'] != b['unidades_impressas'] for b in self.blocos) \
                or len(self.unidades) != self.condominio['unidades']:
            falha('UNIDADES_INCOMPLETAS', self.paginas)
        chaves = [(u['bloco'], u['unidade']) for u in self.unidades]
        if len(chaves) != len(set(chaves)):
            falha('UNIDADE_REPETIDA', self.paginas)
        if any(not u['pessoas'] for u in self.unidades):
            falha('UNIDADE_SEM_PESSOA', self.paginas)


def identificar(conteudo):
    """(código, nome) do condomínio impressos na primeira página; FORMATO_DESCONHECIDO se outro PDF."""
    try:
        pdf = abrir(conteudo)
        tabela, moldura = _celulas(linhas(caracteres(pdf, pdf.pages[0])), 1, True)
    except ErroLeitura as erro:
        if erro.codigo == 'LIMITE_ARQUIVO_EXCEDIDO':
            raise
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    textos = [t for _, t, _ in sorted(moldura, key=lambda m: -m[0])]
    if not textos or textos[0] != TITULO or not tabela:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    c = tabela[0][1]
    if not (25.5 in c and 109.0 in c and re.fullmatch(r'[0-9]{1,6}', ' '.join(c[25.5]['linhas']))):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    return ' '.join(c[25.5]['linhas']), ' '.join(c[109.0]['linhas'])


def eh_cadastro_bcf(conteudo):
    if not conteudo.startswith(b'%PDF-'):
        return False
    try:
        identificar(conteudo)
        return True
    except ErroLeitura:
        return False


def _documento(pessoa, campos):
    tipo = (campos.get('TIPO PESSOA') or [''])[0]
    cpf, cnpj = campos.get('CPF', []), campos.get('CNPJ', [])
    bruto = ''.join(cpf + cnpj).strip()
    if not bruto:
        return None, None
    if (tipo, bool(cpf), bool(cnpj)) == ('FÍSICA', True, False):
        return Documento(tipo='cpf', valor=bruto), None
    if (tipo, bool(cpf), bool(cnpj)) == ('JURÍDICA', False, True):
        return Documento(tipo='cnpj', valor=bruto), None
    return None, 'BCF_CADASTRO_TIPO_DE_DOCUMENTO_DIVERGENTE'


class LeitorCadastroBCF:
    """Uma pessoa por unidade e papel; associação ao financeiro fica na aplicação (nome + unidade)."""
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        fonte = FonteCadastroBCF(conteudo)
        if contexto.codigo_condominio and fonte.condominio['codigo'] != str(contexto.codigo_condominio):
            falha('IDENTIDADE_DIVERGENTE', 1)

        def origem(pagina, y):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=fonte.digest,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=pagina,
                          identificador=f'p{pagina}_y{int(round(y))}')

        unidades, pessoas, ressalvas = {}, [], []
        for u in fonte.unidades:
            chave = chave_unidade(u['bloco'], u['unidade'])
            uid = id_estavel('uni_real', contexto.condominio_id, fonte.condominio['codigo'], chave)
            unidades[uid] = Unidade(id=uid, condominio_id=contexto.condominio_id, administradora_id=contexto.administradora_id,
                                    bloco_original=u['bloco'], unidade_original=u['unidade'], chave_normalizada=chave,
                                    normalizador_versao='bcf_identidade_textual@1', origem=origem(u['pagina'], u['y']))
            vistos = set()
            for p in u['pessoas']:
                o = origem(p['pagina'], p['y'])
                campos = {}
                for rotulo, valor in p['campos']:
                    campos.setdefault(re.sub(r' [0-9]$', '', rotulo), []).append(valor)
                    campos.setdefault(rotulo, [])
                documento, alerta = _documento(p, campos)
                telefones, alertas = [], [alerta] if alerta else []
                for rotulo in ORDEM_TELEFONE:
                    for valor in campos.get(rotulo, []):
                        lidos, valido = _telefone(valor)
                        telefones += lidos
                        if not valido:
                            alertas.append('BCF_CADASTRO_TELEFONE_NAO_SEGMENTADO')
                emails = []
                for rotulo, valor in p['campos']:
                    if rotulo.startswith('E-MAIL') and valor:
                        if email_valido(valor):
                            emails.append(valor.lower())
                        else:
                            alertas.append('BCF_CADASTRO_EMAIL_INVALIDO')
                telefones, emails = list(dict.fromkeys(telefones)), list(dict.fromkeys(emails))
                chave_pessoa = (p['papel'], ''.join(p['nome'].split()).casefold())
                if chave_pessoa in vistos:
                    falha('PESSOA_REPETIDA', p['pagina'])
                vistos.add(chave_pessoa)
                pid = id_estavel('pessoa_bcf', uid, *chave_pessoa)
                evidencias = (EvidenciaDocumento(documento=documento, origem=o, titular_id=pid),) if documento else ()
                valido = documento is not None and documento_validado(documento)
                pessoas.append(Pessoa(id=pid, unidade_id=uid, nome=p['nome'], relacao_unidade='bcf_' + p['papel'],
                    documento=documento if valido else None, documento_origem=o if valido else None,
                    evidencias_documentais=evidencias, origem=o,
                    contato=Contato(telefones=tuple(telefones[:5]), emails=tuple(emails[:3]), origem=o)))
                ficha = {'unidade': u['unidade'], 'bloco': u['bloco'], 'papel': p['papel'], 'nome': p['nome'],
                         'tipo': (campos.get('TIPO PESSOA') or [''])[0],
                         'documento': ''.join(campos.get('CPF', []) + campos.get('CNPJ', [])),
                         'telefones': [[r, v] for r, v in p['campos'] if r.startswith('TELEFONE')],
                         'emails': [[r, v] for r, v in p['campos'] if r.startswith('E-MAIL')]}
                ressalvas.append(RessalvaLeitura(codigo='BCF_CADASTRO_FICHA_ORIGINAL', gravidade='informativo',
                    registro_id=uid, origens=(o,), valores_originais=(json.dumps(ficha, ensure_ascii=False),)))
                if len(telefones) > 5 or len(emails) > 3:
                    ressalvas.append(RessalvaLeitura(codigo='CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                                                     registro_id=uid, origens=(o,)))
                for codigo in sorted(set(alertas)):
                    ressalvas.append(RessalvaLeitura(codigo=codigo, registro_id=uid, origens=(o,)))
        ressalvas.append(RessalvaLeitura(codigo='BCF_CADASTRO_IDENTIDADE_E_COMPLETUDE', gravidade='informativo',
            origens=(origem(1, 0),), valores_originais=(json.dumps({
                'formato': FORMATO, 'codigo': fonte.condominio['codigo'], 'condominio': fonte.condominio['nome'],
                'processado_em': fonte.processado, 'paginas': fonte.paginas, 'blocos': len(fonte.blocos),
                'unidades': len(fonte.unidades), 'pessoas': len(pessoas)}, ensure_ascii=False),)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(ressalvas))


def pdf_bcf_aceito(conteudo):
    """Sondagem do upload para o cadastro BCF (Ghostscript: "startxref" deslocado e fonte Type3).

    Mesmas barreiras do SondadorLocal (proteção, limites, página sem texto), com leitura
    tolerante da xref e texto pela tabela fechada de glifos, e somente para o "RELATÓRIO DE
    UNIDADES" reconhecido; a leitura completa e as conferências continuam obrigatórias.
    """
    from conversor.adapters.document_probe import LimitesSondagem
    limites = LimitesSondagem()
    try:
        identificar(conteudo)
        pdf = abrir(conteudo)
        total = 0
        for pagina in pdf.pages:
            n = len(caracteres(pdf, pagina))
            total += n
            if not n or total > limites.caracteres:
                return False
        return True
    except Exception:
        return False
