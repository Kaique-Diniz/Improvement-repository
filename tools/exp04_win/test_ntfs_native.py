"""Modelo Win32 em memória: não é execução nativa nem evidência DACL."""
import ctypes as C
from pathlib import Path
from types import SimpleNamespace
import struct

import pytest

from tools.exp04_win import ntfs, ntfs_native as native


class Fn:
    def __init__(self, function):
        self.function = function
    def __call__(self, *args):
        return self.function(*args)


def number(value):
    return value.value if hasattr(value, 'value') else value


def put(pointer, kind, value):
    C.cast(pointer, C.POINTER(kind))[0] = value


def sid(tag):
    # Identificadores exclusivamente do modelo, sem nomes/contas reais.
    return bytes([1, 1]) + b'\0' * 6 + struct.pack('<I', tag)


def ace(tag=100, *, mask=1, kind=0, flags=0):
    ident = sid(tag)
    return struct.pack('<BBHI', kind, flags, 8 + len(ident), mask) + ident


def descriptor(rules, control=0x8004):
    body = b''.join(rules)
    acl = struct.pack('<BBHHH', 2, 0, 8 + len(body), len(rules), 0) + body
    return struct.pack('<BBHIIII', 1, 0, control, 0, 0, 0, 20) + acl


class Modelo:
    def __init__(self):
        self.calls, self.handles, self.closed, self.buffers, self.freed = [], {}, [], {}, []
        self.error = 5
        self.fail = None
        self.fail_path = None
        self.change_error_on_close = None
        self.rules = [ace(100), ace(101, kind=1)]
        self.control_file = self.control_parent = 0x8004
        self.fs = 'NTFS'
        self.drive_type = 3
        self.redirected = False
        self.mutation = None
        self.reparse_at = self.kind_at = self.hardlink_at = None
        self.metadata_reads = {}
        self.changed = False
        self.other_volume = None
        self.kernel = SimpleNamespace(**{n: Fn(lambda *a, name=n: self.dispatch(name, *a)) for n in
            ['CreateFileW', 'GetFileInformationByHandle', 'GetFileType', 'GetDriveTypeW', 'GetFinalPathNameByHandleW', 'CloseHandle',
             'LocalFree', 'GetVolumeInformationByHandleW']})
        self.security = SimpleNamespace(**{n: Fn(lambda *a, name=n: self.dispatch(name, *a)) for n in
            ['GetSecurityInfo', 'IsValidSecurityDescriptor', 'GetSecurityDescriptorLength',
             'GetSecurityDescriptorControl', 'GetSecurityDescriptorDacl', 'IsValidAcl',
             'GetAclInformation', 'GetAce', 'IsValidSid', 'GetLengthSid', 'IsWellKnownSid']})

    def load(self, name, **kwargs):
        assert kwargs == {'use_last_error': True}
        return {'kernel32': self.kernel, 'advapi32': self.security}[name]

    def dispatch(self, name, *a):
        self.calls.append((name, a))
        if (name == self.fail and name not in ('GetSecurityInfo', 'CloseHandle', 'LocalFree')
                and (self.fail_path is None or a[0] == self.fail_path)):
            if name == 'CreateFileW':
                return C.c_void_p(-1).value
            return 0
        if name == 'CreateFileW':
            path, access, share, security, disposition, flags, template = a
            assert access in (0x80, 0x20080) and share == 3 and disposition == 3
            assert flags == 0x02200000 and security is None and template is None
            h = len(self.handles) + 10
            self.handles[h] = path
            return h
        if name == 'GetFileInformationByHandle':
            h, target = a
            info = native.FileInfo()
            path = self.handles[h]
            directory = not path.endswith('arquivo.json')
            info.attrs = 0x10 if directory else 0x80
            if path == self.reparse_at:
                info.attrs |= 0x400
            if path == self.kind_at:
                info.attrs ^= 0x10
            info.volume, info.index_low, info.links = (8 if path == self.other_volume else 7), h, 1
            if path == self.hardlink_at:
                info.links = 2
            self.metadata_reads[h] = self.metadata_reads.get(h, 0) + 1
            if self.changed and self.metadata_reads[h] > 1:
                info.index_low += 1
            C.memmove(target, C.byref(info), C.sizeof(info))
            return 1
        if name == 'GetFileType':
            return 1
        if name == 'GetDriveTypeW':
            return self.drive_type
        if name == 'GetFinalPathNameByHandleW':
            value = '\\\\?\\' + (r'C:\redirecionado' if self.redirected else self.handles[a[0]])
            a[1].value = value
            return len(value)
        if name == 'CloseHandle':
            self.closed.append(a[0])
            if self.change_error_on_close is not None:
                self.error = self.change_error_on_close
            return 0 if name == self.fail else 1
        if name == 'GetVolumeInformationByHandleW':
            a[-2].value = self.fs
            return 1
        if name == 'GetSecurityInfo':
            h = a[0]
            assert a[1:3] == (1, 4) and a[3] is a[4] is a[6] is None
            control = self.control_file if self.handles[h].endswith('arquivo.json') else self.control_parent
            buf = C.create_string_buffer(descriptor(self.rules, control))
            address = C.addressof(buf)
            self.buffers[address] = buf
            put(a[-1], C.c_void_p, address)
            put(a[5], C.c_void_p, address + 20)
            if self.mutation:
                self.mutation(buf)
            return 5 if name == self.fail else 0
        if name == 'LocalFree':
            address = number(a[0]);self.freed.append(address)
            return address if self.fail == name else None
        if name == 'IsValidSecurityDescriptor':
            return 1
        if name == 'GetSecurityDescriptorLength':
            return C.sizeof(self.buffers[number(a[0])]) - 1
        if name == 'GetSecurityDescriptorControl':
            raw = C.string_at(number(a[0]), 20)
            put(a[1], native.U16, struct.unpack_from('<H', raw, 2)[0]);put(a[2], native.U32, 1)
            return 1
        if name == 'GetSecurityDescriptorDacl':
            put(a[1], native.BOOL, 1);put(a[2], C.c_void_p, number(a[0]) + 20);put(a[3], native.BOOL, 0)
            return 1
        if name == 'IsValidAcl':
            return 1
        if name == 'GetAclInformation':
            header = C.string_at(number(a[0]), 8)
            info = native.AclSize()
            info.count = struct.unpack_from('<H', header, 4)[0]
            info.used = struct.unpack_from('<H', header, 2)[0]
            C.memmove(a[1], C.byref(info), C.sizeof(info))
            return 1
        if name == 'GetAce':
            offset = 8
            for _ in range(a[1]):
                offset += int.from_bytes(C.string_at(number(a[0]) + offset + 2, 2), 'little')
            put(a[2], C.c_void_p, number(a[0]) + offset)
            return 1
        if name == 'IsValidSid':
            return 1
        if name == 'GetLengthSid':
            return 12
        if name == 'IsWellKnownSid':
            return int(int.from_bytes(C.string_at(number(a[0]) + 8, 4), 'little') == a[1])
        raise AssertionError('API_NAO_PREVISTA_NO_MODELO')


