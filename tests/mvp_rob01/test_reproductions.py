import asyncio
from pathlib import Path
import threading

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.datastructures import FormData

from conversor.web import ephemeral as ep
from conversor.web.demo import documentos_demo
from tests.web.test_classic_local import boot, ORIGIN
from tests.web.test_ephemeral import Clock


@pytest.fixture
def client(tmp_path):
    app=ep.criar_app_efemero(area_temporaria=tmp_path,relogio=Clock())
    with TestClient(app,base_url=ORIGIN) as c:
        boot(c);yield c


def post(c):
    return c.post('/api/conversoes',data={'data_ref':'2026-10-21','modo':'A'},
        files={k:(k,v)for k,v in documentos_demo().items()})


def free_slots(runtime):
    count=0
    while count<2 and runtime.slots.acquire(False):count+=1
    for _ in range(count):runtime.slots.release()
    return count


def test_cancelar_worker_nao_retem_resultado_sem_destinatario(client,monkeypatch):
    runtime=client.app.state.ciclo;started=threading.Event();release=threading.Event();done=threading.Event()
    original=ep.analisar;processar=runtime.processar
    def blocking(*args,destino,**kw):
        Path(destino,'intermediario_sintetico.json').write_text('{}',encoding='utf-8');started.set()
        assert release.wait(8);return original(*args,destino=destino,**kw)
    def terminado(*a,**kw):
        try:return processar(*a,**kw)
        finally:done.set()
    monkeypatch.setattr(ep,'analisar',blocking);monkeypatch.setattr(runtime,'processar',terminado)
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),base_url=ORIGIN,
                cookies=dict(client.cookies),headers=dict(client.headers)) as remote:
            pending=asyncio.create_task(remote.post('/api/conversoes',data={'data_ref':'2026-10-21','modo':'A'},
                files={k:(k,v)for k,v in documentos_demo().items()}))
            try:
                assert await asyncio.to_thread(started.wait,5)
                pending.cancel()
                with pytest.raises(asyncio.CancelledError):await pending
                assert list(runtime.root.iterdir()) and free_slots(runtime)==1
            finally:
                release.set();assert await asyncio.to_thread(done.wait,8)
    asyncio.run(run())
    assert not runtime.results
    assert not list(runtime.root.iterdir()) and free_slots(runtime)==2


def test_cancelar_identificacao_mantem_slot_ate_fim_do_worker(client,monkeypatch):
    runtime=client.app.state.ciclo;started=threading.Event();release=threading.Event();done=threading.Event();original=runtime.administracao.criar
    def blocking(*a,**kw):
        started.set()
        try:
            assert release.wait(8);return original(*a,**kw)
        finally:done.set()
    monkeypatch.setattr(runtime.administracao,'criar',blocking)
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),base_url=ORIGIN,cookies=dict(client.cookies),headers=dict(client.headers)) as remote:
            task=asyncio.create_task(remote.post('/api/identificar',files={'inadimplencia':('ficticio.pdf',documentos_demo()['inadimplencia'])}))
            try:
                assert await asyncio.to_thread(started.wait,5);task.cancel()
                with pytest.raises(asyncio.CancelledError):await task
                assert free_slots(runtime)==1
            finally:release.set();assert await asyncio.to_thread(done.wait,8)
    asyncio.run(run())


def test_limpeza_pendente_nao_se_executa_com_lock_de_estado(client):
    runtime=client.app.state.ciclo;started=threading.Event();release=threading.Event();done=threading.Event()
    class Pendente(ep.tempfile.TemporaryDirectory):
        def cleanup(self):
            started.set();assert release.wait(8);return super().cleanup()
    d=Pendente(prefix='conversao-',dir=runtime.root)
    if hasattr(runtime,'_registrar_diretorio'):runtime._registrar_diretorio(d)
    runtime.pendentes.append(d)
    action=getattr(runtime,'retomar_limpezas',runtime.limpar)
    def run():
        try:action()
        finally:done.set()
    t=threading.Thread(target=run);t.start()
    try:
        assert started.wait(5)
        acquired=runtime.lock.acquire(False)
        if acquired:runtime.lock.release()
        assert acquired
    finally:release.set();assert done.wait(8);t.join()


def test_orcamento_inclui_resumo_sem_truncar_payload(client,monkeypatch):
    runtime=client.app.state.ciclo;one=post(client);assert one.status_code==200
    r=runtime.results[one.json()['id']];budget=len(r.excel or b'')+len(r.detalhes)+1
    assert len(str(r.resumo))>1
    assert client.delete('/api/conversoes/'+one.json()['id']).status_code==200
    monkeypatch.setattr(ep,'MAX_CACHE',budget)
    response=post(client)
    assert response.status_code==503
    assert response.json()['detail']=='LIMITE_DE_RESULTADOS_APAGUE_OU_AGUARDE'
    assert not runtime.results and not list(runtime.root.iterdir())


def test_falha_no_close_do_formulario_libera_slot_nao_agendado(client,monkeypatch):
    original=FormData.close
    async def fail(self):
        await original(self);raise OSError('DETALHE_SINTETICO_PRIVADO')
    monkeypatch.setattr(FormData,'close',fail)
    response=post(client)
    assert response.status_code==500 and 'DETALHE_SINTETICO_PRIVADO'not in response.text
    assert free_slots(client.app.state.ciclo)==2


def test_limpeza_recusa_diretorio_substituido_no_mesmo_caminho(client):
    runtime=client.app.state.ciclo
    directory=ep.tempfile.TemporaryDirectory(prefix='conversao-',dir=runtime.root)
    if hasattr(runtime,'_registrar_diretorio'):runtime._registrar_diretorio(directory)
    path=Path(directory.name);original=runtime.root/'original_sintetico_preservado'
    path.rename(original);path.mkdir();marker=path/'sentinela_sintetica.txt';marker.write_bytes(b'NAO_APAGAR')
    try:
        try:
            action=getattr(runtime,'_limpar_diretorio',lambda d:d.cleanup());action(directory)
        except OSError:pass
        assert marker.read_bytes()==b'NAO_APAGAR'
    finally:
        if path.exists():path.rename(runtime.root/'substituto_sintetico_preservado')
        original.rename(path)
        action=getattr(runtime,'_limpar_diretorio',lambda d:d.cleanup());action(directory)
