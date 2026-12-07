"""Identidade suplementar privada de MODELO; não coleta token real."""
from dataclasses import dataclass

CODIGOS = frozenset('''CONTRATO_MODELO_INVALIDO SID_MODELO_INVALIDO TOKEN_NAO_VERIFICADO
IMPERSONACAO_RECUSADA TOKEN_FORA_DA_POLITICA GRUPO_ADMINISTRATIVO_RECUSADO PRIVILEGIO_ESPECIAL_RECUSADO
JANELA_TOKEN_INCOMPATIVEL TOKEN_MODIFICADO_ENTRE_OBSERVACOES TOKEN_NAO_CORRESPONDE_AO_AGENTE SID_A_IGUAL_A_B
AUTHENTICATION_ID_INCONSISTENTE POLITICA_MODELO_NAO_APROVADA DIREITO_DE_PROVA_DEVE_SER_FILE_READ_DATA
OBSERVADOR_NAO_AUTORIZADO_NO_MODELO IDENTIDADE_FISICA_DIVERGENTE ORIGEM_NAO_ATESTADA_NEM_NO_MODELO
ATESTADO_MODELO_NAO_CORRESPONDE_A_ORIGEM RUN_OU_NONCE_REUTILIZADO EVIDENCIA_INCOMPLETA
MODELO_NAO_PODE_SER_NATIVO AUTENTICIDADE_REAL_ALEGADA_SEM_PROVA EVENTO_DE_OUTRA_EXECUCAO
EVENTO_DUPLICADO NONCE_EVENTO_REPETIDO EVENTO_FORA_DE_ORDEM AGENTE_OU_VERSAO_INCOMPATIVEL
CODIGO_OU_POLITICA_DIVERGENTE OBJETO_FISICO_DIVERGENTE HASH_ARTEFATO_OU_SENTINELA_DIVERGENTE
OBSERVACAO_NAO_EXECUTADA ERRO_NAO_COMPROVA_NEGACAO_DACL HASH_EVENTO_DIVERGENTE
EVENTOS_CONTRADITORIOS POSITIVO_A_INSUFICIENTE'''.split())


class Recusa(Exception):
    def __init__(self, codigo='CONTRATO_MODELO_INVALIDO'):
        # Só constantes internas são passadas pelos validadores abaixo.
        self.codigo = codigo if type(codigo) is str and codigo in CODIGOS else 'CONTRATO_MODELO_INVALIDO'
        super().__init__(self.codigo)


def exigir(ok, code='CONTRATO_MODELO_INVALIDO'):
    if not ok:raise Recusa(code)


def inteiro(v, minimo=0, maximo=0xFFFFFFFFFFFFFFFF):
    exigir(type(v) is int and minimo <= v <= maximo)


def booleanos(*args):exigir(all(type(a) is bool for a in args))


def luid(v):
    exigir(type(v) is tuple and len(v) == 2)
    for n in v:inteiro(n, 0, 0xFFFFFFFF)


@dataclass(frozen=True, repr=False)
class GrupoModelo:
    sid: bytes
    atributos: int
    administrativo: bool


@dataclass(frozen=True, repr=False)
class PrivilegioModelo:
    luid: tuple
    atributos: int
    especial: bool


@dataclass(frozen=True, repr=False)
class TokenModelo:
    sid: bytes
    authentication_id: tuple
    token_id: tuple
    modified_id: tuple
    sessao: int
    primario: bool
    interativo: bool
    elevado: bool
    servico: bool
    verificado_somente_modelo: bool
    token_thread_presente: bool
    impersonando: bool
    grupos: tuple
    privilegios: tuple
    adquirido: int


