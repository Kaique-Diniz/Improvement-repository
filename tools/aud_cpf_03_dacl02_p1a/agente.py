"""Agente preparado com ABI Win32, executável SOMENTE sobre DLL concreta de modelo."""
import ctypes as C
from hashlib import sha256
from pathlib import PureWindowsPath

from tools.aud_cpf_03_dacl02.acesso import BackendModelo
from tools.aud_cpf_03_dacl02.coordenador import CoordenadorModelo, CONTEUDO
from ._abi import BindingsModelo, DWORD, FILE_BASIC_INFO, FILE_ID_INFO, FILE_STANDARD_INFO
from ._contratos import Bloqueio, ErroIO, EvidenciaModelo, PlanoModelo, Snapshot, VERSAO
from ._identidade import conferir_extensao
from ._modelo import BibliotecaModelo


def bloqueado(codigo='AGENTE_NATIVO_NAO_ATIVADO_P1A', estado='BLOQUEADO'):
    return {'schema': 'DACL02_P1A_EVIDENCIA@1', 'ambiente': 'MODELO', 'estado': estado,
            'codigo': codigo, 'backend_real_ativado': False, 'ensaio_real_AB_executado': False,
            'DACL_efetiva_homologada': False, 'P1B_autorizado': False}


def _ok(api, value, nome):
    if not value:
        error = api.erro()  # Imediato, antes de metadados, cleanup ou outra chamada.
        raise ErroIO(nome, error)


def _snapshot(api, handle, path, directory):
    identity, basic, standard = FILE_ID_INFO(), FILE_BASIC_INFO(), FILE_STANDARD_INFO()
    for kind, obj in ((18, identity), (0, basic), (1, standard)):
        _ok(api, api.info(handle, kind, C.byref(obj), C.sizeof(obj)), 'GetFileInformationByHandleEx')
    kind = api.kind(handle)
    if kind == 0:_ok(api, kind, 'GetFileType')
    buf = C.create_unicode_buffer(32768)
    size = api.final(handle, buf, len(buf), 0)
    if size == 0:_ok(api, size, 'GetFinalPathNameByHandleW')
    # Comparação literal conservadora; não aproxima ordinal Unicode/8.3 para autorizar.
    if (kind != 1 or not 0 < size < len(buf) or buf.value != '\\\\?\\' + path
            or basic.FileAttributes & 0x400 or bool(basic.FileAttributes & 0x10) != directory
            or standard.Directory not in (0, 1) or bool(standard.Directory) != directory
            or standard.DeletePending != 0 or not standard.NumberOfLinks
            or (not directory and standard.NumberOfLinks != 1)
            or standard.EndOfFile < 0 or (not directory and standard.EndOfFile > 4096)
            or identity.VolumeSerialNumber == 0 or not any(identity.FileId.Identifier)):
        raise ErroIO('OBJETO_OU_CAMINHO_INCONSISTENTE')
    return Snapshot(identity.VolumeSerialNumber, bytes(identity.FileId.Identifier), standard.EndOfFile,
                    standard.NumberOfLinks, directory, basic.FileAttributes,
                    basic.CreationTime, basic.LastWriteTime, basic.ChangeTime)


