"""MVP local efêmero: fachada do diagnóstico existente, sem cadastro persistente."""
import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import gzip
import hmac
import json
from pathlib import Path
import secrets
import stat
import tempfile
import threading
import time
from urllib.parse import urlsplit

import anyio
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.datastructures import Headers, UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from conversor.adapters.document_probe import SondadorLocal
from conversor.adapters.pdf_texto import escopo_extracao
from conversor.adapters.local_addresses import RepositorioEnderecosLocais, diretorio_padrao
from conversor.readers.text_support import ErroLeitura
from conversor.readers.bbz_cadastro import identificar as identificar_cadastro_bbz
from hashlib import sha256

from .service import LIMIT, MAX_LOTE, PERFIS, PedidoDiagnostico, analisar, classificar_lote, reconhecer, separar_lote
from conversor.readers.exp04_identity import validar_cadastro_bbz_protegido
from conversor.readers.cipa_pdf import pdf_cipa_aceito
from conversor.readers import condominio21_pdf, condominio21_unidades
from conversor.readers.pdf_vetorial import eh_texto_vetorial
from conversor.readers.bcf_cadastro_pdf import pdf_bcf_aceito
from conversor.readers.bcf_identity import IdentidadeBCFNaoComprovada
from .local_context import ContextosLocais, ConfiguracaoLocal
from .validation_view import projetar_validacao
from conversor.readers.auto_gestao_identity import IdentidadeTabularNaoComprovada
from conversor.readers.vero_identity import IdentidadeVeroNaoComprovada
from conversor.readers.itajuba_identity import IdentidadeItajubaNaoComprovada
from conversor.readers.beach_parque_identity import IdentidadeBeachParqueNaoComprovada
from conversor.readers.solaris_identity import IdentidadeSolarisNaoComprovada
from conversor.readers.oma_identity import IdentidadeOMANaoComprovada, validar_cadastro_protegido


RETENCAO = 15 * 60
MAX_REQUEST = 3 * LIMIT + 1024 * 1024
MAX_EXCEL = 10 * 1024 * 1024
# Fonte composta: até três relatórios e três cadastros por condomínio (ex.: Soho Residence, Lojas e Salas).
ADICIONAIS = ('inadimplencia_adicional', 'inadimplencia_adicional_2', 'cadastro_adicional', 'cadastro_adicional_2')
# Envio em lote (condomínio com um relatório por torre): papel e torre vêm do conteúdo de cada arquivo.
LOTE = 'lote'
MAX_CACHE = 32 * 1024 * 1024


def parece_cadastro_bbz(conteudo):
    """Relatório de Unidades BBZ enviado no campo do relatório financeiro."""
    if not conteudo or not conteudo.startswith(b'%PDF-'):
        return False
    try:
        identificar_cadastro_bbz(conteudo)
    except ErroLeitura:
        return False
    return True


class UploadExcedido(Exception):
    pass


class FormularioMemoria(MultiPartParser):
    # O limite é aplicado ANTES de escrever o chunk: nunca rolar para disco.
    spool_max_size = LIMIT + 1

    def on_part_begin(self):
        super().on_part_begin()
        self._bytes_part = 0
        self._bytes_header = 0

    def on_header_field(self, data, start, end):
        self._limitar_header(end-start)
        super().on_header_field(data, start, end)

    def on_header_value(self, data, start, end):
        self._limitar_header(end-start)
        super().on_header_value(data, start, end)

    def _limitar_header(self, count):
        self._bytes_header += count
        if self._bytes_header > 8192:
            raise MultiPartException('CABECALHO_MULTIPART_EXCEDIDO')

    def on_end(self):
        self._terminou = True

    def on_part_data(self, data, start, end):
        self._bytes_part += end - start
        if self._current_part.file is not None and self._bytes_part > LIMIT:
            raise UploadExcedido()
        return super().on_part_data(data, start, end)

    async def parse(self):
        try:
            self._terminou = False
            form = await super().parse()
            if not self._terminou:
                raise MultiPartException('FORMULARIO_INCOMPLETO')
            return form
        except BaseException:
            for file in self._files_to_close_on_error:
                file.close()
            raise


@dataclass(repr=False)
class ResultadoTemporario:
    owner: str = field(repr=False)
    resumo: dict = field(repr=False)
    excel: bytes | None = field(repr=False)
    prazo: float
    detalhes: bytes = field(default=b'', repr=False)
    detalhes_comprimidos: bool = False
    ativos: int = 0
    remover: bool = False
    resumo_tamanho: int = 0


@dataclass(repr=False)
class EntregaPendente:
    owner: str
    tipo: str = 'resultado'
    id_: str | None = None
    abandonada: bool = False
    corpo_iniciado: bool = False


def consumir_excecao(future):
    # Recuperar a exceção não impede que o await original a propague. Evita
    # traceback de uma tarefa sem destinatário; nunca registrar seu conteúdo.
    if not future.cancelled():
        future.exception()


