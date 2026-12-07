"""Diagnóstico passivo; nenhum ensaio efetivo entre identidades é habilitado."""
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import re
import stat
import sys

from .passivo import Nativo

MANIFESTO = '.dacl01-sintetico.json'
AMOSTRA = 'amostra_sintetica.json'
CONTEUDO = {'tipo': 'DACL01_AMOSTRA_SINTETICA', 'documento_real': False}


class Bloqueio(Exception):
    def __init__(self, codigo):
        super().__init__(codigo)


def _json(raw):
    def pairs(items):
        d = {}
        for k, v in items:
            if k in d:
                raise Bloqueio('MANIFESTO_INVALIDO')
            d[k] = v
        return d
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=pairs,
                          parse_constant=lambda _: (_ for _ in ()).throw(Bloqueio('MANIFESTO_INVALIDO')))
    except Bloqueio:
        raise
    except Exception:
        raise Bloqueio('MANIFESTO_INVALIDO') from None


def _validar_diretorio(area, base):
    if (not area.is_absolute() or any(p in ('.', '..') for p in area.parts)
            or str(area.parent) != str(base) or not re.fullmatch(r'DACL01-[0-9a-f]{32}', area.name)):
        raise Bloqueio('ESCOPO_NAO_EXCLUSIVO')
    def presente(path):
        try:
            path.lstat()
            return True
        except FileNotFoundError:
            return False
        # PermissionError/outros erros não comprovam ausência: propagar e bloquear.
    for path in (area, *area.parents):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise Bloqueio('LINK_OU_REPARSE_RECUSADO')
        if not stat.S_ISDIR(info.st_mode):
            raise Bloqueio('ESCOPO_NAO_EXCLUSIVO')
        if presente(path/'.git'):
            raise Bloqueio('AREA_GIT_RECUSADA')
        if sum(presente(path/n) for n in ('HEAD', 'objects', 'refs', 'config')) >= 2:
            raise Bloqueio('AREA_GIT_RECUSADA')
        if presente(path/'src/conversor') or presente(path/'pyproject.toml'):
            raise Bloqueio('AREA_OPERACIONAL_RECUSADA')
    entries = list(area.iterdir())
    if {p.name for p in entries} != {MANIFESTO, AMOSTRA}:
        raise Bloqueio('AREA_CONTEM_OBJETOS_NAO_AUTORIZADOS')
    for p in entries:
        st = p.lstat()
        if stat.S_ISLNK(st.st_mode) or getattr(st, 'st_file_attributes', 0) & 0x400 or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise Bloqueio('LINK_OU_TIPO_RECUSADO')


