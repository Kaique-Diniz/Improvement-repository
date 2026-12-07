"""DTOs privados de MODELO; nunca serializar os objetos com asdict/repr."""
from dataclasses import dataclass
from enum import Enum

from tools.aud_cpf_03_dacl01.tokens import Identidade


class Estado(str, Enum):
    APROVADO = 'APROVADO'  # Reservado ao futuro ensaio real; inalcançável em P0.
    REPROVADO = 'REPROVADO'
    NAO_VALIDADO = 'NAO_VALIDADO'
    BLOQUEADO = 'BLOQUEADO'
    INCONCLUSIVO = 'INCONCLUSIVO'


class Operacao(str, Enum):
    ABRIR_EXISTENTE = 'ABRIR_EXISTENTE'
    LER_CONTEUDO = 'LER_CONTEUDO'
    LER_ATRIBUTOS = 'LER_ATRIBUTOS'
    ENUMERAR = 'ENUMERAR'
    CRIAR = 'CRIAR'
    ESCREVER = 'ESCREVER'
    ACRESCENTAR = 'ACRESCENTAR'
    SUBSTITUIR = 'SUBSTITUIR'
    RENOMEAR = 'RENOMEAR'
    EXCLUIR = 'EXCLUIR'
    CONSULTAR_PERMISSOES = 'CONSULTAR_PERMISSOES'
    SOLICITAR_WRITE_DAC = 'SOLICITAR_WRITE_DAC'


class Codigo(str, Enum):
    CONTRATO = 'CONTRATO_MODELO_INVALIDO'
    AMBIENTE = 'AMBIENTE_DACL02_NAO_AUTORIZADO'
    B_AUSENTE = 'SEGUNDA_IDENTIDADE_NAO_DISPONIVEL'
    NATIVO = 'BACKEND_REAL_INDISPONIVEL_P0'
    REUSO = 'EXECUCAO_MODELO_REUTILIZADA'
    EXECUCAO = 'EVIDENCIA_DE_OUTRA_EXECUCAO'
    TOKEN = 'TOKEN_MODELO_NAO_VERIFICADO'
    PERFIL = 'TOKEN_FORA_DO_CENARIO_PADRAO'
    MESMO_SID = 'IDENTIDADES_DISTINTAS_NAO_COMPROVADAS'
    TEMPO = 'CORRELACAO_TEMPORAL_INSUFICIENTE'
    POLITICA = 'POLITICA_NAO_APROVADA'
    ESCOPO = 'ESCOPO_SINTETICO_NAO_COMPROVADO'
    EXTRAS = 'ARQUIVOS_EXTRAS_RECUSADOS'
    REPARSE = 'REDIRECIONAMENTO_MODELO_RECUSADO'
    OBJETO = 'OBJETO_INEXISTENTE'
    FISICA = 'IDENTIDADE_FISICA_DIVERGENTE'
    HASH = 'INTEGRIDADE_DIVERGENTE'
    DIREITO = 'OPERACAO_OU_DIREITOS_INCOMPATIVEIS'
    NAO_EXECUTADO = 'OBSERVACAO_NAO_EXECUTADA'
    POSITIVO = 'CONTROLE_POSITIVO_A_AUSENTE'
    COMPARTILHAMENTO = 'SHARING_OU_LOCK_NAO_COMPROVA_DACL'
    CONTEXTO = 'NEGACAO_SEM_CONTEXTO_SUFICIENTE'
    ACESSO_B = 'ACESSO_B_CONTRARIA_POLITICA_NO_MODELO'
    COERENTE = 'CRITERIOS_COERENTES_SOMENTE_NO_MODELO'
    ANCESTRAL = 'BARREIRA_DO_CAMINHO_SOMENTE_NO_MODELO'
    RECURSO = 'RECURSO_MODELO_INDISPONIVEL'
    FECHAMENTO = 'FECHAMENTO_DE_RECURSO_MODELO_FALHOU'
    INSUFICIENTE = 'EVIDENCIA_INSUFICIENTE'


class Falha(Exception):
    def __init__(self, codigo=Codigo.CONTRATO, estado=Estado.BLOQUEADO):
        self.codigo = codigo if type(codigo) is Codigo else Codigo.CONTRATO
        self.estado = estado if type(estado) is Estado and estado != Estado.APROVADO else Estado.BLOQUEADO
        super().__init__(self.codigo.value)


def exigir(condicao, codigo=Codigo.CONTRATO, estado=Estado.BLOQUEADO):
    if not condicao:
        raise Falha(codigo, estado)


def inteiro(value, minimo=0, maximo=0xFFFFFFFFFFFFFFFF):
    exigir(type(value) is int and minimo <= value <= maximo)


def booleanos(*values):
    exigir(all(type(v) is bool for v in values))


@dataclass(frozen=True, repr=False)
class IdentidadeModelo:
    run_id: str
    papel: str
    token: Identidade
    verificado: bool
    sessao: int
    authentication_id: tuple
    momento: int
    thread_impersonando: bool = False
    privilegio_especial_habilitado: bool = False


@dataclass(frozen=True, repr=False)
class ObjetoModelo:
    volume: int
    file_id: bytes
    sha256: str


@dataclass(frozen=True, repr=False)
class ComponenteModelo:
    caminho: str
    reparse: bool = False
    diretorio: bool = True
    numero_links: int = 1


@dataclass(frozen=True, repr=False)
class LaboratorioModelo:
    raiz: str
    componentes: tuple
    arquivos: tuple
    alvo: str
    existe: bool
    objeto: ObjetoModelo
    conteudo_sintetico: bytes
    sentinela_antes: bytes
    sentinela_depois: bytes


@dataclass(frozen=True, repr=False)
class PoliticaModelo:
    run_id: str
    versao: str
    aprovada_somente_no_modelo: bool
    proprietario_declarado: bool
    ancestrais_declarados: bool
    demais_identidades_declaradas: bool
    leitura_A: str = 'PERMITIDO'
    leitura_B: str = 'NEGADO'


@dataclass(frozen=True, repr=False)
class PedidoModelo:
    run_id: str
    papel: str
    repeticao: int
    operacao: Operacao
    direito: int
    compartilhamento: int
    disposicao: int


@dataclass(frozen=True, repr=False)
class ObservacaoModelo:
    pedido: PedidoModelo
    momento: int
    executada: bool
    existe: bool
    antes: ObjetoModelo
    depois: ObjetoModelo
    abriu: bool
    leu: bool
    bytes_lidos: bytes
    erro_win32: int
    pins_conflitantes_liberados: bool
    causas_alternativas_excluidas: bool
    origem_negacao: str  # OBJETO / ANCESTRAL / INDETERMINADA; declaração apenas de modelo.


@dataclass(frozen=True, repr=False)
class ExecucaoModelo:
    ambiente: str
    run_id: str
    inicio: int
    fim: int
    vm_autorizada_somente_no_modelo: bool
    segunda_identidade_disponivel_no_modelo: bool
    identidades: tuple
    politica: PoliticaModelo
    laboratorio: LaboratorioModelo
