"""Lista geral de Condôminos ("Relatório de Condôminos") em PDF — cadastro por condômino.

Primeira página: "Emitido em: dd/mm/aaaa hh:mm:ss", "Condomínio <nome>", "Lista geral de Condôminos",
"Relatório de Condôminos" e "Total: N Ativos: A Inativos: I"; toda página repete o cabeçalho de colunas
(Condômino, Telefone, E-mail, Unidade, Vaga de Hobby, Ramal, Baixou App, Perfil, Veículos, Nº documento,
Data de nascimento, Gênero, Status) nas mesmas posições.

Cada condômino é uma linha da tabela ancorada no Status; as células com mais de uma linha (nome, telefones,
perfil, CNPJ quebrado) ficam centradas na linha. As linhas de uma célula têm espaçamento fixo; uma célula é
atribuída à linha cujo Status está no seu centro, e qualquer célula sem linha encerra a leitura (só o texto
abaixo da última linha da última página é preservado como texto final). A quantidade de linhas Ativo/Inativo
precisa fechar com o total impresso.

O documento não imprime código do condomínio nem bloco: a identidade é o nome impresso conferido pelo perfil,
e o bloco da unidade (mesmo da inadimplência) é declarado no perfil, nunca presumido. Cadastro por unidade: os
condôminos ativos de perfil exatamente "Proprietário" formam um único contato da unidade (todos os nomes,
telefones e e-mails, sem duplicidade), sem atribuir titularidade individual; o documento só acompanha quando os
proprietários têm um único documento válido (mais de um fica na auditoria, sem escolha). Parentes
("Proprietário: Cônjuge"...), inquilinos e procuradores ficam na auditoria sem associação; unidade sem
proprietário ativo não entra no cadastro. Vaga, ramal, aplicativo, veículos, nascimento e gênero não são lidos
nem preservados.
"""
from datetime import datetime
from hashlib import sha256
import json
import re

from conversor.domain.canonical import (Contato, EvidenciaDocumento, LoteCanonico, Origem, Pessoa, RessalvaLeitura,
                                        Telefone, Unidade, documento_validado)
from conversor.domain.documents import CONTATO_UNIDADE
from conversor.domain.identity import chave_unidade
from conversor.domain.recognition import normalizar_assinatura
from .contact_segments import segmentar_emails, segmentar_telefones
from .passaredo_cadastro import normalizar_documento
from .superlogica_pdf import _partes
from .superlogica_xlsx import _sem_ddd
from .text_support import ErroLeitura, id_estavel

FORMATO = 'lista_condominos_pdf_v1'
TITULOS = ('Lista geral de Condôminos', 'Relatório de Condôminos')
# Rótulo da linha principal do cabeçalho -> x impresso (tolerância de 3 pontos).
CABECALHO = {'Condômino': 68, 'Telefone': 165, 'E-mail': 278, 'Unidade': 367, 'Ramal': 472, 'Perfil': 545,
             'Veículos': 597, 'Nº documento': 653, 'Gênero': 777, 'Status': 813}
# Início (x) de cada coluna de valores; as não lidas só são conferidas na estrutura.
COLUNAS = (('nome', 0), ('telefone', 145), ('email', 212), ('unidade', 360), ('vaga', 400), ('ramal', 440),
           ('app', 495), ('perfil', 525), ('veiculos', 575), ('documento', 650), ('nascimento', 715), ('genero', 765),
           ('status', 805))
NAO_LIDAS = ('vaga', 'ramal', 'app', 'veiculos', 'nascimento', 'genero')
ESPACO_LINHA = 9.0
TOLERANCIA = 0.6
UNIDADE = re.compile(r'[0-9]{6}')
EMITIDO = re.compile(r'Emitido em: ([0-9]{2}/[0-9]{2}/[0-9]{4}) [0-9]{2}:[0-9]{2}:[0-9]{2}')
TOTAIS = ('Total:', 'Ativos:', 'Inativos:')
PROPRIETARIO = 'Proprietário'  # perfil exato; "Proprietário: Cônjuge" etc. são parentes, não titulares


def falha(codigo, pagina=None):
    raise ErroLeitura('LCD_' + codigo, pagina=pagina)


def _coluna(x):
    nome = COLUNAS[0][0]
    for c, inicio in COLUNAS:
        if x >= inicio:
            nome = c
    return nome


