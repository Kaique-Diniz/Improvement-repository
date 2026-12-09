from collections import Counter
from datetime import timedelta
from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path

from openpyxl import load_workbook
import pytest
from fastapi.testclient import TestClient

from conversor.application.exp04_preparation import preparar,projetar_hipotese,resumo_hipotese
from conversor.export.contract import materializar
from conversor.export.xlsx import escrever_xlsx
from conversor.domain.template import Template,COLUNAS
from conversor.readers.text_support import ErroLeitura
from conversor.web.service import PERFIS,reconhecer,ler,analisar,PedidoDiagnostico,configurar
from conversor.web.ephemeral import criar_app_efemero
from tests.web.test_classic_local import boot,ORIGIN
from tests.int02.fixtures import caso as antigo,homologar,PERFIS as ANTIGOS
from .fixtures import NOVOS,REF,NOME,CPF,caso,conhecer,doit_fin,doit_cad,pessoa


@pytest.mark.parametrize('perfil',['on_brooklin','citzy_paulista'])
def test_pdf_invalido_bbz_exp04_nao_e_aceito(perfil):
    with pytest.raises(ErroLeitura):
        reconhecer(b'%PDF-1.4\nCONTEUDO_SINTETICO',perfil_informado=perfil)


@pytest.mark.parametrize('perfil_id',['on_brooklin','citzy_paulista'])
def test_leitor_bbz_pdf_hibrido_reconcilia_e_preserva_pagina_linha(monkeypatch,perfil_id):
    from types import SimpleNamespace
    import pypdf
    from conversor.readers import bbz_xlsx

    starts=(8,23,39,52,61,89,100,114,129,139,152,162)
    def placed(values):
        out=[' ']*190
        for start,value in zip(starts,values,strict=True):
            value=str(value)
            out[start:start+len(value)]=value
        return ''.join(out).rstrip()
    headers=placed(('Recibo','Vencimento','Emissão','Conta','Histórico','Moeda',
        'Valor','Valor','Multa','Correção','Juros','Total'))
    row=placed(('123456','15/10/2026','01/10/2026','1','COTA CONDOMINIAL 10/2026','R$',
        '100,00','100,00','0,00','0,00','0,00','100,00'))
    # Como no PDF real, os valores dos totais ficam alinhados sob as colunas monetárias.
    valores_totais=placed(('','','','','','R$','100,00','100,00','0,00','0,00','0,00','100,00'))
    totals='Total do Recibo:'+valores_totais[len('Total do Recibo:'):]
    unit_total='Total Geral da Unidade:'+valores_totais[len('Total Geral da Unidade:'):]
    perfil=PERFIS[perfil_id]
    lines=(f"Condomínio: {perfil['codigo_origem_documentado']} - {perfil['aliases'][0]}",
        'Período de 01/10/2026 00:00:00 a 31/10/2026 23:59:59',
        'Bloco: 0 Unidade: 0001 TITULAR',headers,row,totals,unit_total)
    class Page:
        def extract_text(self,extraction_mode=None): return '\n'.join(lines)
    class Pdf:
        is_encrypted=False
        pages=(Page(),)
    monkeypatch.setattr(pypdf,'PdfReader',lambda *args,**kwargs:Pdf())
    monkeypatch.setattr(bbz_xlsx.SondadorLocal,'sondar',lambda *a,**k:SimpleNamespace(
        tipo='pdf_texto',bloqueios=(),completo=True,
        fragmentos=tuple(SimpleNamespace(texto=p.extract_text()) for p in Pdf.pages)))
    content=b'%PDF-synthetic-fixture'
    reconhecido,codigo,formato=reconhecer(content,perfil_informado=perfil_id)
    assert reconhecido['id']==perfil_id and formato==bbz_xlsx.LeitorBBZPDF.formato_id
    lote,_=ler(content,reconhecido,codigo,formato,'inadimplencia')
    assert len(lote.unidades)==1 and len(lote.boletos)==1
    assert lote.boletos[0].composicao.total_original==Decimal('100.00')
    assert all(o.pagina==1 and o.linha for o in lote.boletos[0].origens)
    _,lote_preparado,_,descricoes,_=preparar(content,perfil_id,data_ref=REF)
    descricao=descricoes[lote_preparado.boletos[0].id]
    assert descricao.estado=='comprovada' and descricao.classificacao=='cota_condominial'


