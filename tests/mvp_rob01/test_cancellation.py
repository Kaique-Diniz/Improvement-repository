import asyncio
from pathlib import Path
import threading

import httpx
import pytest

from conversor.web import ephemeral as ep
from conversor.web.demo import documentos_demo
from tests.web.test_classic_local import ORIGIN
from .test_reproductions import client, free_slots, post


@pytest.mark.parametrize('stage,keep', [('start',False),('body',True)])
def test_cancelamento_apos_worker_antes_ou_durante_tentativa_de_envio(client,stage,keep):
    runtime=client.app.state.ciclo
    async def run():
        ready=asyncio.Event();hold=asyncio.Event()
        async def app(scope,receive,send):
            async def intercepted(message):
                if message['type']=='http.response.'+stage:
                    ready.set();await hold.wait()
                await send(message)
            await client.app(scope,receive,intercepted)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url=ORIGIN,cookies=dict(client.cookies),headers=dict(client.headers))as c:
            task=asyncio.create_task(c.post('/api/conversoes',data={'data_ref':'2026-10-21','modo':'A'},files={k:(k,v)for k,v in documentos_demo().items()}))
            assert await asyncio.wait_for(ready.wait(),8) is True
            assert len(runtime.results)==1 and not list(runtime.root.iterdir())
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
    asyncio.run(run())
    assert bool(runtime.results)==keep
    assert free_slots(runtime)==2
    runtime.relogio.now+=ep.RETENCAO+1;runtime.limpar();assert not runtime.results


def test_cancelamento_antes_de_agendar_libera_slot(client,monkeypatch):
    runtime=client.app.state.ciclo;original=ep.FormularioMemoria.parse
    async def run():
        entered=asyncio.Event();hold=asyncio.Event()
        async def parse(self):entered.set();await hold.wait();return await original(self)
        monkeypatch.setattr(ep.FormularioMemoria,'parse',parse)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),base_url=ORIGIN,cookies=dict(client.cookies),headers=dict(client.headers))as c:
            task=asyncio.create_task(c.post('/api/conversoes',data={'data_ref':'2026-10-21','modo':'A'},files={'inadimplencia':('ficticio.pdf',documentos_demo()['inadimplencia'])}))
            await asyncio.wait_for(entered.wait(),5);assert free_slots(runtime)==1
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
    asyncio.run(run());assert free_slots(runtime)==2 and not runtime.results and not list(runtime.root.iterdir())


@pytest.mark.parametrize('kind',['download','previa'])
@pytest.mark.parametrize('end',['cancelar','expirar','logout','descartar'])
def test_resposta_ativa_preserva_bytes_e_finaliza_contador(client,kind,end):
    body=post(client).json();runtime=client.app.state.ciclo;owner=client.cookies.get('conversor_session');id_=body['id']
    if kind=='download':response=ep.DownloadTemporario(runtime,id_,runtime.adquirir_download(id_,owner))
    else:
        with runtime.lock:
            r=runtime.obter(id_,owner);r.ativos+=1;response=ep.PreviaTemporaria(runtime,id_,r.detalhes)
    async def run():
        entered=asyncio.Event();release=asyncio.Event()
        async def send(message):
            if message['type']=='http.response.body':entered.set();await release.wait()
        async def receive():return {'type':'http.request','body':b''}
        task=asyncio.create_task(response({'type':'http'},receive,send));await asyncio.wait_for(entered.wait(),5)
        if end=='expirar':runtime.relogio.now+=ep.RETENCAO+1;runtime.limpar()
        if end=='logout':runtime.sair(owner)
        if end=='descartar':assert runtime.apagar(id_,owner)
        assert runtime.results[id_].ativos==1 and response.body
        if end=='cancelar':
            task.cancel()
            with pytest.raises(asyncio.CancelledError):await task
        else:release.set();await task
    asyncio.run(run())
    assert response.body==b''
    assert id_ not in runtime.results or runtime.results[id_].ativos==0
    if end!='cancelar' or kind=='download':assert id_ not in runtime.results