@pytest.fixture
def modelo(monkeypatch):
    m = Modelo()
    monkeypatch.setattr(native, '_windows', lambda: True)
    monkeypatch.setattr(ntfs, 'os', SimpleNamespace(name='nt'))
    monkeypatch.setattr(C, 'WinDLL', m.load, raising=False)
    monkeypatch.setattr(C, 'get_last_error', lambda: m.error, raising=False)
    return m


FILE = r'C:\sintetico\arquivo.json'


def assert_closed(m):
    assert sorted(m.closed) == sorted(m.handles)
    assert sorted(m.freed) == sorted(m.buffers)


def test_contrato_sem_subprocesso_nem_politica(modelo, monkeypatch):
    import subprocess
    monkeypatch.setattr(subprocess, 'run', lambda *a, **k: pytest.fail('SUBPROCESSO_PROIBIDO'))
    r = ntfs.inventariar(FILE)
    assert r == {'schema': 'EXP04_WIN_NTFS@1', 'sistema_arquivos': 'NTFS',
        'arquivo_herda_dacl': True, 'pasta_herda_dacl': True, 'quantidade_regras': 2,
        'regras_amplas_permitindo_leitura': 0, 'regras_nao_resolvidas': 0,
        'acesso_outro_usuario_testado': False, 'dacl_efetiva_homologada': False,
        'politica_integrada_ao_escritor': False, 'codigo': 'DACL_WINDOWS_NAO_VALIDADA'}
    assert_closed(modelo)


