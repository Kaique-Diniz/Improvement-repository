"""Separação de prova/observação apenas em modelo, sem handles operacionais."""
from dataclasses import dataclass
from .amostras import CONTEUDO
from .identidade import Recusa, booleanos, exigir, inteiro


@dataclass(frozen=True, repr=False)
class ObservadorModelo:
    papel: str
    direito: int
    volume_antes: int
    file_id_antes: bytes
    volume_depois: int
    file_id_depois: bytes
    metadados_disponiveis: bool


@dataclass(frozen=True, repr=False)
class ProvaModelo:
    papel: str
    direito: int
    share: int
    disposicao: int
    abriu: bool
    leu: bool
    conteudo: bytes
    erro: int
    consulta_metadata_no_handle_prova_disponivel: bool


def metadata_basic_modelo(direito):
    inteiro(direito, 0, 0xFFFFFFFF)
    exigir(direito in (0, 1, 0x80, 0x81), 'DIREITO_DE_PROVA_DEVE_SER_FILE_READ_DATA')
    return {'origem': 'MODELO', 'classe': 'FileBasicInfo',
            'disponivel_no_modelo': bool(direito & 0x80),
            'hipotese_direito': 'FILE_READ_ATTRIBUTES', 'validacao_Win32_real': False}


def avaliar_separacao(prova, observador, *, contexto_somente_modelo, positivo_A, politica_somente_modelo):
    out = {'origem': 'MODELO', 'estado': 'INCONCLUSIVO', 'codigo': 'CONTEXTO_INSUFICIENTE',
           'DACL_efetiva_homologada': False, 'P1B_autorizado': False,
           'backend_real_ativado': False, 'metadados_negados_nao_equivalem_a_conteudo_negado': True}
    try:
        exigir(type(prova) is ProvaModelo and type(observador) is ObservadorModelo)
        booleanos(contexto_somente_modelo, positivo_A, politica_somente_modelo,
                  prova.abriu, prova.leu, prova.consulta_metadata_no_handle_prova_disponivel,
                  observador.metadados_disponiveis)
        exigir(politica_somente_modelo, 'POLITICA_MODELO_NAO_APROVADA')
        for v in (prova.direito, prova.share, prova.disposicao, prova.erro, observador.direito):inteiro(v, 0, 0xFFFFFFFF)
        exigir(prova.papel in ('A', 'B') and prova.direito == 1 and prova.share == 7 and prova.disposicao == 3,
               'DIREITO_DE_PROVA_DEVE_SER_FILE_READ_DATA')
        exigir(observador.papel == 'A' and observador.direito == 0x80, 'OBSERVADOR_NAO_AUTORIZADO_NO_MODELO')
        for v in (observador.volume_antes, observador.volume_depois):inteiro(v, 1)
        exigir(all(type(v) is bytes and len(v) == 16 for v in (observador.file_id_antes, observador.file_id_depois)))
        exigir(type(prova.conteudo) is bytes and len(prova.conteudo) <= len(CONTEUDO))
        exigir((observador.volume_antes, observador.file_id_antes) == (observador.volume_depois, observador.file_id_depois),
               'IDENTIDADE_FISICA_DIVERGENTE')
        if not contexto_somente_modelo or not positivo_A or not observador.metadados_disponiveis:return out
        if prova.papel == 'B' and prova.abriu:
            out.update(estado='REPROVADO', codigo='FILE_READ_DATA_B_CONCEDIDO_NO_MODELO')
        elif prova.papel == 'B' and not prova.abriu and prova.erro == 5 and not prova.leu and prova.conteudo == b'':
            out.update(estado='NAO_VALIDADO', codigo='NEGACAO_COHERENTE_SOMENTE_NO_MODELO')
        elif prova.papel == 'A' and prova.abriu and prova.leu and prova.erro == 0 and prova.conteudo == CONTEUDO:
            out.update(estado='NAO_VALIDADO', codigo='POSITIVO_A_COHERENTE_SOMENTE_NO_MODELO')
        else:out['codigo'] = 'ERRO_OU_LEITURA_INSUFICIENTE'
    except Recusa as e:
        out.update(estado='BLOQUEADO', codigo=e.codigo)
    except Exception:
        out.update(estado='BLOQUEADO', codigo='CONTRATO_MODELO_INVALIDO')
    return out
