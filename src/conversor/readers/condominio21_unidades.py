"""Unidades por Proprietários/Locatários do Condomínio21 Corporate (Group Software) em PDF.

Cadastro por unidade (UnidPL03): em cada página, administradora, título, condomínio, paginação, linha
"Bloco: NN" e rodapé do sistema. Cada unidade ("Tipo: Apto" e código "BB-AAAA") traz observações e os
blocos "Locatário:" e "Proprietário:" com nome, CPF/CNPJ, RG, endereço, bairro, cidade, UF, CEP, telefone,
WhatsApp, celular, e-mails e observações. Um registro pode continuar na página seguinte. A paginação
recomeça em cada bloco ("Pág: 1/22" a "Pág: 22/22" por bloco) e é conferida assim.

Só o Proprietário vira registro de contato da unidade (documento, telefones e e-mails); o Locatário e o
endereço de correspondência ficam na auditoria e não substituem identidade financeira nem endereço físico.
Não cria unidades, pessoas canônicas nem boletos: a associação é feita na aplicação, pela unidade impressa.

Variante da DOMO GESTÃO DE CONDOMÍNIOS (condomínio de lotes): sem linha "Bloco:", unidade só com o número do
lote ("214"), paginação única do documento, condomínio ~2 pt acima e registros até a margem inferior. A
variante é escolhida pelo perfil (administradora + condomínio), nunca por tentativa no conteúdo.
"""
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
import re

from conversor.domain.canonical import Origem, RessalvaLeitura, Telefone
from .condominio21_pdf import CONDOMINIOS, RODAPE, TEXTO_VETORIAL, exigir_vetorial_autorizado, pontos as _pontos
from .contact_segments import segmentar_emails, segmentar_telefones
from .contatos_unidade_xlsx import CadastroContatos, RegistroContato
from .passaredo_cadastro import normalizar_documento
from .text_support import ErroLeitura

FORMATO = 'condominio21_unidades_proprietarios_locatarios_pdf_v1'
TITULO = 'UNIDADES POR PROPRIETÁRIOS/LOCATÁRIOS'
UNIDADE = re.compile(r'([0-9]{2})-([0-9]{4})')
PAPEIS = {'Proprietário:': 'proprietario', 'Locatário:': 'locatario'}
CAMPOS = {'Endereço:': 'endereco', 'Cidade:': 'cidade', 'Telefone:': 'telefone', 'E-Mail:': 'email',
          'E-Mails adicionais:': 'emails_adicionais', 'CPF/CNPJ:': 'documento', 'Bairro:': 'bairro', 'UF:': 'uf',
          'WhatsApp:': 'whatsapp', 'RG:': 'rg', 'CEP:': 'cep', 'Cel:': 'celular'}
# Rótulos que podem ter continuação sem rótulo na linha seguinte.
CONTINUAVEIS = ('observacoes', 'emails_adicionais', 'endereco')
TOPO_Y, RODAPE_Y = 752.0, 22.0


@dataclass(frozen=True)
class LayoutUnidades:
    nome: str
    faixa_condominio: tuple  # faixa vertical do nome do condomínio
    topo_y: float            # registros abaixo disto
    rodape_y: float          # rodapé do sistema abaixo disto
    unidade: re.Pattern      # código impresso ao lado de "Tipo:"
    por_bloco: bool          # linha "Bloco: NN" no topo e paginação recomeçando em cada bloco
    x_tipo: float            # tipo da unidade à direita disto
    bloco: re.Pattern = re.compile(r'[0-9]{2}')  # texto da linha "Bloco:"


