"""Planilha "Relatório de contatos" por bloco/apartamento (XLSX montado pela administradora).

Uma aba; título "Relatório de contatos" em A1, cabeçalho exato na linha 3 e uma linha por pessoa:
bloco/apto, nome, CPF, telefone e e-mail. A planilha não imprime o condomínio: ela só é aceita
para o perfil já comprovado pelo arquivo financeiro do mesmo envio, que declara este formato.
Não cria unidades, pessoas canônicas nem boletos; a associação é feita na aplicação.
"""
from dataclasses import dataclass, field
from hashlib import sha256
from io import BytesIO
import json
import re

from openpyxl import load_workbook

from conversor.adapters.document_probe import SondadorLocal
from conversor.domain.canonical import Origem, RessalvaLeitura, Telefone
from .contact_segments import segmentar_emails, segmentar_telefones
from .passaredo_cadastro import normalizar_documento
from .text_support import ErroLeitura

FORMATO = 'contatos_unidade_xlsx_v1'
TITULO = 'Relatório de contatos'
CABECALHO = ('bloco/apto.', 'Proprietário/Inquilino', 'CPF', 'TELEFONE', 'E-MAIL')
UNIDADE = re.compile(r'[0-9]{2}-[0-9]{3}')


def falha(codigo, linha=None):
    raise ErroLeitura('CONTATOS_' + codigo, linha=linha)


@dataclass(frozen=True)
class RegistroContato:
    unidade: str
    nome: str
    documento: object  # Documento | None
    telefones: tuple
    emails: tuple
    origem: Origem
    original: dict


@dataclass(frozen=True)
class CadastroContatos:
    registros: tuple
    ressalvas: tuple
    # Compatibilidade com consumidores genéricos de lotes: não há unidades nem boletos.
    unidades: tuple = field(default=())
    pessoas: tuple = field(default=())
    boletos: tuple = field(default=())
    # True quando o próprio documento imprime o condomínio (cadastro Condomínio21 por unidade).
    condominio_impresso: bool = False


def _texto(valor):
    if valor is None:
        return ''
    if isinstance(valor, bool):
        falha('CELULA_NAO_SUPORTADA')
    if isinstance(valor, float):
        if not valor.is_integer():
            falha('CELULA_NAO_SUPORTADA')
        valor = int(valor)
    return ' '.join(str(valor).split())


def _planilha(conteudo):
    sonda = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_contatos')
    if sonda.tipo != 'xlsx' or sonda.bloqueios or not sonda.completo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        livro = load_workbook(BytesIO(conteudo), data_only=False, keep_links=False)
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    if len(livro.worksheets) != 1:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    aba = livro.worksheets[0]
    linhas = [tuple(c.value for c in row[:5]) for row in aba.iter_rows()]
    if len(linhas) < 4 or _texto(linhas[0][0]) != TITULO or tuple(_texto(v) for v in linhas[2]) != CABECALHO:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    if any(c.data_type == 'f' for row in aba.iter_rows() for c in row):
        falha('FORMULA_NAO_SUPORTADA')
    # Células só com espaços fora da tabela são vazias; qualquer outro conteúdo falha.
    if any(_texto(c.value) for row in aba.iter_rows() for c in row[5:]):
        falha('COLUNA_NAO_RECONHECIDA')
    return linhas


def identificar(conteudo):
    """Confere a estrutura; não há identidade de condomínio no documento."""
    _planilha(conteudo)
    return True


class LeitorContatosUnidade:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        linhas = _planilha(conteudo)
        digest = sha256(conteudo).hexdigest()
        registros, notas = [], []
        if any(_texto(v) for v in linhas[1]):
            falha('CONTEUDO_FORA_DA_TABELA', 2)
        for n, valores in enumerate(linhas[3:], 4):
            unidade, nome, documento_texto, telefone, email = (_texto(v) for v in valores)
            if not any((unidade, nome, documento_texto, telefone, email)):
                continue
            if not UNIDADE.fullmatch(unidade):
                falha('UNIDADE_NAO_RECONHECIDA', n)
            if not nome:
                falha('REGISTRO_SEM_NOME', n)
            origem = Origem(arquivo_id=contexto.arquivo_id, sha256=digest,
                            leitor_versao=contexto.leitor_versao or FORMATO + '@1', linha=n,
                            identificador=f'xlsx_aba1_r{n}_A_E')
            documento = normalizar_documento(documento_texto) if documento_texto else None
            if documento_texto and documento is None:
                notas.append(RessalvaLeitura(codigo='CONTATOS_DOCUMENTO_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=(documento_texto,)))
            telefones, pendentes = [], []
            if telefone:
                validos, rejeitados = segmentar_telefones([telefone])
                telefones = [Telefone(ddd=d[:2], numero=d[2:]) for d in validos]
                for texto in rejeitados:
                    # 8/9 dígitos sem DDD: DDD vazio, sem herdar código de outro contato.
                    if re.fullmatch(r'[0-9]{4,5}-?[0-9]{4}', texto):
                        telefones.append(Telefone(ddd='', numero=texto.replace('-', '')))
                    else:
                        pendentes.append(texto)
            if pendentes:
                notas.append(RessalvaLeitura(codigo='CONTATOS_TELEFONE_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=tuple(pendentes)))
            emails, invalidos = segmentar_emails([email]) if email else ([], [])
            if invalidos:
                notas.append(RessalvaLeitura(codigo='CONTATOS_EMAIL_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=tuple(invalidos)))
            original = {'unidade': unidade, 'nome': nome, 'documento': documento_texto, 'telefone': telefone,
                        'email': email}
            registros.append(RegistroContato(unidade=unidade, nome=nome, documento=documento,
                telefones=tuple(dict.fromkeys(telefones))[:5], emails=tuple(dict.fromkeys(e.lower() for e in emails))[:3],
                origem=origem, original=original))
            notas.append(RessalvaLeitura(codigo='CONTATOS_REGISTRO_ORIGINAL', gravidade='informativo', origens=(origem,),
                                         valores_originais=(json.dumps(original, ensure_ascii=False),)))
        if not registros:
            falha('VAZIO')
        return CadastroContatos(registros=tuple(registros), ressalvas=tuple(notas))
