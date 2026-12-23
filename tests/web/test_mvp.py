"""Ponta a ponta HTTP com PDFs inteiramente sintéticos; sem fontes privadas."""
from io import BytesIO

from openpyxl import load_workbook

from conversor.web.demo import documentos_demo
from conversor.web.service import reconhecer


def test_identificacao_fiscal_do_condominio_no_titulo_nao_muda_nome_ou_cpf_titular():
    from tests.sinteticos.layouts_sinteticos import habita_paginas, pdf_posicionado
    paginas=habita_paginas()
    paginas=[[(x,y,t.replace('CONDOMINIO SINTETICO','TREE MORUMBI CNPJ: 00.000.000/0001-91'))
              for x,y,t in pagina] for pagina in paginas]
    perfil,codigo,leitor=reconhecer(pdf_posicionado(paginas))
    assert perfil['id']=='tree' and codigo=='9999' and leitor=='habita_composicao_real_v1'


def test_vinculo_historico_nao_substitui_valor_atual_ou_forca_gabarito(tmp_path):
    from conversor.web.service import analisar,PedidoDiagnostico
    demo=documentos_demo()
    book=load_workbook(BytesIO(demo['referencia']))
    book['Dados'].cell(2,30,999)
    out=BytesIO();book.save(out);book.close()
    r=analisar(demo['inadimplencia'],PedidoDiagnostico(data_ref='2026-10-21',modo='A'),
        processamento_id='comparacao_sintetica',destino=tmp_path,cadastro=demo['cadastro'],referencia=out.getvalue(),
        mapeamento_referencia=[{'linha_excel':2,'unidade':'A/1','boleto':'900001','confere':True}])
    assert r['comparacao']['linhas'][0]['codigo']=='VALOR_ORIGINAL_DIVERGENTE'
    assert r['comparacao']['resumo']['dados']==1
    assert next(d['valor']for d in r['decisoes']if d['cota']=='900001')=='85.00'
    assert r['resumo']['elegivel']==2


def test_anotacao_extra_na_referencia_e_reportada_sem_mudar_o_template(tmp_path):
    from conversor.web.service import analisar,PedidoDiagnostico
    demo=documentos_demo();book=load_workbook(BytesIO(demo['referencia']))
    book['Dados'].cell(6,31,'Anotacao sintetica fora do template')
    out=BytesIO();book.save(out);book.close()
    r=analisar(demo['inadimplencia'],PedidoDiagnostico(data_ref='2026-10-21',modo='A'),
        processamento_id='referencia_com_anotacao',destino=tmp_path,cadastro=demo['cadastro'],referencia=out.getvalue())
    assert r['comparacao']['resumo']['valores_coincidentes']==2
    assert r['comparacao']['resumo']['anotacoes_fora_das_30_colunas']==1
    assert any(x['codigo']=='REFERENCIA_CONTEM_ANOTACAO_FORA_DO_TEMPLATE' for x in r['comparacao']['linhas'])
    output=load_workbook(tmp_path/'TESTE_LOCAL_NAO_IMPORTAR.xlsx')
    assert output['Dados'].max_column==30
    output.close()
