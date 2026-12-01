"""Consultas Win32 limitadas à sonda sintética. Nunca altera segurança.

O chamador fornece um arquivo sintético descartável. Só arquivo/pasta têm
DACL consultada; os ancestrais são fixados por handles para recusar reparse.
Não lê conteúdo, nomes de contas, SDDL ou texto de SIDs para o relatório.
"""
import ctypes as C
import ntpath
import os
import re
import struct
import sys

U32 = C.c_uint32
U16 = C.c_uint16
PTR = C.c_void_p
BOOL = C.c_int32
MAX_SD = 131072
BROAD_TYPES = (1, 17, 27, 28, 13)  # tipos WELL_KNOWN_SID_TYPE do contrato


class FalhaNativa(Exception):
    """Somente etapa técnica constante e código numérico; nunca caminho."""
    def __init__(self, etapa, erro=0):
        if not re.fullmatch('[A-Z_]+', etapa) or type(erro) is not int or erro < 0:
            etapa, erro = 'INTERPRETACAO', 0
        super().__init__(f'SONDA_NTFS_INDISPONIVEL; etapa={etapa}; win32={erro}')


class FileInfo(C.Structure):
    _fields_ = [('attrs', U32), ('creation', U32 * 2), ('access', U32 * 2),
                ('write', U32 * 2), ('volume', U32), ('size_high', U32),
                ('size_low', U32), ('links', U32), ('index_high', U32), ('index_low', U32)]


class AclSize(C.Structure):
    _fields_ = [('count', U32), ('used', U32), ('free', U32)]


def _windows():
    return os.name == 'nt' and sys.platform == 'win32'


def _caminhos(arquivo):
    value = os.fspath(arquivo)
    if not isinstance(value, str) or '\0' in value:
        raise FalhaNativa('CAMINHO')
    value = value.replace('/', '\\')
    drive, tail = ntpath.splitdrive(value)
    if not re.fullmatch('[A-Za-z]:', drive) or not tail.startswith('\\'):
        raise FalhaNativa('CAMINHO')
    parts = tail[1:].split('\\')
    if len(parts) < 2 or any(not p or p in ('.', '..') or p[-1] in ' .'
            or any(ord(c) < 32 or c in '<>:"|?*' for c in p)
            or re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?', p)
            for p in parts):
        raise FalhaNativa('CAMINHO')
    paths = [drive + '\\']
    for part in parts:
        paths.append(ntpath.join(paths[-1], part))
    return paths


