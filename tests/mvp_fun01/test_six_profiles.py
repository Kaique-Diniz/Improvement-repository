"""Contrato HTTP já existente; a projeção UI observa decisões A/B, sem recomputar."""
import pytest
from fastapi.testclient import TestClient
from conversor.web.ephemeral import criar_app_efemero
from tests.int02.fixtures import PERFIS,caso,homologar
from tests.web.test_classic_local import boot,ORIGIN
from .test_projection import project


@pytest.mark.parametrize('perfil',PERFIS)
@pytest.mark.parametrize('modo',['A','B'])
@pytest.mark.parametrize('divergente',[False,True])
def test_decisoes_reais_sinteticas_seis_perfis_AB(tmp_path,monkeypatch,perfil,modo,divergente):
    c=caso(perfil,**({'nome_cad':'Outra Pessoa Inteiramente Ficticia'} if divergente else {}));homologar(monkeypatch,[c])
    with TestClient(criar_app_efemero(area_temporaria=tmp_path),base_url=ORIGIN) as client:
        boot(client)
        response=client.post('/api/conversoes',data={'data_ref':str(c.ref),'modo':modo,'condominio':perfil},files={'inadimplencia':('sintetico.'+c.ext,c.financeiro),'cadastro':('sintetico.'+c.ext_cad,c.cadastro)})
        assert response.status_code==200;body=response.json();url='/api/conversoes/'+body['id']
        details=client.get(url+'/detalhes').json();model=project(details,body['revisao_cadastral_'+perfil])
        totals={k:sum(r['counts'][k]for r in model['rows'])for k in ['analisados','incluidos','excluidos','retidos']}
        assert totals==dict(analisados=3,incluidos=1,excluidos=2,retidos=0)
        assert totals['analisados']==len(details['decisoes']) and totals['incluidos']==body['resumo']['dividas_efetivamente_geradas']
        assert sum(line['tipo']=='cadastral'for line in details['previa_template']['linhas'])==int(modo=='B')
        if divergente:assert body['cadastro_'+perfil]['associacoes_retidas']>0
        assert client.get(url+'/operacional.xlsx').status_code==409
        assert client.delete(url).status_code==200 and client.get(url+'/detalhes').status_code==404
        assert not client.app.state.ciclo.results and not list(client.app.state.ciclo.root.iterdir())
