"""CONDOFY: impressão da tela "Pessoas" do CRM Sila (PDF gerado pelo navegador).

Cada página: data/hora e "CRM Sila | Condofy" no alto; no rodapé o endereço da tela e "n / N". A primeira
página traz os filtros: condomínio "Nome (CÓDIGO)", situação "Ativo", "Filtros ativos: CÓDIGO Ativo",
"NN pessoa(s)" e as colunas PESSOA, CONTATO, TIPO, VÍNCULOS, UNIDADES. Um registro por pessoa: nome
(que pode vir truncado com "…") e CPF/CNPJ; e-mail (também truncável) e telefone; tipo ("Usuário",
"Proprietário", "Proprietário e Usuário"); vínculo "CÓDIGO Casa NN" ou "CÓDIGO NNN", "CÓDIGO Loja N", "CÓDIGO Sala N" (o primeiro vínculo;
"+N ..." indica vínculos ocultos na tela); marcas P/U e contagem de unidades. As faixas das colunas vêm do
cabeçalho de cada página (o zoom da impressão varia). O fechamento "Exibindo A a B de N registros ... Página k
de P" e o "N pessoa(s)" conferem a contagem. Um único arquivo precisa ser a lista inteira (1 a N, Página 1 de
1); uma lista paginada no sistema só é aceita em partes (`ler_partes`): uma impressão por página do CRM, todas
presentes, contíguas, do mesmo condomínio e total. Nome ou e-mail truncados nunca são completados: e-mail
truncado é descartado e nome truncado fica marcado no registro original.
"""
from collections import Counter
from hashlib import sha256
import json
import re

from conversor.domain.canonical import Origem, RessalvaLeitura, Telefone
from conversor.domain.recognition import normalizar_assinatura
from .condominio21_pdf import _pontos
from .contact_segments import segmentar_emails, segmentar_telefones
from .contatos_unidade_xlsx import CadastroContatos, RegistroContato
from .passaredo_cadastro import normalizar_documento
from .text_support import ContextoLeitura, ErroLeitura

FORMATO = 'condofy_sila_pessoas_pdf_v1'
TITULO = 'CRM Sila | Condofy'
URL = 'https://sila.condofy.com.br/people'
COLUNAS = ('PESSOA', 'CONTATO', 'TIPO', 'VÍNCULOS', 'UNIDADES')
FIXOS_TOPO = {'Dashboard', 'Pessoas', 'Importação', 'pessoa(s)', 'filtro(s)',
              'Proprietários e usuários vinculados aos condomínios', 'Nome, documento ou email...', 'Todos os tipos',
              'Ativo', 'Filtros ativos:', 'Limpar todos'} | set(COLUNAS)
TIPOS = ('Usuário', 'Proprietário', 'Proprietário e Usuário')
TRUNCADO = '…'
PREFIXOS = ('Casa', 'Loja', 'Sala')
X_ANCORA = (70.0, 80.0)
CORPO, RODAPE = 805.0, 30.0
CONDOMINIO = re.compile(r'(\S.*) \(([A-Z0-9]{2,20})\)')
DOCUMENTO = re.compile(r'[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|[0-9]{2}\.[0-9]{3}\.[0-9]{3}/[0-9]{4}-[0-9]{2}')
FECHAMENTO = re.compile(r'Exibindo ([0-9]+) a ([0-9]+) de ([0-9]+) registros Linhas por página: ([0-9]+) '
                        r'Página ([0-9]+) de ([0-9]+)')


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('SILA_' + codigo, pagina=pagina, linha=linha)


def _faixa(itens, faixa):
    return [p for p in itens if faixa[0] <= p[0] < faixa[1]]


def _pagina(pi, total, partes):
    topo = [t for x, y, t in partes if y > CORPO]
    rodape = sorted((x, t) for x, y, t in partes if y < RODAPE)
    if TITULO not in topo or len(topo) != 2 or not any(re.fullmatch(r'[0-9]{2}/[0-9]{2}/[0-9]{4}, [0-9]{2}:[0-9]{2}', t)
                                                       for t in topo):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    if [t for x, t in rodape] != [URL, str(pi), '/', str(total)]:
        raise ErroLeitura('FORMATO_DESCONHECIDO')


