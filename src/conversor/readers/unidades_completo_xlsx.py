"""Relatório de Unidades - Completo exportado em XLSX (layout de página), como cadastro LELLO.

Só o titular ("cliente" do cabeçalho da unidade) é lido: documento em "Dados pessoais" e contatos em
"Telefone/e-mail do cliente". Unidade, locatário, pagador e correspondência não substituem o titular e
não são transferidos. Não escolhe titular de dívida: a associação continua nominal (política LELLO/Vero).
"""
from hashlib import sha256
from io import BytesIO
import json
import re
import unicodedata

from openpyxl import load_workbook

from conversor.domain.canonical import (Contato, EvidenciaDocumento, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura, Unidade)
from conversor.domain.identity import chave_unidade
from .bbz_cadastro import SECOES, email_valido
from .passaredo_cadastro import extrair_telefones, normalizar_documento
from .text_support import ErroLeitura, id_estavel

FORMATO = 'unidades_completo_xlsx_v1'
TITULO = 'Relatório de Unidades - Completo'

# (administradora_id, condominio_id) -> condomínio impresso, gramática do código da unidade e
# correspondência explícita "Bloco" do cadastro -> bloco do relatório financeiro (comprovada por condomínio).
CONDOMINIOS = {
    ('lello_2', 'cond_lello_the_winner'): dict(condominio='1117 - CONDOMINIO EDIFICIO THE WINNER',
                                               unidade=r'[0-9]{6}', blocos={'0': ''}),
}
TIPOS = {'Física': 'cpf', 'Jurídica': 'cnpj'}
CONTATO = re.compile(r'(Celular|Telefone residencial|Telefone comercial|Telefone|E-mail)\s+-\s*(.*)', re.S)


def falha(codigo, linha=None):
    raise ErroLeitura('UNIDADES_XLSX_' + codigo, linha=linha)


def _normal(texto):
    return unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode().lower().strip()


def identificar(conteudo):
    if not conteudo.startswith(b'PK'):
        return False
    try:
        wb = load_workbook(BytesIO(conteudo), read_only=True, data_only=True)
    except Exception:
        return False
    try:
        for row in wb.worksheets[0].iter_rows(max_row=12, values_only=True):
            if TITULO in [str(v).strip() for v in row if v is not None]:
                return True
        return False
    finally:
        wb.close()


