"""Modelo independente de Windows SDK, perfil WIN64_AMD64/pack padrão 8.

Nenhum binding a função carregada, WINFUNCTYPE instanciado ou DLL resolvida.
"""
import sys
if sys.platform == 'win32' and 'ctypes' not in sys.modules:
    raise RuntimeError('IMPORTACAO_CTYPES_WINDOWS_REQUER_REVISAO')
import ctypes as C
from dataclasses import dataclass

DWORD, BOOL, BOOLEAN, WCHAR = C.c_uint32, C.c_int32, C.c_ubyte, C.c_uint16
HANDLE = C.c_void_p
PWSTR, P_DWORD = C.POINTER(WCHAR), C.POINTER(DWORD)


class FILE_ID_128(C.Structure):
    _fields_ = [('Identifier', C.c_ubyte * 16)]


class FILE_ID_INFO(C.Structure):
    _fields_ = [('VolumeSerialNumber', C.c_uint64), ('FileId', FILE_ID_128)]


class FILE_BASIC_INFO(C.Structure):
    _fields_ = [('CreationTime', C.c_int64), ('LastAccessTime', C.c_int64),
                ('LastWriteTime', C.c_int64), ('ChangeTime', C.c_int64), ('FileAttributes', DWORD)]


class FILE_STANDARD_INFO(C.Structure):
    _fields_ = [('AllocationSize', C.c_int64), ('EndOfFile', C.c_int64),
                ('NumberOfLinks', DWORD), ('DeletePending', BOOLEAN), ('Directory', BOOLEAN)]


class LUID(C.Structure):
    _fields_ = [('LowPart', DWORD), ('HighPart', C.c_int32)]


class TOKEN_STATISTICS(C.Structure):
    _fields_ = [('TokenId', LUID), ('AuthenticationId', LUID), ('ExpirationTime', C.c_int64),
                ('TokenType', C.c_int32), ('ImpersonationLevel', C.c_int32),
                ('DynamicCharged', DWORD), ('DynamicAvailable', DWORD),
                ('GroupCount', DWORD), ('PrivilegeCount', DWORD), ('ModifiedId', LUID)]


ESTRUTURAS = {t.__name__: t for t in (FILE_ID_128, FILE_ID_INFO, FILE_BASIC_INFO,
                                      FILE_STANDARD_INFO, LUID, TOKEN_STATISTICS)}
ESPERADO = {
    'FILE_ID_128': (16, 1, {'Identifier': 0}),
    'FILE_ID_INFO': (24, 8, {'VolumeSerialNumber': 0, 'FileId': 8}),
    'FILE_BASIC_INFO': (40, 8, {'CreationTime': 0, 'LastAccessTime': 8,
                              'LastWriteTime': 16, 'ChangeTime': 24, 'FileAttributes': 32}),
    'FILE_STANDARD_INFO': (24, 8, {'AllocationSize': 0, 'EndOfFile': 8,
                                 'NumberOfLinks': 16, 'DeletePending': 20, 'Directory': 21}),
    'LUID': (8, 4, {'LowPart': 0, 'HighPart': 4}),
    'TOKEN_STATISTICS': (56, 8, {'TokenId': 0, 'AuthenticationId': 8, 'ExpirationTime': 16,
        'TokenType': 24, 'ImpersonationLevel': 28, 'DynamicCharged': 32, 'DynamicAvailable': 36,
        'GroupCount': 40, 'PrivilegeCount': 44, 'ModifiedId': 48}),
}
ASSINATURAS = {
    'CreateFileW': ('WINAPI', 'HANDLE', ('PCWSTR', 'DWORD', 'DWORD', 'PVOID', 'DWORD', 'DWORD', 'HANDLE')),
    'ReadFile': ('WINAPI', 'BOOL', ('HANDLE', 'PVOID', 'DWORD', 'P_DWORD', 'PVOID')),
    'GetFileInformationByHandleEx': ('WINAPI', 'BOOL', ('HANDLE', 'INT32', 'PVOID', 'DWORD')),
    'GetFileType': ('WINAPI', 'DWORD', ('HANDLE',)),
    'GetFinalPathNameByHandleW': ('WINAPI', 'DWORD', ('HANDLE', 'PWSTR', 'DWORD', 'DWORD')),
    'GetDriveTypeW': ('WINAPI', 'DWORD', ('PCWSTR',)),
    'GetVolumeInformationByHandleW': ('WINAPI', 'BOOL', ('HANDLE', 'PWSTR', 'DWORD', 'P_DWORD', 'P_DWORD', 'P_DWORD', 'PWSTR', 'DWORD')),
    'CloseHandle': ('WINAPI', 'BOOL', ('HANDLE',)),
}
ENUMS = {'FileBasicInfo': 0, 'FileStandardInfo': 1, 'FileIdInfo': 18,
         'TokenUser': 1, 'TokenPrivileges': 3, 'TokenStatistics': 10, 'TokenSessionId': 12}