def _colunas(partes, y_max=CORPO):
    """(y, faixas) do cabeçalho de colunas: a linha mais alta com as cinco colunas abaixo de y_max."""
    cab = [(x, y, t) for x, y, t in partes if t in COLUNAS and RODAPE < y < y_max]
    linhas = sorted({round(y, 0) for x, y, t in cab}, reverse=True)
    for yl in linhas:
        linha = sorted(p for p in cab if abs(p[1] - yl) < 1.5)
        if tuple(t for x, y, t in linha) == COLUNAS:
            xs = {t: x for x, y, t in linha}
            return linha[0][1], {'nome': (X_ANCORA[0], xs['CONTATO']), 'contato': (xs['CONTATO'], xs['TIPO']),
                                 'tipo': (xs['TIPO'], xs['VÍNCULOS']), 'vinculo': (xs['VÍNCULOS'], xs['UNIDADES'] - 5),
                                 'unidades': (xs['UNIDADES'] - 5, 600.0)}, linha
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def _filtros(partes):
    """(nome, código, pessoas) do topo da primeira página."""
    y_cab, _, _ = _colunas(partes)
    itens = [(x, y, t) for x, y, t in partes if y_cab - 1.5 < y < CORPO]
    condominio = [m for x, y, t in itens if (m := CONDOMINIO.fullmatch(t))]
    if len(condominio) != 1 or tuple(t for x, y, t in sorted(itens) if t in COLUNAS) != COLUNAS:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    nome, codigo = condominio[0][1], condominio[0][2]
    numeros = [(x, t) for x, y, t in sorted(itens) if re.fullmatch(r'[0-9]+', t)]
    resto = [t for x, y, t in itens if t not in FIXOS_TOPO and not re.fullmatch(r'[0-9]+', t)
             and t != condominio[0][0] and t != codigo]
    if resto or len(numeros) != 2 or [t for x, y, t in itens].count(codigo) != 1:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    return nome, codigo, int(numeros[0][1])


def identificar(conteudo):
    """(nome, código) do condomínio filtrado na primeira página."""
    for pi, total, partes in _pontos(conteudo):
        _pagina(pi, total, partes)
        nome, codigo, _ = _filtros(partes)
        return nome, codigo
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def _vinculo(itens, codigo, n, pi):
    """Primeiro vínculo, marcas P/U e vínculos ocultos ("+N ...") da região VÍNCULOS de um registro."""
    resto = sorted(itens, key=lambda p: (p[0], -p[1]))
    mais = [p for p in resto if p[2] == '+']
    ocultos, usados = 0, set()
    for x0, y0, t0 in mais:
        direita = sorted(p for p in resto if p[0] > x0 and abs(p[1] - y0) < 1.5)
        # "+N" e o resto da palavra (impressa em pedaços) na mesma linha.
        if (not direita or not re.fullmatch(r'[0-9]+', direita[0][2])
                or any(re.search(r'[0-9]', q[2]) or q[2] in ('P', 'U', codigo) for q in direita[1:])):
            falha('VINCULO_NAO_RECONHECIDO', pi, n)
        ocultos += int(direita[0][2])
        usados.update([(x0, y0, t0), *direita])
    resto = [p for p in resto if p not in usados]
    codigos = [p for p in resto if p[2] == codigo]
    casa = [p for p in resto if p[2] in PREFIXOS]
    marcas = [t for x, y, t in resto if t in ('P', 'U')]
    # Unidade textual: "NNN", "Casa NN" (em um ou dois pedaços) ou sigla não numérica (ex.: "ADM").
    numeros = [t for x, y, t in resto if re.fullmatch(r'[0-9]{1,4}|(?:Casa|Loja|Sala) [0-9]{1,4}|Quiosque(?: [0-9]{1,4})?|[A-Z]{2,6}', t)
               and t != codigo and t not in ('P', 'U')]
    if (len(codigos) != 1 or len(casa) > 1 or len(numeros) != 1 or not marcas or len(mais) > 1
            or len(resto) != 1 + len(casa) + len(marcas) + 1 or (casa and not numeros[0].isdigit())):
        falha('VINCULO_NAO_RECONHECIDO', pi, n)
    unidade = (casa[0][2] + ' ' if casa else '') + numeros[0]
    return unidade, marcas, ocultos