PADRAO = LayoutUnidades('padrao', (752.0, 768.0), TOPO_Y, RODAPE_Y, UNIDADE, True, 130.0)
DOMO = LayoutUnidades('domo_lotes', (766.0, 772.0), 762.0, 5.0, re.compile(r'[0-9]{1,4}'), False, 115.0)
# DOMO com "Bloco: NN" e unidade "02-202" (bloco de dois dígitos, apartamento de três).
DOMO_BLOCOS = LayoutUnidades('domo_blocos', (766.0, 772.0), 762.0, 5.0, re.compile(r'([0-9]{2})-([0-9]{3})'), True, 115.0)
# Mesma variante com apartamento de dois dígitos ("01-14") e o bloco de garagens "GA" ("GA-023", Tipo: Garagem),
# preservado como unidade própria (sem equivalência com apartamentos).
DOMO_BLOCOS2 = LayoutUnidades('domo_blocos2', (766.0, 772.0), 762.0, 5.0,
                              re.compile(r'([0-9]{2}(?=-[0-9]{2}$)|GA(?=-[0-9]{3}$))-([0-9]{2,3})'), True, 115.0,
                              re.compile(r'[0-9]{2}|GA'))
LAYOUTS = {('adm_domo', 'cond_domo_lotes_recanto_do_sabia'): DOMO,
           ('adm_domo', 'cond_domo_eco_residence_jardim_gibertoni'): DOMO,
           ('adm_domo', 'cond_domo_parque_monte_olimpo'): DOMO_BLOCOS,
           ('adm_domo', 'cond_domo_residencial_nova_estancia'): DOMO,
           ('adm_domo', 'cond_domo_residencial_vila_plenna'): DOMO_BLOCOS2}


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('C21_UNIDADES_' + codigo, pagina=pagina, linha=linha)


def identificar_pagina(partes, layout=None):
    """(administradora, condomínio) impressos; sem layout, a primeira paginação conhecida que confere."""
    for lay in (layout,) if layout else (PADRAO, DOMO, DOMO_BLOCOS, DOMO_BLOCOS2):
        administradora = [t for x, y, t in partes if y > 788]
        titulo = [t for x, y, t in partes if 770 < y < 788 and t == TITULO]
        nome = [t for x, y, t in partes if lay.faixa_condominio[0] < y < lay.faixa_condominio[1]]
        if len(administradora) != 1 or len(titulo) != 1 or len(nome) != 1:
            continue
        if not any(t.startswith(RODAPE) for x, y, t in partes if y < lay.rodape_y):
            continue
        return administradora[0], nome[0]
    return None


def identificar(conteudo):
    """(administradora impressa, condomínio impresso) da primeira página; não lê registros."""
    for pi, total, partes in _pontos(conteudo, vetorial=True):
        identidade = identificar_pagina(partes)
        if identidade is None:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        return exigir_vetorial_autorizado(conteudo, identidade)
    raise ErroLeitura('FORMATO_DESCONHECIDO')


def _linhas(partes, layout=PADRAO):
    corpo = sorted((p for p in partes if layout.rodape_y < p[1] < layout.topo_y), key=lambda p: (-p[1], p[0]))
    linhas = []
    for parte in corpo:
        if linhas and abs(linhas[-1][0] - parte[1]) < 1.5:
            linhas[-1][1].append(parte)
        else:
            linhas.append((parte[1], [parte]))
    return [sorted(itens) for _, itens in linhas]


def _telefones(textos):
    telefones, pendentes = [], []
    for texto in textos:
        validos, rejeitados = segmentar_telefones([texto])
        novos = [Telefone(ddd=d[:2], numero=d[2:]) for d in validos]
        for r in rejeitados:
            # 8/9 dígitos sem DDD: DDD vazio, sem herdar código de outro contato.
            if re.fullmatch(r'[0-9]{4,5}-?[0-9]{4}', r):
                novos.append(Telefone(ddd='', numero=r.replace('-', '')))
            else:
                pendentes.append(r)
        telefones += [t for t in novos if t not in telefones]
    return telefones, pendentes