@pytest.mark.parametrize('cancel_one',[False,True])
def test_duas_conversoes_terceira_e_identificacao_recusadas(client,monkeypatch,cancel_one):
    runtime=client.app.state.ciclo;all_started=threading.Event();release=threading.Event();done=threading.Event();guard=threading.Lock();counts={'start':0,'done':0};original=ep.analisar;processar=runtime.processar
    def blocking(*a,**kw):
        with guard:
            counts['start']+=1
            if counts['start']==2:all_started.set()
        assert release.wait(10);return original(*a,**kw)
    def finish(*a,**kw):
        try:return processar(*a,**kw)
        finally:
            with guard:
                counts['done']+=1
                if counts['done']==2:done.set()
    monkeypatch.setattr(ep,'analisar',blocking);monkeypatch.setattr(runtime,'processar',finish)
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),base_url=ORIGIN,cookies=dict(client.cookies),headers=dict(client.headers))as c:
            async def convert(mode):return await c.post('/api/conversoes',data={'data_ref':'2026-10-21','modo':mode},files={k:(k,v)for k,v in documentos_demo().items()})
            tasks=[asyncio.create_task(convert(m))for m in ('A','B')]
            try:
                assert await asyncio.to_thread(all_started.wait,5);assert free_slots(runtime)==0
                assert (await convert('A')).status_code==503
                assert (await c.post('/api/identificar',files={'inadimplencia':('ficticio.pdf',documentos_demo()['inadimplencia'])})).status_code==503
                if cancel_one:
                    tasks[0].cancel()
                    with pytest.raises(asyncio.CancelledError):await tasks[0]
                    assert free_slots(runtime)==0
            finally:release.set()
            responses=await asyncio.gather(*tasks,return_exceptions=True)
            assert await asyncio.to_thread(done.wait,8)
            assert sum(getattr(r,'status_code',None)==200 for r in responses)==(1 if cancel_one else 2)
    asyncio.run(run())
    assert len(runtime.results)==(1 if cancel_one else 2) and free_slots(runtime)==2
    assert not list(runtime.root.iterdir())


def test_logout_durante_processamento_recusa_publicacao(client,monkeypatch):
    runtime=client.app.state.ciclo;start=threading.Event();release=threading.Event();original=ep.analisar
    def blocking(*a,**kw):start.set();assert release.wait(8);return original(*a,**kw)
    monkeypatch.setattr(ep,'analisar',blocking)
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),base_url=ORIGIN,cookies=dict(client.cookies),headers=dict(client.headers))as c:
            task=asyncio.create_task(c.post('/api/conversoes',data={'data_ref':'2026-10-21','modo':'A'},files={k:(k,v)for k,v in documentos_demo().items()}))
            try:assert await asyncio.to_thread(start.wait,5);runtime.sair(client.cookies.get('conversor_session'))
            finally:release.set()
            assert (await task).status_code==401
    asyncio.run(run());assert not runtime.results and free_slots(runtime)==2


def test_shutdown_aguarda_worker_e_nao_publica_tardiamente(client,monkeypatch):
    runtime=client.app.state.ciclo;start=threading.Event();release=threading.Event();shutdown_done=threading.Event();shutdown_entered=threading.Event();original=ep.analisar;errors=[]
    original_shutdown=runtime.pool.shutdown
    def sinalizar(*a,**kw):shutdown_entered.set();return original_shutdown(*a,**kw)
    monkeypatch.setattr(runtime.pool,'shutdown',sinalizar)
    def blocking(*a,**kw):start.set();assert release.wait(8);return original(*a,**kw)
    monkeypatch.setattr(ep,'analisar',blocking)
    def close():
        try:runtime.encerrar()
        except Exception as e:errors.append(type(e).__name__)
        finally:shutdown_done.set()
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),base_url=ORIGIN,cookies=dict(client.cookies),headers=dict(client.headers))as c:
            task=asyncio.create_task(c.post('/api/conversoes',data={'data_ref':'2026-10-21','modo':'A'},files={k:(k,v)for k,v in documentos_demo().items()}))
            assert await asyncio.to_thread(start.wait,5)
            closer=threading.Thread(target=close);closer.start()
            try:
                # Aguardar o início real do shutdown sem sleep como prova.
                assert await asyncio.to_thread(shutdown_entered.wait,5)
                assert runtime.encerrando and not shutdown_done.is_set()
            finally:release.set()
            assert (await task).status_code==401
            assert await asyncio.to_thread(shutdown_done.wait,8);closer.join()
    asyncio.run(run());assert not errors and not runtime.root.exists() and not runtime.results


def test_cancelamento_agendado_antes_de_iniciar_analise(client,monkeypatch):
    runtime=client.app.state.ciclo;entered=threading.Event();release=threading.Event();done=threading.Event();original=runtime.processar;calls=[]
    def delayed(*a,**kw):
        entered.set()
        try:assert release.wait(8);return original(*a,**kw)
        finally:done.set()
    def nao_chamar(*a,**kw):calls.append(True);raise AssertionError('ANALISE_INDEVIDA')
    monkeypatch.setattr(runtime,'processar',delayed);monkeypatch.setattr(ep,'analisar',nao_chamar)
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),base_url=ORIGIN,cookies=dict(client.cookies),headers=dict(client.headers))as c:
            task=asyncio.create_task(c.post('/api/conversoes',data={'data_ref':'2026-10-21','modo':'A'},files={k:(k,v)for k,v in documentos_demo().items()}))
            try:
                assert await asyncio.to_thread(entered.wait,5);task.cancel()
                with pytest.raises(asyncio.CancelledError):await task
            finally:release.set();assert await asyncio.to_thread(done.wait,8)
    asyncio.run(run());assert not calls and not runtime.results and free_slots(runtime)==2
