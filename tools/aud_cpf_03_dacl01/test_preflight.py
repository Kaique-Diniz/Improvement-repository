"""Somente objetos sintéticos e identidades simuladas; não comprova Windows."""
from contextlib import contextmanager
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tools.aud_cpf_03_dacl01.preflight import diagnosticar, CONTEUDO, MANIFESTO, AMOSTRA
from tools.aud_cpf_03_dacl01.tokens import Identidade
from tools.aud_cpf_03_dacl01.modelo import avaliar_modelo, ContratoInvalido
from tools.aud_cpf_03_dacl01.__main__ import main

RUN = 'a' * 32


class Modelo:
    def __init__(self, base):
        self.root = base
        self.token = Identidade(b'IDENTIDADE_SIMULADA_NAO_WINDOWS', False, False, False, True, True)
        self.opened = []
        self.closed = []
        self.read = []
        self.report = {'schema':'EXP04_WIN_NTFS@1', 'sistema_arquivos':'NTFS',
            'arquivo_herda_dacl':True, 'pasta_herda_dacl':True, 'quantidade_regras':3,
            'regras_amplas_permitindo_leitura':0, 'regras_nao_resolvidas':0,
            'acesso_outro_usuario_testado':False, 'dacl_efetiva_homologada':False,
            'politica_integrada_ao_escritor':False, 'codigo':'DACL_WINDOWS_NAO_VALIDADA'}
    def windows(self): return True
    def base(self): return self.root
    def identidade(self): return self.token
    def inventario(self, _): return self.report
    @contextmanager
    def fixar(self, path, **kwargs):
        self.opened.append(path.name)
        try: yield None
        finally: self.closed.append(path.name)
    def ler(self, path, limite):
        self.read.append(path.name)
        raw = path.read_bytes()
        if len(raw) > limite: raise OSError('SENTINELA_PRIVADA')
        return raw


@pytest.fixture
def area(tmp_path):
    root = tmp_path / ('DACL01-' + RUN);root.mkdir()
    data = json.dumps(CONTEUDO).encode()
    (root/AMOSTRA).write_bytes(data)
    (root/MANIFESTO).write_text(json.dumps({'schema':'DACL01_AREA_SINTETICA@1','execucao_id':RUN,
        'arquivo':AMOSTRA,'sha256_arquivo':sha256(data).hexdigest(),
        'documento_real':False,'proposito':'AUDITORIA_DESCARTAVEL'}))
    return root


def test_diagnostico_modelo_nunca_aprova_b_ou_dacl(area):
    m=Modelo(area.parent);r=diagnosticar(area,_backend=m)
    assert r['ambiente']=='MODELO' and r['estado']=='BLOQUEADO'
    assert r['codigo']=='SEGUNDA_IDENTIDADE_NAO_DISPONIVEL'
    assert r['pre_requisitos_locais_conferidos'] is True
    assert r['dacl_efetiva_homologada'] is r['portao_B_autorizado'] is r['modo_ativo_habilitado'] is False
    assert m.opened==['DACL01-'+RUN,MANIFESTO,AMOSTRA]
    assert m.closed==[AMOSTRA,MANIFESTO,'DACL01-'+RUN]
    text=json.dumps(r)
    assert 'IDENTIDADE_SIMULADA' not in text and str(area) not in text


def test_modo_ativo_recusado_antes_de_qualquer_leitura(area):
    m=Modelo(area.parent);r=diagnosticar(area,ativo=True,_backend=m)
    assert r['codigo']=='MODO_ATIVO_NAO_AUTORIZADO' and not m.opened and not m.read


def test_windows_indisponivel_nao_abre(area):
    m=Modelo(area.parent);m.windows=lambda:False
    r=diagnosticar(area,_backend=m)
    assert r['codigo']=='WINDOWS_REAL_NAO_DISPONIVEL' and not m.opened


@pytest.mark.parametrize('key,value',[('administrador',True),('elevado',True),
    ('privilegios_especiais',True),('primario',False),('interativo',False),('servico',True),('sid',b'')])
def test_tokens_fora_do_cenario_nao_aprovam(area,key,value):
    m=Modelo(area.parent);m.token=replace(m.token,**{key:value})
    r=diagnosticar(area,_backend=m)
    assert r['codigo']==('TOKEN_ATUAL_NAO_VERIFICADO' if key=='sid' else 'TOKEN_FORA_DO_CENARIO_PADRAO') and not m.opened


