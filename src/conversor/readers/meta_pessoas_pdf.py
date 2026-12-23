"""META CONTABILIDADE (PDF): "LISTA DE UNIDADES E PESSOAS DO CONDOMÍNIO" (JasperReports, páginas giradas /Rotate 90).

Leitura geométrica e fechada; complemento cadastral, nunca financeiro. Como no relatório de inadimplentes, as linhas
impressas são valores de x e as colunas, valores de y. Cada página repete o topo (título e nome do condomínio; CNPJ do
condomínio) e o cabeçalho (Bloco, Unidade, Fração ideal, Nome, Função, Cpf/Cnpj, Email, Telefone); o rodapé traz a
data/hora de emissão e "N/T". A identidade vem do nome e do CNPJ impressos, nunca do nome do arquivo.

Cada pessoa é uma linha (bloco, unidade, fração, nome, função e CPF/CNPJ opcional); e-mails e telefones são
empilhados a partir da linha da pessoa (um por linha impressa); contatos que passam da página continuam no alto da
seguinte (bloco repetido na primeira linha, só contatos nas demais, antes da primeira pessoa da página). Cada bloco fecha com "Número de pessoas únicas no
bloco" (Função, Genero, Pessoas na função e Total): mesmas funções do bloco, contagem impressa não maior que as linhas
da função e Total igual à soma; a comparação com os nomes distintos fica na auditoria (o sistema conta pessoas pelo
cadastro próprio, não impresso);
depois dele pode começar outro bloco, com o cabeçalho repetido. Funções: Proprietário, Inquilino, Dependente,
Imobiliária. Telefone sem DDD ("9999-9999") é preservado com DDD vazio; documento inválido não é atribuído.
"""
from collections import Counter, defaultdict
from datetime import datetime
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

FORMATO = 'meta_unidades_pessoas_pdf_v1'
TITULO = 'LISTA DE UNIDADES E PESSOAS DO CONDOMÍNIO'
CABECALHO = ('Bloco', 'Unidade', 'Fração ideal', 'Nome', 'Função', 'Cpf/Cnpj', 'Email', 'Telefone')
FUNCOES = ('Proprietário', 'Inquilino', 'Dependente', 'Imobiliária')
RESUMO = 'Número de pessoas únicas no bloco'
CABECALHO_RESUMO = ('Função', 'Genero', 'Pessoas na função')
GENEROS = ('Feminino', 'Masculino', 'Não informado', 'Pessoa jurídica')
Y_BLOCO, Y_UNIDADE, Y_FRACAO, Y_NOME = (40.0, 80.0), (80.0, 130.0), (130.0, 190.0), (190.0, 380.0)
Y_FUNCAO, Y_DOC, Y_EMAIL, Y_FONE = (380.0, 420.0), (455.0, 540.0), (540.0, 720.0), (720.0, 900.0)
X_RODAPE = 570.0
CNPJ = re.compile(r'([0-9]{2})\.([0-9]{3})\.([0-9]{3})/([0-9]{4})-([0-9]{2})')
EMISSAO = re.compile(r'([0-9]{2}/[0-9]{2}/[0-9]{4}) ([0-9]{2}:[0-9]{2}:[0-9]{2})')
FONE_SEM_DDD = re.compile(r'([0-9]{4,5})-([0-9]{4})')


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('META_CADASTRO_' + codigo, pagina=pagina, linha=linha)


def _em(item, faixa):
    return faixa[0] <= item[1] < faixa[1]


def _linhas(partes):
    grupos = []
    for x, y, t in sorted(partes, key=lambda p: (p[0], p[1])):
        if grupos and abs(grupos[-1][0] - x) < 1.5:
            grupos[-1][1].append((x, y, t))
        else:
            grupos.append((x, [(x, y, t)]))
    return [(x, sorted(itens, key=lambda p: p[1])) for x, itens in grupos]


def _topo(linhas):
    textos = [[t for _, _, t in itens] for _, itens in linhas[:3]]
    if (len(textos) < 3 or len(textos[0]) != 2 or textos[0][0] != TITULO or len(textos[1]) != 1
            or not CNPJ.fullmatch(textos[1][0]) or tuple(textos[2]) != CABECALHO):
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    return ' '.join(textos[0][1].split()), ''.join(CNPJ.fullmatch(textos[1][0]).groups())


