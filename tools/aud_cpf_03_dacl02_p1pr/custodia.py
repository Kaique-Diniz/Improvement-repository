"""Validação/adversários em memória; não assina, transporta ou persiste evidências."""
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from types import MappingProxyType

from .identidade import (Recusa, TokenModelo, correlacionar, exigir, identidades_distintas,
                        inteiro, privado_canonico, projetar)

VERSAO = 'P1PR_EVENTO_MODELO@1'


def hexa(v, size):exigir(type(v) is str and re.fullmatch('[0-9a-f]{'+str(size)+'}', v) is not None)


@dataclass(frozen=True, repr=False)
class ContextoModelo:
    run: str
    nonce_execucao: str
    inicio: int
    fim: int
    identidade_A: TokenModelo
    identidade_B: TokenModelo
    codigo_sha: str
    politica_sha: str
    politica_aprovada_somente_modelo: bool
    volume: int
    file_id: bytes
    artefato_sha: str
    sentinela_sha: str


@dataclass(frozen=True, repr=False)
class EventoModelo:
    origem: str
    versao: str
    run: str
    nonce_execucao: str
    evento_id: str
    nonce_evento: str
    agente: str
    versao_agente: str
    codigo_sha: str
    politica_sha: str
    sequencia: int
    momento: int
    token_antes: TokenModelo
    token_depois: TokenModelo
    volume: int
    file_id: bytes
    artefato_sha: str
    sentinela_sha: str
    resultado: str
    erro_win32: int
    observacao_executada: bool
    atestado_modelo_id: str
    hash_declarado: str
    alega_autenticidade_real: bool = False


def corpo_privado(e):
    # Não publicar o corpo nem seu hash (que inclui identidade privada).
    exigir(type(e) is EventoModelo)
    return {'origem': e.origem, 'versao': e.versao, 'run': e.run,
            'nonce_execucao': e.nonce_execucao, 'evento_id': e.evento_id,
            'nonce_evento': e.nonce_evento, 'agente': e.agente, 'versao_agente': e.versao_agente,
            'codigo_sha': e.codigo_sha, 'politica_sha': e.politica_sha,
            'sequencia': e.sequencia, 'momento': e.momento,
            'token_antes': privado_canonico(e.token_antes), 'token_depois': privado_canonico(e.token_depois),
            'volume': e.volume, 'file_id': e.file_id.hex(), 'artefato_sha': e.artefato_sha,
            'sentinela_sha': e.sentinela_sha, 'resultado': e.resultado,
            'erro_win32': e.erro_win32, 'observacao_executada': e.observacao_executada,
            'atestado_modelo_id': e.atestado_modelo_id, 'alega_autenticidade_real': e.alega_autenticidade_real}


