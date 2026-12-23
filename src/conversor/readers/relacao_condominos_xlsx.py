"""Relação de Condôminos Simplificada exportada em XLSX (layout de página, uma aba "Page 1").

Mesmo conteúdo e mesma política do leitor PDF (`relacao_condominos_pdf`): título, "Condomínio: <código> -
<nome>" e CNPJ do condomínio em todas as páginas; colunas Bloco / Unidade / Cliente / Nome / Agenda de contatos;
rodapé "Emitido em ... - Página n de N" e, na última página, "Quantidade de Condômino: N". A agenda de cada
registro começa uma linha acima da linha do registro e pode continuar no topo da página seguinte. As colunas
são derivadas do cabeçalho impresso; qualquer linha fora da gramática bloqueia.
"""
from hashlib import sha256
from io import BytesIO
import re

from openpyxl import load_workbook

from conversor.adapters.document_probe import LimitesSondagem
from conversor.domain.canonical import Origem
from .relacao_condominos_pdf import (BLOCO, CLIENTE, CNPJ, COLUNAS, CONDOMINIO, EMITIDO, GRUPOS, QUANTIDADE, TITULO,
                                     UNIDADE, LeitorRelacaoCondominos, falha, reconhecer as _reconhecer)
from .text_support import ErroLeitura

FORMATO = 'relacao_condominos_simplificada_xlsx_v1'


def eh_relacao_condominos_xlsx(conteudo):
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


