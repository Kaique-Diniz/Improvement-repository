import asyncio
import gc
from pathlib import Path
import threading
import weakref

import pytest
from fastapi import HTTPException

from conversor.web import ephemeral as ep
from .test_reproductions import client, free_slots, post


@pytest.mark.parametrize('failures',[1,3])
def test_limpeza_falha_e_recupera_somente_seu_diretorio(client,monkeypatch,failures):
    runtime=client.app.state.ciclo;original=ep.tempfile.TemporaryDirectory;left=[failures]
    sibling=runtime.root.parent/'conversor-efemero-alheio-sintetico';sibling.mkdir();marker=sibling/'sentinela.txt';marker.write_bytes(b'PRESERVAR')
    class Locked(original):
        def cleanup(self):
            if Path(self.name).parent==runtime.root and left[0]:left[0]-=1;raise PermissionError('CAMINHO_PRIVADO_SINTETICO')
            return super().cleanup()
    monkeypatch.setattr(ep.tempfile,'TemporaryDirectory',Locked)
    r=post(client)
    assert r.status_code==500 and r.json()['detail']=='LIMPEZA_TEMPORARIA_PENDENTE'
    assert 'PRIVADO'not in r.text and runtime.pendentes and not runtime.results
    for _ in range(failures+1):runtime.retomar_limpezas()
    assert not runtime.pendentes and not list(runtime.root.iterdir())
    assert marker.read_bytes()==b'PRESERVAR'


def test_falha_persistente_roda_lote_e_nao_esquece_referencia(client,monkeypatch):
    runtime=client.app.state.ciclo;original=ep.tempfile.TemporaryDirectory;deny=[True]
    class Locked(original):
        def cleanup(self):
            if Path(self.name).parent==runtime.root and deny[0]:raise PermissionError('SINTETICO')
            return super().cleanup()
    monkeypatch.setattr(ep.tempfile,'TemporaryDirectory',Locked)
    try:
        assert post(client).status_code==500
        first=runtime.pendentes[0]
        for _ in range(3):runtime.retomar_limpezas()
        assert runtime.pendentes==[first] and Path(first.name).is_dir()
        # Nova conversão pode terminar quando só a limpeza antiga continua falhando.
        original_cleanup=Locked.cleanup
        def only_old(self):
            if self is first and deny[0]:raise PermissionError('SINTETICO')
            return original.cleanup(self)
        monkeypatch.setattr(Locked,'cleanup',only_old)
        assert post(client).status_code==200 and runtime.pendentes==[first]
        assert free_slots(runtime)==2
    finally:deny[0]=False;runtime.retomar_limpezas(encerrar=True)
    assert not runtime.pendentes


def test_coletor_de_metadados_nao_bloqueia_em_IO_pendente(client,monkeypatch):
    runtime=client.app.state.ciclo;entered=threading.Event();release=threading.Event();root=runtime.root
    class Pending(ep.tempfile.TemporaryDirectory):
        def cleanup(self):entered.set();assert release.wait(8);return super().cleanup()
    d=Pending(prefix='conversao-',dir=root);runtime._registrar_diretorio(d);runtime.pendentes.append(d)
    t=threading.Thread(target=runtime.retomar_limpezas);t.start()
    try:
        assert entered.wait(5)
        r=post(client);assert r.status_code==200
        runtime.relogio.now+=ep.RETENCAO+1;runtime.limpar()
        assert not runtime.results
        assert Path(d.name).exists()
    finally:release.set();t.join(8);assert not t.is_alive()
    assert not runtime.pendentes


def test_shutdown_com_falha_persistente_nao_declara_descarte(client,monkeypatch):
    runtime=client.app.state.ciclo;original=ep.tempfile.TemporaryDirectory;deny=[True]
    class Locked(original):
        def cleanup(self):
            if Path(self.name).parent==runtime.root and deny[0]:raise PermissionError('SINTETICO')
            return super().cleanup()
    monkeypatch.setattr(ep.tempfile,'TemporaryDirectory',Locked)
    assert post(client).status_code==500
    try:
        with pytest.raises(RuntimeError,match='LIMPEZA_TEMPORARIA_PENDENTE'):runtime.encerrar()
        assert runtime.pendentes and runtime.root.exists()
    finally:deny[0]=False;runtime.encerrar()
    assert not runtime.pendentes and not runtime.root.exists()


def test_reparse_simulado_na_recuperacao_e_recusado(client,monkeypatch):
    runtime=client.app.state.ciclo;d=ep.tempfile.TemporaryDirectory(prefix='conversao-',dir=runtime.root);runtime._registrar_diretorio(d)
    original=runtime._assinatura_diretorio
    def deny(path):
        if Path(path)==Path(d.name):raise OSError('LIMPEZA_TEMPORARIA_PENDENTE')
        return original(path)
    try:
        monkeypatch.setattr(runtime,'_assinatura_diretorio',deny)
        with pytest.raises(OSError):runtime._limpar_diretorio(d)
        assert Path(d.name).is_dir()
    finally:monkeypatch.setattr(runtime,'_assinatura_diretorio',original);runtime._limpar_diretorio(d)


def test_link_interno_nao_apaga_sentinela_externa(tmp_path,client):
    runtime=client.app.state.ciclo;d=ep.tempfile.TemporaryDirectory(prefix='conversao-',dir=runtime.root);runtime._registrar_diretorio(d)
    external=tmp_path/'alvo_sintetico';external.mkdir();marker=external/'sentinela';marker.write_bytes(b'PRESERVAR')
    try:
        try:(Path(d.name)/'link_sintetico').symlink_to(external,target_is_directory=True)
        except OSError as e:
            if getattr(e,'winerror',None)==1314:pytest.skip('ROB01_SYMLINK_SEM_PRIVILEGIO_1314; controle nativo NAO_VALIDADO')
            raise
        runtime._limpar_diretorio(d)
        assert marker.read_bytes()==b'PRESERVAR'
    finally:
        if Path(d.name).exists():runtime._limpar_diretorio(d)


@pytest.mark.parametrize('ending',['descarte','expiracao','logout'])
def test_referencias_cache_liberadas_sem_promessa_de_apagamento_RAM(client,ending):
    runtime=client.app.state.ciclo;r=post(client);id_=r.json()['id'];cached=runtime.results[id_];ref=weakref.ref(cached);del cached
    if ending=='descarte':assert client.delete('/api/conversoes/'+id_).status_code==200
    if ending=='expiracao':runtime.relogio.now+=ep.RETENCAO+1;runtime.limpar()
    if ending=='logout':runtime.sair(client.cookies.get('conversor_session'))
    gc.collect();assert not runtime.results and ref() is None


def test_limite_exato_inclui_resumo_e_ativos_nao_sao_excluidos(client,monkeypatch):
    runtime=client.app.state.ciclo;first=post(client);id_=first.json()['id'];r=runtime.results[id_]
    total=len(r.excel or b'')+len(r.detalhes)+r.resumo_tamanho
    assert r.resumo_tamanho>0
    assert client.delete('/api/conversoes/'+id_).status_code==200
    monkeypatch.setattr(ep,'MAX_CACHE',total)
    second=post(client);assert second.status_code==200
    id_=second.json()['id'];owner=client.cookies.get('conversor_session')
    content=runtime.adquirir_download(id_,owner)
    assert runtime.apagar(id_,owner) and id_ in runtime.results
    assert post(client).status_code==503
    assert content and runtime.results[id_].ativos==1
    runtime.liberar_download(id_);assert id_ not in runtime.results