class CicloEfemero:
    def __init__(self, *, pai=None, area_enderecos=None, relogio=time.monotonic):
        self.pai, self.relogio = pai, relogio
        self.area_enderecos, self.enderecos = area_enderecos, None
        self.lock = threading.RLock()
        self.sessions, self.attempts, self.results = {}, {}, {}
        self.csrf = {}
        self.sem_login = False
        self.administracao = ContextosLocais(self)
        self.slots = threading.BoundedSemaphore(2)
        self.pendentes = []
        self._identidades = {}
        self._limpeza_lock = threading.Lock()
        self._encerrar_lock = threading.Lock()
        self._encerramento_concluido = False
        self.root = None
        self.pool = None
        self.encerrando = False

    def iniciar(self):
        if self.pool is not None and not self._encerramento_concluido:
            raise RuntimeError('LIMPEZA_TEMPORARIA_PENDENTE')
        self._encerramento_concluido = False
        self.encerrando = False
        if self.area_enderecos is not None:
            self.enderecos = RepositorioEnderecosLocais(self.area_enderecos)
            if self.pai is not None and (self.enderecos.raiz.is_relative_to(Path(self.pai).absolute())
                    or Path(self.pai).absolute().is_relative_to(self.enderecos.raiz)):
                raise ErroLeitura('CONFIGURACAO_LOCAL_SEPARAR_DOCUMENTOS_TEMPORARIOS')
        self.temp = tempfile.TemporaryDirectory(prefix='conversor-efemero-', dir=self.pai)
        self.root = Path(self.temp.name)
        self._registrar_diretorio(self.temp)
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='conversor-efemero')

    @staticmethod
    def _assinatura_diretorio(path):
        path = Path(path).absolute()
        for component in (path, *path.parents):
            info = component.lstat()
            if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
                    or getattr(info, 'st_file_attributes', 0) & 0x400):
                raise OSError('LIMPEZA_TEMPORARIA_PENDENTE')
        info = path.lstat()
        if not info.st_ino:
            raise OSError('LIMPEZA_TEMPORARIA_PENDENTE')
        return info.st_dev, info.st_ino

    def _registrar_diretorio(self, directory):
        path = Path(directory.name).absolute()
        try:
            identity = self._assinatura_diretorio(path)
        except OSError:
            directory._finalizer.detach()
            raise OSError('LIMPEZA_TEMPORARIA_PENDENTE') from None
        with self.lock:
            self._identidades[directory] = (path, identity)

    def _limpar_diretorio(self, directory):
        # I/O somente fora do lock de estado. Não procurar por prefixos e não
        # substituir a remoção protegida da biblioteca padrão por recursão própria.
        with self.lock:
            expected = self._identidades.get(directory)
            root_identity = self._identidades.get(self.temp)
        try:
            if (expected is None or root_identity is None
                    or Path(directory.name).absolute() != expected[0]
                    or self._assinatura_diretorio(expected[0]) != expected[1]
                    or self._assinatura_diretorio(root_identity[0]) != root_identity[1]):
                raise OSError('LIMPEZA_TEMPORARIA_PENDENTE')
        except OSError:
            directory._finalizer.detach()
            self.temp._finalizer.detach()
            raise OSError('LIMPEZA_TEMPORARIA_PENDENTE') from None
        try:
            directory.cleanup()
        except Exception:
            directory._finalizer.detach()
            raise OSError('LIMPEZA_TEMPORARIA_PENDENTE') from None
        with self.lock:
            self._identidades.pop(directory, None)
            if directory in self.pendentes:
                self.pendentes.remove(directory)

    def retomar_limpezas(self, *, encerrar=False):
        # Um único consumidor; lote pequeno e rotação em falhas persistentes.
        if not self._limpeza_lock.acquire(blocking=False):
            return
        try:
            with self.lock:
                batch = self.pendentes[:] if encerrar else self.pendentes[:2]
            for directory in batch:
                try:
                    self._limpar_diretorio(directory)
                except OSError:
                    with self.lock:
                        if directory in self.pendentes:
                            self.pendentes.remove(directory)
                            self.pendentes.append(directory)
        finally:
            self._limpeza_lock.release()

    def limpar(self):
        with self.lock:
            now = self.relogio()
            self.sessions = {s: t for s, t in self.sessions.items() if t > now}
            self.csrf = {s:t for s,t in self.csrf.items() if s in self.sessions}
            self.administracao.limpar(now)
            self.attempts = {ip: [t for t in ts if now-t < 60] for ip, ts in self.attempts.items() if any(now-t < 60 for t in ts)}
            for id_, result in list(self.results.items()):
                if result.prazo <= now or result.owner not in self.sessions:
                    result.remover = True
                if result.remover and not result.ativos:
                    del self.results[id_]

    def abandonar_entrega(self, entrega):
        with self.lock:
            entrega.abandonada = True
            if entrega.id_ is not None:
                if entrega.tipo == 'contexto':
                    ctx = self.administracao.contextos.get(entrega.id_)
                    if ctx is not None and ctx['owner'] == entrega.owner:
                        self.administracao.contextos.pop(entrega.id_, None)
                else:
                    result = self.results.get(entrega.id_)
                    if result is not None and result.owner == entrega.owner:
                        result.remover = True
            self.limpar()

    def identificar(self, raw, owner, escolha, entrega):
        try:
            with self.lock:
                if self.encerrando or entrega.abandonada:
                    return None
            with escopo_extracao():
                data = self.administracao.criar(raw, owner, escolha)
            with self.lock:
                entrega.id_ = data['contexto']
                if entrega.abandonada or self.encerrando or not self.autenticar(owner):
                    self.abandonar_entrega(entrega)
                    return None
            return data
        finally:
            self.slots.release()

    def autenticar(self, token):
        self.limpar()
        with self.lock:
            return self.sessions.get(token, 0) > self.relogio()

    def sair(self, token):
        with self.lock:
            self.sessions.pop(token, None)
        self.limpar()

    def processar(self, files, pedido, owner, entrega=None):
        # A sondagem de segurança do upload e a análise reutilizam a mesma extração.
        with escopo_extracao():
            return self._processar(files, pedido, owner, entrega)

    def _processar(self, files, pedido, owner, entrega=None):
        directory = None
        try:
            if self.encerrando:
                raise HTTPException(503, 'ENCERRANDO')
            with self.lock:
                if entrega is not None and entrega.abandonada:
                    return None
            perfil_bbz_protegido = None
            for role, content in files.items():
                probe = SondadorLocal().sondar(content, arquivo_id=role)
                if (role == 'inadimplencia' and content.startswith(b'%PDF-') and
                        tuple(probe.bloqueios) == ('DOCUMENTO_PROTEGIDO',)):
                    # Só o perfil que declara relatório financeiro protegido sem senha (validado no reconhecimento).
                    perfil_bbz_protegido = reconhecer(content, perfil_informado=pedido.condominio)[0]
                    continue
                if (role.startswith('cadastro') and content.startswith(b'%PDF-') and
                        tuple(probe.bloqueios) == ('DOCUMENTO_PROTEGIDO',)):
                    if perfil_bbz_protegido is None:
                        try:
                            perfil_bbz_protegido = reconhecer(files['inadimplencia'], perfil_informado=pedido.condominio)[0]
                        except ErroLeitura:
                            perfil_bbz_protegido = {}
                    if perfil_bbz_protegido.get('cadastro_pdf_protegido_sem_senha'):
                        validar_cadastro_bbz_protegido(content, perfil_bbz_protegido)
                    elif role == 'cadastro':
                        validar_cadastro_protegido(content, files['inadimplencia'], escolha=pedido.condominio, perfis=PERFIS)
                    else:
                        raise HTTPException(422, 'DOCUMENTO_NAO_EXTRAIVEL_COM_SEGURANCA')
                    continue
                if (role != 'referencia' and content.startswith(b'%PDF-')
                        and tuple(probe.bloqueios) == ('DOCUMENTO_INVALIDO',)
                        and (pdf_cipa_aceito(content) or pdf_bcf_aceito(content))):
                    # Geradores CIPA e BCF (Ghostscript) gravam "startxref" deslocado: mesmas barreiras, xref reconstruída.
                    continue
                if (role != 'referencia' and content.startswith(b'%PDF-')
                        and tuple(probe.bloqueios) == ('PDF_SEM_TEXTO',) and eh_texto_vetorial(content)):
                    # "Microsoft: Print To PDF" (texto só em contornos): só condomínios Condomínio21 autorizados.
                    try:
                        (condominio21_pdf.identificar if role.startswith('inadimplencia')
                         else condominio21_unidades.identificar)(content)
                    except ErroLeitura:
                        raise HTTPException(422, 'DOCUMENTO_NAO_EXTRAIVEL_COM_SEGURANCA')
                    continue
                if probe.tipo not in ('pdf_texto', 'xlsx') or probe.bloqueios or not probe.completo:
                    raise HTTPException(422, 'DOCUMENTO_NAO_EXTRAIVEL_COM_SEGURANCA')
            inadimplencias_adicionais = tuple(files[k] for k in ADICIONAIS if k.startswith('inadimplencia') and k in files)
            cadastros_adicionais = tuple(files[k] for k in ADICIONAIS if k.startswith('cadastro') and k in files)
            lote = [files[k] for k in sorted((k for k in files if k.startswith(LOTE + '_')), key=lambda k: int(k.split('_')[1]))]
            if lote:
                if inadimplencias_adicionais or cadastros_adicionais:
                    raise HTTPException(422, 'LOTE_E_CAMPOS_ADICIONAIS_SIMULTANEOS')
                # O relatório identificado também pode vir no lote: o mesmo arquivo só é lido uma vez.
                principal = sha256(files['inadimplencia']).hexdigest()
                cadastro_campo = sha256(files['cadastro']).hexdigest() if 'cadastro' in files else None
                restantes = [c for c in lote if sha256(c).hexdigest() not in (principal, cadastro_campo)]
                _, financeiros, cadastros_lote = separar_lote([files['inadimplencia'], *restantes],
                                                              condominio=pedido.condominio)
                inadimplencias_adicionais = tuple(c for c in financeiros if sha256(c).hexdigest() != principal)
                cadastros_adicionais = cadastros_lote
            directory = tempfile.TemporaryDirectory(prefix='conversao-', dir=self.root)
            self._registrar_diretorio(directory)
            path = Path(directory.name)
            # Só a configuração administrativa de endereço pode persistir.
            # Inventários, vínculos e fontes continuam restritos à conversão atual.
            result = analisar(files['inadimplencia'], pedido, processamento_id='diagnostico_efemero',
                destino=path, cadastro=files.get('cadastro'), referencia=files.get('referencia'),
                historico=(), estado_historico='nao_disponivel', origem='upload_efemero',
                inadimplencias_adicionais=inadimplencias_adicionais, cadastros_adicionais=cadastros_adicionais,
                repositorio_vinculos=None, buscar_endereco=lambda a,c:self.administracao.buscar_endereco(owner,a,c))
            validacao = projetar_validacao(result.get('validacao_conversao'),
                arquivo_disponivel=result['arquivo_teste_disponivel'])
            excel = None
            if validacao['excel_diagnostico_disponivel']:
                output = path / 'TESTE_LOCAL_NAO_IMPORTAR.xlsx'
                if output.stat().st_size > MAX_EXCEL:
                    raise HTTPException(413, 'RESULTADO_EXCEDE_LIMITE')
                excel = output.read_bytes()
            summary = {k: result[k] for k in ('condominio', 'perfil', 'administradora', 'resumo', 'data_ref', 'modo',
                'arquivo_teste_disponivel', 'autoriza_cobranca', 'permite_exportacao_operacional')}
            summary['validacao_conversao'] = validacao
            summary['arquivo_teste_disponivel'] = validacao['excel_diagnostico_disponivel']
            detalhes = b''
            detalhes_comprimidos = False
            if self.sem_login:
                canonical = json.loads((path/'canonico.json').read_text(encoding='utf-8'))
                payload = {k:result[k] for k in ('decisoes','previa_template','codificacao_template',
                    'endereco_condominio','comparacao','resumo','data_ref','modo','perfil','condominio')}
                payload['boletos'] = {b['id']:b for b in canonical['boletos']}
                if result['perfil']=='terraco_beach_parque' and result['modo']=='B':
                    payload['modo_b_cadastral_beach_parque'] = result['modo_b_cadastral_beach_parque']
                detalhes_json = json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode('utf-8')
                detalhes_gzip = gzip.compress(detalhes_json, compresslevel=6, mtime=0)
                if len(detalhes_gzip) < len(detalhes_json):
                    detalhes = detalhes_gzip
                    detalhes_comprimidos = True
                else:
                    detalhes = detalhes_json
                if len(detalhes)>MAX_CACHE:
                    raise HTTPException(413,'LIMITE_DA_PREVIA_EXCEDIDO')
            summary['avisos'] = ['DIAGNOSTICO_NAO_IMPORTAR', 'HISTORICO_ANTERIOR_NAO_DISPONIVEL',
                'VINCULOS_PERSISTENTES_INDISPONIVEIS_EVIDENCIA_SOMENTE_DESTA_CONVERSAO']
            # Subcondomínios do layout OMA (perfis com oma_subcondominio) entram sem lista fixa.
            for perfil_tabular in ('passaredo', 'forest_hill', 'parque_santa_monica', 'vero_encanto', 'itajuba', 'terraco_beach_parque', 'wish_passeio_castanheiras', 'doutor_boghos_boghossian_fase_i',
                                   *(i for i, p in PERFIS.items() if p.get('oma_subcondominio'))):
                chave_cadastro = 'cadastro_' + perfil_tabular
                if chave_cadastro in result:
                    summary[chave_cadastro] = result[chave_cadastro]
                    chave_revisao = 'revisao_cadastral_' + perfil_tabular
                    summary[chave_revisao] = result[chave_revisao]
                    summary['identificacao_condominio'] = result['identificacao_condominio']
            for perfil_exp04 in ('panorama_diadema_club', 'do_it_pinheiros'):
                chave_cadastro = 'cadastro_' + perfil_exp04
                if chave_cadastro in result:
                    summary[chave_cadastro] = result[chave_cadastro]
                chave_revisao = 'revisao_cadastral_' + perfil_exp04
                if chave_revisao in result:
                    summary[chave_revisao] = result[chave_revisao]
            resumo_tamanho = len(json.dumps(summary, ensure_ascii=False, allow_nan=False,
                                            separators=(',', ':')).encode('utf-8'))
        except HTTPException:
            raise
        except ErroLeitura as error:
            if error.codigo in ('EXP04_POLITICA_COBRANCA_NAO_APROVADA','EXP04_INTEGRACAO_NAO_APROVADA','EXP04_CADASTRO_IDENTIDADE_NAO_COMPROVADA','BBZ_PDF_FINANCEIRO_NAO_HOMOLOGADO',
                    'FONTES_ADICIONAIS_NAO_HABILITADAS_PARA_O_PERFIL','FONTE_COMPOSTA_DE_OUTRO_CONDOMINIO','FONTE_COMPOSTA_DUPLICADA',
                    'CADASTRO_COMPOSTO_DUPLICADO','FONTES_COMPOSTAS_SOBREPOSTAS','CADASTRO_DE_OUTRO_CONDOMINIO',
                    'LOTE_VAZIO_OU_EXCEDE_LIMITE','LOTE_COM_MAIS_DE_UM_CONDOMINIO','LOTE_ARQUIVO_NAO_RECONHECIDO',
                    'LOTE_SEM_RELATORIO_DE_INADIMPLENCIA','SL_BLOCO_DIVERGENTE_DO_RELATORIO'):
                raise HTTPException(422,error.codigo)from None
            if error.codigo in ('PASSAREDO_LAYOUT_RECONHECIDO_INFORME_PERFIL','AUTO_GESTAO_LAYOUT_RECONHECIDO_INFORME_PERFIL','OMA_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL','VERO_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL','ITAJUBA_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL','ITAJUBA_CADASTRO_IDENTIDADE_NAO_COMPROVADA','BPQ_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL','SOLARIS_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL','BCF_IDENTIDADE_PROVAVEL_CONFIRME_PERFIL','IDENTIDADE_DOCUMENTAL_CONFLITANTE'):
                raise HTTPException(422, error.codigo) from None
            raise HTTPException(422, 'DOCUMENTO_NAO_CONVERTIDO_COM_SEGURANCA') from None
        except Exception:
            raise HTTPException(422, 'DOCUMENTO_NAO_CONVERTIDO_COM_SEGURANCA') from None
        finally:
            try:
                if directory is not None:
                    try:
                        self._limpar_diretorio(directory)
                    except OSError:
                        with self.lock:
                            if directory not in self.pendentes:
                                self.pendentes.append(directory)
                        raise HTTPException(500, 'LIMPEZA_TEMPORARIA_PENDENTE') from None
            finally:
                self.slots.release()
        # Não reter nem devolver o resultado se a limpeza dos arquivos falhou.
        with self.lock:
            self.limpar()
            if entrega is not None and entrega.abandonada:
                return None
            if self.encerrando or not self.autenticar(owner):
                raise HTTPException(401, 'SESSAO_ENCERRADA')
            if len(self.results) >= 8 or sum(len(r.excel or b'')+len(r.detalhes)+r.resumo_tamanho for r in self.results.values()) + len(excel or b'')+len(detalhes)+resumo_tamanho > MAX_CACHE:
                raise HTTPException(503, 'LIMITE_DE_RESULTADOS_APAGUE_OU_AGUARDE')
            id_ = secrets.token_urlsafe(24)
            self.results[id_] = ResultadoTemporario(owner, summary, excel, self.relogio()+RETENCAO,
                                                  detalhes=detalhes, detalhes_comprimidos=detalhes_comprimidos,
                                                  resumo_tamanho=resumo_tamanho)
            if entrega is not None:
                entrega.id_ = id_
            return {'id': id_, **summary, 'retencao_segundos': RETENCAO}

    def obter(self, id_, owner):
        self.limpar()
        result = self.results.get(id_)
        if result is None or result.owner != owner or result.remover:
            raise HTTPException(404, 'RESULTADO_INDISPONIVEL')
        return result

    def adquirir_download(self, id_, owner):
        with self.lock:
            result = self.obter(id_, owner)
            if result.resumo.get('validacao_conversao', {}).get('estado') == 'erro_critico':
                raise HTTPException(409, 'EXCEL_BLOQUEADO_PELA_CONFERENCIA')
            if result.excel is None or not result.resumo.get('arquivo_teste_disponivel'):
                raise HTTPException(409, 'SEM_LINHAS_APTAS_PARA_EXCEL_DIAGNOSTICO')
            result.ativos += 1
            return result.excel

    def liberar_download(self, id_):
        with self.lock:
            result = self.results.get(id_)
            if result is not None:
                result.ativos -= 1
                result.remover = True
            self.limpar()

    def liberar_previa(self, id_):
        with self.lock:
            result = self.results.get(id_)
            if result is not None:result.ativos -= 1
            self.limpar()

    def apagar(self, id_, owner):
        with self.lock:
            result = self.obter(id_, owner)
            result.remover = True
            pending = result.ativos > 0
            self.limpar()
            return pending

    def encerrar(self):
        with self._encerrar_lock:
            if self._encerramento_concluido:
                return
            with self.lock:
                self.encerrando = True
            self.pool.shutdown(wait=True)
            with self.lock:
                self.sessions.clear()
            self.limpar()
            self.retomar_limpezas(encerrar=True)
            if self.pendentes:
                self.temp._finalizer.detach()
                raise RuntimeError('LIMPEZA_TEMPORARIA_PENDENTE')
            try:
                self._limpar_diretorio(self.temp)
            except OSError:
                raise RuntimeError('LIMPEZA_TEMPORARIA_PENDENTE') from None
            self._encerramento_concluido = True


