"""Configuração administrativa local: seis campos, sem arquivos de conversão.

Reutiliza o histórico versionado e a escrita atômica do repositório existente.
As verificações de caminhos não constituem homologação de DACL Windows.
"""
import os
from pathlib import Path
import stat
import subprocess

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from conversor.adapters.condominium_addresses import RepositorioEnderecos
from conversor.readers.text_support import ErroLeitura


class EnderecoLocal(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, hide_input_in_errors=True)
    logradouro: str = Field(min_length=1, max_length=200)
    numero: str = Field(default='', max_length=30)
    cep: str = Field(default='', pattern=r'^(?:[0-9]{8})?$')
    bairro: str = Field(default='', max_length=120)
    cidade: str = Field(default='', max_length=120)
    uf: str = Field(default='', pattern=r'^(?:[A-Z]{2})?$')

    @field_validator('*')
    @classmethod
    def texto_administrativo(cls, value, info):
        if any(ord(c) < 32 or ord(c) == 127 for c in value) or (
                info.field_name == 'logradouro' and not value.strip()):
            raise ValueError('ENDERECO_LOCAL_INVALIDO')
        return value


def diretorio_padrao():
    if os.name == 'nt':
        root = os.environ.get('LOCALAPPDATA')
        if not root:
            raise ErroLeitura('CONFIGURACAO_LOCAL_INDISPONIVEL')
        return Path(root) / 'ConversorMVP' / 'enderecos'
    return Path(os.environ.get('XDG_STATE_HOME', str(Path.home()/'.local'/'state'))) / 'ConversorMVP' / 'enderecos'


class RepositorioEnderecosLocais(RepositorioEnderecos):
    PERMITIDOS = frozenset(('enderecos_condominios.json', '.enderecos_condominios.lock'))

    def __init__(self, raiz):
        raiz = Path(raiz)
        if not raiz.is_absolute() or '..' in raiz.parts:
            raise ErroLeitura('CONFIGURACAO_LOCAL_EXIGE_CAMINHO_ABSOLUTO')
        self.raiz = raiz
        self._conferir_area()
        raiz.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._conferir_area()
        super().__init__(raiz, limite_bytes=1024*1024)

    def _conferir_area(self):
        projeto = Path(__file__).resolve().parents[3]
        if self.raiz.is_relative_to(projeto):
            raise ErroLeitura('CONFIGURACAO_LOCAL_DEVE_FICAR_FORA_DO_PROJETO')
        if any(p.casefold().startswith(('onedrive', 'dropbox', 'google drive', 'googledrive'))
                for p in self.raiz.parts) or str(self.raiz).startswith(('\\\\', '//')):
            raise ErroLeitura('CONFIGURACAO_LOCAL_EXIGE_AREA_LOCAL')
        for p in (*reversed(self.raiz.parents), self.raiz):
            try:
                st = p.lstat()
            except FileNotFoundError:
                continue
            if stat.S_ISLNK(st.st_mode) or getattr(st, 'st_file_attributes', 0) & 0x400:
                raise ErroLeitura('CONFIGURACAO_LOCAL_NAO_PODE_SER_LINK')
            if not stat.S_ISDIR(st.st_mode):
                raise ErroLeitura('CONFIGURACAO_LOCAL_AREA_INVALIDA')
            if os.path.lexists(p/'.git') or ((p/'HEAD').is_file() and (p/'objects').is_dir()):
                raise ErroLeitura('CONFIGURACAO_LOCAL_DEVE_FICAR_FORA_DO_GIT')
        existente = next(p for p in (self.raiz, *self.raiz.parents) if p.is_dir())
        try:
            result = subprocess.run(['git', '-C', str(existente), 'rev-parse', '--git-dir'],
                capture_output=True, timeout=5,
                env={**{k:v for k,v in os.environ.items() if not k.startswith('GIT_')}, 'LC_ALL':'C'})
        except (OSError, subprocess.TimeoutExpired):
            raise ErroLeitura('CONFIGURACAO_LOCAL_AREA_NAO_VERIFICADA') from None
        if result.returncode == 0:
            raise ErroLeitura('CONFIGURACAO_LOCAL_DEVE_FICAR_FORA_DO_GIT')
        if result.returncode != 128 or b'not a git repository' not in result.stderr:
            raise ErroLeitura('CONFIGURACAO_LOCAL_AREA_NAO_VERIFICADA')
        if self.raiz.exists():
            for child in self.raiz.iterdir():
                st = child.lstat()
                if (child.name not in self.PERMITIDOS or not stat.S_ISREG(st.st_mode)
                        or st.st_nlink != 1 or getattr(st, 'st_file_attributes', 0) & 0x400):
                    raise ErroLeitura('CONFIGURACAO_LOCAL_EXIGE_AREA_EXCLUSIVA')

    def _conferir_caminhos(self):
        self._conferir_area()
        super()._conferir_caminhos()

    def _carregar(self):
        acervo = super()._carregar()
        try:
            for registro in acervo.registros:
                EnderecoLocal.model_validate(registro.padrao.endereco.model_dump(exclude={'complemento'}))
        except ValidationError:
            raise ErroLeitura('CADASTRO_ENDERECOS_INVALIDO') from None
        return acervo

    def salvar(self, administradora_id, condominio_id, endereco, **kwargs):
        EnderecoLocal.model_validate(endereco.model_dump(exclude={'complemento'}))
        if endereco.complemento:
            raise ErroLeitura('ENDERECO_LOCAL_INVALIDO')
        return super().salvar(administradora_id, condominio_id, endereco, **kwargs)

    def _serializar(self, acervo):
        return acervo.model_dump(mode='json', exclude={
            'registros': {'__all__': {'padrao': {'endereco': {'complemento'}}}}})
