"""Dados Gerais de Proprietários do Condomínio21 Corporate (Group Software) em PDF.

O documento lista pessoas, sem unidade: nome, telefones, CPF/CNPJ e e-mail. Não cria
unidades, pessoas canônicas nem boletos; a associação ao sacado é feita na aplicação,
somente por nome idêntico e único (decisão do responsável, 11/12/2026).
"""
from dataclasses import dataclass, field
from hashlib import sha256
import json
import re

from conversor.domain.canonical import Origem, RessalvaLeitura, Telefone
from .condominio21_pdf import CONDOMINIOS, RODAPE, _pontos
from .contact_segments import segmentar_emails, segmentar_telefones
from .passaredo_cadastro import normalizar_documento
from .text_support import ErroLeitura

FORMATO = 'condominio21_proprietarios_pdf_v1'
TITULO = 'DADOS GERAIS DE PROPRIETÁRIOS'
CABECALHO = ('Nome', 'Telefone', 'WhatsApp', 'Celular', 'CPF/CNPJ', 'E-Mail')
COLUNAS = (('nome', 40.0, 150.0), ('telefone', 150.0, 225.0), ('whatsapp', 225.0, 300.0),
           ('celular', 300.0, 380.0), ('documento', 380.0, 450.0), ('email', 450.0, 594.0))
# Linhas do mesmo registro ficam a ~9 pt; registros distintos, a partir de ~11 pt.
CONTINUACAO_MAX = 10.3


def falha(codigo, pagina=None, linha=None):
    raise ErroLeitura('C21_CADASTRO_' + codigo, pagina=pagina, linha=linha)


@dataclass(frozen=True)
class RegistroProprietario:
    nome: str
    documento: object  # Documento | None
    telefones: tuple
    emails: tuple
    origem: Origem
    original: dict


@dataclass(frozen=True)
class CadastroProprietarios:
    registros: tuple
    ressalvas: tuple
    total_informado: int
    # Compatibilidade com consumidores genéricos de lotes: não há unidades nem boletos.
    unidades: tuple = field(default=())
    pessoas: tuple = field(default=())
    boletos: tuple = field(default=())


def identificar(conteudo):
    for pi, total, partes in _pontos(conteudo):
        textos = {t for x, y, t in partes if y > 740}
        if TITULO not in textos or not any(t.startswith(RODAPE) for x, y, t in partes if y < 5):
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        administradora = [t for x, y, t in partes if y > 795]
        nome = [t for x, y, t in partes if 755 < y < 768]
        if len(administradora) != 1 or len(nome) != 1:
            falha('CABECALHO_INVALIDO', pi)
        return administradora[0], nome[0]
    raise ErroLeitura('FORMATO_DESCONHECIDO')


