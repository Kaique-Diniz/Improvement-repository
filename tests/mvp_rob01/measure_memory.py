"""Medição explícita offline: Python/tracemalloc, não RSS nem homologação.

Executar como módulo com --saida em diretório externo ao Git. Usa o serviço
real com documentos demo sintéticos; apenas o cenário de estresse injeta um
campo ASCII sintético no resumo, sem alterar produção ou limites.
"""
import argparse
import gc
import json
from pathlib import Path
import tempfile
import tracemalloc
from unittest.mock import patch
import weakref

from fastapi.testclient import TestClient
from conversor.web import ephemeral as ep
from tests.web.test_classic_local import boot, ORIGIN
from tests.web.test_ephemeral import Clock
from .test_reproductions import post


def medir(extra,ending):
    gc.collect();tracemalloc.start();initial=tracemalloc.get_traced_memory()[0]
    original=ep.analisar
    def synthetic(*a,**kw):
        data=original(*a,**kw)
        if extra:data['resumo']['estresse_ASCII_exclusivamente_sintetico']='S'*extra
        return data
    with tempfile.TemporaryDirectory(prefix='rob01-medicao-') as parent:
        with TestClient(ep.criar_app_efemero(area_temporaria=parent,relogio=Clock()),base_url=ORIGIN) as client:
            boot(client);runtime=client.app.state.ciclo
            with patch.object(ep,'analisar',synthetic):response=post(client)
            status=response.status_code;response_bytes=len(response.content)
            current,peak=tracemalloc.get_traced_memory();sizes={};reference=None
            if status==200:
                id_=next(iter(runtime.results));item=runtime.results[id_];reference=weakref.ref(item)
                sizes={'excel':len(item.excel or b''),'detalhes':len(item.detalhes),'resumo_UTF8':item.resumo_tamanho}
                sizes['cache_logico_total']=sum(sizes.values());del item
                if ending=='descarte':assert client.delete('/api/conversoes/'+id_).status_code==200
                elif ending=='expiracao':runtime.relogio.now+=ep.RETENCAO+1;runtime.limpar()
                elif ending=='logout':runtime.sair(client.cookies.get('conversor_session'))
                elif ending=='encerramento':runtime.encerrar()
            else:assert status==503 and response.json()['detail']=='LIMITE_DE_RESULTADOS_APAGUE_OU_AGUARDE'
            del response;gc.collect();after=tracemalloc.get_traced_memory()[0]
            assert not runtime.results and not list(runtime.root.iterdir()) if runtime.root.exists() else not runtime.results
            assert reference is None or reference() is None
    gc.collect();final=tracemalloc.get_traced_memory()[0];tracemalloc.stop()
    return {'cenario':'demo_pequeno' if not extra else 'resumo_e_previa_ASCII_injetados_somente_no_ensaio',
        'insercao_sintetica_bytes':extra,'termino':ending,'HTTP':status,'bytes_corpo_HTTP':response_bytes,
        'bytes_cache':sizes,'tracemalloc_base':initial,'tracemalloc_com_resposta':current,
        'tracemalloc_pico':peak,'tracemalloc_apos_descarte':after,'tracemalloc_apos_contexto':final,
        'referencia_resultado_liberada':reference is None or reference() is None,
        'cache_vazio':True,'limpeza_propria_comprovada':True}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--saida',type=Path,required=True);args=parser.parse_args()
    output=args.saida.absolute()
    if output.exists() or any((p/'.git').exists() for p in (output,*output.parents)):raise SystemExit('SAIDA_INADEQUADA')
    records=[medir(0,ending) for ending in ('descarte','expiracao','logout','encerramento')]
    records.append(medir(ep.MAX_CACHE//2-65536,'descarte'))
    records.append(medir(ep.MAX_CACHE//2,'descarte'))
    assert [r['HTTP'] for r in records]==[200,200,200,200,200,503]
    data={'plataforma':'Linux CPython 3.12; nenhuma evidencia Windows/DACL',
        'limite_cache_inalterado':ep.MAX_CACHE,'metodo':'tracemalloc e weakref; sem medicao RSS/alocacoes nativas',
        'limitacao':'Injecao de resumo nao representa carga financeira privada; picos Python excedem cache logico.',
        'medicoes':records}
    output.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'cenarios':len(records),'cache_limite':ep.MAX_CACHE,'status':'MEDIDO_SINTETICO'}))

if __name__=='__main__':main()
