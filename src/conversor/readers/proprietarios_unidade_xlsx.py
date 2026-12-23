"""Planilha de proprietários por unidade montada pela administradora (XLSX, sem condomínio impresso).

Uma aba; cabeçalho exato na linha 1 e uma linha por unidade. Duas variantes: (Unidade, Nome / Razão social
proprietário, email principal, email secundário, CPF / CNPJ) — Imigrantes, unidade "11" — e (BLOCO, Unidade,
..., CPF / CNPJ, Celular, Outro tel / fixo) — Solar dos Duques: a coluna rotulada BLOCO com "1" e a unidade
"102" formam o código impresso no relatório, "Bloco 1-102" (o rótulo da coluna é a palavra impressa; nenhum
outro bloco é presumido). A planilha não imprime o condomínio: só é aceita para o
perfil já comprovado pelo arquivo financeiro do mesmo envio, que declara este formato. Não cria unidades,
pessoas canônicas nem boletos; a associação é feita na aplicação. Unidade repetida falha.
"""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import re

from openpyxl import load_workbook

from conversor.adapters.document_probe import SondadorLocal
from conversor.domain.canonical import Origem, RessalvaLeitura, Telefone
from .contact_segments import segmentar_emails, segmentar_telefones
from .contatos_unidade_xlsx import CadastroContatos, RegistroContato
from .passaredo_cadastro import normalizar_documento
from .text_support import ErroLeitura

FORMATO = 'proprietarios_unidade_xlsx_v1'
CABECALHO = ('Unidade', 'Nome / Razão social proprietário', 'email principal', 'email secundário', 'CPF / CNPJ')
CABECALHO_BLOCO = ('BLOCO',) + CABECALHO + ('Celular', 'Outro tel / fixo')
UNIDADE = re.compile(r'[0-9]{1,4}')
BLOCO = re.compile(r'[0-9]{1,3}')


def falha(codigo, linha=None):
    raise ErroLeitura('PROPRIETARIOS_' + codigo, linha=linha)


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
    sonda = SondadorLocal().sondar(conteudo, arquivo_id='verificacao_proprietarios')
    if sonda.tipo != 'xlsx' or sonda.bloqueios or not sonda.completo:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    try:
        livro = load_workbook(BytesIO(conteudo), data_only=False, keep_links=False)
    except Exception:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None
    if len(livro.worksheets) != 1:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    aba = livro.worksheets[0]
    primeira = next(aba.iter_rows(max_row=1, values_only=True), ())
    largura = next((len(c) for c in (CABECALHO_BLOCO, CABECALHO) if tuple(_texto(v) for v in primeira[:len(c)]) == c), None)
    if largura is None:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    linhas = [tuple(c.value for c in row[:largura]) for row in aba.iter_rows()]
    if len(linhas) < 2:
        raise ErroLeitura('FORMATO_DESCONHECIDO')
    if any(c.data_type == 'f' for row in aba.iter_rows() for c in row):
        falha('FORMULA_NAO_SUPORTADA')
    if any(_texto(c.value) for row in aba.iter_rows() for c in row[largura:]):
        falha('COLUNA_NAO_RECONHECIDA')
    return linhas


def identificar(conteudo):
    """Confere a estrutura; não há identidade de condomínio no documento."""
    _planilha(conteudo)
    return True


class LeitorProprietariosUnidade:
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        linhas = _planilha(conteudo)
        digest = sha256(conteudo).hexdigest()
        registros, notas = [], []
        com_bloco = len(linhas[0]) == len(CABECALHO_BLOCO)
        for n, valores in enumerate(linhas[1:], 2):
            textos = [_texto(v) for v in valores]
            if not any(textos):
                continue
            bloco, (unidade, nome, email1, email2, documento_texto), fones = (
                (textos[0], textos[1:6], textos[6:]) if com_bloco else ('', textos, []))
            if not UNIDADE.fullmatch(unidade) or (com_bloco and not BLOCO.fullmatch(bloco)):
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
            emails, invalidos = segmentar_emails([e for e in (email1, email2) if e])
            if invalidos:
                notas.append(RessalvaLeitura(codigo='CONTATOS_EMAIL_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                             valores_originais=tuple(invalidos)))
            telefones = []
            if any(fones):
                validos, rejeitados = segmentar_telefones([f for f in fones if f])
                telefones = [Telefone(ddd=d[:2], numero=d[2:]) for d in validos]
                if rejeitados:
                    notas.append(RessalvaLeitura(codigo='CONTATOS_TELEFONE_INVALIDO_NAO_ATRIBUIDO', origens=(origem,),
                                                 valores_originais=tuple(rejeitados)))
            original = {'bloco': bloco, 'unidade': unidade, 'nome': nome, 'email_principal': email1,
                        'email_secundario': email2, 'documento': documento_texto, 'telefones': fones}
            codigo = f'Bloco {bloco}-{unidade}' if com_bloco else unidade
            registros.append(RegistroContato(unidade=codigo, nome=nome, documento=documento,
                telefones=tuple(dict.fromkeys(telefones))[:5],
                emails=tuple(dict.fromkeys(e.lower() for e in emails))[:3], origem=origem, original=original))
            notas.append(RessalvaLeitura(codigo='CONTATOS_REGISTRO_ORIGINAL', gravidade='informativo', origens=(origem,),
                                         valores_originais=(json.dumps(original, ensure_ascii=False),)))
        if not registros:
            falha('VAZIO')
        if any(q > 1 for q in Counter(r.unidade for r in registros).values()):
            falha('UNIDADE_REPETIDA')
        return CadastroContatos(registros=tuple(registros), ressalvas=tuple(notas))
