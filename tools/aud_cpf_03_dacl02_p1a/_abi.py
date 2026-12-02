"""Tipos Win32 explícitos; binds apenas em biblioteca de MODELO concreta.

Não carrega WinDLL. Aceitar uma DLL real exige alteração separada em P1-B.
"""
import ctypes as C
from ._contratos import Bloqueio

DWORD, BOOL, HANDLE = C.c_uint32, C.c_int32, C.c_void_p


class FILE_ID_128(C.Structure):
    _fields_ = [('Identifier', C.c_ubyte * 16)]


class FILE_ID_INFO(C.Structure):
    _fields_ = [('VolumeSerialNumber', C.c_uint64), ('FileId', FILE_ID_128)]


class FILE_BASIC_INFO(C.Structure):
    _fields_ = [('CreationTime', C.c_int64), ('LastAccessTime', C.c_int64),
                ('LastWriteTime', C.c_int64), ('ChangeTime', C.c_int64), ('FileAttributes', DWORD)]


class FILE_STANDARD_INFO(C.Structure):
    _fields_ = [('AllocationSize', C.c_int64), ('EndOfFile', C.c_int64),
                ('NumberOfLinks', DWORD), ('DeletePending', C.c_ubyte), ('Directory', C.c_ubyte)]


class LUID(C.Structure):
    _fields_ = [('LowPart', DWORD), ('HighPart', C.c_int32)]


class TOKEN_STATISTICS(C.Structure):
    _fields_ = [('TokenId', LUID), ('AuthenticationId', LUID), ('ExpirationTime', C.c_int64),
                ('TokenType', C.c_int32), ('ImpersonationLevel', C.c_int32),
                ('DynamicCharged', DWORD), ('DynamicAvailable', DWORD),
                ('GroupCount', DWORD), ('PrivilegeCount', DWORD), ('ModifiedId', LUID)]


class BindingsModelo:
    def __init__(self, dll):
        from ._modelo import BibliotecaModelo, FuncaoModelo
        if type(dll) is not BibliotecaModelo:
            raise Bloqueio()
        def bind(name, result, *args):
            fn = getattr(dll, name)
            if type(fn) is not FuncaoModelo:
                raise Bloqueio()
            fn.argtypes, fn.restype = list(args), result
            return fn
        self.open = bind('CreateFileW', HANDLE, C.c_wchar_p, DWORD, DWORD, HANDLE, DWORD, DWORD, HANDLE)
        self.read = bind('ReadFile', BOOL, HANDLE, HANDLE, DWORD, C.POINTER(DWORD), HANDLE)
        self.info = bind('GetFileInformationByHandleEx', BOOL, HANDLE, C.c_int32, HANDLE, DWORD)
        self.close = bind('CloseHandle', BOOL, HANDLE)
        self.kind = bind('GetFileType', DWORD, HANDLE)
        self.final = bind('GetFinalPathNameByHandleW', DWORD, HANDLE, C.c_wchar_p, DWORD, DWORD)
        self.drive = bind('GetDriveTypeW', DWORD, C.c_wchar_p)
        self.volume = bind('GetVolumeInformationByHandleW', BOOL, HANDLE, C.c_wchar_p, DWORD,
                           C.POINTER(DWORD), C.POINTER(DWORD), C.POINTER(DWORD), C.c_wchar_p, DWORD)
        self.erro = lambda: BibliotecaModelo.erro_imediato(dll)