def identificar(conteudo):
    """(nome, CNPJ) impressos na primeira página."""
    for pi, total, partes in _pontos(conteudo):
        return _topo(_linhas([p for p in partes if p[0] < X_RODAPE]))
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def _telefones(textos):
    validos, sem_ddd, rejeitados = [], [], []
    for t in textos:
        if m := FONE_SEM_DDD.fullmatch(t):
            sem_ddd.append(t)
            validos.append(Telefone(ddd='', numero=m[1] + m[2]))
            continue
        achados, resto = segmentar_telefones([t])
        validos += [Telefone(ddd=d[:2], numero=d[2:]) for d in achados]
        rejeitados += resto
    return validos, sem_ddd, rejeitados


class LeitorMetaPessoasPDF:
    formato_id = FORMATO

    def __init__(self, nome_impresso, cnpj_impresso):
        self.esperado = (normalizar_assinatura(nome_impresso), cnpj_impresso)

    def ler(self, conteudo, *, contexto):
        digest = sha256(conteudo).hexdigest()
        pessoas, resumos, emissao, identidade = [], [], None, None
        bloco_aberto, resumo = None, None  # resumo: estado do fechamento do bloco em leitura
        for pi, total_paginas, partes in _pontos(conteudo):
            rodape = sorted((p for p in partes if p[0] >= X_RODAPE), key=lambda p: p[1])
            textos_rodape = [t for _, _, t in rodape]
            if (len(textos_rodape) != 4 or not EMISSAO.fullmatch(textos_rodape[1])
                    or textos_rodape[2:] != [str(pi), f'/{total_paginas}']):
                falha('RODAPE_INVALIDO', pi)
            if emissao not in (None, textos_rodape[1]):
                falha('EMISSAO_DIVERGENTE', pi)
            emissao = textos_rodape[1]
            linhas = _linhas([p for p in partes if p[0] < X_RODAPE])
            topo = _topo(linhas)
            if identidade is None:
                if (normalizar_assinatura(topo[0]), topo[1]) != self.esperado:
                    falha('IDENTIDADE_DIVERGENTE', pi)
                identidade = topo
            elif topo != identidade:
                falha('CABECALHO_DIVERGENTE', pi)
            # Primeira passada: linhas de pessoa, de cabeçalho e do fechamento do bloco; contatos ficam para depois.
            ancoras, contatos, herdada = [], [], None
            for n, (x, itens) in enumerate(linhas[3:], 4):
                textos = [t for _, _, t in itens]
                funcao = [i for i in itens if _em(i, Y_FUNCAO) and i[2] in FUNCOES]
                if tuple(textos) == CABECALHO:
                    if resumo is None or resumo['estado'] != 'total':
                        falha('CABECALHO_FORA_DE_LUGAR', pi, n)
                    resumo = None
                    continue
                if textos == [RESUMO]:
                    if bloco_aberto is None or resumo is not None:
                        falha('FECHAMENTO_FORA_DE_LUGAR', pi, n)
                    resumo = {'bloco': bloco_aberto, 'estado': 'titulo', 'linhas': [], 'origem': (pi, n)}
                    resumos.append(resumo)
                    bloco_aberto = None
                    continue
                if resumo is not None:
                    if resumo['estado'] == 'titulo' and tuple(textos) == CABECALHO_RESUMO:
                        resumo['estado'] = 'linhas'
                        continue
                    if resumo['estado'] == 'linhas' and len(textos) == 3 and textos[0] in FUNCOES \
                            and textos[1] in GENEROS and textos[2].isdigit():
                        resumo['linhas'].append((textos[0], textos[1], int(textos[2])))
                        continue
                    if resumo['estado'] == 'linhas' and len(textos) == 2 and textos[0] == 'Total' and textos[1].isdigit():
                        resumo['total'] = int(textos[1])
                        resumo['estado'] = 'total'
                        continue
                    falha('FECHAMENTO_INVALIDO', pi, n)
                if funcao:
                    bloco = [t for _, y, t in itens if Y_BLOCO[0] <= y < Y_BLOCO[1]]
                    unidade = [t for _, y, t in itens if Y_UNIDADE[0] <= y < Y_UNIDADE[1]]
                    fracao = [t for _, y, t in itens if Y_FRACAO[0] <= y < Y_FRACAO[1]]
                    nome = [t for _, y, t in itens if Y_NOME[0] <= y < Y_NOME[1]]
                    doc = [t for _, y, t in itens if Y_DOC[0] <= y < Y_DOC[1]]
                    resto = [i for i in itens if i[1] >= Y_EMAIL[0]]
                    if (len(funcao) != 1 or len(bloco) != 1 or len(unidade) != 1 or len(fracao) != 1 or len(nome) != 1
                            or len(doc) > 1 or len(itens) != 5 + len(doc) + len(resto)
                            or not re.fullmatch(r'[0-9A-Z]{1,4}', bloco[0]) or not re.fullmatch(r'[0-9A-Z]{1,6}', unidade[0])
                            or not re.fullmatch(r'[0-9]+,[0-9]+', fracao[0])):
                        falha('PESSOA_NAO_RECONHECIDA', pi, n)
                    if bloco_aberto not in (None, bloco[0]):
                        falha('BLOCO_SEM_FECHAMENTO', pi, n)
                    if any(r['bloco'] == bloco[0] for r in resumos):
                        falha('BLOCO_REPETIDO', pi, n)
                    bloco_aberto = bloco[0]
                    p = {'bloco': bloco[0], 'unidade': unidade[0], 'fracao': fracao[0], 'nome': ' '.join(nome[0].split()),
                         'funcao': funcao[0][2], 'doc': doc[0] if doc else '', 'emails': [], 'telefones': [],
                         'pagina': pi, 'linha': n, 'x': x}
                    pessoas.append(p)
                    ancoras.append(p)
                    contatos += resto
                    continue
                if all(i[1] >= Y_EMAIL[0] for i in itens):
                    contatos += itens
                    continue
                if (not ancoras and pessoas and pessoas[-1]['pagina'] == pi - 1 and itens[0][2] == pessoas[-1]['bloco']
                        and _em(itens[0], Y_BLOCO) and len(itens) > 1 and all(i[1] >= Y_EMAIL[0] for i in itens[1:])):
                    # Contatos da última pessoa da página anterior continuados no alto desta (bloco repetido na
                    # primeira linha; as linhas seguintes, antes da primeira pessoa da página, só com contatos).
                    herdada = pessoas[-1]
                    herdada['continuada_na_pagina'] = True
                    contatos += itens[1:]
                    continue
                falha('LINHA_NAO_RECONHECIDA', pi, n)
            # Segunda passada: cada e-mail/telefone pertence à pessoa cuja faixa (da linha dela, menos a margem de
            # alinhamento, até a próxima pessoa) o contém; nada antes da primeira pessoa da página.
            for x, y, t in sorted(contatos):
                dono = [p for p in ancoras if p['x'] - 3.0 <= x] or ([herdada] if herdada else [])
                if not dono:
                    falha('CONTATO_SEM_PESSOA', pi)
                (dono[-1]['emails'] if _em((x, y), Y_EMAIL) else dono[-1]['telefones']).append(t)
        if identidade is None:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        if not pessoas or bloco_aberto is not None or resumo is None or resumo['estado'] != 'total':
            falha('FECHAMENTO_AUSENTE')
        conferencia = []
        for r in resumos:
            do_bloco = [p for p in pessoas if p['bloco'] == r['bloco']]
            impressos = Counter()
            for funcao, _, quantidade in r['linhas']:
                impressos[funcao] += quantidade
            linhas_funcao = Counter(p['funcao'] for p in do_bloco)
            nomes_funcao = Counter()
            for funcao in FUNCOES:
                nomes_funcao[funcao] = len({normalizar_assinatura(p['nome']) for p in do_bloco if p['funcao'] == funcao})
            # O sistema conta pessoas únicas pelo seu próprio cadastro (não impresso): a contagem impressa por função
            # não pode passar das linhas do bloco e as funções têm de ser as mesmas; diferença com os nomes distintos
            # fica registrada.
            if (set(+impressos) != set(+linhas_funcao) or any(impressos[f] > linhas_funcao[f] for f in impressos)
                    or r['total'] != sum(q for *_, q in r['linhas'])):
                falha('FECHAMENTO_DO_BLOCO_DIVERGENTE', *r['origem'])
            conferencia.append({'bloco': r['bloco'], 'pessoas_unicas': r['total'], 'linhas': len(do_bloco),
                                'unidades': len({p['unidade'] for p in do_bloco}), 'por_funcao': dict(+impressos),
                                'nomes_distintos_por_funcao': dict(+nomes_funcao),
                                'contagem_impressa_igual_aos_nomes_distintos': +impressos == +nomes_funcao})
        try:
            data = datetime.strptime(emissao.split()[0], '%d/%m/%Y').date()
        except ValueError:
            falha('EMISSAO_INVALIDA')
        registros, notas = [], []
        for p in pessoas:
            origem = Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                            leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=p['pagina'], linha=p['linha'],
                            identificador=f"p{p['pagina']}_l{p['linha']}_pessoa", data_fonte=data)
            documento = normalizar_documento(p['doc']) if p['doc'] else None
            if p['doc'] and documento is None:
                notas.append(RessalvaLeitura(codigo='CONTATOS_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=(p['doc'],)))
            emails, invalidos = segmentar_emails(p['emails']) if p['emails'] else ([], [])
            telefones, sem_ddd, rejeitados = _telefones(p['telefones'])
            if invalidos:
                notas.append(RessalvaLeitura(codigo='CONTATOS_EMAIL_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=tuple(invalidos)))
            if rejeitados:
                notas.append(RessalvaLeitura(codigo='CONTATOS_TELEFONE_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=tuple(rejeitados)))
            if sem_ddd:
                notas.append(RessalvaLeitura(codigo='TELEFONE_SEM_DDD', gravidade='informativo', origens=(origem,),
                                             valores_originais=tuple(sem_ddd)))
            original = {'bloco': p['bloco'], 'unidade': p['unidade'], 'fracao_ideal': p['fracao'], 'nome': p['nome'],
                        'funcao': p['funcao'], 'documento': p['doc'], 'emails': p['emails'], 'telefones': p['telefones']}
            telefones = tuple(dict.fromkeys(telefones))
            emails = tuple(dict.fromkeys(e.lower() for e in emails))
            if len(telefones) > 5 or len(emails) > 3:
                notas.append(RessalvaLeitura(codigo='CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                    origens=(origem,), valores_originais=tuple(t.ddd + t.numero for t in telefones[5:]) + emails[3:]))
            registros.append(RegistroContato(unidade=f"{p['bloco']}-{p['unidade']}", nome=p['nome'], documento=documento,
                telefones=telefones[:5], emails=emails[:3], origem=origem, original=original))
            notas.append(RessalvaLeitura(codigo='META_CADASTRO_REGISTRO_ORIGINAL', gravidade='informativo',
                                         origens=(origem,), valores_originais=(json.dumps(original, ensure_ascii=False),)))
        notas.append(RessalvaLeitura(codigo='META_CADASTRO_RECONCILIADO', gravidade='informativo',
            origens=(registros[0].origem,), valores_originais=(json.dumps({
                'emissao': emissao, 'pessoas': len(registros), 'funcoes': dict(Counter(p['funcao'] for p in pessoas)),
                'blocos': conferencia}, ensure_ascii=False),)))
        return CadastroContatos(registros=tuple(registros), ressalvas=tuple(notas), condominio_impresso=True)


def reconhecer_meta_cadastro(conteudo, perfis, *, escolha=None):
    """Perfil pelo nome e pelo CNPJ impressos na lista."""
    nome, cnpj = identificar(conteudo)
    candidatos = [p for p in perfis.values() if p.get('familia') == 'meta_pdf' and p.get('cnpj_impresso') == cnpj
                  and normalizar_assinatura(nome) in {normalizar_assinatura(a) for a in p['aliases']}]
    if len(candidatos) != 1:
        raise ErroLeitura('CONDOMINIO_DESCONHECIDO_OU_AMBIGUO')
    perfil = candidatos[0]
    if escolha not in (None, 'auto', perfil['id']):
        raise ErroLeitura('IDENTIDADE_DOCUMENTAL_CONFLITANTE')
    LeitorMetaPessoasPDF(perfil['aliases'][0], perfil['cnpj_impresso']).ler(conteudo, contexto=ContextoLeitura(
        perfil['condominio_id'], perfil['administradora_id'], FORMATO, 'identificacao', perfil['id']))
    return dict(perfil, identificacao_diagnostica='condominio_e_cnpj_impressos_no_documento'), perfil['id'], FORMATO
