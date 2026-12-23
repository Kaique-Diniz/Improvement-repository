"""Union Data (Cndr033): "Relatório de Condôminos Simples" — cadastro por unidade.

Moldura de cada página: administradora e "Página: nnnn" (sequencial, sem total), título,
"Condomínio: 0172 - NOME" e o rodapé "Sistemas Union Data ... Cndr033". Rótulos e valores
usam fontes distintas (rótulo / valor), e a posição x separa as colunas.

Registro (um condômino por unidade): "Cód." + "01 / 0104" (bloco / unidade; o texto da unidade
pode continuar na linha seguinte, ex. "209/10") + "NOME CPF: ... RG: ..." (o documento e o RG
podem continuar nas linhas seguintes); "Telefone" com números separados por espaços duplos,
"Cel.:" (com observação opcional após " - "), "e-mail:" com endereços separados por ";" (podem
continuar na linha seguinte) e "Endereço:" + "Cidade/Cep/Bairro:" (correspondência: não é usada).
O rótulo "End. Extra do Prop.:" aparece sem valor e é ignorado.

Bloco e unidade originais continuam textuais ("01", "0104", "GER.", "VG0186"); o vínculo com o
financeiro ("Bloco: 1", "Condômino: 0104") usa a chave normalizada da identidade (zeros à
esquerda de códigos numéricos). RG e endereços não entram na auditoria.
"""
from hashlib import sha256
import json
import re

from conversor.domain.canonical import (Contato, Documento, EvidenciaDocumento, LoteCanonico, Origem, Pessoa,
                                        RessalvaLeitura, Telefone, Unidade, documento_validado)
from conversor.domain.identity import chave_unidade
from .bbz_cadastro import email_valido
from .text_support import ErroLeitura, id_estavel
from .uniondata_pdf import (FORMATO_CADASTRO as FORMATO, RELATORIO_CADASTRO, RODAPE, TITULO_CADASTRO, linhas,
                            nome_condominio, paginas)

CONDOMINIO = re.compile(r'([0-9]+) - (\S.*)')
FONTE_ROTULO, FONTE_VALOR = 'F2', 'F3'
X_UNIDADE, X_NOME, X_VALOR, X_CIDADE = 60, 80, 60, 300
DOCUMENTO = re.compile(r'(?P<nome>.*?)\s*CPF:\s*(?P<doc>[0-9./\- ]*?)\s*(?:RG:\s*(?P<rg>.*))?')
IGNORADO = 'End. Extra do Prop.:'


def falha(codigo, pagina=None):
    raise ErroLeitura('UNION_CADASTRO_' + codigo, pagina=pagina)


def _moldura(partes, pi):
    textos = [p[0] for p in partes]
    if TITULO_CADASTRO not in textos or RODAPE not in textos or RELATORIO_CADASTRO not in textos:
        falha('MOLDURA_INCOMPLETA', pi)
    if f'Página: {pi:04d}' not in textos:
        falha('PAGINACAO_INCOMPLETA', pi)
    linhas_ = linhas(partes)
    cond = [l for l in linhas_ if l[0][0] == 'Condomínio:']
    if len(cond) != 1 or len(cond[0]) != 2 or (m := CONDOMINIO.fullmatch(cond[0][1][0])) is None:
        falha('CONDOMINIO_AUSENTE', pi)
    topo = cond[0][0][2]
    rodape = max(p[2] for p in partes if p[0] in (RODAPE, RELATORIO_CADASTRO)) + 1.5
    administradora = [p[0] for p in partes if p[2] > topo + 1.5 and p[0] != TITULO_CADASTRO and not p[0].startswith('Página:')]
    return (m[1], ' '.join(m[2].split())), topo, rodape, ' '.join(administradora)


def identificar(conteudo):
    """(código, nome) impressos na primeira página do cadastro."""
    primeira = paginas(conteudo, ate=1)[0]
    try:
        return _moldura(primeira, 1)[0]
    except ErroLeitura:
        raise ErroLeitura('FORMATO_DESCONHECIDO') from None