class MotorModelo:
    def __init__(self):
        self._emitidos = set()  # Somente antirreplay desta instância; não custódia durável.

    def executar(self, plano, dll):
        try:
            if type(dll) is not BibliotecaModelo or type(plano) is not PlanoModelo:
                raise Bloqueio()
            if plano.ambiente != 'MODELO' or plano.versao != VERSAO or plano.papel not in ('A', 'B'):
                raise Bloqueio()
            if plano.politica_real_aprovada is not False or type(plano.contexto_comprovado_somente_no_modelo) is not bool:
                raise Bloqueio()
            if dll.plano is not plano or dll.calls or dll.handles:
                return bloqueado('EVIDENCIA_MODELO_REUTILIZADA')
            context = CoordenadorModelo().executar(plano.contexto, BackendModelo(plano.eventos_contexto))
            if context['codigo'] not in ('CRITERIOS_COERENTES_SOMENTE_NO_MODELO', 'BARREIRA_DO_CAMINHO_SOMENTE_NO_MODELO'):
                return bloqueado(context['codigo'], context['estado'])
            e = plano.contexto
            key = (e.run_id, plano.papel)
            if key in self._emitidos:return bloqueado('EVIDENCIA_MODELO_REUTILIZADA')
            self._emitidos.add(key)
            conferir_extensao(plano.extensao, e.identidades[0 if plano.papel == 'A' else 1], e.inicio, e.fim)
            return self._executar_modelo(plano, dll, context['alcance_somente_no_modelo'])
        except Bloqueio:
            return bloqueado()
        except Exception:
            return bloqueado('CONTRATO_OU_IDENTIDADE_MODELO_INVALIDO')

    @staticmethod
    def _executar_modelo(plano, dll, alcance):
        api = BindingsModelo(dll)
        lab = plano.contexto.laboratorio
        root = PureWindowsPath(lab.raiz)
        paths = [*map(str, reversed(root.parents)), str(root), str(PureWindowsPath(lab.alvo))]
        handles, snapshots, errors = [], [], []
        before = after = None
        opened = read_complete = False
        target_attempted = False
        data = bytearray()
        close_attempted = closed = 0
        phase = 'ANCESTRAL'
        start = dll.tick
        primary = None
        try:
            if api.drive(paths[0]) != 3:raise ErroIO('VOLUME_NAO_LOCAL_FIXO')
            for i, path in enumerate(paths):
                directory = i != len(paths)-1
                phase = 'ANCESTRAL' if directory else 'ALVO'
                if not directory:target_attempted = True
                h = api.open(path, 0x80 if directory else 1, 7, None, 3, 0x02200000, None)
                if h in (None, 0, C.c_void_p(-1).value):
                    error = api.erro()
                    raise ErroIO('CreateFileW', error)
                handles.append(h)
                if not directory:opened = True
                snap = _snapshot(api, h, path, directory)
                snapshots.append(snap)
                if snap.volume != lab.objeto.volume:raise ErroIO('VOLUME_DIVERGENTE')
                if i == 0:
                    fs = C.create_unicode_buffer(32)
                    _ok(api, api.volume(h, None, 0, None, None, None, fs, len(fs)), 'GetVolumeInformationByHandleW')
                    if fs.value != 'NTFS':raise ErroIO('VOLUME_NAO_NTFS')
                if not directory:
                    before = snap
                    if snap.file_id_128 != lab.objeto.file_id:raise ErroIO('FILE_ID_DIVERGENTE')
                    if snap.tamanho != len(CONTEUDO):raise ErroIO('TAMANHO_DIVERGENTE')
            while len(data) < before.tamanho:
                limit = before.tamanho-len(data)
                buf, count = C.create_string_buffer(limit), DWORD()
                _ok(api, api.read(handles[-1], buf, limit, C.byref(count), None), 'ReadFile')
                if not 0 < count.value <= limit:raise ErroIO('LEITURA_PARCIAL_OU_CONTAGEM_INVALIDA')
                data.extend(buf.raw[:count.value])
            buf, count = C.create_string_buffer(1), DWORD()
            _ok(api, api.read(handles[-1], buf, 1, C.byref(count), None), 'ReadFile')
            if count.value != 0:raise ErroIO('CONTEUDO_ADICIONAL')
            if sha256(data).hexdigest() != lab.objeto.sha256:raise ErroIO('CONTEUDO_ALTERADO')
            for i, h in enumerate(handles):
                snap = _snapshot(api, h, paths[i], i != len(handles)-1)
                if i == len(handles)-1:after = snap
                if snap != snapshots[i]:raise ErroIO('OBJETO_SUBSTITUIDO_OU_ALTERADO')
            read_complete = True
        except ErroIO as error:
            primary = error
            errors.append((error.api, error.win32))
        except Exception:
            primary = ErroIO('CONTRATO_API_MODELO_INVALIDO')
            errors.append((primary.api, 0))
        finally:
            for h in reversed(handles):
                close_attempted += 1
                try:
                    ok = api.close(h)
                    error = api.erro() if not ok else 0
                    if not ok:errors.append(('CloseHandle', error))
                    else:closed += 1
                except Exception:
                    errors.append(('CloseHandle', 0))
        state, code = 'NAO_VALIDADO', 'LEITURA_COERENTE_SOMENTE_NO_MODELO'
        if closed != close_attempted:
            state, code = 'BLOQUEADO', 'FECHAMENTO_NAO_COMPROVADO'
        elif primary:
            state, code = 'INCONCLUSIVO', 'FALHA_API_OU_INTEGRIDADE_MODELO'
            if (plano.papel == 'B' and opened and before is not None
                  and before.file_id_128 == lab.objeto.file_id and primary.api == 'ReadFile'
                  and plano.contexto_comprovado_somente_no_modelo):
                state, code = 'REPROVADO', 'ABERTURA_B_CONTRARIA_POLITICA_NO_MODELO'
            elif primary.win32 in (32, 33):code = 'SHARING_OU_LOCK_NAO_COMPROVA_DACL'
            elif (primary.api == 'CreateFileW' and primary.win32 == 5 and plano.papel == 'B'
                  and plano.contexto_comprovado_somente_no_modelo):
                if phase == 'ALVO':
                    state, code = 'NAO_VALIDADO', 'NEGACAO_CONTEXTUALIZADA_SOMENTE_NO_MODELO'
                else:
                    code = 'ATRIBUTOS_ANCESTRAL_NEGADOS_NAO_PROVAM_TRAVESSIA'
        elif plano.papel == 'B':
            state, code = ('REPROVADO', 'ABERTURA_B_CONTRARIA_POLITICA_NO_MODELO') if plano.contexto_comprovado_somente_no_modelo else ('INCONCLUSIVO', 'CONTEXTO_INSUFICIENTE')
        if not plano.contexto_comprovado_somente_no_modelo and state == 'NAO_VALIDADO':
            state, code = 'INCONCLUSIVO', 'CONTEXTO_INSUFICIENTE'
        if not plano.contexto.inicio <= start <= dll.tick <= plano.contexto.fim:
            state, code = 'BLOQUEADO', 'CORRELACAO_TEMPORAL_INVALIDA'
        evidence = EvidenciaModelo(plano.contexto.run_id, plano.papel, VERSAO, 1, 7, 3,
                    start, dll.tick, opened, read_complete, len(data), before, after,
                    tuple(errors), close_attempted, closed, alcance, target_attempted, state, code)
        return evidence.publico()
