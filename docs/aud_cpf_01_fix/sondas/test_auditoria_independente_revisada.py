"""Sondas de auditoria sintéticas; arquivos externos à candidata imutável."""
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile,ZIP_DEFLATED

import pytest
from conversor.application.cadastral_rows import associacao_cadastral_b
from conversor.domain.canonical import Documento, EvidenciaDocumento, documento_validado
from conversor.domain.documents import resolver_documento
from conversor.readers.passaredo_cadastro import normalizar_documento
from conversor.readers.itajuba_cadastro import LeitorCadastroItajuba
from conversor.readers.text_support import ContextoLeitura,ErroLeitura
from conversor.web import service
from tests.int02.fixtures import caso,CPF,homologar
from tests.itajuba.fixtures import cadastro,ficha

CPF_FMT='00000000000';CNPJ_FMT='00000000000000'

@pytest.mark.parametrize('value,mask,accepted',[
 ('00000000191',None,True),('000.000.001-91',None,True),
 ('00000000000191',None,True),('00.000.000/0001-91',None,True),
 (191,CPF_FMT,True),(191,CNPJ_FMT,True),(191.0,CPF_FMT,False),
 (191.25,CPF_FMT,False),(-191,CPF_FMT,False),(True,CPF_FMT,False),(False,CPF_FMT,False),
 (float('nan'),CPF_FMT,False),(float('inf'),CPF_FMT,False),(float('-inf'),CPF_FMT,False),
 ('191',CPF_FMT,False),(191,'General',False),(191,'UNKNOWN',False),
 (10**11,CPF_FMT,False),(10**14,CNPJ_FMT,False),
 (11111111111,CPF_FMT,False),('00000000190',CPF_FMT,False),('',CPF_FMT,False),(None,CPF_FMT,False),
 (191,r'000\.000\.000\-00',True),(191,r'00\.000\.000\/0000\-00',True),
 (191,'000"."000"."000"-"00',True),(191,'00"."000"."000"/"0000"-"00',True),
],ids=lambda value: 'nan'if isinstance(value,float)and value!=value else None)
def test_matriz_normalizador(value,mask,accepted):
    doc=normalizar_documento(value,formato_excel=mask)
    assert bool(doc and documento_validado(doc))==accepted


def sintetico_fracionario(literal):
    def mask(book,sheet):sheet['D3'].number_format=CPF_FMT
    source=cadastro([ficha(documento=191)],mutar=mask);dest=BytesIO()
    q='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
    with ZipFile(BytesIO(source))as src,ZipFile(dest,'w',ZIP_DEFLATED)as out:
        for entry in src.infolist():
            raw=src.read(entry.filename)
            if entry.filename=='xl/worksheets/sheet1.xml':
                tree=ET.fromstring(raw);cell=next(c for c in tree.iter(q+'c')if c.get('r')=='D3')
                cell.find(q+'v').text=literal;raw=ET.tostring(tree,encoding='utf-8')
            out.writestr(entry,raw)
    return dest.getvalue()


@pytest.mark.parametrize('literal',['191.00000000000001','191.0000000000000000001'],ids=['fracao-17-digitos','fracao-22-digitos'])
def test_fonte_fracionaria_exata_nao_deve_virar_documento(literal):
    parser=LeitorCadastroItajuba();raw=sintetico_fracionario(literal)
    ctx=ContextoLeitura('condominio_itajuba','bn_planner',parser.formato_id,'cadastro','itajuba')
    lote=parser.ler(raw,contexto=ctx)
    assert not bool(resolver_documento(lote.pessoas[0]).valor), 'FONTE_FRACIONARIA_PROMOVIDA_APOS_ARREDONDAMENTO'


@pytest.fixture
def cadeia(monkeypatch):
    from conversor.application.itajuba import associar
    c=caso('itajuba');homologar(monkeypatch,[c])
    p,code,reader=service.reconhecer(c.financeiro,perfil_informado='itajuba')
    fin,_=service.ler(c.financeiro,p,code,reader,'inadimplencia')
    p,code,reader=service.reconhecer(c.cadastro,cadastro=True,perfil_informado='itajuba')
    cad,_=service.ler(c.cadastro,p,code,reader,'cadastro')
    lote,people,_,_=associar(fin,cad);u=lote.unidades[0];base=lote.pessoas[0]
    decisions=[{'id':b.id,'unidade_id':u.id,'situacao_financeira':'excluido'}for b in lote.boletos]
    return lote,u,base,decisions,people,cad