@pytest.mark.parametrize('tipo', native.BROAD_TYPES)
@pytest.mark.parametrize('mask,kind,count', [(1, 0, 1), (2, 0, 0), (1, 1, 0), (0x80000000, 0, 0)])
def test_grupos_amplos_por_sid_sem_inferir_acesso_efetivo(modelo, tipo, mask, kind, count):
    modelo.rules = [ace(tipo, mask=mask, kind=kind)]
    r = ntfs.inventariar(FILE)
    assert r['regras_amplas_permitindo_leitura'] == count
    assert r['quantidade_regras'] == 1 and not r['dacl_efetiva_homologada']
    assert_closed(modelo)


@pytest.mark.parametrize('file_control,parent_control', [(0x8004, 0x9004), (0x9004, 0x8004), (0x9004, 0x9004)])
def test_heranca_independente_de_arquivo_e_pasta(modelo, file_control, parent_control):
    modelo.control_file, modelo.control_parent = file_control, parent_control
    r = ntfs.inventariar(FILE)
    assert r['arquivo_herda_dacl'] == (file_control == 0x8004)
    assert r['pasta_herda_dacl'] == (parent_control == 0x8004)
    assert_closed(modelo)


@pytest.mark.parametrize('path', ['relativo.json', r'C:relativo.json', r'\\servidor\pasta\arquivo.json',
    r'\\?\C:\pasta\arquivo.json', r'C:\pasta\..\arquivo.json', r'C:\pasta\arquivo.json:stream',
    r'C:\pasta\NUL', r'C:\pasta\COM1.txt', 'C:\\pasta\\arquivo. ', 'C:\\pasta\\arquivo\0'])
def test_caminhos_inadequados_sem_abrir(modelo, path):
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='CAMINHO'):
        ntfs.inventariar(path)
    assert not modelo.calls


@pytest.mark.parametrize('field,path', [('reparse_at', r'C:\sintetico'), ('reparse_at', FILE),
    ('kind_at', FILE), ('kind_at', r'C:\sintetico'), ('hardlink_at', FILE)])
def test_nao_regular_hardlink_symlink_junction_e_ancestrais_fecham(modelo, field, path):
    setattr(modelo, field, path)
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='TIPO_OU_REDIRECIONAMENTO'):
        ntfs.inventariar(FILE)
    assert_closed(modelo)


@pytest.mark.parametrize('api', ['CreateFileW', 'GetFileInformationByHandle', 'GetFileType',
    'GetDriveTypeW', 'GetFinalPathNameByHandleW', 'GetVolumeInformationByHandleW', 'GetSecurityInfo', 'IsValidSecurityDescriptor',
    'GetSecurityDescriptorControl', 'GetSecurityDescriptorDacl', 'IsValidAcl',
    'GetSecurityDescriptorLength', 'GetAclInformation', 'GetAce', 'IsValidSid', 'GetLengthSid', 'CloseHandle', 'LocalFree'])
def test_falhas_nativas_nao_geram_contadores_nem_vazam_dados(modelo, api):
    modelo.fail = api
    with pytest.raises(ntfs.EvidenciaInsuficiente) as e:
        ntfs.inventariar(FILE)
    assert 'C:' not in str(e.value) and 'sintetico' not in str(e.value)
    assert_closed(modelo)


@pytest.mark.parametrize('offset,value', [(2, b'\0\0'), (20, b'\x01'), (22, b'\xff\xff'),
    (24, b'\xff\xff'), (28, b'\x05'), (30, b'\x04\0'), (37, b'\xff')])
def test_estruturas_invalidas_nao_sao_interpretadas(modelo, offset, value):
    def mutate(buf):
        C.memmove(C.addressof(buf) + offset, value, len(value))
    modelo.mutation = mutate
    with pytest.raises(ntfs.EvidenciaInsuficiente):
        ntfs.inventariar(FILE)
    assert_closed(modelo)


def test_ace_duplicada_nao_inventa_contagem_da_projecao_dotnet(modelo):
    modelo.rules = [ace(100), ace(100, mask=2)]
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='PROJECAO_AMBIGUA'):
        ntfs.inventariar(FILE)
    assert_closed(modelo)


def test_dacl_vazia_confirmada_nao_autoriza_isolamento(modelo):
    modelo.rules = []
    r = ntfs.inventariar(FILE)
    assert r['quantidade_regras'] == r['regras_amplas_permitindo_leitura'] == 0
    assert r['dacl_efetiva_homologada'] is False
    assert_closed(modelo)


