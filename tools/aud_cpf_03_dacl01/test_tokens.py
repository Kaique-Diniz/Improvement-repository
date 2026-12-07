"""APIs de token simuladas; não consulta identidades do computador."""
import ctypes as C
import struct
from types import SimpleNamespace
import pytest

from tools.aud_cpf_03_dacl01 import tokens
from tools.exp04_win.test_ntfs_native import Fn, put, number


SID = b'\x01\x01'+b'\0'*6+struct.pack('<I',777)
NAMES = ('SeChangeNotifyPrivilege','SeShutdownPrivilege','SeUndockPrivilege',
    'SeIncreaseWorkingSetPrivilege','SeTimeZonePrivilege')


class Modelo:
    def __init__(self):
        self.calls=[];self.closed=[];self.error=0;self.fail=None
        self.groups=[(11,0)];self.privileges=[(1,0)];self.elevated=0;self.token_type=1
        self.impersonation=False;self.bad_sid=False;self.bad_length=False
        self.probe_errors={20:24};self.info_fail={};self.return_lengths={};self.write_limits={}
        self.kernel=SimpleNamespace(**{n:Fn(lambda *a,name=n:self.run(name,*a))for n in
            ['GetCurrentProcess','GetCurrentThread','CloseHandle']})
        self.security=SimpleNamespace(**{n:Fn(lambda *a,name=n:self.run(name,*a))for n in
            ['OpenProcessToken','OpenThreadToken','GetTokenInformation','IsValidSid','GetLengthSid',
             'IsWellKnownSid','LookupPrivilegeValueW']})
    def load(self,name,**kw):
        assert kw=={'use_last_error':True}
        return {'kernel32':self.kernel,'advapi32':self.security}[name]
    def data(self,kind,base):
        if kind==1:
            offset=C.sizeof(tokens.SidAttributes)
            item=tokens.SidAttributes(base+offset,0)
            data=bytes(item)+(b'\x01\xff'+SID[2:]if self.bad_sid else SID)
            return data
        if kind==2:
            offset=tokens.GroupHeader.groups.offset
            end=offset+len(self.groups)*C.sizeof(tokens.SidAttributes)
            data=bytearray(end+len(self.groups)*12);struct.pack_into('<I',data,0,len(self.groups))
            for index,(tag,flags) in enumerate(self.groups):
                raw=bytes(tokens.SidAttributes(base+end+index*12,flags))
                start=offset+index*C.sizeof(tokens.SidAttributes);data[start:start+len(raw)]=raw
                data[end+index*12:end+(index+1)*12]=SID[:8]+struct.pack('<I',tag)
            return bytes(data)
        if kind==3:
            return struct.pack('<I',len(self.privileges))+b''.join(struct.pack('<IiI',low,0,flags)for low,flags in self.privileges)
        assert kind in (20,8)
        return struct.pack('<I',self.elevated) if kind==20 else struct.pack('<i',self.token_type)
    def run(self,name,*a):
        self.calls.append((name,a))
        if name==self.fail:
            self.error=5
            if name=='CloseHandle':self.closed.append(number(a[0]))
            return 0
        if name=='GetCurrentProcess':return C.c_void_p(-1).value
        if name=='GetCurrentThread':return C.c_void_p(-2).value
        if name=='CloseHandle':self.closed.append(number(a[0]));return 1
        if name=='OpenThreadToken':
            assert a[1:3]==(8,1)
            if self.impersonation:put(a[3],C.c_void_p,66);return 1
            self.error=1008;return 0
        if name=='OpenProcessToken':
            assert a[1]==8;put(a[2],C.c_void_p,55);return 1
        if name=='GetTokenInformation':
            kind=a[1];base=0 if a[2]is None else C.cast(a[2],C.c_void_p).value;data=self.data(kind,base)
            put(a[4],tokens.U32,self.return_lengths.get(kind,len(data)+(1 if self.bad_length and a[2]is not None else 0)))
            if a[2]is None:self.error=self.probe_errors.get(kind,122);return 0
            if kind in self.info_fail:self.error=self.info_fail[kind];return 0
            assert a[3]>=len(data), 'BUFFER_INSUFICIENTE_NO_MODELO'
            size=self.write_limits.get(kind,len(data))
            C.memmove(a[2],data,size);return 1
        if name=='IsValidSid':return 1
        if name=='GetLengthSid':return 12
        if name=='IsWellKnownSid':return int(int.from_bytes(C.string_at(number(a[0])+8,4),'little')==a[1])
        if name=='LookupPrivilegeValueW':
            assert a[0]is None
            luid=tokens.Luid(NAMES.index(a[1])+1,0);C.memmove(a[2],C.byref(luid),C.sizeof(luid));return 1
        raise AssertionError('API_NAO_PREVISTA')


