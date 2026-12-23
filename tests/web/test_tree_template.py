"""Dados inventados; nenhum endereço ou contato real nas configurações de teste."""
import json

import pytest
from pydantic import ValidationError

from conversor.domain.canonical import Endereco
from conversor.export.identifiers import selecionar_perfil, EnderecoPadrao
from conversor.readers.text_support import ErroLeitura
from conversor.web import service
from tests.web.test_template_identifiers import unidade


def perfil_tree():
    return selecionar_perfil(json.loads(service.PERFIS_SAIDA_PATH.read_bytes()),administradora_id='adm_habita',condominio_id='cond_habita')


def endereco():
    return {'endereco':{'logradouro':'Rua Inteiramente Ficticia','numero':'123','cep':'00000000','bairro':'Bairro Inventado','cidade':'Cidade Inventada','uf':'SP'},
        'evidencia':{'arquivo':'endereco_sintetico.json','sha256':'a'*64,'aba':'declaracao','celulas':{'endereco':'registro_sintetico'}}}


@pytest.mark.parametrize('bloco,codigo',[('1','01'),('2','02'),('DEP','DEP')])
def test_codificacao_tree_explicita_preserva_identidade(bloco,codigo):
    u=unidade(bloco,'0007',condominio='cond_habita',admin='adm_habita');original=u.model_dump()
    assert perfil_tree().codificar(u,administradora_id='adm_habita')==(f'BL{codigo}-UNI0007-TREE MORUMBI',f'BL{codigo}-UNI0007')
    assert u.model_dump()==original


def test_vg_sem_evidencia_nao_recebe_codigo_inventado():
    with pytest.raises(ErroLeitura,match='TORRE_SEM_MAPEAMENTO_DOCUMENTAL'):
        perfil_tree().codificar(unidade('VG',condominio='cond_habita',admin='adm_habita'),administradora_id='adm_habita')


@pytest.mark.parametrize('atual',[Endereco(logradouro='Rua Atual Sintetica'),Endereco(cidade='Cidade Atual'),Endereco(numero='9')])
def test_endereco_cadastrado_prevalece_sobre_fonte_inclusive_parcial(atual):
    perfil=perfil_tree().model_copy(update={'endereco_padrao':EnderecoPadrao.model_validate(endereco())})
    saida,status=perfil.preencher_endereco(atual)
    assert saida==perfil.endereco_padrao.endereco and status=='endereco_explicito_configurado'
    assert saida is not atual


def test_endereco_padrao_preserva_complemento_e_sem_configuracao_preserva_fonte():
    p=perfil_tree().model_copy(update={'endereco_padrao':EnderecoPadrao.model_validate(endereco())})
    saida,status=p.preencher_endereco(Endereco(complemento='CODIGO-UNIDADE'))
    assert saida.logradouro=='Rua Inteiramente Ficticia'and saida.complemento=='CODIGO-UNIDADE'
    assert status=='endereco_explicito_configurado'
    original=Endereco();assert perfil_tree().preencher_endereco(original)==(original,'sem_endereco_configurado')


@pytest.mark.parametrize('campo,valor',[('logradouro',''),('complemento','APTO INVENTADO')])
def test_endereco_ambiguo_ou_complemento_de_unidade_nao_e_padrao(campo,valor):
    data=endereco();data['endereco'][campo]=valor
    with pytest.raises(ValidationError):EnderecoPadrao.model_validate(data)