class LeitorUnidadesProprietariosC21:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        esperado = CONDOMINIOS.get((contexto.administradora_id, contexto.condominio_id))
        if esperado is None:
            falha('CONTEXTO_DIVERGENTE')
        layout = LAYOUTS.get((contexto.administradora_id, contexto.condominio_id), PADRAO)
        digest = sha256(conteudo).hexdigest()
        unidades, bloco, unidade, pessoa, ultimo = [], None, None, None, None
        paginacao = None  # (número, total) da página anterior, dentro do bloco
        vetorial = (contexto.administradora_id, contexto.condominio_id) in TEXTO_VETORIAL
        for pi, total, partes in _pontos(conteudo, vetorial=vetorial):
            if identificar_pagina(partes, layout) != esperado:
                falha('IDENTIDADE_DIVERGENTE', pi)
            pags = [m for x, y, t in partes if y > 768 for m in [re.fullmatch(r'Pág: ([0-9]+)/([0-9]+)', t)] if m]
            if len(pags) != 1:
                falha('PAGINACAO_INCOMPLETA', pi)
            numero, total_bloco = int(pags[0][1]), int(pags[0][2])
            linhas = _linhas(partes, layout)
            if not layout.por_bloco:
                # Paginação única: páginas em sequência, do 1 ao total impresso.
                if numero != pi or total_bloco != total:
                    falha('PAGINACAO_INCOMPLETA', pi)
                paginacao, linhas = (numero, total_bloco), [None] + linhas
            elif not linhas or [t for x, y, t in linhas[0]][:1] != ['Bloco:'] or len(linhas[0]) != 2:
                falha('BLOCO_AUSENTE', pi)
            if layout.por_bloco:
                bloco_pagina = linhas[0][1][2]
                if not layout.bloco.fullmatch(bloco_pagina):
                    falha('BLOCO_INVALIDO', pi)
                if bloco is not None and bloco_pagina != bloco and pessoa is not None:
                    falha('REGISTRO_ENTRE_BLOCOS', pi)
                novo_bloco = bloco_pagina != bloco
                if (novo_bloco and (numero != 1 or (paginacao and paginacao[0] != paginacao[1]))) or (
                        not novo_bloco and paginacao != (numero - 1, total_bloco)) or numero > total_bloco:
                    falha('PAGINACAO_INCOMPLETA', pi)
                paginacao = (numero, total_bloco)
                bloco = bloco_pagina
            for n, itens in enumerate(linhas[1:], 2):
                textos = [t for x, y, t in itens]
                if 'Tipo:' in textos:
                    codigos = [t for x, y, t in itens if x < 115 and layout.unidade.fullmatch(t)]
                    tipo = [t for x, y, t in itens if x > layout.x_tipo and t != 'Tipo:']
                    if len(codigos) != 1 or len(tipo) != 1 or len(itens) != 3:
                        falha('UNIDADE_INVALIDA', pi, n)
                    if pessoa is not None:
                        falha('REGISTRO_SEM_OBSERVACOES', pi, n)
                    if layout.por_bloco and layout.unidade.fullmatch(codigos[0])[1] != bloco:
                        falha('UNIDADE_FORA_DO_BLOCO', pi, n)
                    unidade = {'codigo': codigos[0], 'tipo': tipo[0], 'pagina': pi, 'linha': n, 'observacoes': [],
                               'pessoas': []}
                    unidades.append(unidade)
                    ultimo = None
                    continue
                if unidade is None:
                    falha('CONTEUDO_ANTES_DA_UNIDADE', pi, n)
                if textos[0] == 'Observações:':
                    alvo = pessoa if pessoa is not None else unidade
                    alvo['observacoes'] += textos[1:]
                    ultimo = (alvo, 'observacoes')
                    if pessoa is not None:
                        pessoa['aberta'] = False
                        pessoa = None
                    continue
                if textos[0] in PAPEIS:
                    if pessoa is not None:
                        falha('REGISTRO_SEM_OBSERVACOES', pi, n)
                    rotulos = [i for i, t in enumerate(textos) if t in CAMPOS]
                    nome = textos[1:rotulos[0] if rotulos else None]
                    if not nome:
                        falha('REGISTRO_SEM_NOME', pi, n)
                    pessoa = {'papel': PAPEIS[textos[0]], 'nome': ' '.join(nome), 'pagina': pi, 'linha': n,
                              'observacoes': [], 'aberta': True, **{c: [] for c in CAMPOS.values()}}
                    unidade['pessoas'].append(pessoa)
                    itens, textos = itens[1 + len(nome):], textos[1 + len(nome):]
                    if not textos:
                        ultimo = None
                        continue
                if textos[0] not in CAMPOS:
                    # Continuação sem rótulo: só de campo que admite quebra.
                    if ultimo is None or ultimo[1] not in CONTINUAVEIS or any(t in CAMPOS for t in textos):
                        falha('LINHA_NAO_RECONHECIDA', pi, n)
                    ultimo[0][ultimo[1]] += textos
                    continue
                if pessoa is None:
                    falha('CAMPO_FORA_DO_REGISTRO', pi, n)
                campo = None
                for t in textos:
                    if t in CAMPOS:
                        campo = CAMPOS[t]
                    else:
                        pessoa[campo].append(t)
                ultimo = (pessoa, campo)
        if pessoa is not None:
            falha('REGISTRO_SEM_OBSERVACOES')
        if paginacao and paginacao[0] != paginacao[1]:
            falha('PAGINACAO_INCOMPLETA')
        if not unidades:
            falha('VAZIO')
        codigos = Counter(u['codigo'] for u in unidades)
        if any(n > 1 for n in codigos.values()):
            falha('UNIDADE_REPETIDA')
        registros, notas = [], []
        for u in unidades:
            papeis = Counter(p['papel'] for p in u['pessoas'])
            if papeis['proprietario'] != 1 or papeis['locatario'] > 1 or set(papeis) - {'proprietario', 'locatario'}:
                falha('PAPEIS_INVALIDOS', u['pagina'], u['linha'])
            for p in u['pessoas']:
                origem = Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                                leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=p['pagina'],
                                linha=p['linha'], identificador=f"p{p['pagina']}_l{p['linha']}_{p['papel']}")
                original = {'unidade': u['codigo'], 'tipo': u['tipo'], 'papel': p['papel'], 'nome': p['nome'],
                            **{c: ' '.join(p[c]) for c in CAMPOS.values()}, 'observacoes': ' '.join(p['observacoes'])}
                notas.append(RessalvaLeitura(codigo='C21_UNIDADES_REGISTRO_ORIGINAL', gravidade='informativo',
                    origens=(origem,), valores_originais=(json.dumps(original, ensure_ascii=False),)))
                if p['papel'] != 'proprietario':
                    continue
                documento_texto = ' '.join(p['documento'])
                documento = normalizar_documento(documento_texto) if documento_texto else None
                if documento_texto and documento is None:
                    notas.append(RessalvaLeitura(codigo='CONTATOS_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                                 valores_originais=(documento_texto,)))
                telefones, pendentes = _telefones(p['telefone'] + p['whatsapp'] + p['celular'])
                if pendentes:
                    notas.append(RessalvaLeitura(codigo='CONTATOS_TELEFONE_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                                 valores_originais=tuple(pendentes)))
                textos_email = p['email'] + p['emails_adicionais']
                emails, invalidos = segmentar_emails(textos_email) if textos_email else ([], [])
                if invalidos:
                    notas.append(RessalvaLeitura(codigo='CONTATOS_EMAIL_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                                 valores_originais=tuple(invalidos)))
                registros.append(RegistroContato(unidade=u['codigo'], nome=p['nome'], documento=documento,
                    telefones=tuple(telefones)[:5], emails=tuple(dict.fromkeys(e.lower() for e in emails))[:3],
                    origem=origem, original=original))
        notas.append(RessalvaLeitura(codigo='C21_UNIDADES_LOCATARIOS_SO_NA_AUDITORIA', gravidade='informativo',
            origens=(registros[0].origem,), valores_originais=(
                str(sum(p['papel'] == 'locatario' for u in unidades for p in u['pessoas'])),)))
        return CadastroContatos(registros=tuple(registros), ressalvas=tuple(notas), condominio_impresso=True)
