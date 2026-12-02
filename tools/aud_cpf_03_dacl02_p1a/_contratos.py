from dataclasses import dataclass
from typing import Protocol

from tools.aud_cpf_03_dacl02.contratos import ExecucaoModelo

VERSAO = 'DACL02_P1A@1'
APIS = frozenset(('CreateFileW', 'ReadFile', 'GetFileInformationByHandleEx', 'CloseHandle',
                  'GetFileType', 'GetFinalPathNameByHandleW', 'GetVolumeInformationByHandleW'))
VALIDACOES = frozenset(('OBJETO_OU_CAMINHO_INCONSISTENTE', 'VOLUME_NAO_LOCAL_FIXO',
    'VOLUME_DIVERGENTE', 'VOLUME_NAO_NTFS', 'FILE_ID_DIVERGENTE', 'TAMANHO_DIVERGENTE',
    'LEITURA_PARCIAL_OU_CONTAGEM_INVALIDA', 'CONTEUDO_ADICIONAL', 'CONTEUDO_ALTERADO',
    'OBJETO_SUBSTITUIDO_OU_ALTERADO', 'CONTRATO_API_MODELO_INVALIDO'))


class Bloqueio(Exception):
    def __init__(self):
        super().__init__('AGENTE_NATIVO_NAO_ATIVADO_P1A')


class ErroIO(Exception):
    def __init__(self, api, win32=0):
        # APIs são constantes internas, não caminhos nem mensagens do SO.
        self.api, self.win32 = api, win32
        super().__init__('FALHA_API_MODELO')


@dataclass(frozen=True, repr=False)
class ExtensaoTokenModelo:
    sessao: int
    authentication_id: tuple
    privilegios: tuple  # (LUID low, LUID high, atributos uint32), somente modelo.
    momento: int
    verificada_somente_no_modelo: bool


class InterfaceExtensaoToken(Protocol):
    def coletar(self) -> ExtensaoTokenModelo:
        """Futuro TokenSessionId/TOKEN_STATISTICS/TokenPrivileges; não implementado."""
        ...


@dataclass(frozen=True, repr=False)
class PlanoModelo:
    contexto: ExecucaoModelo
    eventos_contexto: tuple
    papel: str
    extensao: ExtensaoTokenModelo
    contexto_comprovado_somente_no_modelo: bool = True
    politica_real_aprovada: bool = False
    ambiente: str = 'MODELO'
    versao: str = VERSAO


@dataclass(frozen=True, repr=False)
class Snapshot:
    volume: int
    file_id_128: bytes
    tamanho: int
    links: int
    diretorio: bool
    atributos: int
    criacao: int
    escrita: int
    mudanca: int


@dataclass(frozen=True, repr=False)
class EvidenciaModelo:
    run_id: str
    papel: str
    versao: str
    direito: int
    share: int
    disposicao: int
    inicio_modelo: int
    fim_modelo: int
    abriu: bool
    leitura_concluida: bool
    bytes_lidos: int
    antes: Snapshot | None
    depois: Snapshot | None
    erros: tuple
    fechamentos_tentados: int
    fechamentos_concluidos: int
    alcance_contexto_modelado: str
    abertura_alvo_tentada: bool
    estado: str
    codigo: str

    def publico(self):
        return {'schema': 'DACL02_P1A_EVIDENCIA@1', 'ambiente': 'MODELO',
                'run_id': self.run_id, 'papel': self.papel, 'versao': self.versao,
                'direito_solicitado': self.direito, 'compartilhamento': self.share,
                'disposicao': self.disposicao, 'inicio_modelo': self.inicio_modelo,
                'fim_modelo': self.fim_modelo, 'abertura_concedida_modelo': self.abriu,
                'abertura_alvo_tentada_modelo': self.abertura_alvo_tentada,
                'alcance_somente_do_contexto_modelado': self.alcance_contexto_modelado,
                'leitura_concluida_modelo': self.leitura_concluida,
                'quantidade_bytes_lidos': self.bytes_lidos,
                'identidade_no_handle_antes_observada_modelo': self.antes is not None,
                'identidade_no_handle_depois_observada_modelo': self.depois is not None,
                'erros_api_modelo': [
                    {'api': a if type(a) is str and a in APIS | VALIDACOES else 'CONTRATO_API_MODELO_INVALIDO',
                     'win32': c if type(a) is str and a in APIS and type(c) is int and 0 <= c <= 0xFFFFFFFF else None}
                    for a, c in self.erros],
                'fechamentos_tentados_modelo': self.fechamentos_tentados,
                'fechamentos_concluidos_modelo': self.fechamentos_concluidos,
                'estado': self.estado if self.estado in ('NAO_VALIDADO', 'INCONCLUSIVO', 'BLOQUEADO', 'REPROVADO') else 'BLOQUEADO',
                'codigo': self.codigo,
                'backend_real_ativado': False, 'ensaio_real_AB_executado': False,
                'DACL_efetiva_homologada': False, 'P1B_autorizado': False}


def executar_real(*args, **kwargs):
    """Sem loader, flags, caminhos ou alteração de autorização em P1-A."""
    raise Bloqueio()
