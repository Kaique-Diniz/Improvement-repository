"""Leitura do token atual. Não altera privilégios nem executa outra identidade."""
import ctypes as C
from dataclasses import dataclass, field
import os
import sys

U32, PTR = C.c_uint32, C.c_void_p


class TokenIndisponivel(Exception):
    def __init__(self):
        super().__init__('TOKEN_ATUAL_NAO_VERIFICADO')


@dataclass(frozen=True)
class Identidade:
    sid: bytes = field(repr=False)
    administrador: bool
    elevado: bool
    privilegios_especiais: bool
    primario: bool
    bypass_travessia: bool
    interativo: bool = True
    servico: bool = False

    def resumo(self):
        return {'identidade_atual_verificada': True, 'grupo_administrativo_presente': self.administrador,
                'token_elevado': self.elevado, 'privilegios_especiais_presentes': self.privilegios_especiais,
                'token_primario': self.primario, 'bypass_travessia_presente': self.bypass_travessia,
                'token_interativo': self.interativo, 'conta_ou_grupo_de_servico': self.servico}


class SidAttributes(C.Structure):
    _fields_ = [('sid', PTR), ('flags', U32)]


class GroupHeader(C.Structure):
    _fields_ = [('count', U32), ('groups', SidAttributes * 1)]


class Luid(C.Structure):
    _fields_ = [('low', U32), ('high', C.c_int32)]


class LuidAttributes(C.Structure):
    _fields_ = [('id', Luid), ('flags', U32)]


class TokenElevation(C.Structure):
    _fields_ = [('TokenIsElevated', U32)]  # TOKEN_ELEVATION: DWORD


TokenType = C.c_int32  # TOKEN_TYPE: enum Win32, TokenPrimary=1/TokenImpersonation=2