def medir():
    return {'larguras': {'DWORD': C.sizeof(DWORD), 'BOOL': C.sizeof(BOOL),
            'BOOLEAN': C.sizeof(BOOLEAN), 'WCHAR_SDK': C.sizeof(WCHAR),
            'HANDLE': C.sizeof(HANDLE), 'wchar_ctypes_host': C.sizeof(C.c_wchar)},
            'estruturas': {name: (C.sizeof(t), C.alignment(t),
                         {field[0]: getattr(t, field[0]).offset for field in t._fields_})
                          for name, t in ESTRUTURAS.items()}}


def validar_estrutura(dados):
    # Validador puro: dados recebidos são apenas modelo, nunca atestação Windows.
    try:
        if type(dados) is not dict or set(dados) != {'larguras', 'estruturas'}:return False
        widths = dados['larguras']
        if type(widths) is not dict or set(widths) != {'DWORD', 'BOOL', 'BOOLEAN', 'WCHAR_SDK', 'HANDLE', 'wchar_ctypes_host'}:return False
        if any(type(v) is not int for v in widths.values()):return False
        if any(widths[k] != v for k, v in {'DWORD': 4, 'BOOL': 4, 'BOOLEAN': 1, 'WCHAR_SDK': 2, 'HANDLE': 8}.items()):return False
        if type(dados['estruturas']) is not dict or set(dados['estruturas']) != set(ESPERADO):return False
        for name, expected in ESPERADO.items():
            actual = dados['estruturas'][name]
            if type(actual) not in (tuple, list) or len(actual) != 3:return False
            if type(actual[0]) is not int or type(actual[1]) is not int:return False
            if type(actual[2]) is not dict or any(type(v) is not int for v in actual[2].values()):return False
            if tuple(actual) != expected:return False
        return True
    except Exception:
        return False


def validar_assinaturas(assinaturas):
    return type(assinaturas) is dict and assinaturas == ASSINATURAS


@dataclass(frozen=True, repr=False)
class SaidaModelo:
    endereco: int
    capacidade: int
    alinhamento: int
    gravavel: bool
    preenchidos_somente_modelo: int


def validar_saida(saida, tamanho, alinhamento):
    if type(saida) is not SaidaModelo:return False
    values = (saida.endereco, saida.capacidade, saida.alinhamento, saida.preenchidos_somente_modelo, tamanho, alinhamento)
    if any(type(v) is not int for v in values):return False
    return (0 < saida.endereco < 2**64 and tamanho > 0 and alinhamento in (1, 2, 4, 8)
            and saida.endereco % alinhamento == 0 and saida.alinhamento == alinhamento
            and tamanho <= saida.capacidade <= 4096 and saida.endereco <= 2**64-saida.capacidade
            and saida.preenchidos_somente_modelo == tamanho
            and saida.gravavel is True)


def handle_modelo_valido(value):
    return type(value) is int and 0 < value < 2**64-1