@pytest.mark.parametrize('perfil',NOVOS)
def test_reconhecimento_e_leitores_por_papel(monkeypatch,perfil):
    f,c=caso(perfil);conhecer(monkeypatch,perfil,f,c)
    p,code,parser=reconhecer(f)
    assert p['id']==perfil and p['identidade_EXP04']['politica_cobranca_aprovada']is False
    pc,cc,lc=reconhecer(c,cadastro=True,perfil_informado=perfil)
    assert pc['id']==perfil and cc==code
    lote,_=ler(f,p,code,parser,'inadimplencia');cad,_=ler(c,pc,cc,lc,'cadastro')
    assert len(lote.boletos)==3 and not cad.boletos
    assert sum(b.composicao.total_original for b in lote.boletos)==Decimal('300.00')
    assert all(b.composicao.itens[1].valor==Decimal('-10.00')for b in lote.boletos)
    with pytest.raises(ErroLeitura):ler(c,p,code,parser,'cadastro')


@pytest.mark.parametrize('financeiro',NOVOS)
@pytest.mark.parametrize('cadastro',NOVOS)
def test_cruzamentos_de_cadastro(monkeypatch,financeiro,cadastro):
    f,cf=caso(financeiro);_,cc=caso(cadastro)
    conhecer(monkeypatch,financeiro,f,cf)
    if financeiro==cadastro:
        assert len(preparar(f,financeiro,cadastro=cf)[1].boletos)==3
    else:
        with pytest.raises(ErroLeitura):preparar(f,financeiro,cadastro=cc)


@pytest.mark.parametrize('perfil',NOVOS)
def test_perfil_confirmado_gera_diagnostico_sem_integracao_perfis_pendentes_bloqueiam(tmp_path,perfil):
    prazo=31 if perfil=='on_brooklin' else 30
    f,_=caso(perfil,dias=(prazo+1,prazo,prazo-1))
    if PERFIS[perfil]['politica_cobranca_status']=='CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO':
        config=configurar(PERFIS[perfil],'bbz')
        regra=next(r for r in config.regras if r.id==PERFIS[perfil]['regra_prazo'])
        assert regra.quando.tipo=='dias_atraso' and regra.quando.operador=='gt' and regra.quando.valor==prazo
        # Panorama (linha 239) e Do It (linha 399): régua 08/12/2026; demais EXP04 BBZ: régua 03/12/2026.
        regua={'panorama_diadema_club':'regua_bbz_20261208',
               'do_it_pinheiros':'regua_bbz_20261208'}.get(perfil,'regua_bbz_20261203')
        assert config.fontes[0].arquivo_id==regua==PERFIS[perfil]['origem_regua']['arquivo_id']
        result=analisar(f,PedidoDiagnostico(data_ref=REF,modo='A',condominio=perfil),
            processamento_id='ficticio',destino=tmp_path/'saida')
        assert result['arquivo_teste_disponivel']
        assert result['autoriza_cobranca'] is False and result['permite_exportacao_operacional'] is False
        if PERFIS[perfil].get('integracao_status')=='APROVADA':
            # Identificadores de teste pelo perfil de saída documentado no template.
            assert result['manifesto_diagnostico']['identificadores_sinteticos_nao_integrar'] is False
            assert result['codificacao_template']['perfil_id']=={'panorama_diadema_club':'panorama_diadema_template_diagnostico','on_brooklin':'on_brooklin_template_diagnostico','citzy_paulista':'citzy_paulista_template_diagnostico',
                'do_it_pinheiros':'do_it_pinheiros_template_diagnostico'}[perfil]
            assert not any(v['cedente'].startswith('EXP04_NAO_INTEGRAR_')
                           for v in result['codificacao_template']['unidades'].values())
            return
        assert result['manifesto_diagnostico']['identificadores_sinteticos_nao_integrar'] is True
        ids=result['codificacao_template']['unidades']
        assert all(v['estado']=='diagnostico_nao_integrar' and v['cedente'].startswith('EXP04_NAO_INTEGRAR_')
            for v in ids.values())
        workbook=load_workbook(tmp_path/'saida'/'TESTE_LOCAL_NAO_IMPORTAR.xlsx',data_only=True)
        try:
            sheet=workbook['Dados']; values=[cell.value for row in sheet.iter_rows() for cell in row]
            assert sheet.max_column==30 and sheet.max_row==2
            assert any(isinstance(value,str) and value.startswith('EXP04_NAO_INTEGRAR_') for value in values)
        finally:workbook.close()
        return
    else:
        assert PERFIS[perfil]['dias']is None
        with pytest.raises(ErroLeitura,match='EXP04_POLITICA_COBRANCA_NAO_APROVADA'):
            configurar(PERFIS[perfil],'bbz')
        bloqueio='EXP04_POLITICA_COBRANCA_NAO_APROVADA'
    with pytest.raises(ErroLeitura,match=bloqueio):
        analisar(f,PedidoDiagnostico(data_ref=REF,modo='B',condominio=perfil),processamento_id='ficticio',destino=tmp_path/'saida')
    assert not(tmp_path/'saida').exists()