def diagnosticar(area=None, *, ativo=False, _backend=None):
    modelo = _backend is not None
    out = {'schema': 'DACL01_PREFLIGHT@1', 'ambiente': 'MODELO' if modelo else 'OBSERVACAO_LOCAL',
           'estado': 'BLOQUEADO', 'codigo': 'EVIDENCIA_INSUFICIENTE',
           'somente_leitura': True, 'ensaio_entre_contas_executado': False,
           'segunda_identidade_disponivel': False, 'dacl_efetiva_homologada': False,
           'politica_integrada_ao_escritor': False, 'portao_B_autorizado': False,
           'modo_ativo_habilitado': False, 'pre_requisitos_locais_conferidos': False}
    try:
        if ativo:
            raise Bloqueio('MODO_ATIVO_NAO_AUTORIZADO')
        backend = _backend if modelo else Nativo()
        if not backend.windows():
            raise Bloqueio('WINDOWS_REAL_NAO_DISPONIVEL')
        if area is None:
            raise Bloqueio('AREA_NAO_INFORMADA')
        if sys.version_info[:2] != (3, 12):
            raise Bloqueio('PYTHON_312_OBRIGATORIO')
        identity = backend.identidade()
        summary = identity.resumo()
        names = {'identidade_atual_verificada', 'grupo_administrativo_presente', 'token_elevado',
                 'privilegios_especiais_presentes', 'token_primario', 'bypass_travessia_presente',
                 'token_interativo', 'conta_ou_grupo_de_servico'}
        if (type(summary) is not dict or set(summary) != names or any(type(v) is not bool for v in summary.values())
                or summary['identidade_atual_verificada'] is not True):
            raise Bloqueio('EVIDENCIA_INSUFICIENTE')
        if type(identity.sid) is not bytes or not 8 <= len(identity.sid) <= 68:
            raise Bloqueio('TOKEN_ATUAL_NAO_VERIFICADO')
        out.update(summary)
        if (not identity.sid or identity.administrador or identity.elevado
                or identity.privilegios_especiais or not identity.primario
                or not identity.interativo or identity.servico):
            raise Bloqueio('TOKEN_FORA_DO_CENARIO_PADRAO')
        path, base = Path(area), backend.base()
        # Fixar a área antes de enumerar ou ler os dois objetos permitidos.
        with ExitStack() as stack:
            stack.enter_context(backend.fixar(path, diretorio=True))
            _validar_diretorio(path, base)
            stack.enter_context(backend.fixar(path/MANIFESTO, ler=True))
            stack.enter_context(backend.fixar(path/AMOSTRA, ler=True))
            _validar_diretorio(path, base)
            raw = backend.ler(path/MANIFESTO, 4096)
            doc = _json(raw)
            keys = {'schema', 'execucao_id', 'arquivo', 'sha256_arquivo', 'documento_real', 'proposito'}
            if (type(doc) is not dict or set(doc) != keys or doc['schema'] != 'DACL01_AREA_SINTETICA@1'
                    or doc['execucao_id'] != path.name[7:] or doc['arquivo'] != AMOSTRA
                    or doc['documento_real'] is not False or doc['proposito'] != 'AUDITORIA_DESCARTAVEL'
                    or not isinstance(doc['sha256_arquivo'], str)
                    or not re.fullmatch('[0-9a-f]{64}', doc['sha256_arquivo'])):
                raise Bloqueio('MANIFESTO_INVALIDO')
            sample = backend.ler(path/AMOSTRA, 256)
            sample_obj = _json(sample)
            if (type(sample_obj) is not dict or set(sample_obj) != set(CONTEUDO)
                    or sample_obj['tipo'] != CONTEUDO['tipo'] or sample_obj['documento_real'] is not False
                    or hashlib.sha256(sample).hexdigest() != doc['sha256_arquivo']):
                raise Bloqueio('AMOSTRA_SINTETICA_NAO_COMPROVADA')
            inventory = backend.inventario(path/AMOSTRA)
            inv_keys = {'schema', 'sistema_arquivos', 'arquivo_herda_dacl', 'pasta_herda_dacl',
                        'quantidade_regras', 'regras_amplas_permitindo_leitura', 'regras_nao_resolvidas',
                        'acesso_outro_usuario_testado', 'dacl_efetiva_homologada', 'politica_integrada_ao_escritor', 'codigo'}
            if (type(inventory) is not dict or set(inventory) != inv_keys
                    or any(type(inventory[k]) is not int or inventory[k] < 0 for k in
                       ('quantidade_regras', 'regras_amplas_permitindo_leitura', 'regras_nao_resolvidas'))
                    or any(type(inventory[k]) is not bool for k in ('arquivo_herda_dacl', 'pasta_herda_dacl'))
                    or inventory['regras_nao_resolvidas'] != 0
                    or inventory['sistema_arquivos'] != 'NTFS' or inventory['schema'] != 'EXP04_WIN_NTFS@1'
                    or inventory['codigo'] != 'DACL_WINDOWS_NAO_VALIDADA'
                    or any(inventory[k] is not False for k in ('acesso_outro_usuario_testado',
                       'dacl_efetiva_homologada', 'politica_integrada_ao_escritor'))):
                raise Bloqueio('INVENTARIO_INSUFICIENTE')
            if backend.ler(path/MANIFESTO, 4096) != raw or backend.ler(path/AMOSTRA, 256) != sample:
                raise Bloqueio('INTEGRIDADE_DIVERGENTE')
            out.update(execucao_id=doc['execucao_id'], inventario_ntfs=inventory)
        _validar_diretorio(path, base)
        out['pre_requisitos_locais_conferidos'] = True
        raise Bloqueio('SEGUNDA_IDENTIDADE_NAO_DISPONIVEL')
    except Bloqueio as e:
        out['codigo'] = str(e)
    except Exception:
        out['codigo'] = 'EVIDENCIA_INSUFICIENTE'
    return out
