"""Leitura por handles em modelo de memória, sem consulta Windows real."""
import ctypes as C
from types import SimpleNamespace
import pytest
from tools.aud_cpf_03_dacl01.passivo import Nativo, EscopoIndisponivel
from tools.exp04_win import ntfs_native as native
from tools.exp04_win.test_ntfs_native import Modelo, Fn, FILE, assert_closed


@pytest.fixture
def reader(monkeypatch):
    m=Modelo();m.data=b'{"documento_real":false}'
    original=m.kernel.GetFileInformationByHandle.function
    def info(h,target):
        result=original(h,target)
        if m.handles.get(h)==FILE:
            C.cast(target,C.POINTER(native.FileInfo)).contents.size_low=len(m.data)
        return result
    m.kernel.GetFileInformationByHandle.function=info
    def read(h,buf,limit,out,overlapped):
        assert overlapped is None and limit==257
        C.memmove(buf,m.data,len(m.data));C.cast(out,C.POINTER(C.c_uint32))[0]=len(m.data)
        return 1
    m.kernel.ReadFile=Fn(read)
    # O leitor pede READ_DATA, mas não solicita escrita/DELETE/WRITE_DAC.
    original_open=m.kernel.CreateFileW.function
    def open_(path,access,*args):
        assert access in (0x80,0x81)
        return original_open(path,0x80,*args)
    m.kernel.CreateFileW.function=open_
    monkeypatch.setattr(native,'_windows',lambda:True)
    monkeypatch.setattr(C,'WinDLL',m.load,raising=False)
    monkeypatch.setattr(C,'get_last_error',lambda:m.error,raising=False)
    return m


def test_leitura_limitada_somente_do_objeto_fixado(reader):
    assert Nativo().ler(FILE,256)==reader.data
    assert_closed(reader)


def test_leitura_oversize_recusada_antes_de_ler(reader):
    reader.data=b'x'*257
    with pytest.raises(EscopoIndisponivel):Nativo().ler(FILE,256)
    assert_closed(reader)


def test_falha_de_leitura_fecha_handles(reader):
    reader.kernel.ReadFile.function=lambda *args:0
    with pytest.raises(EscopoIndisponivel):Nativo().ler(FILE,256)
    assert_closed(reader)


def test_link_nunca_e_percorrido_pelo_leitor(reader):
    reader.reparse_at=FILE
    with pytest.raises(Exception):Nativo().ler(FILE,256)
    assert_closed(reader)


def test_sem_windows_nao_abre_arquivo(monkeypatch):
    monkeypatch.setattr(native,'_windows',lambda:False)
    with pytest.raises(EscopoIndisponivel):Nativo().ler(FILE,256)