@pytest.mark.parametrize('perfil',NOVOS)
@pytest.mark.parametrize('prazo',[30,60])
def test_limites_hipoteticos_A_B_30_colunas(tmp_path,monkeypatch,perfil,prazo):
    f,c=caso(perfil,dias=(prazo+1,prazo,prazo-1));conhecer(monkeypatch,perfil,f,c)
    p,lote,_,desc,_=preparar(f,perfil,cadastro=c)
    a,_=projetar_hipotese(p,lote,data_ref=REF,prazo_hipotetico=prazo,modo='A',descricoes=desc)
    b,_=projetar_hipotese(p,lote,data_ref=REF,prazo_hipotetico=prazo,modo='B',descricoes=desc)
    assert len(a)==1 and len(b)==2 and [x for x in b if x.tipo=='divida']==a
    assert a[0].divida.vencimento==REF-timedelta(days=prazo+1)and a[0].divida.valor==Decimal('100.00')
    assert b[1].divida is None
    vals=[materializar(x).valores for x in b]
    assert all(len(v)==30 for v in vals)and all(x==''for x in vals[-1][24:])
    # Somente DTOs fictícios são escritos neste teste; não habilita exportação real.
    path=tmp_path/'SINTETICO_NAO_IMPORTAR.xlsx'
    escrever_xlsx(b,Template(id='exp04_ficticio',nome='Sintetico',versao='1',espaco_final_coluna_27=False),path,data_ref=REF)
    w=load_workbook(path);assert tuple(c.value for c in w['Dados'][1])==COLUNAS;w.close()


@pytest.mark.parametrize('perfil',NOVOS)
def test_multiplicidade_financeira_e_cadastro_opcional(monkeypatch,perfil):
    f,c=caso(perfil,dias=(31,31,30));conhecer(monkeypatch,perfil,f,c)
    p,lote,_,desc,_=preparar(f,perfil)
    r=resumo_hipotese(p,lote,data_ref=REF,prazo_hipotetico=30,descricoes=desc)
    assert r['dividas']==2 and r['valor_original']=='200.00'and r['cadastrais_B']==1
    assert not r['politica_aprovada']and r['financeiro_A_B_igual']


@pytest.mark.parametrize('alteracao,codigo',[
    (lambda s:setattr(s['G8'],'value',999),'DOIT_TOTAL_RECIBO_DIVERGENTE'),
    (lambda s:setattr(s.cell(s.max_row-1,7),'value',999),'DOIT_RESUMO_UNIDADE_DIVERGENTE'),
    (lambda s:setattr(s.cell(s.max_row,7),'value',999),'DOIT_RESUMO_GERAL_DIVERGENTE'),
    (lambda s:setattr(s['E6'],'value','=1+1'),'DOIT_FORMULA_NAO_PERMITIDA'),
    (lambda s:s.delete_rows(s.max_row),'DOIT_RESUMO_INCOMPLETO_OU_AMBIGUO')])
def test_doit_fechamentos_formulas_e_cauda_recusam_alteracao(alteracao,codigo):
    with pytest.raises(ErroLeitura,match=codigo):preparar(doit_fin(mutar=alteracao),'do_it_pinheiros')


@pytest.mark.parametrize('tipo',['multiplo','parente','locatario','imobiliaria','invalido','nome_divergente','validado','divisao_pendente','divisao_mapeada'])
def test_doit_A1_titularidade_e_retencoes(monkeypatch,tipo):
    if tipo=='multiplo':ps=[pessoa(),pessoa(documento='00000000272')]
    elif tipo in ('parente','locatario','imobiliaria'):
        ps=[pessoa(papel={'parente':'Proprietário: Cônjuge','locatario':'Inquilino: Responsável contratualmente','imobiliaria':'Imobiliária'}[tipo])]
    elif tipo=='invalido':ps=[pessoa(documento='00000000000')]
    elif tipo=='nome_divergente':ps=[pessoa(nome='Outra Pessoa Ficticia')]
    elif tipo=='divisao_pendente':ps=[pessoa(divisao='SETOR COMERCIAL')]
    elif tipo=='divisao_mapeada':ps=[pessoa(divisao='SETOR RESIDENCIAL',numero='0001')]
    else:ps=[pessoa()]
    f,c=doit_fin(),doit_cad(ps);conhecer(monkeypatch,'do_it_pinheiros',f,c)
    p,lote,_,desc,ret=preparar(f,'do_it_pinheiros',cadastro=c)
    linhas,_=projetar_hipotese(p,lote,data_ref=REF,prazo_hipotetico=30,modo='A')
    assert len(linhas)==1
    val=materializar(linhas[0]).valores
    validado=tipo in ('validado','divisao_mapeada')
    assert val[3]==NOME and (val[2]==CPF)==validado
    assert bool(val[21])==validado