@pytest.mark.parametrize('kind',['fora','relativo','git','bare','operacional','extra','diretorio','link-quebrado','hardlink'])
def test_caminhos_e_escopos_inadequados(area,kind,tmp_path):
    m=Modelo(area.parent);target=area
    if kind=='fora':m.root=tmp_path/'outro'
    elif kind=='relativo':target=Path('relativo')
    elif kind=='git':(area.parent/'.git').mkdir()
    elif kind=='bare':(area.parent/'objects').mkdir();(area.parent/'config').write_text('')
    elif kind=='operacional':(area.parent/'pyproject.toml').write_text('')
    elif kind=='extra':(area/'terceiro.txt').write_text('SINTETICO')
    elif kind=='diretorio':(area/AMOSTRA).unlink();(area/AMOSTRA).mkdir()
    elif kind=='link-quebrado':
        from tests.windows_support import criar_symlink
        (area/AMOSTRA).unlink();criar_symlink(area/AMOSTRA,area/'ausente')
    else:
        import os
        os.link(area/AMOSTRA,area.parent/'link-sintetico')
    r=diagnosticar(target,_backend=m)
    assert r['estado']=='BLOQUEADO' and not r['pre_requisitos_locais_conferidos'] and not m.read
    assert m.closed==list(reversed(m.opened))


@pytest.mark.parametrize('change',['hash','real','run','filename','extra','duplicate','nonfinite','content'])
def test_manifesto_nao_promove_dados_arbitrarios(area,change):
    p=area/MANIFESTO;d=json.loads(p.read_text())
    if change=='hash':d['sha256_arquivo']='0'*64
    elif change=='real':d['documento_real']=True
    elif change=='run':d['execucao_id']='b'*32
    elif change=='filename':d['arquivo']='../SENTINELA_PRIVADA'
    elif change=='extra':d['nome']='SENTINELA_PRIVADA'
    elif change=='content':(area/AMOSTRA).write_text('SENTINELA_PRIVADA')
    elif change=='duplicate':p.write_text('{"schema":1,"schema":2}')
    else:p.write_text('{"schema":NaN}')
    if change not in ('duplicate','nonfinite'):p.write_text(json.dumps(d))
    m=Modelo(area.parent);r=diagnosticar(area,_backend=m)
    assert r['estado']=='BLOQUEADO' and not r['pre_requisitos_locais_conferidos']
    assert 'SENTINELA' not in json.dumps(r) and m.closed==list(reversed(m.opened))


@pytest.mark.parametrize('field,value',[('dacl_efetiva_homologada',True),('sistema_arquivos','FAT32'),
    ('codigo','APROVADO'),('regras_nao_resolvidas',-1),('quantidade_regras',True),('caminho','SENTINELA_PRIVADA')])
def test_contrato_inventario_invalido_nao_vaza(area,field,value):
    m=Modelo(area.parent);m.report[field]=value;r=diagnosticar(area,_backend=m)
    assert r['codigo']=='INVENTARIO_INSUFICIENTE' and 'SENTINELA' not in json.dumps(r)


def test_excecao_privada_nao_vaza_e_recursos_sao_finalizados(area):
    m=Modelo(area.parent)
    def fail(*a):raise OSError('SENTINELA_PRIVADA')
    m.inventario=fail;r=diagnosticar(area,_backend=m)
    assert r['codigo']=='EVIDENCIA_INSUFICIENTE' and 'SENTINELA' not in json.dumps(r)
    assert m.closed==list(reversed(m.opened))


def test_cli_ativo_nao_habilita_portao(capsys):
    assert main(['--ativo','--area','SENTINELA_PRIVADA'])==2
    text=capsys.readouterr().out
    assert 'MODO_ATIVO_NAO_AUTORIZADO'in text and 'SENTINELA_PRIVADA'not in text


def test_cli_argumento_arbitrario_nao_expoe_entrada(capsys):
    assert main(['--senha','SENTINELA_PRIVADA'])==2
    assert 'SENTINELA_PRIVADA'not in capsys.readouterr().out


def caso_modelo():
    return {'ambiente':'MODELO','identidades_verificadas':True,'identidades_distintas':True,
        'objeto_existente':True,'controle_A_positivo':True,'tentativa_B_real':True,
        'erro_win32':5,'acesso_B':False,'causas_alternativas_excluidas':True,
        'bytes_preservados':True,'correlacao_objeto':True,'repetivel':True}


@pytest.mark.parametrize('field,value',[('identidades_distintas',False),('identidades_verificadas',False),
    ('objeto_existente',False),('controle_A_positivo',False),('tentativa_B_real',False),
    ('acesso_B',True),('erro_win32',2),('erro_win32',3),('erro_win32',32),('erro_win32',33),
    ('causas_alternativas_excluidas',False),('bytes_preservados',False),('correlacao_objeto',False),('repetivel',False)])
def test_logica_do_ensaio_futuro_sem_aceitar_erros_genericos(field,value):
    obj=caso_modelo();obj[field]=value;r=avaliar_modelo(obj)
    assert r['estado']=='NAO_VALIDADO' and not r['comprova_isolamento']
    assert r['codigo']!='CRITERIOS_COERENTES_SOMENTE_NO_MODELO'


def test_modelo_coerente_tambem_nao_gera_prova():
    r=avaliar_modelo(caso_modelo())
    assert r['codigo']=='CRITERIOS_COERENTES_SOMENTE_NO_MODELO' and not r['portao_B_autorizado']


