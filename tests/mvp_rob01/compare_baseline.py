"""Registro agregado de 12 XLSX sintéticos para comparação entre duas árvores.

Este arquivo deve ser executado por caminho absoluto a partir de diretório
externo, com PYTHONPATH apontando exclusivamente à árvore examinada.
Não compara bytes ZIP nem grava documentos/linhas cadastrais no relatório.
"""
import argparse
from decimal import Decimal
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile

from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pytest
from conversor.web.ephemeral import criar_app_efemero
from conversor.domain.template import COLUNAS
from tests.int02.fixtures import PERFIS,caso,homologar
from tests.web.test_classic_local import boot,ORIGIN,ADDRESS


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--saida',type=Path,required=True);args=parser.parse_args()
    assert not args.saida.exists()
    records=[]
    for perfil in PERFIS:
        c=caso(perfil)
        with pytest.MonkeyPatch.context() as patch,tempfile.TemporaryDirectory(prefix='rob01-comparacao-') as parent:
            homologar(patch,[c])
            with TestClient(criar_app_efemero(area_temporaria=parent),base_url=ORIGIN) as client:
                boot(client)
                identified=client.post('/api/identificar',files={'inadimplencia':('sintetico.'+c.ext,c.financeiro)})
                assert identified.status_code==200
                context=identified.json()['contexto']
                assert client.put('/api/contextos/'+context+'/configuracao',json={'revisao_esperada':0,'endereco':ADDRESS,'mapeamentos':[]}).status_code==200
                for mode in ('A','B'):
                    result=client.post('/api/conversoes',data={'data_ref':str(c.ref),'modo':mode,'condominio':perfil,'contexto':context},files={'inadimplencia':('sintetico.'+c.ext,c.financeiro),'cadastro':('sintetico.'+c.ext_cad,c.cadastro)})
                    assert result.status_code==200;body=result.json()
                    assert not body['autoriza_cobranca'] and not body['permite_exportacao_operacional']
                    download=client.get('/api/conversoes/'+body['id']+'/excel');assert download.status_code==200
                    book=load_workbook(BytesIO(download.content));rows=list(book['Dados'].values);book.close()
                    assert rows[0]==COLUNAS
                    canonical=json.dumps(rows,ensure_ascii=False,default=str,separators=(',',':')).encode('utf-8')
                    records.append({'perfil':perfil,'modo':mode,'referencia':str(c.ref),'linhas_sem_cabecalho':len(rows)-1,
                        'colunas':len(rows[0]),'sha256_celulas_e_cabecalho':sha256(canonical).hexdigest(),
                        'resumo':body['resumo'],'cadastro':body.get('cadastro_'+perfil),
                        'revisao_cadastral':body.get('revisao_cadastral_'+perfil),
                        'endereco_configurado_sintetico':True,'exportacao_operacional':False})
    args.saida.write_text(json.dumps(records,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8')
    print(json.dumps({'cenarios':len(records),'origem':'fixtures sintéticas; hashes somente das células, não do ZIP'}))

if __name__=='__main__':main()