class FonteCadastroUnion:
    def __init__(self, conteudo):
        self.digest = sha256(conteudo).hexdigest()
        todas = paginas(conteudo)
        self.paginas = len(todas)
        self.identidade, self.administradora, self.registros = None, None, []
        atual, zona = None, None
        for pi, partes in enumerate(todas, 1):
            identidade, topo, rodape, administradora = _moldura(partes, pi)
            if self.identidade not in (None, identidade) or self.administradora not in (None, administradora):
                falha('CONDOMINIO_DIVERGENTE', pi)
            self.identidade, self.administradora = identidade, administradora
            for linha in linhas([p for p in partes if rodape < p[2] < topo - 1.5]):
                rotulos = [p for p in linha if p[3] == FONTE_ROTULO and p[0] != IGNORADO]
                valores = [p for p in linha if p[3] == FONTE_VALOR]
                if any(p[3] not in (FONTE_ROTULO, FONTE_VALOR) for p in linha):
                    falha('FONTE_INESPERADA', pi)
                y = linha[0][2]
                nomes_rotulos = [p[0] for p in rotulos]
                if not rotulos and not valores:
                    continue  # só "End. Extra do Prop.:", sempre sem valor
                if nomes_rotulos == ['Cód.']:
                    if atual is not None and zona != 'endereco':
                        falha('REGISTRO_INCOMPLETO', pi)
                    unidade = [p for p in valores if p[1] < X_UNIDADE]
                    texto = [p for p in valores if p[1] >= X_NOME]
                    if len(unidade) != 1 or not texto or len(unidade) + len(texto) != len(valores):
                        falha('REGISTRO_INVALIDO', pi)
                    atual = {'unidade': unidade[0][0], 'texto': ' '.join(p[0] for p in texto), 'telefones': [], 'emails': '',
                             'pagina': pi, 'y': y}
                    self.registros.append(atual)
                    zona = 'nome'
                    continue
                if atual is None:
                    falha('LINHA_ANTES_DO_PRIMEIRO_REGISTRO', pi)
                if nomes_rotulos == ['Telefone']:
                    if zona != 'nome' or any(p[1] < X_VALOR for p in valores):
                        falha('TELEFONE_FORA_DE_SEQUENCIA', pi)
                    atual['telefones'].append(' '.join(p[0] for p in valores))
                    zona = 'telefone'
                    continue
                if nomes_rotulos and nomes_rotulos[0].startswith('Endereço:'):
                    if zona not in ('telefone', 'email') or any(n not in ('Endereço:', 'Cidade/Cep/Bairro:',
                                                                         'Endereço: Cidade/Cep/Bairro:') for n in nomes_rotulos):
                        falha('ENDERECO_FORA_DE_SEQUENCIA', pi)
                    zona = 'endereco'  # correspondência: não usada nem auditada
                    continue
                if rotulos:
                    falha('ROTULO_DESCONHECIDO', pi)
                t = ' '.join(p[0] for p in valores)
                if zona == 'nome':
                    unidade = [p for p in valores if p[1] < X_UNIDADE]
                    if unidade:
                        atual['unidade'] += ' ' + ' '.join(p[0] for p in unidade)  # unidade quebrada ("04 / " + "209/10")
                    resto = [p for p in valores if p[1] >= X_NOME]
                    if len(unidade) + len(resto) != len(valores):
                        falha('LINHA_NAO_RECONHECIDA', pi)
                    if resto:
                        atual['texto'] += ' ' + ' '.join(p[0] for p in resto)
                    continue
                if zona in ('telefone', 'email') and valores[0][1] >= X_VALOR:
                    if t.startswith('Cel.:') and zona == 'telefone':
                        atual['telefones'].append(t)
                    elif t.startswith('e-mail:') and zona == 'telefone':
                        atual['emails'] = t[len('e-mail:'):].strip()
                        zona = 'email'
                    elif zona == 'email':
                        atual['emails'] += t  # lista de e-mails continua na linha seguinte
                    else:
                        atual['telefones'].append(t)
                    continue
                falha('LINHA_NAO_RECONHECIDA', pi)
        if atual is None:
            falha('SEM_REGISTROS')
        if zona != 'endereco':
            falha('REGISTRO_INCOMPLETO', self.paginas)


NUMERO_TELEFONE = re.compile(r'(?<![0-9-])(?:\(?([0-9]{2})\)? ?)?([0-9]{4,5}-?[0-9]{4})(?![0-9-])')


def _telefones(linhas_telefone):
    """Números "nnnn-nnnn" / "nnnnn-nnnn" (hífen opcional) com DDD opcional ("11 ", "(11) "); o extrator junta os espaços
    duplos entre números, então cada número é reconhecido pelo padrão. Observações em texto ficam só na
    auditoria; sobra com dígitos é telefone não segmentado (alerta)."""
    numeros, invalidos = [], []
    for texto in linhas_telefone:
        texto = re.sub(r'^Cel\.:\s*', '', texto)
        for m in NUMERO_TELEFONE.finditer(texto):
            numeros.append(Telefone(ddd=m[1] or '', numero=m[2].replace('-', '')))
        resto = NUMERO_TELEFONE.sub(' ', texto)
        if re.search(r'[0-9]', resto):
            invalidos.append(texto)
    return list(dict.fromkeys(numeros)), invalidos


def _separar(texto):
    m = DOCUMENTO.fullmatch(' '.join(texto.split()))
    if m is None:
        return ' '.join(texto.split()), ''
    return m['nome'], re.sub(r'\s', '', m['doc'])