class LeitorCadastroCondominio21:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        esperado = CONDOMINIOS.get((contexto.administradora_id, contexto.condominio_id))
        if esperado is None:
            falha('CONTEXTO_DIVERGENTE')
        digest = sha256(conteudo).hexdigest()
        registros, notas, total_informado = [], [], None
        for pi, total, partes in _pontos(conteudo):
            if identificar_pagina(partes) != esperado:
                falha('IDENTIDADE_DIVERGENTE', pi)
            if [t for x, y, t in partes if y > 770 and t.startswith('Pág:')] != [f'Pág: {pi}/{total}']:
                falha('PAGINACAO_INCOMPLETA', pi)
            if not any(t.startswith(RODAPE) for x, y, t in partes if y < 5):
                falha('RODAPE_INVALIDO', pi)
            cabecalho = tuple(t for x, y, t in sorted(p for p in partes if 730 < p[1] < 740))
            if cabecalho != CABECALHO:
                falha('CABECALHO_INVALIDO', pi)
            corpo = sorted((p for p in partes if 5 < p[1] < 730), key=lambda p: (-p[1], p[0]))
            linhas = []
            for parte in corpo:
                if linhas and abs(linhas[-1][0] - parte[1]) < 1.0:
                    linhas[-1][1].append(parte)
                else:
                    linhas.append((parte[1], [parte]))
            atual, anterior_y = None, None
            for n, (y, itens) in enumerate(linhas, 1):
                textos = [t for x, _, t in itens]
                m = re.fullmatch(r'Total de Proprietários: ([0-9]+)', ' '.join(textos))
                if m:
                    if pi != total or total_informado is not None:
                        falha('TOTAL_FORA_DO_FECHAMENTO', pi, n)
                    total_informado = int(m[1])
                    anterior_y, atual = None, None
                    continue
                if total_informado is not None:
                    falha('CONTEUDO_APOS_TOTAL', pi, n)
                campos = {nome: [t for x, _, t in itens if a <= x < b] for nome, a, b in COLUNAS}
                if sum(map(len, campos.values())) != len(itens):
                    falha('COLUNA_NAO_RECONHECIDA', pi, n)
                so_texto_continuo = not any(campos[k] for k in ('telefone', 'whatsapp', 'celular', 'documento'))
                continua = (atual is not None and anterior_y is not None and anterior_y - y < CONTINUACAO_MAX
                            and so_texto_continuo)
                if not continua:
                    if not campos['nome']:
                        falha('REGISTRO_SEM_NOME', pi, n)
                    atual = {'pagina': pi, 'linha': n, **{k: [] for k, _, _ in COLUNAS}}
                    registros.append(atual)
                for k, valores in campos.items():
                    atual[k].extend(valores)
                anterior_y = y
        if total_informado is None:
            falha('TOTAL_AUSENTE')
        if total_informado != len(registros):
            falha('TOTAL_DIVERGENTE')
        saida = []
        for r in registros:
            origem = Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                            leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=r['pagina'], linha=r['linha'],
                            identificador=f"p{r['pagina']}_l{r['linha']}")
            nome = ' '.join(' '.join(r['nome']).split())
            documento_texto = ' '.join(r['documento'])
            documento = normalizar_documento(documento_texto) if documento_texto else None
            if documento_texto and documento is None:
                notas.append(RessalvaLeitura(codigo='C21_CADASTRO_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=(documento_texto,)))
            telefones, pendentes = [], []
            for campo in ('telefone', 'whatsapp', 'celular'):
                if r[campo]:
                    validos, rejeitados = segmentar_telefones([' '.join(r[campo])])
                    novos = [Telefone(ddd=d[:2], numero=d[2:]) for d in validos]
                    for texto in rejeitados:
                        # 8/9 dígitos sem DDD: DDD vazio, sem herdar código de outro contato.
                        if re.fullmatch(r'[0-9]{4,5}-?[0-9]{4}', texto):
                            novos.append(Telefone(ddd='', numero=texto.replace('-', '')))
                        else:
                            pendentes.append(texto)
                    for tel in novos:
                        if tel not in telefones:
                            telefones.append(tel)
            if pendentes:
                notas.append(RessalvaLeitura(codigo='C21_CADASTRO_TELEFONE_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=tuple(pendentes)))
            emails, invalidos = segmentar_emails(r['email']) if r['email'] else ([], [])
            if invalidos:
                notas.append(RessalvaLeitura(codigo='C21_CADASTRO_EMAIL_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=tuple(invalidos)))
            original = {k: ' '.join(r[k]) for k, _, _ in COLUNAS}
            saida.append(RegistroProprietario(nome=nome, documento=documento, telefones=tuple(telefones[:5]),
                                              emails=tuple(e.lower() for e in emails[:3]), origem=origem, original=original))
            notas.append(RessalvaLeitura(codigo='C21_CADASTRO_ORIGINAL', gravidade='informativo', origens=(origem,),
                                         valores_originais=(json.dumps(original, ensure_ascii=False),)))
        if not saida:
            falha('VAZIO')
        return CadastroProprietarios(registros=tuple(saida), ressalvas=tuple(notas), total_informado=total_informado)


def identificar_pagina(partes):
    administradora = [t for x, y, t in partes if y > 795]
    nome = [t for x, y, t in partes if 755 < y < 768]
    titulo = [t for x, y, t in partes if 770 < y < 790 and t == TITULO]
    if len(administradora) != 1 or len(nome) != 1 or len(titulo) != 1:
        return None
    return administradora[0], nome[0]