def test_substituicao_concorrente_falha_sem_aprovar(modelo):
    modelo.changed = True
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='METADADOS_DIVERGENTES'):
        ntfs.inventariar(FILE)
    assert_closed(modelo)


def test_consulta_nao_escreve_nem_altera_descritoress(modelo, tmp_path):
    arquivo = tmp_path/'somente_sintetico.json';arquivo.write_bytes(b'{"documento_real":false}')
    antes = arquivo.read_bytes()
    ntfs.inventariar(FILE)
    assert arquivo.read_bytes() == antes
    assert all(not name.startswith(('Set', 'Write', 'Delete')) for name, _ in modelo.calls)
    for buf in modelo.buffers.values():
        assert C.string_at(C.addressof(buf), C.sizeof(buf) - 1) == descriptor(modelo.rules)
    assert_closed(modelo)


def test_windows_indisponivel_nao_carrega_api(monkeypatch):
    monkeypatch.setattr(native, '_windows', lambda: False)
    monkeypatch.setattr(native, 'Api', lambda: pytest.fail('NAO_CARREGAR_API'))
    with pytest.raises(native.FalhaNativa, match='WINDOWS_INDISPONIVEL'):
        native.coletar(FILE)


def test_arquivo_inexistente_erro_capturado_antes_da_limpeza(modelo):
    modelo.fail, modelo.fail_path, modelo.error = 'CreateFileW', FILE, 2
    modelo.change_error_on_close = 123
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='etapa=ABERTURA; win32=2'):
        ntfs.inventariar(FILE)
    assert len(modelo.handles) == 2
    assert_closed(modelo)


@pytest.mark.parametrize('missing', ['presenca', 'ponteiro'])
def test_dacl_ausente_ou_nula_nao_vira_zero(modelo, missing):
    fn = modelo.security.GetSecurityDescriptorDacl.function
    def dacl(*args):
        result = fn(*args)
        if missing == 'presenca':
            put(args[1], native.BOOL, 0)
        else:
            put(args[2], C.c_void_p, None)
        return result
    modelo.security.GetSecurityDescriptorDacl.function = dacl
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='DACL_AUSENTE'):
        ntfs.inventariar(FILE)
    assert_closed(modelo)


@pytest.mark.parametrize('offset', [0, 1, 65536])
def test_ponteiro_ace_incompleto_ou_fora_do_descritor(modelo, offset):
    def invalid(acl, index, out):
        put(out, C.c_void_p, number(acl) + offset)
        return 1
    modelo.security.GetAce.function = invalid
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='ACE_LIMITES'):
        ntfs.inventariar(FILE)
    assert_closed(modelo)


def test_campo_sid_resolvido_nao_depende_de_nome_de_conta(modelo):
    modelo.rules = [ace(40000)]
    r = ntfs.inventariar(FILE)
    assert r['quantidade_regras'] == 1
    assert r['regras_nao_resolvidas'] == r['regras_amplas_permitindo_leitura'] == 0
    assert not any('LookupAccount' in name for name, _ in modelo.calls)
    assert_closed(modelo)


def test_todas_as_regras_amplas_sao_contadas_sem_coalescer(modelo):
    modelo.rules = [ace(tipo) for tipo in native.BROAD_TYPES]
    r = ntfs.inventariar(FILE)
    assert r['regras_amplas_permitindo_leitura'] == r['quantidade_regras'] == 5
    assert r['acesso_outro_usuario_testado'] is False
    assert_closed(modelo)


@pytest.mark.parametrize('flags', [1, 2, 4, 8, 0x80])
def test_flags_nao_interpretaveis_em_arquivo_nao_aprovam(modelo, flags):
    modelo.rules = [ace(100, flags=flags)]
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='ACE_NAO_INTERPRETAVEL'):
        ntfs.inventariar(FILE)
    assert_closed(modelo)


def test_api_ausente_nao_expoe_mensagem_arbitraria(modelo, monkeypatch):
    def missing(*args, **kwargs):
        raise AttributeError('SENTINELA_PRIVADA_NAO_EXIBIR')
    monkeypatch.setattr(C, 'WinDLL', missing)
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='SONDA_NTFS_INDISPONIVEL') as e:
        ntfs.inventariar(FILE)
    assert 'SENTINELA' not in str(e.value) and not modelo.calls