def _telefone(texto):
    texto = texto.replace('−', '-')
    validos, rejeitados = segmentar_telefones([texto])
    return [Telefone(ddd=d[:2], numero=d[2:]) for d in validos], rejeitados


class LeitorPessoasSilaCondofy:
    formato_id = FORMATO

    def __init__(self, codigo_esperado=None):
        self.codigo_esperado = codigo_esperado

    def _ler(self, conteudo, contexto):
        """Registros, ressalvas e a paginação impressa de um arquivo (uma página da lista do CRM)."""
        digest = sha256(conteudo).hexdigest()
        registros, notas, paginacao, info = [], [], None, None
        for pi, total, partes in _pontos(conteudo):
            _pagina(pi, total, partes)
            if pi == 1:
                nome_cond, codigo, pessoas = _filtros(partes)
                if self.codigo_esperado is not None and codigo != self.codigo_esperado:
                    falha('CONDOMINIO_DIVERGENTE', pi)
                info = {'condominio': nome_cond, 'codigo': codigo, 'pessoas': pessoas,
                        'impresso_em': next(t for x, y, t in partes if y > CORPO and t != TITULO)}
            if paginacao is not None:
                falha('CONTEUDO_APOS_FECHAMENTO', pi)
            # Cabeçalho de colunas: no fim dos filtros (página 1) ou repetido no alto das seguintes.
            y_cab, faixas, colunas = _colunas(partes)
            corpo = sorted(((x, y, t) for x, y, t in partes if RODAPE < y < CORPO and (x, y, t) not in colunas
                            and y < y_cab - 1.5), key=lambda p: (-p[1], p[0]))
            if pi > 1 and any(y > y_cab + 1.5 for x, y, t in partes if RODAPE < y < CORPO):
                falha('CABECALHO_DE_COLUNAS_AUSENTE', pi)
            final = [p for p in corpo if p[2] == 'Exibindo']
            if final:
                y_fim = final[0][1]
                linha_fim = sorted(p for p in corpo if abs(p[1] - y_fim) < 1.5)
                m = FECHAMENTO.fullmatch(' '.join(t for x, y, t in linha_fim))
                if not m:
                    falha('FECHAMENTO_NAO_RECONHECIDO', pi)
                paginacao = dict(zip(('inicio', 'fim', 'total', 'por_pagina', 'pagina', 'paginas'), map(int, m.groups())))
                corpo = [p for p in corpo if p[1] > y_fim + 1.5]
                if any(p[1] < y_fim - 1.5 for p in partes if RODAPE < p[1]):
                    falha('CONTEUDO_APOS_FECHAMENTO', pi)
            ancoras = [p for p in corpo if X_ANCORA[0] <= p[0] < X_ANCORA[1] and not DOCUMENTO.fullmatch(p[2])]
            usados = set()
            for i, (x0, y0, t0) in enumerate(ancoras):
                reg = [p for p in corpo if y0 - 10.5 < p[1] <= y0 + 3.5]
                usados.update(reg)
                n = len(registros) + 1
                nome = [p for p in _faixa(reg, faixas['nome']) if abs(p[1] - y0) < 1.5]
                doc = [p for p in _faixa(reg, faixas['nome']) if p[1] < y0 - 1.5]
                contato = sorted(_faixa(reg, faixas['contato']), key=lambda p: (-p[1], p[0]))
                tipo = ' '.join(t for x, y, t in sorted(_faixa(reg, faixas['tipo']), key=lambda p: -p[1]))
                vinc = _faixa(reg, faixas['vinculo'])
                contagem = [t for x, y, t in _faixa(reg, faixas['unidades'])]
                if (len(reg) != len(nome) + len(doc) + len(contato) + len(_faixa(reg, faixas['tipo'])) + len(vinc)
                        + len(contagem)):
                    falha('REGISTRO_NAO_RECONHECIDO', pi, n)
                textos_nome = [t for x, y, t in sorted(nome)]
                nome_truncado = textos_nome[1:] == [TRUNCADO]
                if not textos_nome or (len(textos_nome) > 1 and not nome_truncado):
                    falha('NOME_NAO_RECONHECIDO', pi, n)
                if len(doc) > 1 or (doc and not DOCUMENTO.fullmatch(doc[0][2])):
                    falha('DOCUMENTO_NAO_RECONHECIDO', pi, n)
                if tipo not in TIPOS:
                    falha('TIPO_NAO_RECONHECIDO', pi, n)
                unidade, marcas, ocultos = _vinculo(vinc, codigo, n, pi)
                if len(contagem) != 1 or not re.fullmatch(r'[0-9]+', contagem[0]):
                    falha('UNIDADES_NAO_RECONHECIDAS', pi, n)
                email_txt = [t for x, y, t in contato if y > y0 - 1.5]
                fone_txt = [t for x, y, t in contato if y <= y0 - 1.5]
                email_truncado = email_txt[1:] == [TRUNCADO]
                if len(email_txt) > 1 and not email_truncado or len(fone_txt) > 1:
                    falha('CONTATO_NAO_RECONHECIDO', pi, n)
                origem = Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                                leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=pi, linha=n,
                                identificador=f'p{pi}_registro{n}')
                documento = normalizar_documento(doc[0][2]) if doc else None
                if doc and documento is None:
                    notas.append(RessalvaLeitura(codigo='CONTATOS_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                                 valores_originais=(doc[0][2],)))
                emails = []
                if email_txt and email_truncado:
                    notas.append(RessalvaLeitura(codigo='SILA_EMAIL_TRUNCADO_NAO_ATRIBUIDO', gravidade='informativo',
                                                 origens=(origem,), valores_originais=(email_txt[0] + TRUNCADO,)))
                elif email_txt:
                    emails, invalidos = segmentar_emails(email_txt)
                    if invalidos:
                        notas.append(RessalvaLeitura(codigo='CONTATOS_EMAIL_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                                     valores_originais=tuple(invalidos)))
                telefones = []
                if fone_txt:
                    telefones, rejeitados = _telefone(fone_txt[0])
                    if rejeitados:
                        notas.append(RessalvaLeitura(codigo='CONTATOS_TELEFONE_INVALIDO_NAO_ATRIBUIDO',
                                                     origens=(origem,), valores_originais=tuple(rejeitados)))
                original = {'nome': textos_nome[0], 'nome_truncado': nome_truncado, 'documento': doc[0][2] if doc else '',
                            'email': email_txt[0] if email_txt else '', 'email_truncado': email_truncado,
                            'telefone': fone_txt[0] if fone_txt else '', 'tipo': tipo, 'vinculo': f'{codigo} {unidade}',
                            'unidades': ' '.join(marcas + contagem)}
                if ocultos:
                    original['vinculos_ocultos'] = ocultos
                registros.append(RegistroContato(unidade=unidade, nome=' '.join(textos_nome[0].split()), documento=documento,
                    telefones=tuple(dict.fromkeys(telefones))[:5], emails=tuple(dict.fromkeys(e.lower() for e in emails))[:3],
                    origem=origem, original=original))
                notas.append(RessalvaLeitura(codigo='SILA_REGISTRO_ORIGINAL', gravidade='informativo', origens=(origem,),
                                             valores_originais=(json.dumps(original, ensure_ascii=False),)))
            if len(usados) != len(corpo):
                falha('CONTEUDO_NAO_RECONHECIDO', pi)
        if info is None:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        if paginacao is None:
            falha('FECHAMENTO_AUSENTE')
        if (not registros or paginacao['fim'] - paginacao['inicio'] + 1 != len(registros)
                or info['pessoas'] != paginacao['total']):
            falha('CONTAGEM_DE_PESSOAS_DIVERGENTE')
        return registros, notas, dict(info, **paginacao)

    @staticmethod
    def _resultado(registros, notas, info, partes):
        resumo = {'condominio': info['condominio'], 'codigo': info['codigo'], 'pessoas': len(registros),
                  'tipos': dict(Counter(r.original['tipo'] for r in registros)),
                  'nomes_truncados': sum(r.original['nome_truncado'] for r in registros),
                  'emails_truncados': sum(r.original['email_truncado'] for r in registros),
                  'com_vinculos_ocultos': sum('vinculos_ocultos' in r.original for r in registros)}
        if partes:
            resumo['partes'] = partes
        notas = [*notas, RessalvaLeitura(codigo='SILA_LISTA_RECONCILIADA', gravidade='informativo',
                 origens=(registros[0].origem,), valores_originais=(json.dumps(resumo, ensure_ascii=False),))]
        return CadastroContatos(registros=tuple(registros), ressalvas=tuple(notas), condominio_impresso=True)

    def ler(self, conteudo, *, contexto):
        registros, notas, info = self._ler(conteudo, contexto)
        if (info['inicio'], info['fim'], info['pagina'], info['paginas']) != (1, info['total'], 1, 1):
            falha('LISTA_PAGINADA_NO_SISTEMA')
        return self._resultado(registros, notas, info, None)

    def ler_partes(self, conteudos, *, contextos):
        """Lista paginada no CRM: um arquivo por página, todas presentes e contíguas, mesmo condomínio e total."""
        lidas = sorted((self._ler(c, ctx) for c, ctx in zip(conteudos, contextos, strict=True)),
                       key=lambda lida: lida[2]['pagina'])
        infos = [i for _, _, i in lidas]
        chave = {(i['condominio'], i['codigo'], i['total'], i['paginas'], i['por_pagina']) for i in infos}
        if len(chave) != 1:
            falha('PARTES_DIVERGENTES')
        if ([i['pagina'] for i in infos] != list(range(1, infos[0]['paginas'] + 1))
                or [i['inicio'] for i in infos] != [1] + [i['fim'] + 1 for i in infos[:-1]]
                or infos[-1]['fim'] != infos[0]['total']):
            falha('PARTES_INCOMPLETAS')
        registros = [r for regs, _, _ in lidas for r in regs]
        if len({json.dumps(r.original, sort_keys=True, ensure_ascii=False) for r in registros}) != len(registros):
            falha('PARTES_COM_REGISTRO_REPETIDO')
        partes = [{'arquivo': r[0].origem.arquivo_id, 'pagina_do_crm': i['pagina'], 'registros': [i['inicio'], i['fim']],
                   'impresso_em': i['impresso_em']} for (r, _, _), i in zip(lidas, infos)]
        return self._resultado(registros, [n for _, ns, _ in lidas for n in ns], infos[0], partes)


def reconhecer_sila(conteudo, perfis, *, escolha=None):
    """Perfil pelo código e nome do condomínio filtrados na tela do CRM."""
    nome, codigo = identificar(conteudo)
    candidatos = [p for p in perfis.values() if p.get('familia') == 'condofy_pdf' and p.get('sila_codigo') == codigo
                  and normalizar_assinatura(nome) in {normalizar_assinatura(a) for a in p['aliases']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    # Cada arquivo é conferido isoladamente; a completude da lista paginada é conferida ao juntar as partes.
    LeitorPessoasSilaCondofy(codigo)._ler(conteudo, ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], FORMATO, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica='condominio_impresso_no_documento'), perfil['id'], FORMATO