class Api:
    def __init__(self):
        kernel = C.WinDLL('kernel32', use_last_error=True)
        security = C.WinDLL('advapi32', use_last_error=True)
        def bind(dll, name, result, *args):
            fn = getattr(dll, name)
            fn.argtypes, fn.restype = list(args), result
            return fn
        self.open = bind(kernel, 'CreateFileW', PTR, C.c_wchar_p, U32, U32, PTR, U32, U32, PTR)
        self.info = bind(kernel, 'GetFileInformationByHandle', BOOL, PTR, C.POINTER(FileInfo))
        self.kind = bind(kernel, 'GetFileType', U32, PTR)
        self.drive = bind(kernel, 'GetDriveTypeW', U32, C.c_wchar_p)
        self.final = bind(kernel, 'GetFinalPathNameByHandleW', U32, PTR, C.c_wchar_p, U32, U32)
        self.close = bind(kernel, 'CloseHandle', BOOL, PTR)
        self.free = bind(kernel, 'LocalFree', PTR, PTR)
        self.volume = bind(kernel, 'GetVolumeInformationByHandleW', BOOL, PTR, C.c_wchar_p,
                           U32, C.POINTER(U32), C.POINTER(U32), C.POINTER(U32), C.c_wchar_p, U32)
        self.security = bind(security, 'GetSecurityInfo', U32, PTR, C.c_int32, U32,
                             C.POINTER(PTR), C.POINTER(PTR), C.POINTER(PTR),
                             C.POINTER(PTR), C.POINTER(PTR))
        self.valid_sd = bind(security, 'IsValidSecurityDescriptor', BOOL, PTR)
        self.length_sd = bind(security, 'GetSecurityDescriptorLength', U32, PTR)
        self.control = bind(security, 'GetSecurityDescriptorControl', BOOL, PTR,
                            C.POINTER(U16), C.POINTER(U32))
        self.dacl = bind(security, 'GetSecurityDescriptorDacl', BOOL, PTR,
                         C.POINTER(BOOL), C.POINTER(PTR), C.POINTER(BOOL))
        self.valid_acl = bind(security, 'IsValidAcl', BOOL, PTR)
        self.acl_info = bind(security, 'GetAclInformation', BOOL, PTR, C.POINTER(AclSize), U32, C.c_int32)
        self.ace = bind(security, 'GetAce', BOOL, PTR, U32, C.POINTER(PTR))
        self.valid_sid = bind(security, 'IsValidSid', BOOL, PTR)
        self.length_sid = bind(security, 'GetLengthSid', U32, PTR)
        self.well_known = bind(security, 'IsWellKnownSid', BOOL, PTR, C.c_int32)

    @staticmethod
    def exigir(ok, etapa):
        if not ok:
            error = C.get_last_error()  # imediatamente após a API que falhou
            raise FalhaNativa(etapa, error)

    def metadados(self, handle, *, diretorio):
        info = FileInfo()
        self.exigir(self.info(handle, C.byref(info)), 'METADADOS')
        if (info.attrs & 0x400 or bool(info.attrs & 0x10) != diretorio
                or not (info.index_high or info.index_low) or not info.links
                or (not diretorio and info.links != 1)):
            raise FalhaNativa('TIPO_OU_REDIRECIONAMENTO')
        kind = self.kind(handle)
        if kind != 1:  # FILE_TYPE_DISK
            error = C.get_last_error() if kind == 0 else 0
            raise FalhaNativa('TIPO_DISCO', error)
        return (info.volume, info.index_high, info.index_low, info.attrs,
                info.links, info.size_high, info.size_low, tuple(info.write))

    def sistema_arquivos(self, handle):
        name = C.create_unicode_buffer(32)
        self.exigir(self.volume(handle, None, 0, None, None, None, name, len(name)), 'VOLUME')
        if name.value not in ('NTFS', 'ReFS', 'FAT', 'FAT32', 'exFAT'):
            raise FalhaNativa('VOLUME_TIPO')
        return name.value

    def regras(self, handle, *, diretorio):
        sd, returned = PTR(), PTR()
        try:
            error = int(self.security(handle, 1, 4, None, None, C.byref(returned), None, C.byref(sd)))
            if error:
                raise FalhaNativa('LEITURA_DACL', error)  # API retorna o erro diretamente
            if not sd.value or not returned.value or not self.valid_sd(sd):
                raise FalhaNativa('DESCRITOR_INVALIDO')
            length = int(self.length_sd(sd))
            if not 20 <= length <= MAX_SD:
                raise FalhaNativa('DESCRITOR_TAMANHO')
            control, revision = U16(), U32()
            self.exigir(self.control(sd, C.byref(control), C.byref(revision)), 'CONTROLE_DACL')
            if revision.value != 1 or control.value & 0x8004 != 0x8004:
                raise FalhaNativa('CONTROLE_DACL_INVALIDO')
            present, defaulted, acl = BOOL(), BOOL(), PTR()
            self.exigir(self.dacl(sd, C.byref(present), C.byref(acl), C.byref(defaulted)), 'OBTER_DACL')
            if not present.value or not acl.value or acl.value != returned.value:
                raise FalhaNativa('DACL_AUSENTE')
            start, end = sd.value, sd.value + length
            if not start + 20 <= acl.value <= end - 8:
                raise FalhaNativa('DACL_LIMITES')
            header = C.string_at(acl.value, 8)
            rev, reserved, size, count, reserved2 = struct.unpack('<BBHHH', header)
            if rev not in (2, 4) or reserved or reserved2 or not 8 <= size <= end - acl.value:
                raise FalhaNativa('DACL_ESTRUTURA')
            if not self.valid_acl(acl):
                raise FalhaNativa('DACL_INVALIDA')
            sizes = AclSize()
            self.exigir(self.acl_info(acl, C.byref(sizes), C.sizeof(sizes), 2), 'DACL_INFORMACOES')
            if (sizes.count != count or not 8 <= sizes.used <= size
                    or sizes.used + sizes.free != size):
                raise FalhaNativa('DACL_ESTRUTURA')
            if count > (sizes.used - 8) // 16:
                raise FalhaNativa('DACL_ESTRUTURA')
            broad, seen, offset = 0, set(), 8
            for index in range(count):
                pointer = PTR()
                self.exigir(self.ace(acl, index, C.byref(pointer)), 'OBTER_ACE')
                if pointer.value != acl.value + offset or offset + 8 > sizes.used:
                    raise FalhaNativa('ACE_LIMITES')
                kind, flags, ace_size, mask = struct.unpack('<BBHI', C.string_at(pointer.value, 8))
                # Somente ACEs Allow/Deny simples e não ambíguas. Não omitir
                # Object/callback/condições que não possam ser interpretadas.
                if (kind not in (0, 1) or flags & ~0x1F or not mask or ace_size % 4
                        or ace_size < 16 or offset + ace_size > sizes.used
                        or (not diretorio and flags & 0x0F)
                        or (flags & 0x0C and not flags & 0x03)):
                    raise FalhaNativa('ACE_NAO_INTERPRETAVEL')
                sid = pointer.value + 8
                sid_header = C.string_at(sid, 8)
                subcount = sid_header[1]
                sid_size = 8 + 4 * subcount
                if sid_header[0] != 1 or subcount > 15 or sid_size != ace_size - 8:
                    raise FalhaNativa('IDENTIDADE_NAO_RESOLVIDA')
                if not self.valid_sid(sid) or self.length_sid(sid) != sid_size:
                    raise FalhaNativa('IDENTIDADE_NAO_RESOLVIDA')
                identity = C.string_at(sid, sid_size)
                key = (kind, identity)
                # Evitar contar uma projeção bruta que o .NET possa compactar.
                if key in seen:
                    raise FalhaNativa('ACE_PROJECAO_AMBIGUA')
                seen.add(key)
                if kind == 0 and mask & 1 and any(self.well_known(sid, t) for t in BROAD_TYPES):
                    broad += 1
                offset += ace_size
            if offset != sizes.used:
                raise FalhaNativa('DACL_ESTRUTURA')
            # Todas as identidades foram obtidas como SIDs binários válidos.
            # SID sem nome de conta continua SID resolvido (como Translate(SID)).
            # Se a identidade não pôde ser obtida, não retorna zero: lança acima.
            return not bool(control.value & 0x1000), count, broad, 0
        finally:
            if sd.value and self.free(sd):
                error = C.get_last_error()
                raise FalhaNativa('LIBERAR_DESCRITOR', error)