class DownloadTemporario(Response):
    def __init__(self, runtime, id_, content):
        self.runtime, self.id_ = runtime, id_
        super().__init__(content, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            headers={'Content-Disposition': 'attachment; filename="DIAGNOSTICO_NAO_IMPORTAR.xlsx"'})

    async def __call__(self, scope, receive, send):
        try:
            with anyio.fail_after(60):
                await super().__call__(scope, receive, send)
        finally:
            self.runtime.liberar_download(self.id_)
            self.body = b''


class PreviaTemporaria(Response):
    def __init__(self,runtime,id_,content,comprimido=False):
        self.runtime,self.id_=runtime,id_
        headers={'Content-Encoding':'gzip'} if comprimido else None
        super().__init__(content=content,media_type='application/json',headers=headers)

    async def __call__(self,scope,receive,send):
        try:
            with anyio.fail_after(60):await super().__call__(scope,receive,send)
        finally:
            self.runtime.liberar_previa(self.id_)
            self.body=b''


class ProtecaoLocal:
    def __init__(self, app, runtime):
        self.app, self.runtime = app, runtime

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        started = False
        async def seguro(message):
            nonlocal started
            if message['type'] == 'http.response.body':
                entrega = scope.get('state', {}).get('_entrega_efemera')
                if entrega is not None:
                    # O transporte já pode aceitar bytes mesmo se o await falhar.
                    # Não inferir que o cliente recebeu ou deixou de receber o ID.
                    entrega.corpo_iniciado = True
            if message['type'] == 'http.response.start':
                started = True
                message['headers'] = list(message.get('headers', [])) + [
                    (b'cache-control', b'no-store'), (b'x-content-type-options', b'nosniff'),
                    (b'referrer-policy', b'no-referrer'),
                    (b'content-security-policy', b"default-src 'self'; script-src 'self'; style-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")]
            await send(message)
        async def reject(status, code):
            await JSONResponse({'detail': code}, status_code=status)(scope, receive, seguro)
        try:
            if urlsplit('http://'+headers.get('host', '')).hostname not in ('127.0.0.1', 'localhost', '::1'):
                return await reject(400, 'HOST_NAO_PERMITIDO')
            if self.runtime.sem_login:
                origin = headers.get('origin')
                if headers.get('sec-fetch-site') in ('cross-site','same-site') or (origin and origin != f"{scope.get('scheme','http')}://{headers.get('host','')}"):
                    return await reject(403,'ORIGEM_NAO_PERMITIDA')
            if scope['method'] not in ('GET', 'HEAD'):
                origin = headers.get('origin')
                if (origin and (urlsplit(origin).netloc != headers.get('host') or urlsplit(origin).scheme != scope['scheme'])) or headers.get('sec-fetch-site') == 'cross-site':
                    return await reject(403, 'ORIGEM_NAO_PERMITIDA')
            token = Request(scope).cookies.get('conversor_session', '')
            if scope['path'].startswith('/api/') and scope['path'] != '/api/sessao' and not self.runtime.autenticar(token):
                return await reject(401, 'AUTENTICACAO_NECESSARIA')
            if self.runtime.sem_login and (scope['method'] not in ('GET','HEAD') or scope['path'].endswith('/excel')):
                expected = self.runtime.csrf.get(token,'')
                if not expected or not hmac.compare_digest(expected,headers.get('x-csrf-token','')):
                    return await reject(403,'CSRF_INVALIDO')
                if scope['method'] not in ('GET','HEAD') and headers.get('origin') != f"{scope.get('scheme','http')}://{headers.get('host','')}":
                    return await reject(403,'ORIGEM_NAO_PERMITIDA')
            try:
                length = int(headers.get('content-length', '0'))
            except ValueError:
                return await reject(400, 'REQUISICAO_INVALIDA')
            if length < 0:
                return await reject(400, 'REQUISICAO_INVALIDA')
            if length > MAX_REQUEST:
                return await reject(413, 'LIMITE_UPLOAD_EXCEDIDO')
            total = 0
            async def limitado():
                nonlocal total
                message = await receive()
                total += len(message.get('body', b''))
                if total > MAX_REQUEST:
                    raise UploadExcedido()
                return message
            await self.app(scope, limitado, seguro)
        except UploadExcedido:
            if not started: await reject(413, 'LIMITE_UPLOAD_EXCEDIDO')
        except asyncio.CancelledError:
            entrega = scope.get('state', {}).get('_entrega_efemera')
            if entrega is not None and not entrega.corpo_iniciado:
                self.runtime.abandonar_entrega(entrega)
            raise
        except Exception:
            # Nem parsers nem traceback do ASGI podem imprimir conteúdo enviado.
            if not started: await reject(500, 'FALHA_LOCAL_SEGURA')