@pytest.fixture
def modelo(monkeypatch):
    m=Modelo()
    monkeypatch.setattr(tokens,'os',SimpleNamespace(name='nt'))
    monkeypatch.setattr(tokens,'sys',SimpleNamespace(platform='win32'))
    monkeypatch.setattr(C,'WinDLL',m.load,raising=False)
    monkeypatch.setattr(C,'get_last_error',lambda:m.error,raising=False)
    return m


def test_token_atual_so_query_sem_sid_no_resumo(modelo):
    t=tokens.atual()
    assert t.sid==SID and t.interativo and t.primario and t.bypass_travessia
    assert not t.elevado and not t.administrador and not t.privilegios_especiais
    assert 'sid'not in t.resumo()and SID.hex()not in repr(t)
    assert modelo.closed==[55]
    assert all(not n.startswith(('Set','Adjust','CreateProcess','Logon'))for n,_ in modelo.calls)


@pytest.mark.parametrize('kind',['administrador','deny-only','elevado','privilegio-desabilitado','servico','nao-interativo','impersonation-type'])
def test_sinais_nao_sao_omitidos_por_filtro_uac_ou_flags(modelo,kind):
    if kind in ('administrador','deny-only'):modelo.groups.append((26,16 if kind=='deny-only' else 4))
    elif kind=='elevado':modelo.elevated=1
    elif kind=='privilegio-desabilitado':modelo.privileges.append((999,0))
    elif kind=='servico':modelo.groups.append((12,0))
    elif kind=='nao-interativo':modelo.groups=[]
    else:modelo.token_type=2
    t=tokens.atual()
    assert t.administrador or t.elevado or t.privilegios_especiais or t.servico or not t.interativo or not t.primario
    assert modelo.closed==[55]


def test_impersonacao_atual_bloqueia_sem_prosseguir(modelo):
    modelo.impersonation=True
    with pytest.raises(tokens.TokenIndisponivel):tokens.atual()
    assert modelo.closed==[66]
    assert not any(n=='OpenProcessToken'for n,_ in modelo.calls)


@pytest.mark.parametrize('api',['OpenProcessToken','OpenThreadToken','GetTokenInformation','IsValidSid',
    'GetLengthSid','LookupPrivilegeValueW','CloseHandle'])
def test_falhas_de_token_nao_produzem_identidade(modelo,api):
    modelo.fail=api
    with pytest.raises(tokens.TokenIndisponivel,match='TOKEN_ATUAL_NAO_VERIFICADO'):tokens.atual()
    if api not in ('OpenProcessToken','OpenThreadToken'):assert modelo.closed==[55]


@pytest.mark.parametrize('field',['bad_sid','bad_length'])
def test_estruturas_incompletas_nao_viram_sid_verificado(modelo,field):
    setattr(modelo,field,True)
    with pytest.raises(tokens.TokenIndisponivel):tokens.atual()
    assert modelo.closed==[55]


def test_privilegio_removido_nao_e_marcado_como_disponivel(modelo):
    modelo.privileges.append((999,4))
    assert not tokens.atual().privilegios_especiais


def test_linux_nao_consulta_identidade_windows(monkeypatch):
    monkeypatch.setattr(tokens,'os',SimpleNamespace(name='posix'))
    with pytest.raises(tokens.TokenIndisponivel):tokens.atual()


@pytest.mark.parametrize('kind', [20, 8])
def test_classe_fixa_recebe_buffer_tipado_quatro_bytes_sem_sondagem(modelo, kind):
    t = tokens.atual()
    requests = [a for name, a in modelo.calls if name == 'GetTokenInformation' and a[1] == kind]
    assert len(requests) == 1
    args = requests[0]
    expected_type = tokens.TokenElevation if kind == 20 else tokens.TokenType
    assert isinstance(args[2]._obj, expected_type)
    assert args[2] is not None and args[3] == C.sizeof(expected_type) == 4
    assert t.primario and not t.elevado
    assert modelo.closed == [55]


@pytest.mark.parametrize('kind', [20, 8])
@pytest.mark.parametrize('error', [5, 24, 122])
def test_falha_da_consulta_fixa_recusa_sem_fallback_ou_identidade(modelo, kind, error):
    modelo.info_fail[kind] = error
    with pytest.raises(tokens.TokenIndisponivel, match='^TOKEN_ATUAL_NAO_VERIFICADO$'):
        tokens.atual()
    requests = [a for name, a in modelo.calls if name == 'GetTokenInformation' and a[1] == kind]
    assert len(requests) == 1 and requests[0][2] is not None and requests[0][3] == 4
    assert modelo.closed == [55]


@pytest.mark.parametrize('kind', [20, 8])
@pytest.mark.parametrize('returned', [0, 1, 3, 5, 8, 0xFFFFFFFF])
def test_comprimento_fixo_incorreto_nao_e_interpretado(modelo, kind, returned):
    modelo.return_lengths[kind] = returned
    with pytest.raises(tokens.TokenIndisponivel):
        tokens.atual()
    assert modelo.closed == [55]


