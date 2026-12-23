"""Falhas sintéticas do armazenamento de configuração, sem dados privados."""
import json
from pathlib import Path
import subprocess

import pytest
from fastapi.testclient import TestClient

from conversor.adapters.local_addresses import RepositorioEnderecosLocais, diretorio_padrao
from conversor.domain.canonical import Endereco
from conversor.readers.text_support import ErroLeitura
from conversor.web import ephemeral as ep
from tests.web.test_classic_local import ADDRESS, ORIGIN, boot
from tests.int02.fixtures import caso, homologar
from tests.mvp_f1.test_regression import app, config, save, convert, rows
from tests.int02.test_integracao import executar, ler_saida
from tests.windows_support import criar_symlink


def persist(repo, number='1', version=0):
    return repo.salvar('auto_gestao', 'condominio_ficticio',
        Endereco(**(ADDRESS | {'numero': number})),
        versao_esperada=version, sessao_sha256='a'*64)


def test_area_exclusiva_nao_aceita_outros_documentos(tmp_path):
    (tmp_path/'DOCUMENTO_SINTETICO.txt').write_bytes(b'SENTINELA')
    with pytest.raises(ErroLeitura, match='AREA_EXCLUSIVA'):
        RepositorioEnderecosLocais(tmp_path)
    assert (tmp_path/'DOCUMENTO_SINTETICO.txt').read_bytes() == b'SENTINELA'


def test_caminho_relativo_recusado_sem_criar():
    with pytest.raises(ErroLeitura, match='ABSOLUTO'):
        RepositorioEnderecosLocais(Path('endereco-relativo'))
    assert not Path('endereco-relativo').exists()


@pytest.mark.parametrize('tipo', ['git_danificado', 'bare', 'nuvem'])
def test_destinos_inadequados_recusados(tmp_path, tipo):
    if tipo == 'git_danificado':
        (tmp_path/'.git').mkdir()  # HEAD ausente continua sendo metadado Git.
        target = tmp_path/'config'
    elif tipo == 'bare':
        (tmp_path/'HEAD').write_text('ref: refs/heads/main\n'); (tmp_path/'objects').mkdir()
        target = tmp_path/'config'
    else:
        target = tmp_path/'OneDrive-SINTETICO'/'config'
    with pytest.raises(ErroLeitura):
        RepositorioEnderecosLocais(target)
    assert not target.exists()


@pytest.mark.parametrize('tipo', ['ancestral', 'quebrado', 'arquivo', 'hardlink'])
def test_links_recusados_sem_alterar_sentinela(tmp_path, tipo):
    outside = tmp_path/'externo'; outside.mkdir(); sentinel = outside/'SENTINELA'; sentinel.write_bytes(b'PRESERVAR')
    root = tmp_path/'config'
    if tipo == 'ancestral':
        link = tmp_path/'redirecionado'; criar_symlink(link, outside, target_is_directory=True)
        root = link/'config'
    elif tipo == 'quebrado':
        criar_symlink(root, tmp_path/'INEXISTENTE', target_is_directory=True)
    else:
        root.mkdir(); target = root/'enderecos_condominios.json'
        if tipo == 'arquivo':
            criar_symlink(target, sentinel)
        else:
            target.hardlink_to(sentinel)
    with pytest.raises(ErroLeitura):
        RepositorioEnderecosLocais(root)
    assert sentinel.read_bytes() == b'PRESERVAR'


def test_falha_operacional_git_e_timeout_fecham_acesso(tmp_path, monkeypatch):
    import conversor.adapters.local_addresses as store
    for exc in (OSError('SENTINELA_PRIVADA'), subprocess.TimeoutExpired('git', 5)):
        def fail(*a, **k):
            raise exc
        monkeypatch.setattr(store.subprocess, 'run', fail)
        with pytest.raises(ErroLeitura, match='AREA_NAO_VERIFICADA') as error:
            RepositorioEnderecosLocais(tmp_path/'config')
        assert 'SENTINELA_PRIVADA' not in str(error.value)


def test_git_ambiente_isolado_e_erro_nao_esperado_bloqueia(tmp_path, monkeypatch):
    import conversor.adapters.local_addresses as store
    monkeypatch.setenv('GIT_DIR', 'SINTETICO_NAO_USAR')
    def result(*args, **kwargs):
        assert 'GIT_DIR' not in kwargs['env'] and kwargs['env']['LC_ALL'] == 'C'
        assert kwargs['capture_output'] and kwargs['timeout'] == 5
        return subprocess.CompletedProcess(args, 128, b'', b'erro operacional inesperado')
    monkeypatch.setattr(store.subprocess, 'run', result)
    with pytest.raises(ErroLeitura, match='AREA_NAO_VERIFICADA'):
        RepositorioEnderecosLocais(tmp_path/'config')


@pytest.mark.parametrize('raw', [b'{INVALIDO', b'x'*(1024*1024+1)], ids=['json-invalido', 'limite-excedido'])
def test_corrompido_ou_excessivo_nao_sobrescrito(tmp_path, raw):
    repo = RepositorioEnderecosLocais(tmp_path/'config')
    repo.caminho.write_bytes(raw)
    with pytest.raises(ErroLeitura):
        persist(repo)
    assert repo.caminho.read_bytes() == raw