def criar_app_efemero(*, acesso=None, area_temporaria=None, area_enderecos=None, relogio=time.monotonic):
    if acesso is not None and (not isinstance(acesso, str) or not 12 <= len(acesso) <= 128):
        raise ValueError('CHAVE_LOCAL_INVALIDA')
    runtime = CicloEfemero(pai=area_temporaria, area_enderecos=area_enderecos, relogio=relogio)
    runtime.sem_login = acesso is None
    @asynccontextmanager
    async def vida(app):
        runtime.iniciar()
        cleanup = None
        async def janitor():
            nonlocal cleanup
            while True:
                await asyncio.sleep(1)
                runtime.limpar()
                if cleanup is None or cleanup.done():
                    cleanup = asyncio.create_task(asyncio.to_thread(runtime.retomar_limpezas))
                    cleanup.add_done_callback(consumir_excecao)
        cleaner = asyncio.create_task(janitor())
        try:
            yield
        finally:
            cleaner.cancel()
            try: await cleaner
            except asyncio.CancelledError: pass
            if cleanup is not None:
                await asyncio.shield(cleanup)
            await asyncio.to_thread(runtime.encerrar)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=vida)
    app.state.ciclo = runtime
    app.add_middleware(ProtecaoLocal, runtime=runtime)

    @app.exception_handler(RequestValidationError)
    async def parametros_invalidos(request, exc):
        return JSONResponse({'detail':'PARAMETROS_INVALIDOS'},status_code=422)

    class Login(BaseModel):
        model_config = ConfigDict(extra='forbid')
        chave: str = Field(strict=True, max_length=128)

    @app.post('/api/sessao')
    async def login(request: Request):
        if runtime.sem_login:raise HTTPException(405,'SESSAO_AUTOMATICA')
        try:
            data = Login.model_validate(await request.json())
        except Exception:
            raise HTTPException(422, 'PARAMETROS_INVALIDOS') from None
        ip = request.client.host if request.client else 'local'
        with runtime.lock:
            runtime.limpar()
            now = runtime.relogio()
            recent = runtime.attempts.get(ip, [])
            if len(recent) >= 10:
                raise HTTPException(429, 'TENTE_NOVAMENTE_EM_UM_MINUTO')
            if not hmac.compare_digest(data.chave.encode(), acesso.encode()):
                runtime.attempts[ip] = recent+[now]
                raise HTTPException(401, 'CHAVE_INVALIDA')
            if len(runtime.sessions) >= 32:
                raise HTTPException(429, 'LIMITE_DE_SESSOES')
            runtime.attempts.pop(ip, None)
            token = secrets.token_urlsafe(32)
            runtime.sessions[token] = now+8*3600
            runtime.csrf[token] = secrets.token_urlsafe(32)
        response = JSONResponse({'ok': True})
        response.set_cookie('conversor_session', token, httponly=True, samesite='strict', max_age=8*3600,
            secure=request.url.scheme == 'https')
        return response

    @app.get('/api/sessao')
    def sessao(request: Request):
        token=request.cookies.get('conversor_session','')
        if not runtime.autenticar(token):raise HTTPException(401,'SESSAO_ENCERRADA')
        return {'csrf':runtime.csrf[token],'sessao_automatica':runtime.sem_login}

    @app.delete('/api/sessao')
    def logout(request: Request):
        runtime.sair(request.cookies.get('conversor_session', ''))
        response = JSONResponse({'ok': True}); response.delete_cookie('conversor_session')
        return response

    @app.get('/api/config')
    def config():
        return {'perfis': [{'id': p['id'], 'nome': p['nome'], 'administradora': p['administradora']} for p in PERFIS.values()],
            'retencao_segundos': RETENCAO, 'exportacao_operacional': False,
            'vinculos_persistentes': False, 'fontes_anteriores': False}

    async def converter(request, demo=False):
        if runtime.encerrando or not runtime.slots.acquire(blocking=False):
            raise HTTPException(503, 'LIMITE_DE_CONVERSOES_SIMULTANEAS')
        scheduled = False
        form = None
        entrega = None
        try:
            parser = FormularioMemoria(request.headers, request.stream(), max_files=7 + MAX_LOTE, max_fields=4, max_part_size=256)
            form = await parser.parse()
            names = [k for k, _ in form.multi_items()]
            allowed = {'data_ref', 'modo', 'condominio', 'contexto'} | (set() if demo else {'inadimplencia', 'cadastro', 'referencia', LOTE} | set(ADICIONAIS))
            unicos = [k for k in names if k != LOTE]
            if len(unicos) != len(set(unicos)) or not set(names) <= allowed or names.count(LOTE) > MAX_LOTE:
                raise HTTPException(422, 'CAMPOS_INVALIDOS')
            pedido = PedidoDiagnostico(data_ref=form.get('data_ref'), modo=form.get('modo'),
                condominio='auto' if demo else form.get('condominio', 'auto'))
            if demo:
                from .demo import documentos_demo
                files = documentos_demo()
            else:
                files = {}
                for role in ('inadimplencia', 'cadastro', 'referencia', *ADICIONAIS):
                    upload = form.get(role)
                    if upload is None and role != 'inadimplencia': continue
                    if not isinstance(upload, UploadFile): raise HTTPException(422, 'ARQUIVO_NECESSARIO')
                    content = await upload.read(LIMIT+1)
                    types = (b'PK',) if role == 'referencia' else (b'PK', b'%PDF-')
                    if not content or len(content)>LIMIT: raise HTTPException(413, 'ARQUIVO_VAZIO_OU_LIMITE_EXCEDIDO')
                    if not content.startswith(types): raise HTTPException(422, 'FORMATO_INVALIDO')
                    files[role] = content
                for i, upload in enumerate(form.getlist(LOTE), 1):
                    if not isinstance(upload, UploadFile): raise HTTPException(422, 'ARQUIVO_NECESSARIO')
                    content = await upload.read(LIMIT+1)
                    if not content or len(content)>LIMIT: raise HTTPException(413, 'ARQUIVO_VAZIO_OU_LIMITE_EXCEDIDO')
                    if not content.startswith((b'PK', b'%PDF-')): raise HTTPException(422, 'FORMATO_INVALIDO')
                    files[f'{LOTE}_{i}'] = content
            form_contexto = form.get('contexto')
            await form.close(); form = None
            owner = request.cookies.get('conversor_session', '')
            if form_contexto:
                ctx=runtime.administracao.obter(form_contexto,owner)
                if sha256(files['inadimplencia']).hexdigest()!=ctx['sha256'] or pedido.condominio not in ('auto',ctx['perfil']):
                    raise HTTPException(409,'DOCUMENTO_ALTERADO_IDENTIFIQUE_NOVAMENTE')
                # Uso confirmado renova a identificação (metadados, sem documento):
                # permite gerar A e B em sequência com os mesmos arquivos.
                with runtime.lock:
                    ctx['prazo']=runtime.relogio()+900
            entrega = EntregaPendente(owner)
            request.scope.setdefault('state', {})['_entrega_efemera'] = entrega
            future = runtime.pool.submit(runtime.processar, files, pedido, owner, entrega)
            scheduled = True
            wrapped = asyncio.wrap_future(future)
            wrapped.add_done_callback(consumir_excecao)
            return await asyncio.shield(wrapped)
        except asyncio.CancelledError:
            if entrega is not None:
                runtime.abandonar_entrega(entrega)
            raise
        except UploadExcedido:
            raise HTTPException(413, 'LIMITE_UPLOAD_EXCEDIDO') from None
        except (MultiPartException, ValidationError, ValueError):
            raise HTTPException(422, 'FORMULARIO_INVALIDO') from None
        finally:
            try:
                if form is not None: await form.close()
            finally:
                if not scheduled: runtime.slots.release()

    @app.post('/api/conversoes')
    async def upload(request: Request):
        return await converter(request)

    @app.post('/api/exemplo')
    async def exemplo(request: Request):
        return await converter(request, demo=True)

    @app.get('/api/conversoes/{id_}/excel')
    def download(id_: str, request: Request):
        content = runtime.adquirir_download(id_, request.cookies.get('conversor_session', ''))
        return DownloadTemporario(runtime, id_, content)

    @app.get('/api/conversoes/{id_}/validacao')
    def validacao(id_: str, request: Request):
        with runtime.lock:
            result = runtime.obter(id_, request.cookies.get('conversor_session', ''))
            return JSONResponse(result.resumo['validacao_conversao'])

    @app.delete('/api/conversoes/{id_}')
    def apagar(id_: str, request: Request):
        pending = runtime.apagar(id_, request.cookies.get('conversor_session', ''))
        return {'descarte_pendente_de_resposta': pending}

    @app.get('/api/conversoes/{id_}/operacional.xlsx')
    def operacional(id_: str, request: Request):
        with runtime.lock:
            runtime.obter(id_, request.cookies.get('conversor_session', ''))
        raise HTTPException(409, 'EXPORTACAO_OPERACIONAL_NAO_HOMOLOGADA')

    @app.post('/api/identificar-lote')
    async def identificar_lote(request: Request):
        # Somente classificação pelo conteúdo (papel, torre, condomínio); nada é convertido nem retido.
        form=None
        scheduled=False
        if runtime.encerrando or not runtime.slots.acquire(blocking=False):
            raise HTTPException(503,'LIMITE_DE_CONVERSOES_SIMULTANEAS')
        try:
            form=await FormularioMemoria(request.headers,request.stream(),max_files=MAX_LOTE,max_fields=1,max_part_size=64).parse()
            names=[k for k,_ in form.multi_items()]
            if not set(names)<={LOTE,'condominio'} or names.count('condominio')>1 or not 0<names.count(LOTE)<=MAX_LOTE:
                raise HTTPException(422,'CAMPOS_INVALIDOS')
            arquivos=[]
            for upload in form.getlist(LOTE):
                if not isinstance(upload,UploadFile):raise HTTPException(422,'ARQUIVO_NECESSARIO')
                raw=await upload.read(LIMIT+1)
                if not raw or len(raw)>LIMIT:raise HTTPException(413,'LIMITE_UPLOAD_EXCEDIDO')
                arquivos.append(raw)
            escolha=form.get('condominio','auto')
            await form.close();form=None
            def classificar():
                try:
                    with escopo_extracao():
                        seguros=[]
                        for raw in arquivos:
                            probe=SondadorLocal().sondar(raw,arquivo_id='lote')
                            seguros.append(probe.tipo in ('pdf_texto','xlsx') and not probe.bloqueios and probe.completo)
                        resultado=classificar_lote([r if ok else b'' for r,ok in zip(arquivos,seguros)],condominio=escolha)
                        for indice,(item,ok) in enumerate(zip(resultado['itens'],seguros)):
                            if not ok:
                                item.clear();item.update(indice=indice,erro='DOCUMENTO_NAO_EXTRAIVEL_COM_SEGURANCA')
                            item.pop('leitor',None)
                        return resultado
                finally:
                    runtime.slots.release()
            future=runtime.pool.submit(classificar)
            scheduled=True
            return await asyncio.wrap_future(future)
        except ErroLeitura as e:
            raise HTTPException(422,e.codigo if e.codigo.startswith(('LOTE_','FONTES_ADICIONAIS')) else 'DOCUMENTO_NAO_IDENTIFICADO_COM_SEGURANCA') from None
        except (MultiPartException,ValidationError,ValueError):
            raise HTTPException(422,'FORMULARIO_INVALIDO') from None
        finally:
            try:
                if form is not None:await form.close()
            finally:
                if not scheduled:runtime.slots.release()

    @app.post('/api/identificar')
    async def identificar_documento(request: Request):
        form=None
        scheduled=False
        entrega=None
        raw=None
        if runtime.encerrando or not runtime.slots.acquire(blocking=False):
            raise HTTPException(503,'LIMITE_DE_CONVERSOES_SIMULTANEAS')
        try:
            form=await FormularioMemoria(request.headers,request.stream(),max_files=1,max_fields=1,max_part_size=64).parse()
            names=[k for k,_ in form.multi_items()]
            if len(names)!=len(set(names)) or not set(names)<={'inadimplencia','condominio'}:
                raise HTTPException(422,'CAMPOS_INVALIDOS')
            upload=form.get('inadimplencia')
            if not isinstance(upload,UploadFile):raise HTTPException(422,'ARQUIVO_NECESSARIO')
            raw=await upload.read(LIMIT+1)
            if not raw or len(raw)>LIMIT:raise HTTPException(413,'LIMITE_UPLOAD_EXCEDIDO')
            owner=request.cookies.get('conversor_session','')
            escolha=form.get('condominio','auto')
            entrega=EntregaPendente(owner,tipo='contexto')
            request.scope.setdefault('state', {})['_entrega_efemera']=entrega
            future=runtime.pool.submit(runtime.identificar,raw,owner,escolha,entrega)
            scheduled=True
            wrapped=asyncio.wrap_future(future)
            wrapped.add_done_callback(consumir_excecao)
            return await asyncio.shield(wrapped)
        except asyncio.CancelledError:
            if entrega is not None:runtime.abandonar_entrega(entrega)
            raise
        except ErroLeitura as e:
            if isinstance(e,(IdentidadeTabularNaoComprovada,IdentidadeOMANaoComprovada,IdentidadeVeroNaoComprovada,IdentidadeItajubaNaoComprovada,IdentidadeBeachParqueNaoComprovada,IdentidadeSolarisNaoComprovada,IdentidadeBCFNaoComprovada)):
                return JSONResponse({'detail':e.codigo,'confirmacao_necessaria':True,
                    'mensagem':('Relatório de devedores da BCF sem nome do condomínio; confirme o condomínio deste documento.' if isinstance(e,IdentidadeBCFNaoComprovada) else 'Relatório da Administração Solaris sem nome do condomínio; confirme o condomínio deste documento.' if isinstance(e,IdentidadeSolarisNaoComprovada) else 'Beach Parque compatível; confirme a identidade interna do documento.' if isinstance(e,IdentidadeBeachParqueNaoComprovada) else 'Identidade documental BN Planner compatível; confirme o condomínio deste documento.' if isinstance(e,IdentidadeItajubaNaoComprovada) else 'Identidade documental Lello Vero compatível; confirme o condomínio deste documento.' if isinstance(e,IdentidadeVeroNaoComprovada) else 'Identidade documental OMA compatível; confirme o condomínio deste documento.' if isinstance(e,IdentidadeOMANaoComprovada) else 'Layout AUTO GESTÃO reconhecido; condomínio ainda não comprovado. Confirme somente se corresponder ao documento.'),
                    'candidatos':[{'id':id_,'nome':PERFIS[id_]['nome']} for id_ in e.candidatos]},status_code=409)
            if e.codigo!='IDENTIDADE_DOCUMENTAL_CONFLITANTE' and await asyncio.to_thread(parece_cadastro_bbz,raw):
                # Orienta o campo correto; o cadastro nunca é lido como relatório financeiro.
                raise HTTPException(422,'CADASTRO_NO_CAMPO_DE_INADIMPLENCIA') from None
            raise HTTPException(422,'IDENTIDADE_CONFLITANTE' if e.codigo=='IDENTIDADE_DOCUMENTAL_CONFLITANTE' else 'DOCUMENTO_NAO_IDENTIFICADO_COM_SEGURANCA') from None
        except (MultiPartException,ValidationError,ValueError):
            raise HTTPException(422,'FORMULARIO_INVALIDO') from None
        finally:
            try:
                if form is not None:await form.close()
            finally:
                if not scheduled:runtime.slots.release()

    @app.get('/api/contextos/{id_}/configuracao')
    def consultar_configuracao(id_:str,request:Request):
        return runtime.administracao.consultar(id_,request.cookies.get('conversor_session',''))

    @app.put('/api/contextos/{id_}/configuracao')
    def salvar_configuracao(id_:str,dados:ConfiguracaoLocal,request:Request):
        return runtime.administracao.salvar(id_,request.cookies.get('conversor_session',''),dados)

    @app.get('/api/conversoes/{id_}/detalhes')
    def detalhes(id_:str,request:Request):
        with runtime.lock:
            r=runtime.obter(id_,request.cookies.get('conversor_session',''))
            r.ativos += 1
            return PreviaTemporaria(runtime,id_,r.detalhes or b'{}',comprimido=r.detalhes_comprimidos)

    static = Path(__file__).with_name('static')
    @app.get('/')
    def index(request: Request):
        response=FileResponse(static/('classico.html' if runtime.sem_login else 'efemero.html'),media_type='text/html')
        if runtime.sem_login:
            token=request.cookies.get('conversor_session','')
            if not runtime.autenticar(token):
                with runtime.lock:
                    if len(runtime.sessions)>=32:raise HTTPException(429,'LIMITE_DE_SESSOES')
                    token=secrets.token_urlsafe(32);runtime.sessions[token]=runtime.relogio()+8*3600
                    runtime.csrf[token]=secrets.token_urlsafe(32)
                response.set_cookie('conversor_session',token,httponly=True,samesite='strict',max_age=8*3600,secure=request.url.scheme=='https')
        return response
    @app.get('/assets/classico.js')
    def classico_js(): return FileResponse(static/'classico.js',media_type='text/javascript')
    @app.get('/assets/classico.css')
    def classico_css(): return FileResponse(static/'classico.css',media_type='text/css')
    @app.get('/assets/style.css')
    def estilo_classico(): return FileResponse(static/'style.css',media_type='text/css')
    @app.get('/assets/efemero.js')
    def javascript(): return FileResponse(static/'efemero.js', media_type='text/javascript')
    @app.get('/assets/efemero.css')
    def css(): return FileResponse(static/'efemero.css', media_type='text/css')
    return app


def main():
    parser = argparse.ArgumentParser(description='Conversão local efêmera — Excel diagnóstico')
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--enderecos-dir', type=Path, help='Diretório local exclusivo de configuração, fora do Git e dos documentos')
    parser.add_argument('--sem-enderecos-persistentes', action='store_true', help='Manter endereços apenas na sessão')
    args = parser.parse_args()
    if args.sem_enderecos_persistentes and args.enderecos_dir is not None:
        parser.error('Escolha um diretório de endereços ou o modo somente de sessão')
    import uvicorn
    app = criar_app_efemero(area_enderecos=None if args.sem_enderecos_persistentes else (args.enderecos_dir or diretorio_padrao()))
    print(f'Abra http://127.0.0.1:{args.port} — sessão automática; somente neste computador.')
    uvicorn.run(app, host='127.0.0.1', port=args.port, access_log=False, log_level='warning')


if __name__ == '__main__':
    main()