def _cabecalho(partes, pi):
    """y da linha principal do cabeçalho de colunas; posições conferidas."""
    linha = [(t, x, y) for t, x, y in partes if t in CABECALHO]
    ys = {round(y, 1) for t, x, y in linha}
    if len(ys) != 1 or sorted(t for t, _, _ in linha) != sorted(CABECALHO) or any(
            abs(x - CABECALHO[t]) > 3 for t, x, _ in linha):
        falha('CABECALHO_INVALIDO', pi)
    return ys.pop()


def _primeira_pagina(partes, hy):
    acima = sorted(((t, x, y) for t, x, y in partes if y > hy + 8), key=lambda p: (-p[2], p[1]))
    textos = [t for t, _, _ in acima]
    emitidos = [m for t in textos if (m := EMITIDO.fullmatch(t))]
    nomes = [t[len('Condomínio '):] for t in textos if t.startswith('Condomínio ')]
    if len(emitidos) != 1 or len(nomes) != 1 or any(t not in textos for t in TITULOS):
        falha('IDENTIDADE_AUSENTE_OU_MULTIPLA', 1)
    totais = sorted((p for p in acima if round(p[2], 1) == round(next(
        (y for t, _, y in acima if t == 'Total:'), -1), 1)), key=lambda p: p[1])
    rotulos = [t for t, _, _ in totais]
    if (len(totais) != 6 or rotulos[0::2] != list(TOTAIS)
            or not all(re.fullmatch(r'[0-9]+', v) for v in rotulos[1::2])):
        falha('TOTAIS_AUSENTES', 1)
    total, ativos, inativos = map(int, rotulos[1::2])
    if total != ativos + inativos:
        falha('TOTAIS_INCONSISTENTES', 1)
    reconhecidos = {t for t, _, _ in totais} | set(TITULOS) | {emitidos[0][0], 'Condomínio ' + nomes[0]}
    if any(t not in reconhecidos for t in textos):
        falha('TEXTO_INESPERADO_NO_TOPO', 1)
    return ' '.join(nomes[0].split()), datetime.strptime(emitidos[0][1], '%d/%m/%Y').date(), (total, ativos, inativos)


def identificar(conteudo):
    """Nome do condomínio impresso na primeira página; nada além da moldura do relatório."""
    paginas = _partes(conteudo)
    partes = paginas[0][0]
    return _primeira_pagina(partes, _cabecalho(partes, 1))[0]


def eh_lista_condominos(conteudo):
    if not conteudo.startswith(b'%PDF-'):
        return False
    try:
        partes = _partes(conteudo)[0][0]
    except ErroLeitura:
        return False
    textos = {t for t, _, _ in partes}
    return all(t in textos for t in TITULOS)


def _celulas(itens, pi):
    """Agrupa as linhas de uma coluna (de cima para baixo) em células de espaçamento fixo."""
    celulas = []
    for t, x, y in sorted(itens, key=lambda p: (-p[2], p[1])):
        if celulas and abs(celulas[-1][-1][2] - y) < 0.1:
            falha('CELULA_COM_DUAS_PARTES_NA_LINHA', pi)
        if celulas and abs((celulas[-1][-1][2] - y) - ESPACO_LINHA) <= TOLERANCIA:
            celulas[-1].append((t, x, y))
        elif celulas and celulas[-1][-1][2] - y < ESPACO_LINHA + 2:
            falha('ESPACAMENTO_AMBIGUO', pi)
        else:
            celulas.append([(t, x, y)])
    return celulas


def _documento(linhas):
    texto = ''
    for linha in linhas:
        texto += linha if texto.endswith(('-', '/', '.')) or not texto else ' ' + linha
    return texto