def _bloco_unidade(texto):
    m = re.fullmatch(r'(\S+) / (\S.*)', ' '.join(texto.split()))
    if m is None:
        falha('UNIDADE_INVALIDA')
    return m[1], m[2]


class LeitorCadastroUnion:
    """Uma pessoa por registro; a associação ao financeiro fica na aplicação (nome + unidade)."""
    formato_id = FORMATO

    def ler(self, conteudo, *, contexto):
        fonte = FonteCadastroUnion(conteudo)
        codigo, _ = fonte.identidade
        if contexto.codigo_condominio and str(int(codigo)) != str(int(str(contexto.codigo_condominio))):
            falha('IDENTIDADE_DIVERGENTE', 1)

        def origem(pagina, y):
            return Origem(arquivo_id=contexto.arquivo_id, sha256=fonte.digest,
                          leitor_versao=contexto.leitor_versao or FORMATO + '@1', pagina=pagina,
                          identificador=f'p{pagina}_y{int(round(y))}')

        unidades, pessoas, ressalvas = {}, [], []
        for r in fonte.registros:
            o = origem(r['pagina'], r['y'])
            bloco, numero = _bloco_unidade(r['unidade'])
            chave = chave_unidade(bloco, numero)
            uid = id_estavel('uni_real', contexto.condominio_id, str(int(codigo)), chave)
            if uid in unidades:
                falha('UNIDADE_REPETIDA', r['pagina'])
            unidades[uid] = Unidade(id=uid, condominio_id=contexto.condominio_id, administradora_id=contexto.administradora_id,
                                    bloco_original=bloco, unidade_original=numero, chave_normalizada=chave,
                                    normalizador_versao='union_identidade_textual@1', origem=o)
            nome, bruto = _separar(r['texto'])
            if not nome:
                falha('NOME_AUSENTE', r['pagina'])
            n = len(re.sub(r'\D', '', bruto))
            documento = Documento(tipo='cpf' if n == 11 else 'cnpj' if n == 14 else 'outro', valor=bruto) if bruto else None
            valido = documento is not None and bool(documento_validado(documento))
            telefones, invalidos = _telefones(r['telefones'])
            enderecos = [e.strip() for e in re.split(r'[;,]', r['emails']) if e.strip()]
            emails = list(dict.fromkeys(e.lower() for e in enderecos if email_valido(e)))
            pid = id_estavel('pessoa_union', uid, nome_condominio(nome))
            pessoas.append(Pessoa(id=pid, unidade_id=uid, nome=nome, relacao_unidade='condomino_no_cadastro_union',
                documento=documento if valido else None, documento_origem=o if valido else None,
                evidencias_documentais=(EvidenciaDocumento(documento=documento, origem=o, titular_id=pid),) if documento else (),
                origem=o, contato=Contato(telefones=tuple(telefones[:5]), emails=tuple(emails[:3]), origem=o)))
            ressalvas.append(RessalvaLeitura(codigo='UNION_CADASTRO_FICHA_ORIGINAL', gravidade='informativo', registro_id=uid,
                origens=(o,), valores_originais=(json.dumps({'unidade': r['unidade'], 'nome': nome, 'documento': bruto,
                                                             'telefones': r['telefones'], 'emails': r['emails']},
                                                            ensure_ascii=False),)))
            if documento is not None and not valido:
                ressalvas.append(RessalvaLeitura(codigo='UNION_CADASTRO_DOCUMENTO_INVALIDO', registro_id=uid, origens=(o,)))
            if invalidos:
                ressalvas.append(RessalvaLeitura(codigo='UNION_CADASTRO_TELEFONE_NAO_SEGMENTADO', registro_id=uid, origens=(o,),
                                                 valores_originais=tuple(invalidos)))
            if len(emails) != len({e.lower() for e in enderecos}):
                ressalvas.append(RessalvaLeitura(codigo='UNION_CADASTRO_EMAIL_INVALIDO', registro_id=uid, origens=(o,)))
            if len(telefones) > 5 or len(emails) > 3:
                ressalvas.append(RessalvaLeitura(codigo='CONTATOS_EXCEDENTES_PRESERVADOS', gravidade='informativo',
                                                 registro_id=uid, origens=(o,)))
        ressalvas.append(RessalvaLeitura(codigo='UNION_CADASTRO_IDENTIDADE_E_COMPLETUDE', gravidade='informativo',
            origens=(origem(1, 0),), valores_originais=(json.dumps({'formato': FORMATO, 'codigo': codigo,
                'condominio': fonte.identidade[1], 'administradora': fonte.administradora, 'registros': len(fonte.registros),
                'paginas': fonte.paginas}, ensure_ascii=False),)))
        return LoteCanonico(unidades=tuple(unidades.values()), pessoas=tuple(pessoas), boletos=(), ressalvas=tuple(ressalvas))
