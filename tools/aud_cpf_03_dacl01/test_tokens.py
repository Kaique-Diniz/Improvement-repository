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
        return struct.pack('<I',self.elevated if kind==20 else self.token_type)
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
            kind=a[1];base=0 if a[2]is None else C.addressof(a[2]);data=self.data(kind,base)
            put(a[4],tokens.U32,len(data)+(1 if self.bad_length and a[2]is not None else 0))
            if a[2]is None:self.error=122;return 0
            C.memmove(a[2],data,len(data));return 1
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
