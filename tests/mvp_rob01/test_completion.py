"""Falhas tratadas e capacidade compartilhada, somente entradas sintéticas."""
import asyncio
from pathlib import Path
import threading

import httpx
import pytest

from conversor.web import ephemeral as ep
from conversor.web.demo import documentos_demo
from tests.web.test_classic_local import ORIGIN
from .test_reproductions import client, free_slots, post


def test_identificacao_e_conversao_compartilham_dois_workers(client,monkeypatch):
    runtime=client.app.state.ciclo;conversion=threading.Event();identification=threading.Event();release=threading.Event()
    analisar=ep.analisar;criar=runtime.administracao.criar
    def convert(*a,**kw):conversion.set();assert release.wait(8);return analisar(*a,**kw)
    def identify(*a,**kw):identification.set();assert release.wait(8);return criar(*a,**kw)
    monkeypatch.setattr(ep,'analisar',convert);monkeypatch.setattr(runtime.administracao,'criar',identify)
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),base_url=ORIGIN,cookies=dict(client.cookies),headers=dict(client.headers)) as c:
            one=asyncio.create_task(c.post('/api/conversoes',data={'data_ref':'2026-10-21','modo':'A'},files={k:(k,v) for k,v in documentos_demo().items()}))
            two=asyncio.create_task(c.post('/api/identificar',files={'inadimplencia':('sintetico.pdf',documentos_demo()['inadimplencia'])}))
            try:
                assert await asyncio.to_thread(conversion.wait,5) and await asyncio.to_thread(identification.wait,5)
                assert free_slots(runtime)==0
                assert (await c.post('/api/identificar',files={'inadimplencia':('sintetico.pdf',documentos_demo()['inadimplencia'])})).status_code==503
            finally:release.set()
            assert [r.status_code for r in await asyncio.gather(one,two)]==[200,200]
    asyncio.run(run());assert free_slots(runtime)==2 and not list(runtime.root.iterdir())


def test_falha_de_leitura_de_xlsx_nao_publica_nem_expoe_caminho(client,monkeypatch):
    original=Path.read_bytes
    def deny(path):
        if path.name=='TESTE_LOCAL_NAO_IMPORTAR.xlsx':raise PermissionError('CAMINHO_PRIVADO_SINTETICO')
        return original(path)
    monkeypatch.setattr(Path,'read_bytes',deny)
    result=post(client);runtime=client.app.state.ciclo
    assert result.status_code==422 and result.json()['detail']=='DOCUMENTO_NAO_CONVERTIDO_COM_SEGURANCA'
    assert 'PRIVADO' not in result.text and not runtime.results and not runtime.pendentes
    assert not list(runtime.root.iterdir()) and free_slots(runtime)==2


def test_identificacao_cancelada_descarta_contexto_apos_worker(client,monkeypatch):
    runtime=client.app.state.ciclo;start=threading.Event();release=threading.Event();done=threading.Event()
    original=runtime.identificar;criar=runtime.administracao.criar
    def block(*a,**kw):start.set();assert release.wait(8);return criar(*a,**kw)
    def finish(*a,**kw):
        try:return original(*a,**kw)
        finally:done.set()
    monkeypatch.setattr(runtime.administracao,'criar',block);monkeypatch.setattr(runtime,'identificar',finish)
    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app),base_url=ORIGIN,cookies=dict(client.cookies),headers=dict(client.headers)) as c:
            task=asyncio.create_task(c.post('/api/identificar',files={'inadimplencia':('sintetico.pdf',documentos_demo()['inadimplencia'])}))
            try:
                assert await asyncio.to_thread(start.wait,5);task.cancel()
                with pytest.raises(asyncio.CancelledError):await task
            finally:release.set();assert await asyncio.to_thread(done.wait,8)
    asyncio.run(run());assert not runtime.administracao.contextos and free_slots(runtime)==2


def test_retentativas_limitadas_rotacionam_e_shutdown_tenta_todos(client):
    runtime=client.app.state.ciclo;calls=[];deny=[True]
    class Locked(ep.tempfile.TemporaryDirectory):
        def cleanup(self):
            calls.append(self)
            if deny[0]:raise PermissionError('SINTETICO')
            return super().cleanup()
    directories=[Locked(prefix='conversao-',dir=runtime.root) for _ in range(3)]
    for d in directories:runtime._registrar_diretorio(d)
    runtime.pendentes.extend(directories)
    try:
        runtime.retomar_limpezas();assert calls==directories[:2]
        runtime.retomar_limpezas();assert calls[2:]==[directories[2],directories[0]]
        with pytest.raises(RuntimeError,match='LIMPEZA_TEMPORARIA_PENDENTE'):runtime.encerrar()
        assert len(calls)==7 and len(runtime.pendentes)==3
    finally:deny[0]=False;runtime.encerrar()
    assert not runtime.pendentes and not runtime.root.exists()