def atual():
    if os.name != 'nt' or sys.platform != 'win32':
        raise TokenIndisponivel()
    handles = []
    kernel = None
    try:
        kernel = C.WinDLL('kernel32', use_last_error=True)
        security = C.WinDLL('advapi32', use_last_error=True)
        def bind(dll, name, result, *args):
            fn = getattr(dll, name);fn.argtypes, fn.restype = list(args), result
            return fn
        current = bind(kernel, 'GetCurrentProcess', PTR)
        thread = bind(kernel, 'GetCurrentThread', PTR)
        close = bind(kernel, 'CloseHandle', C.c_int32, PTR)
        open_process = bind(security, 'OpenProcessToken', C.c_int32, PTR, U32, C.POINTER(PTR))
        open_thread = bind(security, 'OpenThreadToken', C.c_int32, PTR, U32, C.c_int32, C.POINTER(PTR))
        get = bind(security, 'GetTokenInformation', C.c_int32, PTR, C.c_int32, PTR, U32, C.POINTER(U32))
        valid = bind(security, 'IsValidSid', C.c_int32, PTR)
        length = bind(security, 'GetLengthSid', U32, PTR)
        known = bind(security, 'IsWellKnownSid', C.c_int32, PTR, C.c_int32)
        lookup = bind(security, 'LookupPrivilegeValueW', C.c_int32, C.c_wchar_p, C.c_wchar_p, C.POINTER(Luid))
        impersonated = PTR()
        ok = open_thread(thread(), 8, 1, C.byref(impersonated))
        error = C.get_last_error() if not ok else 0
        if impersonated.value:
            handles.append(impersonated.value)
        if ok or impersonated.value or error != 1008:  # ERROR_NO_TOKEN; não interpretar impersonação como conta padrão
            raise TokenIndisponivel()
        token = PTR()
        ok = open_process(current(), 8, C.byref(token))  # TOKEN_QUERY apenas
        if token.value:
            handles.append(token.value)
        if not ok or not token.value:
            raise TokenIndisponivel()

        def info(kind):
            needed = U32()
            ok = get(token, kind, None, 0, C.byref(needed))
            error = C.get_last_error() if not ok else 0
            if ok or error != 122 or not 4 <= needed.value <= 65536:
                raise TokenIndisponivel()
            buf = C.create_string_buffer(needed.value)
            actual = U32()
            if not get(token, kind, buf, len(buf), C.byref(actual)) or actual.value != needed.value:
                raise TokenIndisponivel()
            return buf

        def info_fixo(kind, tipo):
            value = tipo()
            size = C.sizeof(value)
            if size != 4:
                raise TokenIndisponivel()
            actual = U32()
            if not get(token, kind, C.byref(value), size, C.byref(actual)) or actual.value != size:
                raise TokenIndisponivel()
            return value

        def sid_bytes(pointer, buf, minimum):
            start = C.addressof(buf)
            if not pointer or not start + minimum <= pointer <= start + len(buf) - 8:
                raise TokenIndisponivel()
            header = C.string_at(pointer, 8)
            size = 8 + 4 * header[1]
            if (header[0] != 1 or header[1] > 15 or pointer + size > start + len(buf)
                    or not valid(pointer) or length(pointer) != size):
                raise TokenIndisponivel()
            return C.string_at(pointer, size)

        user = info(1)
        if len(user) < C.sizeof(SidAttributes):
            raise TokenIndisponivel()
        own = sid_bytes(SidAttributes.from_buffer(user).sid, user, C.sizeof(SidAttributes))
        groups = info(2)
        offset = GroupHeader.groups.offset
        count = U32.from_buffer(groups).value
        if offset + count * C.sizeof(SidAttributes) > len(groups):
            raise TokenIndisponivel()
        admin, interactive = False, False
        service = any(known(SidAttributes.from_buffer(user).sid, t) for t in (22, 23, 24))
        for index in range(count):
            entry = SidAttributes.from_buffer(groups, offset + index * C.sizeof(SidAttributes))
            sid_bytes(entry.sid, groups, offset + count * C.sizeof(SidAttributes))
            # Inclui grupos deny-only: UAC filtrado não vira conta padrão.
            admin |= bool(known(entry.sid, 26))
            interactive |= bool(known(entry.sid, 11))
            service |= bool(known(entry.sid, 12))
        privileges = info(3)
        count = U32.from_buffer(privileges).value
        if 4 + count * C.sizeof(LuidAttributes) != len(privileges):
            raise TokenIndisponivel()
        ids = set()
        for i in range(count):
            entry = LuidAttributes.from_buffer(privileges, 4 + i * C.sizeof(LuidAttributes))
            if not entry.flags & 4:  # SE_PRIVILEGE_REMOVED
                ids.add((entry.id.low, entry.id.high))
        allowed, traverse = set(), False
        # Perfil conservador de conta padrão; qualquer outro privilégio
        # presente (mesmo desabilitado) exige revisão de outro cenário.
        names = ('SeChangeNotifyPrivilege', 'SeShutdownPrivilege', 'SeUndockPrivilege',
                 'SeIncreaseWorkingSetPrivilege', 'SeTimeZonePrivilege')
        for name in names:
            luid = Luid()
            if not lookup(None, name, C.byref(luid)):
                raise TokenIndisponivel()
            value = (luid.low, luid.high)
            allowed.add(value)
            if name == 'SeChangeNotifyPrivilege':
                traverse = value in ids
        sensitive = bool(ids - allowed)
        elevation = info_fixo(20, TokenElevation).TokenIsElevated
        token_type = info_fixo(8, TokenType).value
        # TOKEN_ELEVATION define zero/não zero; não truncar o DWORD a um bit.
        # TOKEN_TYPE, ao contrário, aceita somente os dois enumeradores Win32.
        if token_type not in (1, 2):
            raise TokenIndisponivel()
        return Identidade(own, admin, bool(elevation), sensitive,
                          token_type == 1, traverse, interactive, service)
    except TokenIndisponivel:
        raise
    except Exception:
        raise TokenIndisponivel() from None
    finally:
        failure = False
        if kernel is not None:
            for handle in reversed(handles):
                try:
                    if not close(handle):
                        failure = True
                except Exception:
                    failure = True
        if failure:
            raise TokenIndisponivel() from None