def test_estruturas_e_assinaturas_nativas_tem_larguras_win32(modelo):
    api = native.Api()
    assert C.sizeof(native.FileInfo) == 52 and C.sizeof(native.AclSize) == 12
    assert api.open.restype is C.c_void_p
    assert api.security.restype is C.c_uint32
    assert api.control.argtypes[-2] == C.POINTER(C.c_uint16)
    assert api.close.restype is C.c_int32
    assert set(native.BROAD_TYPES) == {1, 17, 27, 28, 13}


def test_so_arquivo_e_pasta_sao_consultados_com_leitura_controle(modelo):
    ntfs.inventariar(FILE)
    opened = [(a[0], a[1]) for name, a in modelo.calls if name == 'CreateFileW']
    assert opened == [('C:\\', 0x80), (r'C:\sintetico', 0x20080), (FILE, 0x20080)]
    security_handles = [a[0] for name, a in modelo.calls if name == 'GetSecurityInfo']
    assert [modelo.handles[h] for h in security_handles] == [FILE, r'C:\sintetico']
    assert modelo.closed == list(reversed(modelo.handles))


def test_falha_no_descritor_da_pasta_libera_ambos_e_todos_handles(modelo):
    original = modelo.security.GetSecurityInfo.function
    count = 0
    def falhar_segundo(*args):
        nonlocal count
        result = original(*args);count += 1
        return 5 if count == 2 else result
    modelo.security.GetSecurityInfo.function = falhar_segundo
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='LEITURA_DACL; win32=5'):
        ntfs.inventariar(FILE)
    assert len(modelo.buffers) == 2
    assert_closed(modelo)


@pytest.mark.parametrize('key,value', [('acesso_outro_usuario_testado', True),
    ('dacl_efetiva_homologada', True), ('politica_integrada_ao_escritor', True),
    ('quantidade_regras', -1), ('regras_nao_resolvidas', -1),
    ('regras_amplas_permitindo_leitura', True), ('arquivo_herda_dacl', 1),
    ('schema', 'NAO_AUTORIZADO'), ('codigo', 'APROVADO'), ('sistema_arquivos', 'DESCONHECIDO')])
def test_wrapper_mantem_rejeicao_de_contrato_incorreto(modelo, monkeypatch, key, value):
    obj = ntfs.inventariar(FILE)
    obj[key] = value
    monkeypatch.setattr(native, 'coletar', lambda _: obj)
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='SONDA_RESULTADO_INVALIDO'):
        ntfs.inventariar(FILE)


def test_wrapper_preserva_campo_nao_resolvidas_sem_reduzir_a_zero(modelo, monkeypatch):
    obj = ntfs.inventariar(FILE)
    obj['regras_nao_resolvidas'] = 1
    monkeypatch.setattr(native, 'coletar', lambda _: obj)
    r = ntfs.inventariar(FILE)
    assert r['regras_nao_resolvidas'] == 1 and r['dacl_efetiva_homologada'] is False


def test_tipo_sistema_arquivos_desconhecido_nao_aprova(modelo):
    modelo.fs = 'SISTEMA_NAO_RECONHECIDO'
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='VOLUME_TIPO'):
        ntfs.inventariar(FILE)
    assert_closed(modelo)


@pytest.mark.parametrize('drive', [0, 1, 2, 4, 5, 6])
def test_unidade_nao_local_fixa_nao_abre_entrada(modelo, drive):
    modelo.drive_type = drive
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='VOLUME_NAO_LOCAL_FIXO'):
        ntfs.inventariar(FILE)
    assert not modelo.handles and not modelo.buffers


def test_raiz_dos_redirecionada_falha_sem_ler_dacl(modelo):
    modelo.redirected = True
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='RAIZ_REDIRECIONADA'):
        ntfs.inventariar(FILE)
    assert not modelo.buffers
    assert_closed(modelo)


@pytest.mark.parametrize('path', [r'C:\sintetico', FILE])
def test_volume_divergente_dos_handles_nao_aprova(modelo, path):
    modelo.other_volume = path
    with pytest.raises(ntfs.EvidenciaInsuficiente, match='VOLUME_DIVERGENTE'):
        ntfs.inventariar(FILE)
    assert not modelo.buffers
    assert_closed(modelo)