def coletar(arquivo):
    if not _windows():
        raise FalhaNativa('WINDOWS_INDISPONIVEL')
    paths = _caminhos(arquivo)
    api, handles = Api(), []
    try:
        if api.drive(paths[0]) != 3:  # DRIVE_FIXED; nunca consultar mapeamento remoto
            raise FalhaNativa('VOLUME_NAO_LOCAL_FIXO')
        snapshots = []
        for index, path in enumerate(paths):
            directory = index != len(paths) - 1
            access = 0x80 | (0x20000 if index >= len(paths) - 2 else 0)
            handle = api.open(path, access, 3, None, 3, 0x02200000, None)
            if handle in (None, PTR(-1).value):
                error = C.get_last_error()
                raise FalhaNativa('ABERTURA', error)
            handles.append(handle)
            snapshots.append(api.metadados(handle, diretorio=directory))
            if index == 0:
                root = C.create_unicode_buffer(32768)
                size = api.final(handle, root, len(root), 0)
                if not size:
                    error = C.get_last_error()
                    raise FalhaNativa('RAIZ_FINAL', error)
                if size >= len(root) or root.value.upper() != ('\\\\?\\' + paths[0]).upper():
                    raise FalhaNativa('RAIZ_REDIRECIONADA')
        if any(snapshot[0] != snapshots[0][0] for snapshot in snapshots):
            raise FalhaNativa('VOLUME_DIVERGENTE')
        system = api.sistema_arquivos(handles[-1])
        if api.sistema_arquivos(handles[-2]) != system:
            raise FalhaNativa('VOLUME_DIVERGENTE')
        inherited, count, broad, unresolved = api.regras(handles[-1], diretorio=False)
        parent_inherited, _, _, _ = api.regras(handles[-2], diretorio=True)
        for i, handle in enumerate(handles):
            directory = i != len(handles) - 1
            observed = api.metadados(handle, diretorio=directory)
            # Diretórios podem receber entradas alheias durante a consulta;
            # sua identidade/tipo devem permanecer, sem exigir mtime global.
            if observed[:5] != snapshots[i][:5] or (not directory and observed != snapshots[i]):
                raise FalhaNativa('METADADOS_DIVERGENTES')
        return {'schema': 'EXP04_WIN_NTFS@1', 'sistema_arquivos': system,
                'arquivo_herda_dacl': inherited, 'pasta_herda_dacl': parent_inherited,
                'quantidade_regras': count, 'regras_amplas_permitindo_leitura': broad,
                'regras_nao_resolvidas': unresolved, 'acesso_outro_usuario_testado': False,
                'dacl_efetiva_homologada': False, 'politica_integrada_ao_escritor': False,
                'codigo': 'DACL_WINDOWS_NAO_VALIDADA'}
    finally:
        failure = None
        for handle in reversed(handles):
            try:
                api.exigir(api.close(handle), 'FECHAR_HANDLE')
            except Exception as error:
                if failure is None:
                    failure = error
        if failure is not None:
            raise failure