def test_limite_escrita_e_falha_atomica_preservam_versao_anterior(tmp_path, monkeypatch):
    import conversor.adapters.private_json as private
    repo = RepositorioEnderecosLocais(tmp_path/'config'); persist(repo)
    original = repo.caminho.read_bytes()
    repo.limite_bytes = len(original)+10
    with pytest.raises(ErroLeitura, match='LIMITE_EXCEDIDO'):
        persist(repo, version=1)
    assert repo.caminho.read_bytes() == original
    repo.limite_bytes = 1024*1024
    def fail(*a):
        raise OSError('FALHA_SINTETICA')
    monkeypatch.setattr(private.os, 'replace', fail)
    with pytest.raises(OSError):
        persist(repo, version=1)
    assert repo.caminho.read_bytes() == original
    presentes = {p.name for p in repo.raiz.iterdir()}
    assert repo.caminho.name in presentes
    assert presentes <= repo.PERMITIDOS
    data = json.loads(original)
    assert set(data['registros'][0]['padrao']['endereco']) == set(ADDRESS)


def test_concorrencia_requer_recarga_e_nao_apaga_endereco_implicitamente(tmp_path):
    store = tmp_path/'config'
    with TestClient(app(tmp_path, store), base_url=ORIGIN) as a, TestClient(app(tmp_path, store), base_url=ORIGIN) as b:
        boot(a); boot(b); raw = caso('passaredo').financeiro
        ua, ca = config(a, raw); ub, cb = config(b, raw)
        assert save(a, ua, ca, ADDRESS).status_code == 200
        assert save(b, ub, cb, ADDRESS | {'numero': '99'}).status_code == 409
        fresh = b.get(ub).json(); assert fresh['endereco'] == ADDRESS
        assert save(b, ub, fresh, ADDRESS | {'numero': '99'}).status_code == 200
        fresh = a.get(ua).json(); assert fresh['endereco']['numero'] == '99'
        assert save(a, ua, fresh, None).status_code == 422
        assert a.get(ua).json()['endereco']['numero'] == '99'


@pytest.mark.parametrize('changes', [{'logradouro':' '}, {'logradouro':'X'*201}, {'cidade':'X\nSENTINELA'},
    {'cep':'123'}, {'uf':'spa'}, {'cpf':'DADO_NAO_AUTORIZADO'}, {'complemento':'INDIVIDUAL'}])
def test_campos_invalidos_nao_persistidos_nem_expostos(tmp_path, changes):
    store = tmp_path/'config'
    with TestClient(app(tmp_path, store), base_url=ORIGIN) as c:
        boot(c); url, current = config(c, caso('passaredo').financeiro)
        r = save(c, url, current, ADDRESS | changes)
        assert r.status_code == 422 and 'DADO_NAO_AUTORIZADO' not in r.text
    assert not (store/'enderecos_condominios.json').exists()


def test_config_invalida_bloqueia_sem_revelar_ou_sobrescrever(tmp_path):
    store = tmp_path/'config'
    with TestClient(app(tmp_path, store), base_url=ORIGIN) as c:
        boot(c); url, current = config(c, caso('passaredo').financeiro)
        raw = b'{SENTINELA_PRIVADA_INVALIDA'
        (store/'enderecos_condominios.json').write_bytes(raw)
        r = c.get(url)
        assert r.status_code == 409 and r.json()['detail'] == 'CONFIGURACAO_LOCAL_INDISPONIVEL'
        assert 'SENTINELA_PRIVADA' not in r.text
        assert save(c, url, current, ADDRESS).status_code == 409
        assert (store/'enderecos_condominios.json').read_bytes() == raw


def test_cli_habilita_local_configuravel_sem_criar_arquivos_antes_lifespan(tmp_path, monkeypatch):
    import uvicorn
    calls = []; monkeypatch.setattr(uvicorn, 'run', lambda app, **kw: calls.append(app))
    monkeypatch.setattr('sys.argv', ['conversor-web', '--enderecos-dir', str(tmp_path/'config')])
    ep.main(); assert calls[-1].state.ciclo.area_enderecos == tmp_path/'config'
    assert not (tmp_path/'config').exists()
    monkeypatch.setattr('sys.argv', ['conversor-web', '--sem-enderecos-persistentes'])
    ep.main(); assert calls[-1].state.ciclo.area_enderecos is None
    monkeypatch.setattr('sys.argv', ['conversor-web'])
    ep.main(); assert calls[-1].state.ciclo.area_enderecos == diretorio_padrao()


def test_documentos_temporarios_separados_da_configuracao(tmp_path):
    with pytest.raises(ErroLeitura, match='SEPARAR_DOCUMENTOS'):
        with TestClient(ep.criar_app_efemero(area_temporaria=tmp_path,
                area_enderecos=tmp_path/'config'), base_url=ORIGIN):
            pass


def test_sem_config_valida_preserva_todos_campos_da_fonte(tmp_path, monkeypatch):
    c = caso('passaredo'); homologar(monkeypatch, [c])
    executar(tmp_path/'baseline', c)
    with TestClient(app(tmp_path, tmp_path/'config'), base_url=ORIGIN) as client:
        boot(client); result = convert(client, c)
        detail = client.get(f"/api/conversoes/{result['id']}/detalhes").json()
        assert not detail['endereco_condominio']['cadastrado']
        actual = rows(client.get(f"/api/conversoes/{result['id']}/excel").content)
    assert actual == ler_saida(tmp_path/'baseline')
