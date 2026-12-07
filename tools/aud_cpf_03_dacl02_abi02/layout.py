"""Definições de estruturas; recebe ctypes já importado pelo controlador novo.

Não importa módulos anteriores, carrega DLL ou resolve função operacional.
"""
ESPERADO = {
    'FILE_ID_128': (16, 1, {'Identifier': 0}),
    'FILE_ID_INFO': (24, 8, {'VolumeSerialNumber': 0, 'FileId': 8}),
    'FILE_BASIC_INFO': (40, 8, {'CreationTime': 0, 'LastAccessTime': 8, 'LastWriteTime': 16,
                              'ChangeTime': 24, 'FileAttributes': 32}),
    'FILE_STANDARD_INFO': (24, 8, {'AllocationSize': 0, 'EndOfFile': 8, 'NumberOfLinks': 16,
                                 'DeletePending': 20, 'Directory': 21}),
    'LUID': (8, 4, {'LowPart': 0, 'HighPart': 4}),
    'TOKEN_STATISTICS': (56, 8, {'TokenId': 0, 'AuthenticationId': 8, 'ExpirationTime': 16,
        'TokenType': 24, 'ImpersonationLevel': 28, 'DynamicCharged': 32, 'DynamicAvailable': 36,
        'GroupCount': 40, 'PrivilegeCount': 44, 'ModifiedId': 48}),
}
LARGURAS = {'DWORD': 4, 'BOOL': 4, 'BOOLEAN': 1, 'LONG': 4, 'WCHAR_SDK': 2,
            'HANDLE': 8, 'PVOID': 8, 'PWSTR': 8, 'P_DWORD': 8}


def _numero(v):
    if type(v) is not int or not 0 <= v <= 1048576:
        raise ValueError('OBSERVACAO_ESTRUTURAL_INVALIDA')
    return v


def medir(c):
    DWORD, BOOL, BOOLEAN, LONG, WCHAR = c.c_uint32, c.c_int32, c.c_ubyte, c.c_int32, c.c_uint16

    class FILE_ID_128(c.Structure):
        _fields_ = [('Identifier', c.c_ubyte * 16)]

    class FILE_ID_INFO(c.Structure):
        _fields_ = [('VolumeSerialNumber', c.c_uint64), ('FileId', FILE_ID_128)]

    class FILE_BASIC_INFO(c.Structure):
        _fields_ = [('CreationTime', c.c_int64), ('LastAccessTime', c.c_int64),
                    ('LastWriteTime', c.c_int64), ('ChangeTime', c.c_int64), ('FileAttributes', DWORD)]

    class FILE_STANDARD_INFO(c.Structure):
        _fields_ = [('AllocationSize', c.c_int64), ('EndOfFile', c.c_int64),
                    ('NumberOfLinks', DWORD), ('DeletePending', BOOLEAN), ('Directory', BOOLEAN)]

    class LUID(c.Structure):
        _fields_ = [('LowPart', DWORD), ('HighPart', LONG)]

    class TOKEN_STATISTICS(c.Structure):
        _fields_ = [('TokenId', LUID), ('AuthenticationId', LUID), ('ExpirationTime', c.c_int64),
                    ('TokenType', c.c_int32), ('ImpersonationLevel', c.c_int32), ('DynamicCharged', DWORD),
                    ('DynamicAvailable', DWORD), ('GroupCount', DWORD), ('PrivilegeCount', DWORD), ('ModifiedId', LUID)]

    scalars = {'DWORD': DWORD, 'BOOL': BOOL, 'BOOLEAN': BOOLEAN, 'LONG': LONG, 'WCHAR_SDK': WCHAR,
               'HANDLE': c.c_void_p, 'PVOID': c.c_void_p, 'PWSTR': c.POINTER(WCHAR), 'P_DWORD': c.POINTER(DWORD)}
    structures = (FILE_ID_128, FILE_ID_INFO, FILE_BASIC_INFO, FILE_STANDARD_INFO, LUID, TOKEN_STATISTICS)
    return {'larguras': {name: _numero(c.sizeof(t)) for name, t in scalars.items()},
            'alinhamentos': {name: _numero(c.alignment(t)) for name, t in scalars.items()},
            'wchar_ctypes_host_bytes': _numero(c.sizeof(c.c_wchar)),
            'DWORD_sem_sinal': DWORD(-1).value == 0xFFFFFFFF,
            'BOOL_com_sinal': BOOL(-1).value == -1,
            'LONG_com_sinal': LONG(-1).value == -1,
            'estruturas': {t.__name__: {'tamanho': _numero(c.sizeof(t)), 'alinhamento': _numero(c.alignment(t)),
                'offsets': {f[0]: _numero(getattr(t, f[0]).offset) for f in t._fields_}}
                for t in structures}}


def validar(d):
    try:
        if type(d) is not dict or set(d) != {'larguras', 'alinhamentos', 'wchar_ctypes_host_bytes',
                                           'DWORD_sem_sinal', 'BOOL_com_sinal', 'LONG_com_sinal', 'estruturas'}:return False
        if type(d['larguras']) is not dict or set(d['larguras']) != set(LARGURAS):return False
        if any(type(v) is not int or v != LARGURAS[k] for k, v in d['larguras'].items()):return False
        if type(d['alinhamentos']) is not dict or set(d['alinhamentos']) != set(LARGURAS):return False
        if any(type(v) is not int or v != LARGURAS[k] for k, v in d['alinhamentos'].items()):return False
        if any(d[k] is not True for k in ('DWORD_sem_sinal', 'BOOL_com_sinal', 'LONG_com_sinal')):return False
        if type(d['wchar_ctypes_host_bytes']) is not int or d['wchar_ctypes_host_bytes'] not in (2, 4):return False
        if type(d['estruturas']) is not dict or set(d['estruturas']) != set(ESPERADO):return False
        for name, (size, align, offsets) in ESPERADO.items():
            row = d['estruturas'][name]
            if type(row) is not dict or set(row) != {'tamanho', 'alinhamento', 'offsets'}:return False
            if type(row['tamanho']) is not int or type(row['alinhamento']) is not int:return False
            if type(row['offsets']) is not dict or any(type(v) is not int for v in row['offsets'].values()):return False
            if (row['tamanho'], row['alinhamento'], row['offsets']) != (size, align, offsets):return False
        return True
    except Exception:
        return False
