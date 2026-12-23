"""Executa a projeção JavaScript real em Node já instalado, sem produto alternativo."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

STATIC=Path(__file__).resolve().parents[2]/'src/conversor/web/static'


def project(data=None,reviews=None):
    node=shutil.which('node')
    if not node:pytest.skip('FUN01_NODE_AUSENTE; projecao JS NAO_EXECUTADA; nao instalar automaticamente')
    script=r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8').split('// FUN-01 PROJECAO INICIO:')[1].split('\n').slice(1).join('\n').split('// FUN-01 PROJECAO FIM')[0];
const input=JSON.parse(fs.readFileSync(0,'utf8')),original=JSON.stringify(input);
function freeze(v){if(v&&typeof v==='object'){Object.values(v).forEach(freeze);Object.freeze(v);}return v;}
freeze(input);const context={input};vm.createContext(context);
vm.runInContext("'use strict';\n"+source+'\nresult=buildUnitConference(input.data,input.reviews)',context);
assert.equal(JSON.stringify(input),original);
process.stdout.write(JSON.stringify(context.result));
'''.replace('result=buildUnitConference','globalThis.result=buildUnitConference')
    run=subprocess.run([node,'-e',script,str(STATIC/'classico.js')],input=json.dumps({'data':data or {},'reviews':reviews or []}),text=True,encoding='utf-8',capture_output=True,timeout=20)
    assert run.returncode==0,run.stderr
    return json.loads(run.stdout)


def decision(id='b1',unit='u1',block='A',number='007',state='elegivel',**extra):
    return dict(id=id,unidade_id=unit,bloco=block,unidade=number,situacao=state,situacao_financeira='elegivel_na_simulacao',valor='0.10',vencimento='2026-10-01',**extra)


def data(*decisions,units=None):
    return {'decisoes':list(decisions),'codificacao_template':{'unidades':units or {}}}


def test_vazio():assert project()['rows']==[]


def test_uma_unidade_conta_sem_alterar_input():
    r=project(data(decision()))['rows'][0]
    assert (r['id'],r['bloco'],r['unidade'],r['identityProven'])==('u1','A','007',True)
    assert r['counts']==dict(analisados=1,incluidos=1,excluidos=0,retidos=0,nao_classificados=0)


def test_mesma_unidade_em_blocos_distintos_nao_se_funde():
    rows=project(data(decision(),decision('b2','u2','B')))['rows']
    assert len(rows)==2 and [r['bloco']for r in rows]==['A','B']


def test_ids_distintos_mesmo_rotulo_permanecem_separados():
    out=project(data(decision(),decision('b2','u2')),[{'unidade':'007','motivo':'FICTICIO'}])
    assert len(out['rows'])==2 and out['unlinkedReviews']==1
    assert all(r['reviews']==0 for r in out['rows'])


def test_mistos_nao_criam_categoria_exclusiva():
    r=project(data(decision(),decision('b2',state='nao_elegivel'),decision('b3',state='revisao')))['rows'][0]
    assert r['mixed'] and r['counts']==dict(analisados=3,incluidos=1,excluidos=1,retidos=1,nao_classificados=0)


@pytest.mark.parametrize('state',['imprevisto','__proto__','constructor'])
def test_estado_desconhecido_nao_inventa_selecao(state):
    r=project(data(decision(state=state)))['rows'][0]
    assert r['counts']['nao_classificados']==1 and r['counts']['incluidos']==r['counts']['excluidos']==r['counts']['retidos']==0


def test_retencao_documental_nao_exclui_divida():
    r=project(data(decision(pendencias_documentais=['DOCUMENTO_FICTICIO_RETIDO'],contato={'documento':'revisao'})))['rows'][0]
    assert r['counts']['incluidos']==1 and r['pendingDocuments']==1 and r['counts']['retidos']==0


def test_revisao_por_id_explicito_nao_usa_nomes():
    out=project(data(decision(),decision('b2','u2','B')),[{'unidade_id':'u2','unidade':'NAO_CORRESPONDE','responsavel_cadastro':'MESMO_NOME','motivo':'FICTICIO'}])
    assert [r['reviews']for r in out['rows']]==[0,1]


def test_revisao_textual_exata_unica_sem_normalizacao():
    out=project(data(decision()),[{'unidade':'007'},{'unidade':'7'},{'unidade':' 007'}])
    assert out['rows'][0]['reviews']==1 and out['unlinkedReviews']==2


def test_revisao_por_bloco_unidade_exatos():
    out=project(data(decision(),decision('b2','u2','B')),[{'bloco':'B','unidade':'007'}])
    assert [r['reviews']for r in out['rows']]==[0,1]


def test_original_divergente_preserva_id_sem_inferir_label():
    out=project(data(decision(),units={'u1':{'bloco_original':'B','unidade_original':'007'}}),[{'unidade':'007'}])
    r=out['rows'][0];assert not r['identityProven'] and r['id']=='u1' and r['counts']['analisados']==1
    assert out['unlinkedReviews']==1


def test_sem_ids_nao_agrupa_por_nome_documento_ou_unidade():
    out=project(data({'id':'b','unidade':'007','nome':'FICTICIO'}))
    assert not out['rows'] and out['unidentifiedDecisions']==1


def test_repeticao_identica_nao_duplica_contagem():
    d=decision();reordered=dict(reversed(list(d.items())))
    out=project(data(d,reordered));assert out['rows'][0]['counts']['analisados']==1 and out['duplicateDecisions']==1


def test_id_de_lancamento_conflitante_nao_ganha_vinculo():
    out=project(data(decision(),decision(unit='u2',block='B')))
    assert not out['rows'] and out['conflictingDecisions']==2


def test_cadastral_modo_B_nao_vira_divida():
    d=data(decision(),units={'antecipada':{'bloco_original':'A','unidade_original':'008'}})
    d['previa_template']={'linhas':[{'tipo':'cadastral','unidade_id':'antecipada','boleto_id':None}]}
    rows=project(d)['rows'];assert len(rows)==2 and sum(r['counts']['analisados']for r in rows)==1
    assert rows[0]['counts']['incluidos']==0


def test_caracteres_html_e_valores_originais_preservados_como_texto():
    d=decision(number='<img src=x onerror=alert(1)>');d['valor']='9007199254740993.01'
    r=project(data(d))['rows'][0]
    assert r['unidade']==d['unidade'] and r['decisions'][0]['valor']=='9007199254740993.01'


def test_milhares_de_unidades_com_estado_independente():
    out=project(data(*(decision('b'+str(i),'u'+str(i),number=str(i))for i in range(3500))))
    assert len(out['rows'])==3500 and sum(r['counts']['analisados']for r in out['rows'])==3500