def test_doit_cadastro_participantes_nao_geram_boletos_e_orfao_retido(monkeypatch):
    ps=[pessoa(),pessoa(nome='Outra Pessoa Ficticia',papel='Proprietário: Filho')]
    f,c=doit_fin(),doit_cad(ps,mutar=lambda s:s.append(['']*11+['00000000191']))
    conhecer(monkeypatch,'do_it_pinheiros',f,c)
    _,lote,cad,_,_=preparar(f,'do_it_pinheiros',cadastro=c)
    assert len(cad.pessoas)==2 and len(cad.unidades)==1 and not cad.boletos
    assert len(lote.boletos)==3 and any(r.codigo=='DOIT_REGISTRO_SEM_IDENTIDADE_RETIDO'for r in cad.ressalvas)


def test_doit_cadastro_novo_nao_confirmado_so_pela_escolha():
    with pytest.raises(ErroLeitura,match='EXP04_CADASTRO_IDENTIDADE_NAO_COMPROVADA'):
        reconhecer(doit_cad(),cadastro=True,perfil_informado='do_it_pinheiros')


@pytest.mark.parametrize('perfil',NOVOS)
def test_HTTP_novos_disponibilizam_diagnostico_com_vinculo_pendente(tmp_path,monkeypatch,perfil):
    prazo=31 if perfil=='on_brooklin' else 30
    f,cad=caso(perfil,dias=(prazo+1,prazo,prazo-1));conhecer(monkeypatch,perfil,f,cad)
    app=criar_app_efemero(area_temporaria=tmp_path)
    with TestClient(app,base_url=ORIGIN)as c:
        boot(c)
        r=c.post('/api/identificar',files={'inadimplencia':('nome-enganoso.xlsx',f)})
        assert r.status_code==200 and r.json()['perfil']==perfil
        r=c.post('/api/conversoes',data={'data_ref':REF.isoformat(),'modo':'B','condominio':perfil},
            files={'inadimplencia':('outro-condominio.xlsx',f),'cadastro':('cadastro.bin',cad)})
        if PERFIS[perfil]['politica_cobranca_status']=='CONFIRMADA_PELO_RESPONSAVEL_DIAGNOSTICO':
            assert r.status_code==200 and r.json()['arquivo_teste_disponivel']
            assert r.json()['autoriza_cobranca'] is False and r.json()['permite_exportacao_operacional'] is False
            detalhes=c.get('/api/conversoes/'+r.json()['id']+'/detalhes').json()
            ids=detalhes['codificacao_template']['unidades'].values()
            # Panorama: integração aprovada (09/12/2026); demais seguem sintéticos.
            sintetico=PERFIS[perfil].get('integracao_status')!='APROVADA'
            assert all(i['cedente'].startswith('EXP04_NAO_INTEGRAR_')==sintetico for i in ids)
            saida=c.get('/api/conversoes/'+r.json()['id']+'/excel')
            assert saida.status_code==200
            workbook=load_workbook(BytesIO(saida.content),data_only=True)
            try:
                assert workbook['Dados'].max_column==30
                values=[cell.value for row in workbook['Dados'].iter_rows() for cell in row]
                assert any(isinstance(v,str) and v.startswith('EXP04_NAO_INTEGRAR_') for v in values)==sintetico
            finally:workbook.close()
            assert CPF.encode() not in saida.content
        else:
            assert r.status_code==422 and r.json()['detail']=='EXP04_POLITICA_COBRANCA_NAO_APROVADA'
            assert 'Pessoa'not in r.text and CPF not in r.text
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('perfil',ANTIGOS)
def test_HTTP_seis_antigos_continuam_convertendo_e_baixando(tmp_path,monkeypatch,perfil):
    x=antigo(perfil);homologar(monkeypatch,[x])
    with TestClient(criar_app_efemero(area_temporaria=tmp_path),base_url=ORIGIN)as c:
        boot(c)
        idr=c.post('/api/identificar',files={'inadimplencia':('arquivo.bin',x.financeiro)})
        assert idr.status_code==200 and idr.json()['perfil']==perfil
        r=c.post('/api/conversoes',data={'data_ref':x.ref.isoformat(),'modo':'B','condominio':perfil},
            files={'inadimplencia':('arquivo.bin',x.financeiro),'cadastro':('cadastro.bin',x.cadastro)})
        assert r.status_code==200
        saida=c.get('/api/conversoes/'+r.json()['id']+'/excel')
        assert saida.status_code==200
        w=load_workbook(BytesIO(saida.content));assert tuple(c.value for c in w['Dados'][1])==COLUNAS;w.close()
    assert not list(tmp_path.iterdir())
