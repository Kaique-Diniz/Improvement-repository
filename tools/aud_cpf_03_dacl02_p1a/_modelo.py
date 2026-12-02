"""DLL sintética em memória; não usa filesystem, ctypes.WinDLL ou token real."""
import ctypes as C
from dataclasses import replace
from pathlib import PureWindowsPath

from tools.aud_cpf_03_dacl02.coordenador import CONTEUDO
from . import _abi as A
from ._contratos import Snapshot


class FuncaoModelo:
    def __init__(self, callback):
        self.callback = callback
        self.argtypes = self.restype = None

    def __call__(self, *args):
        return self.callback(*args)


class BibliotecaModelo:
    def __init__(self, plano):
        self.plano = plano
        self.calls, self.handles, self.closed = [], {}, []
        self.error = 0
        self.tick = 10
        self.data = CONTEUDO
        self.pos = 0
        self.chunk = 4096
        self.eof_antecipado = False
        self.falha = None
        self.erro_falha = 5
        self.erro_open_alvo = 0
        self.erro_close = 0
        self.mudanca = None  # (campo de Snapshot, valor) após primeira ReadFile
        self.reparse_indice = None
        self.links = 1
        self.alvo_diretorio = False
        self.file_type = 1
        self.sistema = 'NTFS'
        self.reportar_excesso = False
        self.final_divergente = False
        self.classe_info_nao_suportada = None
        for name in ('CreateFileW', 'ReadFile', 'GetFileInformationByHandleEx', 'CloseHandle',
                     'GetFileType', 'GetFinalPathNameByHandleW', 'GetDriveTypeW',
                     'GetVolumeInformationByHandleW'):
            setattr(self, name, FuncaoModelo(lambda *args, n=name: BibliotecaModelo._call(self, n, *args)))

    def erro_imediato(self):
        self.calls.append(('ERRO_CAPTURADO', self.error))
        return self.error

    def snapshot(self, handle):
        path = self.handles[handle]
        target = PureWindowsPath(path) == PureWindowsPath(self.plano.contexto.laboratorio.alvo)
        obj = self.plano.contexto.laboratorio.objeto
        snap = Snapshot(obj.volume, obj.file_id if target else handle.to_bytes(16, 'little'),
                        len(self.data) if target else 0, self.links if target else 1,
                        self.alvo_diretorio if target else True, 0x20 if target else 0x10, 1, 2, 3)
        if self.reparse_indice == handle-1:
            snap = replace(snap, atributos=snap.atributos | 0x400)
        if self.mudanca and self.pos > 0 and target:
            snap = replace(snap, **{self.mudanca[0]: self.mudanca[1]})
        return snap

    def _call(self, name, *args):
        self.calls.append((name, args))
        self.tick += 1
        if name == self.falha:
            self.error = self.erro_falha
            return C.c_void_p(-1).value if name == 'CreateFileW' else 0
        if name == 'GetDriveTypeW':return 3
        if name == 'CreateFileW':
            path, access, share, sec, disposition, flags, template = args
            assert access in (1, 0x80) and share == 7 and disposition == 3
            assert sec is template is None and flags == 0x02200000
            if PureWindowsPath(path) == PureWindowsPath(self.plano.contexto.laboratorio.alvo) and self.erro_open_alvo:
                self.error = self.erro_open_alvo
                return C.c_void_p(-1).value
            handle = len(self.handles)+1
            self.handles[handle] = path
            return handle
        if name == 'CloseHandle':
            handle = args[0]
            if self.erro_close:
                self.error = self.erro_close
                return 0
            self.closed.append(handle)
            return 1
        if name == 'GetFileType':return self.file_type
        if name == 'GetFinalPathNameByHandleW':
            handle, buf, size, flags = args
            value = '\\\\?\\' + self.handles[handle]
            if self.final_divergente:value += '.externo'
            if len(value) >= size:return len(value)
            buf.value = value
            return len(value)
        if name == 'GetVolumeInformationByHandleW':
            args[6].value = self.sistema
            return 1
        if name == 'GetFileInformationByHandleEx':
            handle, kind, buf, size = args
            if kind == self.classe_info_nao_suportada:
                self.error = 87
                return 0
            snap = self.snapshot(handle)
            if kind == 18:
                value = A.FILE_ID_INFO();value.VolumeSerialNumber = snap.volume
                value.FileId.Identifier[:] = snap.file_id_128
            elif kind == 1:
                value = A.FILE_STANDARD_INFO(4096, snap.tamanho, snap.links, 0, int(snap.diretorio))
            elif kind == 0:
                value = A.FILE_BASIC_INFO(snap.criacao, 0, snap.escrita, snap.mudanca, snap.atributos)
            else:raise AssertionError('CLASSE_INFO_NAO_DECLARADA')
            assert size == C.sizeof(value)
            C.memmove(buf, C.byref(value), size)
            return 1
        if name == 'ReadFile':
            handle, buf, size, returned, overlapped = args
            assert overlapped is None
            data = self.data[self.pos:self.pos+min(size, self.chunk)] if not self.eof_antecipado else b''
            C.memmove(buf, data, len(data));self.pos += len(data)
            C.cast(returned, C.POINTER(A.DWORD))[0] = size+1 if self.reportar_excesso else len(data)
            return 1
        raise AssertionError('API_NAO_DECLARADA')