class LeitorListaCondominos:
    formato_id = FORMATO

    def __init__(self, nome_impresso, bloco):
        """``bloco``: bloco da unidade declarado no perfil (o documento não o imprime)."""
        if not isinstance(bloco, str) or not re.fullmatch(r'[0-9A-Za-z]{1,6}', bloco):
            falha('BLOCO_NAO_DECLARADO')
        self.nome_impresso, self.bloco = ' '.join(nome_impresso.split()), bloco

    def ler(self, conteudo, *, contexto):
        paginas = _partes(conteudo)
        digest = sha256(conteudo).hexdigest()
        versao = contexto.leitor_versao or FORMATO + '@1'

        def origem(pi, y, data=None):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest, leitor_versao=versao, pagina=pi,
                          identificador=f'p{pi}_y{int(round(y))}', data_fonte=data)

        nome, emitido, (total, ativos, inativos) = _primeira_pagina(paginas[0][0], _cabecalho(paginas[0][0], 1))
        if normalizar_assinatura(nome) != normalizar_assinatura(self.nome_impresso):
            falha('IDENTIDADE_DIVERGENTE', 1)
        registros, finais = [], []
        for pi, (partes, _) in enumerate(paginas, 1):
            hy = _cabecalho(partes, pi)
            if pi > 1 and any(y > hy + 8 for _, _, y in partes):
                falha('TEXTO_INESPERADO_NO_TOPO', pi)
            dados = [(t, x, y) for t, x, y in partes if y < hy - 8]
            ancoras = sorted((y for t, x, y in dados if _coluna(x) == 'status'), reverse=True)
            if any(t not in ('Ativo', 'Inativo') for t, x, y in dados if _coluna(x) == 'status'):
                falha('STATUS_INVALIDO', pi)
            if not ancoras:
                falha('PAGINA_SEM_CONDOMINOS', pi)
            linhas = {a: {} for a in ancoras}
            por_coluna = {}
            for t, x, y in dados:
                por_coluna.setdefault(_coluna(x), []).append((t, x, y))
            for coluna, itens in por_coluna.items():
                for celula in _celulas(itens, pi):
                    centro = (celula[0][2] + celula[-1][2]) / 2
                    alvo = next((a for a in ancoras if abs(a - centro) <= 0.5), None)
                    if alvo is None:
                        if pi == len(paginas) and celula[0][2] < ancoras[-1] - 12:
                            finais.append((' '.join(t for t, _, _ in celula), pi, celula[0][2]))
                            continue
                        falha('CELULA_SEM_LINHA', pi)
                    if coluna in NAO_LIDAS:
                        continue
                    if coluna in linhas[alvo]:
                        falha('CELULA_REPETIDA', pi)
                    linhas[alvo][coluna] = [t for t, _, _ in celula]
            for a in ancoras:
                r = linhas[a]
                if not all(c in r for c in ('nome', 'unidade', 'perfil', 'status')):
                    falha('LINHA_INCOMPLETA', pi)
                if len(r['unidade']) != 1 or not UNIDADE.fullmatch(r['unidade'][0]):
                    falha('UNIDADE_INVALIDA', pi)
                registros.append({'pagina': pi, 'y': a, 'nome': ' '.join(' '.join(r['nome']).split()),
                                  'unidade': r['unidade'][0], 'perfil': ' '.join(' '.join(r['perfil']).split()),
                                  'status': r['status'][0], 'telefones': r.get('telefone', []),
                                  'emails': r.get('email', []), 'documento': _documento(r.get('documento', []))})
        contagem = {s: sum(r['status'] == s for r in registros) for s in ('Ativo', 'Inativo')}
        if contagem['Ativo'] != ativos or contagem['Inativo'] not in (0, inativos):
            falha('TOTAL_DIVERGENTE')
        o0 = origem(1, 0, emitido)
        notas = [RessalvaLeitura(codigo='LCD_TOTAIS_RECONCILIADOS', gravidade='informativo', origens=(o0,),
                                 valores_originais=(f'total:{total}', f'ativos:{ativos}', f'inativos:{inativos}',
                                                    f'listados:{len(registros)}', f'emitido:{emitido.isoformat()}'))]
        if inativos and not contagem['Inativo']:
            notas.append(RessalvaLeitura(codigo='LCD_INATIVOS_NAO_LISTADOS', gravidade='informativo', origens=(o0,),
                                         valores_originais=(str(inativos),)))
        notas += [RessalvaLeitura(codigo='LCD_TEXTO_FINAL_PRESERVADO', gravidade='informativo',
                                  origens=(origem(pi, y),), valores_originais=(t,)) for t, pi, y in finais]
        unidades, pessoas, grupos = {}, [], {}
        for r in registros:
            o = origem(r['pagina'], r['y'], emitido)
            chave = chave_unidade(self.bloco, r['unidade'])
            uid = id_estavel('uni_real', contexto.condominio_id, chave)
            original = {'unidade': r['unidade'], 'nome': r['nome'], 'perfil': r['perfil'], 'status': r['status'],
                        'telefone': r['telefones'], 'email': r['emails'], 'documento': r['documento']}
            notas.append(RessalvaLeitura(codigo='LCD_CONTATO_ORIGINAL', gravidade='informativo', registro_id=uid,
                                         origens=(o,), valores_originais=(json.dumps(original, ensure_ascii=False),)))
            grupos.setdefault(uid, (chave, r['unidade'], []))[2].append((r, o))
        for uid, (chave, unidade_original, membros) in grupos.items():
            donos = [(r, o) for r, o in membros if r['perfil'] == PROPRIETARIO and r['status'] == 'Ativo']
            for r, o in membros:
                if (r, o) not in donos:
                    notas.append(RessalvaLeitura(codigo='LCD_CONTATO_NAO_ASSOCIADO', gravidade='informativo',
                                                 registro_id=uid, origens=(o,), valores_originais=(r['perfil'],)))
            if not donos:
                # Sem proprietário ativo a unidade não entra no cadastro: nenhum outro perfil a representa.
                notas.append(RessalvaLeitura(codigo='LCD_UNIDADE_SEM_PROPRIETARIO_ATIVO', gravidade='informativo',
                                             registro_id=uid, origens=tuple(o for _, o in membros)))
                continue
            o = donos[0][1]
            unidades[uid] = Unidade(id=uid, condominio_id=contexto.condominio_id,
                administradora_id=contexto.administradora_id, bloco_original=self.bloco,
                unidade_original=unidade_original, chave_normalizada=chave,
                normalizador_versao='lista_condominos_identidade_textual@1', origem=o)
            nomes = list(dict.fromkeys(r['nome'] for r, _ in donos))
            documentos, fones, emails, pendentes, invalidos = {}, [], [], [], []
            for r, od in donos:
                if r['documento'] not in ('', '-'):
                    documento = normalizar_documento(r['documento'])
                    if documento is None or not documento_validado(documento):
                        notas.append(RessalvaLeitura(codigo='LCD_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', registro_id=uid,
                                                     origens=(od,), valores_originais=(r['documento'],)))
                    else:
                        documentos.setdefault(documento_validado(documento), (documento, od))
                for linha in r['telefones']:
                    for parte in linha.split(','):
                        if not parte.strip():
                            continue
                        if _sem_ddd(parte.strip()):
                            fones.append(re.sub(r'\D', '', parte))
                            continue
                        achados, resto = segmentar_telefones([parte.strip()])
                        fones += achados
                        pendentes += resto
                achados, ruins = segmentar_emails([';'.join(r['emails'])]) if r['emails'] else ([], [])
                emails += achados
                invalidos += ruins
            if len(documentos) > 1:
                # Proprietários com documentos distintos: nenhum é escolhido; ficam na auditoria.
                notas.append(RessalvaLeitura(codigo='LCD_DOCUMENTOS_MULTIPLOS_NAO_ATRIBUIDOS', gravidade='informativo',
                                             registro_id=uid, origens=tuple(od for _, od in documentos.values())))
            fones, emails = list(dict.fromkeys(fones)), list(dict.fromkeys(e.lower() for e in emails))
            if pendentes:
                notas.append(RessalvaLeitura(codigo='TELEFONE_INVALIDO_OU_SEM_DDD', registro_id=uid, origens=(o,),
                                             valores_originais=tuple(pendentes)))
            if invalidos:
                notas.append(RessalvaLeitura(codigo='EMAIL_NAO_SEGMENTADO', registro_id=uid, origens=(o,),
                                             valores_originais=tuple(invalidos)))
            if len(fones) > 5 or len(emails) > 3:
                notas.append(RessalvaLeitura(codigo='LCD_CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                                             registro_id=uid, origens=(o,),
                                             valores_originais=tuple(fones[5:]) + tuple(emails[3:])))
            pessoas.append(Pessoa(id=id_estavel('pes_real', uid, 'proprietarios_ativos'), unidade_id=uid,
                nome=' / '.join(nomes), relacao_unidade=CONTATO_UNIDADE, origem=o,
                evidencias_documentais=tuple(EvidenciaDocumento(documento=d, origem=od)
                                             for d, od in documentos.values()) if len(documentos) == 1 else (),
                contato=Contato(telefones=tuple(Telefone(ddd='' if len(d) < 10 else d[:2],
                                                         numero=d if len(d) < 10 else d[2:]) for d in fones[:5]),
                                emails=tuple(emails[:3]), origem=o)))
        if not unidades:
            falha('CADASTRO_VAZIO')
        return LoteCanonico(unidades=tuple(unidades.values()), boletos=(), pessoas=tuple(pessoas), ressalvas=tuple(notas))