class LeitorUnidadesCompletoXLSX:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        config = CONDOMINIOS.get((contexto.administradora_id, contexto.condominio_id))
        if config is None:
            falha('CONTEXTO_DIVERGENTE')
        try:
            wb = load_workbook(BytesIO(conteudo), data_only=True)
        except Exception:
            falha('ARQUIVO_INVALIDO')
        try:
            if len(wb.worksheets) != 1:
                falha('ABAS_INESPERADAS')
            linhas = [(r[0].row, {c.column: str(c.value).strip() for c in r
                                  if c.value is not None and str(c.value).strip()})
                      for r in wb.worksheets[0].iter_rows()]
        finally:
            wb.close()
        linhas = [(n, cells) for n, cells in linhas if cells]
        digest = sha256(conteudo).hexdigest()

        def origem(n):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', linha=n,
                          identificador=f'Page1_linha{n}')

        paginas = sum(1 for _, cells in linhas if TITULO in cells.values())
        condominios = [v for _, cells in linhas for v in cells.values() if v.startswith('Condomínio:')]
        if not paginas or len(condominios) != paginas:
            falha('PAGINACAO_INCOMPLETA')
        if any(re.sub(r'\s+', ' ', v[len('Condomínio:'):]).strip() != config['condominio'] for v in condominios):
            falha('IDENTIDADE_DIVERGENTE')

        unidades, fichas, ordem, notas = {}, {}, [], []
        atual, secao, resumo, apos_cabecalho_pagina = None, None, [], False
        for n, cells in linhas:
            # Cabeçalho/rodapé de página (título, condomínio + CNPJ do condomínio, endereço do condomínio, emissão)
            # interrompem uma ficha que continua na página seguinte: nunca pertencem ao titular.
            if (TITULO in cells.values() or any(v.startswith('Condomínio:') for v in cells.values())
                    or (set(cells) == {3} and cells[3].startswith('Endereço:'))
                    or (set(cells) == {57} and re.search(r'\d{2}/\d{2}/\d{4}', cells[57]))):
                apos_cabecalho_pagina = True
                continue
            nova_pagina, apos_cabecalho_pagina = apos_cabecalho_pagina, False
            bloco = re.fullmatch(r'Bloco:\s*(\S+)', cells.get(3, ''))
            if cells.get(3, '').startswith('Bloco:'):
                unidade = re.fullmatch(rf"({config['unidade']}) - (.+)", cells.get(24, ''))
                cliente = re.fullmatch(r'Código do cliente:\s*(\S+)', cells.get(130, ''))
                if not (bloco and cells.get(21) == 'Unidade:' and unidade and cliente) or len(cells) != 4:
                    falha('CABECALHO_UNIDADE_INVALIDO', n)
                chave = (bloco[1], unidade[1], unidade[2], cliente[1])
                if atual is not None and chave == atual and nova_pagina:
                    continue  # continuação da mesma unidade em nova página: a seção em andamento segue
                if any(k[1] == unidade[1] for k in fichas):
                    falha('UNIDADE_DUPLICADA', n)
                if bloco[1] not in config['blocos']:
                    falha('BLOCO_SEM_CORRESPONDENCIA_DOCUMENTAL', n)
                atual, secao = chave, None
                fichas[chave] = {'linha': n, 'tipo': None, 'docs': [], 'telefones': [], 'emails': [], 'linhas': [n]}
                ordem.append(chave)
                continue
            if 'Total de Unidade' in cells.values():
                resumo.append((n, cells))
                continue
            for v in cells.values():
                if _normal(v) in SECOES:
                    secao = SECOES[_normal(v)]
            if atual is None or secao != 'titular':
                continue
            ficha = fichas[atual]
            ficha['linhas'].append(n)
            for coluna, v in sorted(cells.items()):
                if _normal(v) in SECOES:
                    continue
                if v.startswith('Tipo de pessoa:'):
                    tipo = v.split(':', 1)[1].strip()
                    if tipo not in TIPOS or ficha['tipo'] not in (None, tipo):
                        falha('TIPO_PESSOA_INVALIDO', n)
                    ficha['tipo'] = tipo
                elif re.match(r'(CPF|CNPJ):', v):
                    tipo_doc, valor = v.split(':', 1)
                    if valor.strip():
                        ficha['docs'].append((tipo_doc.lower(), valor.strip(), n))
                elif m := CONTATO.fullmatch(v):
                    if m[1] == 'E-mail':
                        for token in re.split(r'[;,\s]+', m[2].strip()):
                            if token and email_valido(token) and token.lower() not in ficha['emails']:
                                ficha['emails'].append(token.lower())
                    else:
                        for telefone in extrair_telefones(m[2]):
                            if telefone not in ficha['telefones']:
                                ficha['telefones'].append(telefone)

        if not ordem:
            falha('SEM_UNIDADES')
        totais = [cells for _, cells in resumo]
        if len(totais) != 1:
            falha('RESUMO_AUSENTE_OU_AMBIGUO')
        numeros = [v for k, v in sorted(totais[0].items()) if re.fullmatch(r'\d+', v)]
        if not numeros or int(numeros[0]) != len(ordem):
            falha('CONTAGEM_UNIDADES_DIVERGENTE', resumo[0][0])

        pessoas = []
        for chave in ordem:
            bloco_cadastro, codigo, nome, cliente = chave
            ficha = fichas[chave]
            bloco = config['blocos'][bloco_cadastro]
            uid = id_estavel('uni_real', contexto.condominio_id, chave_unidade(bloco, codigo))
            unidades[uid] = Unidade(id=uid, condominio_id=contexto.condominio_id,
                                    administradora_id=contexto.administradora_id, bloco_original=bloco,
                                    unidade_original=codigo, chave_normalizada=chave_unidade(bloco, codigo),
                                    normalizador_versao='lello_identidade_textual@1', origem=origem(ficha['linha']))
            if ficha['tipo'] is None:
                falha('TIPO_PESSOA_AUSENTE', ficha['linha'])
            validos, invalidos = [], []
            for tipo_doc, valor, n in ficha['docs']:
                doc = normalizar_documento(valor)
                if doc is not None and doc.tipo == tipo_doc == TIPOS[ficha['tipo']]:
                    validos.append((doc, origem(n)))
                else:
                    invalidos.append(valor)
            pid = id_estavel('participante_unidades_xlsx', uid, cliente)
            pessoas.append(Pessoa(
                id=pid, unidade_id=uid, nome=nome,
                documento=validos[0][0] if validos else None, documento_origem=validos[0][1] if validos else None,
                evidencias_documentais=tuple(EvidenciaDocumento(documento=d, origem=o, titular_id=pid) for d, o in validos),
                relacao_unidade='condomino_cadastrado', origem=origem(ficha['linha']),
                contato=Contato(telefones=tuple(ficha['telefones'][:5]), emails=tuple(ficha['emails'][:3]))))
            notas.append(RessalvaLeitura(
                codigo='VERO_PARTICIPANTE_ORIGINAL', gravidade='informativo', registro_id=pid,
                origens=tuple(origem(n) for n in ficha['linhas']),
                valores_originais=(json.dumps({'tipo': ficha['tipo'], 'bloco_cadastro': bloco_cadastro,
                                               'codigo_cliente': cliente, 'linhas': ficha['linhas'],
                                               'contatos_excedentes': max(0, len(ficha['telefones']) - 5)
                                               + max(0, len(ficha['emails']) - 3),
                                               'terceiros_nao_transferidos': True}, ensure_ascii=False),)))
            if invalidos:
                notas.append(RessalvaLeitura(codigo='VERO_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', registro_id=pid,
                                             origens=(origem(ficha['linha']),), valores_originais=tuple(invalidos)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas), boletos=(),
                            ressalvas=tuple(notas))