@pytest.mark.parametrize('alteracao',['missing','unidade','nome','documento','contato','titular_evidencia','papel_cadastro','unidade_cadastro','nome_cadastro','nenhum_excluido','duplicado','outro_condominio','conflito_a1','conflito_cadastro','papel_locatario'])
def test_associacao_fail_closed(cadeia,alteracao):
    lote,u,base,decisions,people,cad=cadeia;people=dict(people);decisions=deepcopy(decisions);key=decisions[-1]['id'];p=people[key]
    if alteracao=='missing':del people[key]
    elif alteracao=='unidade':people[key]=p.model_copy(update={'unidade_id':'outra_unidade_sintetica'})
    elif alteracao=='nome':people[key]=p.model_copy(update={'nome':'Outro Titular Ficticio'})
    elif alteracao=='documento':people[key]=p.model_copy(update={'documento':None,'documento_origem':None,'evidencias_documentais':()})
    elif alteracao=='contato':people[key]=p.model_copy(update={'contato':p.contato.model_copy(update={'emails':('outro@example.invalid',)})})
    elif alteracao=='titular_evidencia':
        people[key]=p.model_copy(update={'documento':None,'documento_origem':None,'evidencias_documentais':tuple(e.model_copy(update={'titular_id':'outro_titular'})for e in p.evidencias_documentais)})
    elif alteracao=='papel_cadastro':cad=cad.model_copy(update={'pessoas':tuple(p.model_copy(update={'relacao_unidade':'pagador'})for p in cad.pessoas)})
    elif alteracao=='unidade_cadastro':cad=cad.model_copy(update={'unidades':tuple(x.model_copy(update={'unidade_original':'OUTRA'})for x in cad.unidades)})
    elif alteracao=='nome_cadastro':cad=cad.model_copy(update={'pessoas':tuple(p.model_copy(update={'nome':'Outro Titular Ficticio'})for p in cad.pessoas)})
    elif alteracao=='conflito_a1':
        people[key]=p.model_copy(update={'documento':Documento(tipo='cpf',valor='00000000272')})
    elif alteracao=='conflito_cadastro':
        owner=cad.pessoas[0];e=owner.evidencias_documentais[0]
        extra=e.model_copy(update={'documento':Documento(tipo='cpf',valor='00000000272')})
        cad=cad.model_copy(update={'pessoas':(owner.model_copy(update={'evidencias_documentais':owner.evidencias_documentais+(extra,)}),)})
    elif alteracao=='papel_locatario':cad=cad.model_copy(update={'pessoas':tuple(p.model_copy(update={'relacao_unidade':'locatario'})for p in cad.pessoas)})
    elif alteracao=='nenhum_excluido':
        for d in decisions:d['situacao_financeira']='elegivel_na_simulacao'
    elif alteracao=='duplicado':decisions.append(decisions[0].copy())
    else:u=u.model_copy(update={'condominio_id':'outro_condominio'})
    result,audit=associacao_cadastral_b(lote,u,base,decisions,people,cad)
    assert result is None and not audit['comprovada']


def test_coorte_mista_nao_escolhe_documento_do_primeiro_elegivel(cadeia):
    lote,u,base,decisions,people,cad=cadeia;people=dict(people);decisions=deepcopy(decisions)
    first=decisions[0]['id'];decisions[0]['situacao_financeira']='elegivel_na_simulacao'
    people[first]=people[first].model_copy(update={'documento':None,'documento_origem':None,'evidencias_documentais':()})
    result,audit=associacao_cadastral_b(lote,u,base,decisions,people,cad)
    assert result is not None and resolver_documento(result).valor==CPF and audit['comprovada']
    assert set(audit)=={'unidade_id','comprovada','estado'}


def test_arquivo_amostral_real_continua_bloqueado_sem_trocar_hash():
    from hashlib import sha256
    index=Path('/workspace/work/MVP-REVISAO-CPF-CADASTRAL/auditoria_anexos/INDICE_RECEBIDOS_PRIVADO.json')
    entries=json.loads(index.read_bytes());path=Path(next(x for x in entries if x['name']=='itajuba-cadastro.xlsx')['result']['path']);raw=path.read_bytes()
    assert sha256(raw).hexdigest()=='87720bcffc28c7bf9f4954124339532d490ebe8adeb7a62534572b04fe82172d'
    assert service.PERFIS['itajuba']['fontes_homologacao_sha256']['cadastro']=='969989cd7072baf839d95499abe0cadf1ef0cd2a5d1b2bc3c9ff471f891613fc'
    for escolha in ('auto','itajuba'):
        with pytest.raises(ErroLeitura,match='ITAJUBA_CADASTRO_IDENTIDADE_NAO_COMPROVADA'):
            service.reconhecer(raw,cadastro=True,perfil_informado=escolha)

@pytest.mark.parametrize('mode',['A','B'])
def test_servico_nao_contorna_origem_itajuba_ao_projetar_b(tmp_path,mode):
    from datetime import date
    index=Path('/workspace/work/MVP-REVISAO-CPF-CADASTRAL/auditoria_anexos/INDICE_RECEBIDOS_PRIVADO.json')
    entries=json.loads(index.read_bytes())
    def raw(name):return Path(next(x for x in entries if x['name']==name)['result']['path']).read_bytes()
    with pytest.raises(ErroLeitura,match='ITAJUBA_CADASTRO_IDENTIDADE_NAO_COMPROVADA'):
        service.analisar(raw('itajuba-inadimplencia.pdf'),service.PedidoDiagnostico(data_ref=date(2026,10,7),modo=mode,condominio='itajuba'),
            processamento_id='auditoria_bloqueio_origem',destino=tmp_path,cadastro=raw('itajuba-cadastro.xlsx'),historico=(),estado_historico='nao_disponivel')
    assert not list(tmp_path.iterdir())