def digest_modelo(e):
    return sha256(json.dumps(corpo_privado(e), sort_keys=True, separators=(',', ':'),
                             ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()


@dataclass(frozen=True, repr=False)
class AtestadoModelo:
    identificador: str
    evento_id: str
    run: str
    agente: str
    hash_evento: str


class AutoridadeModelo:
    """Registro de expectativas sintéticas, NÃO autoridade/assinatura real."""
    def __init__(self, atestados):
        exigir(type(atestados) is tuple and len(atestados) <= 64)
        table = {}
        for a in atestados:
            exigir(type(a) is AtestadoModelo)
            for v in (a.identificador, a.evento_id, a.run):hexa(v, 32)
            hexa(a.hash_evento, 64);exigir(a.agente in ('A', 'B'))
            exigir(a.identificador not in table)
            table[a.identificador] = a
        self._table = MappingProxyType(table)

    def conferir(self, evento):
        at = self._table.get(evento.atestado_modelo_id)
        exigir(at is not None, 'ORIGEM_NAO_ATESTADA_NEM_NO_MODELO')
        exigir((at.evento_id, at.run, at.agente, at.hash_evento) ==
               (evento.evento_id, evento.run, evento.agente, evento.hash_declarado),
               'ATESTADO_MODELO_NAO_CORRESPONDE_A_ORIGEM')


def saida(codigo, estado='BLOQUEADO', count=0):
    return {'schema': 'P1PR_CUSTODIA@1', 'origem': 'MODELO', 'estado': estado, 'codigo': codigo,
            'eventos_modelo_validados': count, 'autenticidade_real_comprovada': False,
            'antirreplay_duravel_implementado': False, 'interoperabilidade_Win32_comprovada': False,
            'DACL_efetiva_homologada': False, 'P1B_autorizado': False, 'backend_real_ativado': False}


class SessaoModelo:
    def __init__(self):
        self._runs = set()
        self._nonces = set()

    def avaliar(self, ctx, eventos, autoridade):
        count = 0
        try:
            exigir(type(ctx) is ContextoModelo and type(autoridade) is AutoridadeModelo)
            hexa(ctx.run, 32);hexa(ctx.nonce_execucao, 32)
            exigir(ctx.run not in self._runs and ctx.nonce_execucao not in self._nonces, 'RUN_OU_NONCE_REUTILIZADO')
            self._runs.add(ctx.run);self._nonces.add(ctx.nonce_execucao)
            inteiro(ctx.inicio);inteiro(ctx.fim);exigir(ctx.inicio < ctx.fim)
            identidades_distintas(ctx.identidade_A, ctx.identidade_B)
            exigir(ctx.politica_aprovada_somente_modelo is True, 'POLITICA_MODELO_NAO_APROVADA')
            for v in (ctx.codigo_sha, ctx.politica_sha, ctx.artefato_sha, ctx.sentinela_sha):hexa(v, 64)
            inteiro(ctx.volume, 1);exigir(type(ctx.file_id) is bytes and len(ctx.file_id) == 16)
            exigir(type(eventos) is tuple and len(eventos) == 4, 'EVIDENCIA_INCOMPLETA')
            ids, results, ultimo_momento = set(), {}, ctx.inicio
            for seq, e in enumerate(eventos, 1):
                exigir(type(e) is EventoModelo)
                exigir(all(type(v) is str for v in (e.origem, e.versao, e.run, e.nonce_execucao,
                    e.evento_id, e.nonce_evento, e.agente, e.versao_agente, e.codigo_sha,
                    e.politica_sha, e.artefato_sha, e.sentinela_sha, e.resultado,
                    e.atestado_modelo_id, e.hash_declarado)))
                exigir(e.origem == 'MODELO' and e.versao == VERSAO, 'MODELO_NAO_PODE_SER_NATIVO')
                exigir(e.alega_autenticidade_real is False, 'AUTENTICIDADE_REAL_ALEGADA_SEM_PROVA')
                exigir(e.run == ctx.run and e.nonce_execucao == ctx.nonce_execucao, 'EVENTO_DE_OUTRA_EXECUCAO')
                for v in (e.evento_id, e.nonce_evento, e.atestado_modelo_id):hexa(v, 32)
                exigir(e.evento_id not in ids, 'EVENTO_DUPLICADO');ids.add(e.evento_id)
                exigir(e.nonce_evento not in self._nonces, 'NONCE_EVENTO_REPETIDO')
                inteiro(e.sequencia, 1, 4);inteiro(e.momento)
                exigir(e.sequencia == seq and ultimo_momento <= e.momento <= ctx.fim, 'EVENTO_FORA_DE_ORDEM')
                ultimo_momento = e.momento
                alias = 'A' if seq in (1, 3) else 'B'
                exigir(e.agente == alias and e.versao_agente == 'AGENTE_MODELO@1', 'AGENTE_OU_VERSAO_INCOMPATIVEL')
                exigir((e.codigo_sha, e.politica_sha) == (ctx.codigo_sha, ctx.politica_sha), 'CODIGO_OU_POLITICA_DIVERGENTE')
                esperado = ctx.identidade_A if alias == 'A' else ctx.identidade_B
                correlacionar(e.token_antes, e.token_depois, esperado, ctx.inicio, e.momento, ctx.fim)
                inteiro(e.volume, 1);exigir(type(e.file_id) is bytes and len(e.file_id) == 16)
                exigir((e.volume, e.file_id) == (ctx.volume, ctx.file_id), 'OBJETO_FISICO_DIVERGENTE')
                exigir((e.artefato_sha, e.sentinela_sha) == (ctx.artefato_sha, ctx.sentinela_sha), 'HASH_ARTEFATO_OU_SENTINELA_DIVERGENTE')
                exigir(e.observacao_executada is True, 'OBSERVACAO_NAO_EXECUTADA')
                exigir(e.resultado in ('PERMITIDO', 'NEGADO'))
                inteiro(e.erro_win32, 0, 0xFFFFFFFF)
                exigir((e.resultado == 'PERMITIDO' and e.erro_win32 == 0) or
                       (e.resultado == 'NEGADO' and e.erro_win32 == 5), 'ERRO_NAO_COMPROVA_NEGACAO_DACL')
                hexa(e.hash_declarado, 64)
                exigir(digest_modelo(e) == e.hash_declarado, 'HASH_EVENTO_DIVERGENTE')
                AutoridadeModelo.conferir(autoridade, e)
                self._nonces.add(e.nonce_evento)
                exigir(alias not in results or results[alias] == e.resultado, 'EVENTOS_CONTRADITORIOS')
                results[alias] = e.resultado;count += 1
            exigir(results['A'] == 'PERMITIDO', 'POSITIVO_A_INSUFICIENTE')
            if results['B'] == 'PERMITIDO':return saida('ACESSO_B_CONTRARIO_SOMENTE_NO_MODELO', 'REPROVADO', count)
            out = saida('INTEGRIDADE_ORIGEM_FRESCOR_COERENTES_SOMENTE_MODELO', 'NAO_VALIDADO', count)
            out['identidades_modelo'] = [projetar(ctx.identidade_A, 'A'), projetar(ctx.identidade_B, 'B')]
            return out
        except Recusa as error:
            return saida(error.codigo, count=count)
        except Exception:
            return saida('CONTRATO_MODELO_INVALIDO', count=count)