@pytest.mark.parametrize('kind', [20, 8])
def test_estrutura_fixa_truncada_e_recusada(modelo, kind):
    modelo.write_limits[kind] = 2
    modelo.return_lengths[kind] = 2
    with pytest.raises(tokens.TokenIndisponivel):
        tokens.atual()
    assert modelo.closed == [55]


@pytest.mark.parametrize('value', [-1, 0, 3, 0x7FFFFFFF])
def test_tipo_de_token_desconhecido_nao_produz_identidade(modelo, value):
    modelo.token_type = value
    with pytest.raises(tokens.TokenIndisponivel):
        tokens.atual()
    assert modelo.closed == [55]


@pytest.mark.parametrize('value', [1, 2, 0x80000000, 0xFFFFFFFF])
def test_elevacao_dword_nao_zero_e_preservada_sem_mascaramento(modelo, value):
    modelo.elevated = value
    assert tokens.atual().elevado is True
    assert modelo.closed == [55]


@pytest.mark.parametrize('kind', [1, 2, 3])
def test_consultas_dinamicas_preservam_duas_chamadas_e_tamanho_exato(modelo, kind):
    tokens.atual()
    calls = [a for name, a in modelo.calls if name == 'GetTokenInformation' and a[1] == kind]
    assert len(calls) == 2
    assert calls[0][2] is None and calls[0][3] == 0
    assert calls[1][2] is not None and calls[1][3] == len(modelo.data(kind, 0))
    assert modelo.closed == [55]


@pytest.mark.parametrize('kind', [1, 2, 3])
def test_bad_length_nao_e_aceito_indiscriminadamente_em_classes_dinamicas(modelo, kind):
    modelo.probe_errors[kind] = 24
    with pytest.raises(tokens.TokenIndisponivel):
        tokens.atual()
    calls = [a for name, a in modelo.calls if name == 'GetTokenInformation' and a[1] == kind]
    assert len(calls) == 1 and calls[0][2] is None
    assert modelo.closed == [55]


@pytest.mark.parametrize('kind', ['tipo-impersonacao', 'elevado', 'administrador', 'deny-only'])
def test_token_consultado_nao_e_promovido_a_elegivel_pelo_preflight(modelo, kind):
    from tools.aud_cpf_03_dacl01.preflight import diagnosticar
    if kind == 'tipo-impersonacao':
        modelo.token_type = 2
    elif kind == 'elevado':
        modelo.elevated = 1
    else:
        modelo.groups.append((26, 16 if kind == 'deny-only' else 4))
    backend = SimpleNamespace(windows=lambda: True, identidade=tokens.atual)
    out = diagnosticar('AREA_NAO_DEVE_SER_ABERTA', _backend=backend)
    assert out['ambiente'] == 'MODELO'
    assert out['codigo'] == 'TOKEN_FORA_DO_CENARIO_PADRAO'
    assert out['estado'] == 'BLOQUEADO' and out['pre_requisitos_locais_conferidos'] is False
    assert out['portao_B_autorizado'] is False and out['dacl_efetiva_homologada'] is False
    assert modelo.closed == [55]


@pytest.mark.parametrize('kind', [20, 8])
def test_falha_fixa_nao_divulga_sid_nem_erro_privado_e_fecha_handle(modelo, kind):
    modelo.info_fail[kind] = 5
    with pytest.raises(tokens.TokenIndisponivel) as error:
        tokens.atual()
    assert str(error.value) == 'TOKEN_ATUAL_NAO_VERIFICADO'
    assert SID.hex() not in repr(error.value) and str(SID) not in repr(error.value)
    assert modelo.closed == [55]
    assert all(not n.startswith(('Set', 'Adjust', 'CreateProcess', 'Logon')) for n, _ in modelo.calls)


def test_falha_de_fechamento_apos_consultas_fixas_invalida_identidade(modelo):
    modelo.fail = 'CloseHandle'
    with pytest.raises(tokens.TokenIndisponivel):
        tokens.atual()
    assert {a[1] for n, a in modelo.calls if n == 'GetTokenInformation'} == {1, 2, 3, 8, 20}
    assert modelo.closed == [55]


def test_falha_de_api_nao_vira_identidade_padrao_no_preflight(modelo):
    from tools.aud_cpf_03_dacl01.preflight import diagnosticar
    modelo.info_fail[20] = 24
    out = diagnosticar('AREA_NAO_DEVE_SER_ABERTA', _backend=SimpleNamespace(
        windows=lambda: True, identidade=tokens.atual))
    assert out['codigo'] == 'EVIDENCIA_INSUFICIENTE'
    assert out['pre_requisitos_locais_conferidos'] is False
    assert 'identidade_atual_verificada' not in out
    assert out['dacl_efetiva_homologada'] is False and out['portao_B_autorizado'] is False
    assert modelo.closed == [55]