@pytest.mark.parametrize('change',['tipo','extra','estado','bool','erro'])
def test_contrato_modelo_estrito(change):
    obj=caso_modelo()
    if change=='tipo':obj=[]
    elif change=='extra':obj['sid']='SENTINELA_PRIVADA'
    elif change=='estado':obj['ambiente']='NATIVO'
    elif change=='bool':obj['identidades_distintas']=1
    else:obj['erro_win32']=True
    with pytest.raises(ContratoInvalido,match='CONTRATO_MODELO_INVALIDO'):avaliar_modelo(obj)


@pytest.mark.parametrize('iguais',[True,False])
def test_dois_processos_com_mesmo_sid_nao_viram_contas_distintas(iguais):
    from tools.aud_cpf_03_dacl01.modelo import comparar_sids_no_modelo
    a=b'IDENTIDADE_SIMULADA_A';b=bytes(bytearray(a)) if iguais else b'IDENTIDADE_SIMULADA_B'
    assert a is not b
    r=comparar_sids_no_modelo(a,b)
    assert r['identidades_distintas'] is (not iguais)
    assert r['ambiente']=='MODELO' and not r['comprova_isolamento']


def test_documento_real_falso_exige_booleano_na_amostra(area):
    value={'tipo':CONTEUDO['tipo'],'documento_real':0}
    raw=json.dumps(value).encode();(area/AMOSTRA).write_bytes(raw)
    d=json.loads((area/MANIFESTO).read_text());d['sha256_arquivo']=sha256(raw).hexdigest()
    (area/MANIFESTO).write_text(json.dumps(d))
    r=diagnosticar(area,_backend=Modelo(area.parent))
    assert r['codigo']=='AMOSTRA_SINTETICA_NAO_COMPROVADA'


def test_identidade_com_campo_privado_nao_e_repassada(area):
    m=Modelo(area.parent)
    m.token=SimpleNamespace(resumo=lambda:{'SID':'SENTINELA_PRIVADA'})
    r=diagnosticar(area,_backend=m)
    assert r['codigo']=='EVIDENCIA_INSUFICIENTE' and 'SENTINELA'not in json.dumps(r)


def test_python_incompativel_bloqueia_sem_ler_objeto(area,monkeypatch):
    from tools.aud_cpf_03_dacl01 import preflight
    monkeypatch.setattr(preflight,'sys',SimpleNamespace(version_info=(3,11)))
    m=Modelo(area.parent);r=diagnosticar(area,_backend=m)
    assert r['codigo']=='PYTHON_312_OBRIGATORIO' and not m.read


def test_area_ausente_bloqueia_sem_ler_identidade(tmp_path):
    m=Modelo(tmp_path);m.identidade=lambda:pytest.fail('NAO_CONSULTAR_TOKEN')
    assert diagnosticar(_backend=m)['codigo']=='AREA_NAO_INFORMADA'


def test_inventario_parcial_nao_vira_pre_requisito_conferido(area):
    m=Modelo(area.parent);m.report['regras_nao_resolvidas']=1
    r=diagnosticar(area,_backend=m)
    assert r['codigo']=='INVENTARIO_INSUFICIENTE' and not r['pre_requisitos_locais_conferidos']


def test_metadado_negado_nao_e_interpretado_como_ausencia(area,monkeypatch):
    original=Path.lstat
    def negar(path,*a,**kw):
        if path==area.parent/'.git':raise PermissionError('SENTINELA_PRIVADA')
        return original(path,*a,**kw)
    monkeypatch.setattr(Path,'lstat',negar)
    m=Modelo(area.parent);r=diagnosticar(area,_backend=m)
    assert r['codigo']=='EVIDENCIA_INSUFICIENTE' and not r['pre_requisitos_locais_conferidos']
    assert not m.read and 'SENTINELA'not in json.dumps(r)


def test_falha_de_fechamento_nao_mantem_preflight_concluido(area):
    m=Modelo(area.parent)
    original=m.fixar
    @contextmanager
    def fechar_com_falha(path,**kw):
        with original(path,**kw):yield None
        raise OSError('SENTINELA_PRIVADA')
    m.fixar=fechar_com_falha
    r=diagnosticar(area,_backend=m)
    assert r['codigo']=='EVIDENCIA_INSUFICIENTE' and not r['pre_requisitos_locais_conferidos']
    assert not r['portao_B_autorizado'] and 'SENTINELA'not in json.dumps(r)


def test_identidade_nao_verificada_nao_completa_preflight(area):
    m=Modelo(area.parent);obj=m.token.resumo();obj['identidade_atual_verificada']=False
    m.token=SimpleNamespace(resumo=lambda:obj)
    r=diagnosticar(area,_backend=m)
    assert r['codigo']=='EVIDENCIA_INSUFICIENTE' and not m.opened