def validar_token(t):
    exigir(type(t) is TokenModelo)
    exigir(type(t.sid) is bytes and 8 <= len(t.sid) <= 68, 'SID_MODELO_INVALIDO')
    for value in (t.authentication_id, t.token_id, t.modified_id):luid(value)
    inteiro(t.sessao, 0, 0xFFFFFFFF);inteiro(t.adquirido)
    booleanos(t.primario, t.interativo, t.elevado, t.servico, t.verificado_somente_modelo,
              t.token_thread_presente, t.impersonando)
    exigir(t.verificado_somente_modelo, 'TOKEN_NAO_VERIFICADO')
    exigir(not t.token_thread_presente and not t.impersonando, 'IMPERSONACAO_RECUSADA')
    exigir(t.primario and t.interativo and not t.elevado and not t.servico, 'TOKEN_FORA_DA_POLITICA')
    exigir(type(t.grupos) is tuple and len(t.grupos) <= 128)
    seen = set()
    for g in t.grupos:
        exigir(type(g) is GrupoModelo and type(g.sid) is bytes and 8 <= len(g.sid) <= 68)
        inteiro(g.atributos, 0, 0xFFFFFFFF);booleanos(g.administrativo)
        exigir(g.sid not in seen);seen.add(g.sid)
        # Inclui deny-only (0x10); não omitir grupo administrativo desabilitado.
        exigir(not g.administrativo, 'GRUPO_ADMINISTRATIVO_RECUSADO')
    exigir(type(t.privilegios) is tuple and len(t.privilegios) <= 128)
    seen = set()
    for p in t.privilegios:
        exigir(type(p) is PrivilegioModelo);luid(p.luid);inteiro(p.atributos, 0, 0xFFFFFFFF)
        booleanos(p.especial)
        exigir(not p.atributos & ~0x80000007 and not (p.atributos & 4 and p.atributos & 3))
        exigir(p.luid not in seen);seen.add(p.luid)
        exigir(not (p.especial and not p.atributos & 4), 'PRIVILEGIO_ESPECIAL_RECUSADO')


def chave_estavel(t):
    validar_token(t)
    return (t.sid, t.authentication_id, t.token_id, t.modified_id, t.sessao,
            t.primario, t.interativo, t.elevado, t.servico, t.token_thread_presente, t.impersonando,
            tuple((g.sid, g.atributos, g.administrativo) for g in t.grupos),
            tuple((p.luid, p.atributos, p.especial) for p in t.privilegios))


def correlacionar(antes, depois, esperado, inicio, momento, fim):
    for t in (antes, depois, esperado):validar_token(t)
    for v in (inicio, momento, fim):inteiro(v)
    exigir(inicio <= antes.adquirido <= momento <= depois.adquirido <= fim, 'JANELA_TOKEN_INCOMPATIVEL')
    exigir(chave_estavel(antes) == chave_estavel(depois), 'TOKEN_MODIFICADO_ENTRE_OBSERVACOES')
    exigir(chave_estavel(antes) == chave_estavel(esperado), 'TOKEN_NAO_CORRESPONDE_AO_AGENTE')


def identidades_distintas(a, b):
    validar_token(a);validar_token(b)
    exigir(a.sid != b.sid, 'SID_A_IGUAL_A_B')
    exigir(a.authentication_id != b.authentication_id, 'AUTHENTICATION_ID_INCONSISTENTE')


def projetar(t, alias):
    validar_token(t);exigir(type(alias) is str and alias in ('A', 'B'))
    return {'alias': alias, 'origem': 'MODELO', 'identidade_verificada_somente_modelo': True,
            'primario': t.primario, 'interativo': t.interativo,
            'privilegios_presentes_modelo': sum(not p.atributos & 4 for p in t.privilegios),
            'privilegios_habilitados_modelo': sum(bool(p.atributos & 2) for p in t.privilegios),
            'privilegios_removidos_modelo': sum(bool(p.atributos & 4) for p in t.privilegios),
            'identidade_real_autenticada': False}


def privado_canonico(t):
    # Uso exclusivamente interno ao hash de modelo; nunca enviar ao relatório público.
    validar_token(t)
    return {'sid': t.sid.hex(), 'authentication_id': t.authentication_id, 'token_id': t.token_id,
            'modified_id': t.modified_id, 'sessao': t.sessao, 'primario': t.primario,
            'interativo': t.interativo, 'elevado': t.elevado, 'servico': t.servico,
            'verificado_somente_modelo': t.verificado_somente_modelo,
            'token_thread_presente': t.token_thread_presente, 'impersonando': t.impersonando,
            'adquirido': t.adquirido,
            'grupos': [(g.sid.hex(), g.atributos, g.administrativo) for g in t.grupos],
            'privilegios': [(p.luid, p.atributos, p.especial) for p in t.privilegios]}
