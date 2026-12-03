"""API e contratos preservados; somente fixtures fictícias dos seis perfis."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from conversor.web import ephemeral as ep
from conversor.domain.template import COLUNAS
from tests.int02.fixtures import PERFIS, caso, homologar
from tests.web.test_classic_local import boot, ORIGIN, ADDRESS
from tests.web.test_ephemeral import Clock


@pytest.mark.parametrize('perfil', PERFIS)
@pytest.mark.parametrize('mode', ['A', 'B'])
def test_revisoes_recebidas_na_mesma_sessao_sem_novo_payload(tmp_path, monkeypatch, perfil, mode):
    c = caso(perfil, nome_cad='Pessoa Divergente Inteiramente Ficticia'); homologar(monkeypatch, [c])
    app = ep.criar_app_efemero(area_temporaria=tmp_path)
    with TestClient(app, base_url=ORIGIN) as client:
        boot(client)
        ctx = client.post('/api/identificar', files={'inadimplencia': ('enganoso.'+c.ext, c.financeiro)}).json()
        assert ctx['perfil'] == perfil
        r = client.post('/api/conversoes', data={'data_ref': str(c.ref), 'modo': mode, 'condominio': perfil, 'contexto': ctx['contexto']},
            files={'inadimplencia': ('enganoso.'+c.ext, c.financeiro), 'cadastro': ('ficticio.'+c.ext_cad, c.cadastro)})
        assert r.status_code == 200; body = r.json(); rows = body['revisao_cadastral_'+perfil]
        assert rows and all('motivo' in row and 'unidade' in row for row in rows)
        assert all(not set(row)&{'cpf','cnpj','telefone','email','endereco'} for row in rows)
        assert body['validacao_conversao']['estado'] in ('conforme','conforme_com_ressalvas')
        assert body['resumo']['dividas_efetivamente_geradas'] == 1
        assert not body['autoriza_cobranca'] and not body['permite_exportacao_operacional']
        url='/api/conversoes/'+body['id']
        assert client.get(url+'/operacional.xlsx').status_code == 409
        book=load_workbook(BytesIO(client.get(url+'/excel').content));values=list(book['Dados'].values);book.close()
        assert values[0] == COLUNAS and len(values) == 2+int(mode=='B')
        assert not values[1][2] and not any(values[1][11:24])
        assert client.get(url+'/validacao').status_code == 404


def test_enderecos_salvos_e_identidades_nao_transitam_mesmo_administrador(tmp_path, monkeypatch):
    a,b=caso('passaredo'),caso('forest_hill');homologar(monkeypatch,[a,b])
    app=ep.criar_app_efemero(area_temporaria=tmp_path)
    with TestClient(app,base_url=ORIGIN) as client:
        boot(client)
        def identify(c):return client.post('/api/identificar',files={'inadimplencia':('nome-ficticio.xlsx',c.financeiro)}).json()
        ca=identify(a);ua='/api/contextos/'+ca['contexto']+'/configuracao'
        assert client.put(ua,json={'revisao_esperada':0,'endereco':ADDRESS,'mapeamentos':[]}).status_code==200
        cb=identify(b);assert cb['administradora']==ca['administradora'] and cb['perfil']!=ca['perfil']
        assert cb['endereco'] is None
        saved=identify(a);assert saved['endereco']==ADDRESS
        client.cookies.clear();boot(client)
        assert client.get(ua).status_code==404
        assert identify(a)['endereco'] is None


def test_conflito_de_revisao_nao_sobrescreve_o_endereco(tmp_path,monkeypatch):
    c=caso('passaredo');homologar(monkeypatch,[c])
    with TestClient(ep.criar_app_efemero(area_temporaria=tmp_path),base_url=ORIGIN) as client:
        boot(client);ctx=client.post('/api/identificar',files={'inadimplencia':('ficticio.xlsx',c.financeiro)}).json()['contexto']
        url='/api/contextos/'+ctx+'/configuracao';data={'revisao_esperada':0,'endereco':ADDRESS,'mapeamentos':[]}
        assert client.put(url,json=data).status_code==200
        stale=client.put(url,json=data|{'endereco':ADDRESS|{'logradouro':'Nunca substituir automaticamente'}})
        assert stale.status_code==409 and stale.json()['detail']=='CONFIGURACAO_ALTERADA_RECARREGUE'
        assert client.get(url).json()['endereco']==ADDRESS


def test_contexto_expirado_recusa_analise_e_nao_cria_resultado(tmp_path,monkeypatch):
    c=caso('passaredo');homologar(monkeypatch,[c]);clock=Clock()
    app=ep.criar_app_efemero(area_temporaria=tmp_path,relogio=clock)
    with TestClient(app,base_url=ORIGIN) as client:
        boot(client);ctx=client.post('/api/identificar',files={'inadimplencia':('ficticio.xlsx',c.financeiro)}).json()['contexto'];clock.now+=901
        r=client.post('/api/conversoes',data={'data_ref':str(c.ref),'modo':'A','contexto':ctx,'condominio':c.perfil},files={'inadimplencia':('ficticio.xlsx',c.financeiro)})
        assert r.status_code==404 and r.json()['detail']=='CONTEXTO_INDISPONIVEL'
        assert not app.state.ciclo.results


def test_arquivo_modificado_nao_reusa_hash_contexto(tmp_path,monkeypatch):
    a=caso('passaredo');b=caso('passaredo',dias=(70,));homologar(monkeypatch,[a])
    app=ep.criar_app_efemero(area_temporaria=tmp_path)
    with TestClient(app,base_url=ORIGIN) as client:
        boot(client);ctx=client.post('/api/identificar',files={'inadimplencia':('ficticio.xlsx',a.financeiro)}).json()['contexto']
        r=client.post('/api/conversoes',data={'data_ref':str(a.ref),'modo':'A','contexto':ctx,'condominio':a.perfil},files={'inadimplencia':('ficticio.xlsx',b.financeiro)})
        assert r.status_code==409 and r.json()['detail']=='DOCUMENTO_ALTERADO_IDENTIFIQUE_NOVAMENTE'
        assert not app.state.ciclo.results


def test_Itajuba_nao_ganha_excecao_de_proveniencia(tmp_path):
    c=caso('itajuba');app=ep.criar_app_efemero(area_temporaria=tmp_path)
    with TestClient(app,base_url=ORIGIN) as client:
        boot(client)
        r=client.post('/api/conversoes',data={'data_ref':str(c.ref),'modo':'B','condominio':'itajuba'},files={'inadimplencia':('ficticio.pdf',c.financeiro),'cadastro':('ficticio.xlsx',c.cadastro)})
        assert r.status_code==422 and r.json()['detail']=='ITAJUBA_CADASTRO_IDENTIDADE_NAO_COMPROVADA'
        assert not app.state.ciclo.results


def test_interfaces_novas_sao_apenas_leitura_e_sem_sinks_ou_storage():
    root=Path(__file__).resolve().parents[2];js=(root/'src/conversor/web/static/classico.js').read_text(encoding='utf-8');html=(root/'src/conversor/web/static/classico.html').read_text(encoding='utf-8')
    for bad in ('innerHTML','insertAdjacentHTML','localStorage','sessionStorage','indexedDB','console.log'):
        assert bad not in js
    for id_ in ('identificar-novamente','revisao-motivo','revisao-busca','revisao-anterior','revisao-proxima','recuperar-resultado','recarregar-substituir','recarregar-manter'):
        assert 'id="'+id_+'"' in html
    assert 'slice(start,start+100)' in js and '.slice(0,99)' in js
    assert 'aria-live="polite"' in html and 'autocomplete="off"' in html
    assert 'aprovar cadastro' not in html.lower() and 'liberar contato' not in html.lower()
