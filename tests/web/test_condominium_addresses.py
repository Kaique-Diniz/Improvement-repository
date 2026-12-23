"""Cadastro autenticado e persistente; endereços 100% fictícios."""
from concurrent.futures import ThreadPoolExecutor
import json


from conversor.adapters.condominium_addresses import RepositorioEnderecos
from conversor.domain.canonical import Endereco
from conversor.readers.text_support import ErroLeitura

TREE='/api/condominios/adm_habita/cond_habita/endereco'
PLAZA='/api/condominios/adm_fl/cond_fl/endereco'
ENDERECO={'logradouro':'Rua do Teste Ficticio','numero':'007','cep':'00000001',
    'bairro':'Bairro Inventado','cidade':'Cidade Ficticia','uf':'SP'}


def salvar(c,url=TREE,versao=0,endereco=None):
    return c.put(url,json={'endereco':endereco or ENDERECO,'versao_esperada':versao})


def test_duas_gravacoes_simultaneas_nao_perdem_atualizacao(tmp_path):
    root=tmp_path/'privado';root.mkdir();r=RepositorioEnderecos(root)
    def gravar(numero):
        try:
            p=r.salvar('adm_habita','cond_habita',Endereco(**(ENDERECO|{'numero':numero})),versao_esperada=0,sessao_sha256='a'*64)
            return p.evidencia.versao
        except ErroLeitura as e:return e.codigo
    with ThreadPoolExecutor(max_workers=2)as pool:resultados=list(pool.map(gravar,['1','2']))
    assert sorted(map(str,resultados))==['1','ENDERECO_ALTERADO_POR_OUTRA_SESSAO']
    assert len(json.loads((root/'enderecos_condominios.json').read_text(encoding='utf-8'))['registros'])==1


def test_endereco_cadastrado_parcial_nao_mistura_campos_da_fonte(tmp_path):
    from conversor.export.identifiers import preencher_endereco
    from conversor.adapters.condominium_addresses import RepositorioEnderecos
    root=tmp_path/'privado';root.mkdir()
    padrao=RepositorioEnderecos(root).salvar('adm_fl','cond_fl',Endereco(logradouro='Edificio Ficticio'),
        versao_esperada=0,sessao_sha256='a'*64)
    fonte=Endereco(logradouro='Outro Local Ficticio',numero='999',cep='00000002',uf='RJ',complemento='UNIDADE-FICTICIA')
    antes=fonte.model_dump();saida,_=preencher_endereco(fonte,padrao)
    assert saida.logradouro=='Edificio Ficticio'and saida.numero==saida.cep==saida.uf==''
    assert saida.complemento==fonte.complemento and fonte.model_dump()==antes


def test_sem_endereco_cadastrado_mantem_fonte_inclusive_parcial():
    from conversor.export.identifiers import preencher_endereco
    fonte=Endereco(cidade='Cidade Ficticia',complemento='UNIDADE-FICTICIA')
    assert preencher_endereco(fonte,None)==(fonte,'sem_endereco_configurado')