class FonteRelacaoCondominosXLSX:
    def __init__(self, conteudo):
        limites = LimitesSondagem()
        if not conteudo.startswith(b'PK') or len(conteudo) > limites.bytes_arquivo:
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        self.digest = sha256(conteudo).hexdigest()
        try:
            wb = load_workbook(BytesIO(conteudo), read_only=True, data_only=True)
        except Exception:
            raise ErroLeitura('FORMATO_DESCONHECIDO') from None
        try:
            if len(wb.worksheets) != 1:
                falha('ABAS_INESPERADAS')
            ws = wb.worksheets[0]
            if (ws.max_row or 0) > limites.linhas_planilha or (ws.max_column or 0) > limites.colunas_planilha:
                raise ErroLeitura('LIMITE_ARQUIVO_EXCEDIDO')
            linhas = []
            for numero, row in enumerate(ws.iter_rows(values_only=True), 1):
                celulas = {coluna: ' '.join(str(v).split()) for coluna, v in enumerate(row, 1)
                           if v is not None and str(v).strip()}
                if celulas:
                    linhas.append((numero, celulas))
        finally:
            wb.close()
        if not linhas or TITULO not in linhas[0][1].values():
            raise ErroLeitura('FORMATO_DESCONHECIDO')
        self.identidade, self.registros = self._ler(linhas)

    def _ler(self, linhas):
        identidades, registros, paginas, total, continuidades = set(), [], 0, None, 0
        bandas = cabecalho_pendente = None
        emitidos, cond_pagina = [], None
        da_pagina, agenda = [], []
        for n, cel in linhas:
            valores = set(cel.values())
            if TITULO in valores:
                if len(cel) != 1 or (paginas and len(emitidos) != paginas):
                    falha('MOLDURA_INVALIDA', paginas + 1)
                paginas += 1
                registros.extend(da_pagina)
                da_pagina, cond_pagina, cabecalho_pendente = [], None, True
                continue
            if paginas == 0:
                falha('MOLDURA_INVALIDA')
            if cabecalho_pendente and cond_pagina is None:
                c = [m for v in valores if (m := CONDOMINIO.fullmatch(v))]
                j = [m for v in valores if (m := CNPJ.fullmatch(v))]
                if len(cel) != 2 or len(c) != 1 or len(j) != 1:
                    falha('MOLDURA_INVALIDA', paginas)
                cond_pagina = (c[0][1], ' '.join(c[0][2].split()), j[0][1])
                continue
            if cabecalho_pendente:
                ordem = tuple(v for _, v in sorted(cel.items()))
                if ordem != COLUNAS:
                    falha('COLUNAS_AUSENTES', paginas)
                atuais = tuple(sorted(cel))
                if bandas is not None and atuais != bandas:
                    falha('COLUNAS_DESLOCADAS', paginas)
                bandas, cabecalho_pendente = atuais, False
                continue
            if m := next((EMITIDO.fullmatch(v) for v in valores if EMITIDO.fullmatch(v)), None):
                if len(cel) != 1:
                    falha('MOLDURA_INVALIDA', paginas)
                emitidos.append((int(m[2]), int(m[3]), m[1]))
                identidades.add(cond_pagina)
                continue
            if m := next((QUANTIDADE.fullmatch(v) for v in valores if QUANTIDADE.fullmatch(v)), None):
                if len(cel) != 1 or total is not None:
                    falha('TOTAL_FORA_DE_POSICAO', paginas)
                total = (int(m[1]), paginas)
                continue
            if total is not None:
                falha('CONTEUDO_APOS_TOTAL', paginas)
            x_bloco, x_unidade, x_cliente, x_nome, x_agenda = bandas

            def coluna(x):
                if x < x_unidade:
                    return 'bloco'
                if x < x_cliente:
                    return 'unidade'
                if x < x_nome:
                    return 'cliente'
                if x < x_agenda:
                    return 'nome'
                return 'grupo' if x == x_agenda else 'contato'

            por = {}
            for x, v in cel.items():
                por.setdefault(coluna(x), []).append((x, v))
            if set(por) == {'bloco', 'unidade', 'cliente', 'nome'}:
                if any(len(v) != 1 for v in por.values()):
                    falha('REGISTRO_INCOMPLETO', paginas)
                b, u, c, nome = (por[k][0][1] for k in ('bloco', 'unidade', 'cliente', 'nome'))
                if not (BLOCO.fullmatch(b) and UNIDADE.fullmatch(u) and CLIENTE.fullmatch(c)):
                    falha('REGISTRO_INVALIDO', paginas)
                da_pagina.append(dict(bloco=b, unidade=u, cliente=c, nome=nome, pagina=paginas, y=n, contatos=[]))
                continue
            if set(por) <= {'grupo', 'contato'} and len(por.get('contato', ())) == 1 and len(por.get('grupo', ())) <= 1:
                rotulo = por['grupo'][0][1] if 'grupo' in por else None
                if rotulo is not None and rotulo not in GRUPOS:
                    falha('GRUPO_DE_CONTATO_INVALIDO', paginas)
                x, valor = por['contato'][0]
                agenda.append((paginas, n, rotulo, valor, x))
                continue
            falha('LINHA_NAO_RECONHECIDA', paginas)
        registros.extend(da_pagina)
        # Agenda: a primeira linha fica uma linha acima do registro; dono = último registro com linha <= n + 1.
        for pagina, n, rotulo, valor, x in agenda:
            da_mesma = [r for r in registros if r['pagina'] == pagina and r['y'] <= n + 1]
            if da_mesma:
                dono = max(da_mesma, key=lambda r: r['y'])
            else:
                anteriores = [r for r in registros if r['pagina'] < pagina]
                if not anteriores:
                    falha('AGENDA_SEM_REGISTRO', pagina)
                dono = anteriores[-1]
                continuidades += 1
            dono['contatos'].append((rotulo, valor, pagina, x, n))
        if not paginas or len(emitidos) != paginas or cabecalho_pendente:
            falha('MOLDURA_INVALIDA')
        if [(a, b) for a, b, _ in emitidos] != [(i, paginas) for i in range(1, paginas + 1)]:
            falha('PAGINACAO_INCOMPLETA')
        if total is None or total[1] != paginas:
            falha('TOTAL_AUSENTE')
        if total[0] != len(registros):
            falha('CONTAGEM_DIVERGENTE')
        if len(identidades) != 1:
            falha('IDENTIDADE_DIVERGENTE_ENTRE_PAGINAS')
        codigo, nome, cnpj = next(iter(identidades))
        return dict(formato=FORMATO, codigo=codigo, nome=nome, cnpj=cnpj, emitido_em_original=emitidos[0][2],
                    registros_resumo=total[0], paginas=paginas, continuidades=continuidades,
                    endereco=''), registros


def identificar(conteudo):
    identidade = FonteRelacaoCondominosXLSX(conteudo).identidade
    return identidade['codigo'], identidade['nome']


class LeitorRelacaoCondominosXLSX(LeitorRelacaoCondominos):
    formato_id = FORMATO
    Fonte = FonteRelacaoCondominosXLSX

    def _origem(self, fonte, contexto, pagina, y, x=0):
        return Origem(arquivo_id=contexto.arquivo_id, sha256=fonte.digest,
                      leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=pagina, linha=int(y),
                      identificador=f'Page1_linha{int(y)}_coluna{int(x)}')


def reconhecer(conteudo, perfis, *, escolha=None):
    """Perfis com `cadastro_relacao_condominos`: código e nome impressos identificam o condomínio; senão None."""
    if not eh_relacao_condominos_xlsx(conteudo):
        return None
    return _reconhecer(conteudo, perfis, escolha=escolha, identificar_fonte=identificar, formato=FORMATO)
