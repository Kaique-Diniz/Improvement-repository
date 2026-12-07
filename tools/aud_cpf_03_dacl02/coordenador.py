"""Coordenador exclusivamente de modelos, com resultados públicos reduzidos.

Não contém adaptador de filesystem, Win32, credenciais ou execução de processos.
Não autentica fatos nativos nem aceita alegações de ambiente NATIVO.
"""
import hashlib
from pathlib import PureWindowsPath
import re

from .acesso import BackendModelo
from .contratos import (Codigo, ComponenteModelo, Estado, ExecucaoModelo, Falha,
                        LaboratorioModelo, ObjetoModelo, ObservacaoModelo,
                        Operacao, PedidoModelo, PoliticaModelo, booleanos, exigir, inteiro)
from .identidade import projetar_identidade

CONTEUDO = b'{"tipo":"DACL02_AMOSTRA_SINTETICA","documento_real":false}\n'
SENTINELA = b'SENTINELA_SINTETICA_DACL02'


def _objeto(obj):
    exigir(type(obj) is ObjetoModelo)
    inteiro(obj.volume, 1)
    exigir(type(obj.file_id) is bytes and len(obj.file_id) == 16)
    exigir(type(obj.sha256) is str and re.fullmatch('[0-9a-f]{64}', obj.sha256) is not None)


def _laboratorio(lab, run):
    exigir(type(lab) is LaboratorioModelo)
    root = PureWindowsPath('C:/LAB_DACL02') / run
    exigir(type(lab.raiz) is str and PureWindowsPath(lab.raiz) == root, Codigo.ESCOPO)
    exigir(type(lab.arquivos) is tuple and lab.arquivos == ('amostra.json', 'manifesto.json'), Codigo.EXTRAS)
    expected = (*reversed(root.parents), root, root/'amostra.json', root/'manifesto.json')
    exigir(type(lab.componentes) is tuple and len(lab.componentes) == len(expected), Codigo.ESCOPO)
    for i, component in enumerate(lab.componentes):
        exigir(type(component) is ComponenteModelo)
        booleanos(component.reparse, component.diretorio)
        exigir(type(component.caminho) is str and PureWindowsPath(component.caminho) == expected[i], Codigo.ESCOPO)
        exigir(not component.reparse, Codigo.REPARSE)
        exigir(component.diretorio == (i < len(expected)-2), Codigo.ESCOPO)
        inteiro(component.numero_links, 1)
        exigir(component.diretorio or component.numero_links == 1, Codigo.REPARSE)
    exigir(type(lab.alvo) is str and PureWindowsPath(lab.alvo) == root/'amostra.json', Codigo.ESCOPO)
    booleanos(lab.existe)
    exigir(lab.existe, Codigo.OBJETO)
    _objeto(lab.objeto)
    exigir(type(lab.conteudo_sintetico) is bytes and lab.conteudo_sintetico == CONTEUDO, Codigo.ESCOPO)
    exigir(hashlib.sha256(lab.conteudo_sintetico).hexdigest() == lab.objeto.sha256, Codigo.HASH)
    exigir(type(lab.sentinela_antes) is bytes and lab.sentinela_antes == SENTINELA, Codigo.ESCOPO)
    exigir(type(lab.sentinela_depois) is bytes and lab.sentinela_depois == lab.sentinela_antes, Codigo.HASH)


def _correlacionar(obj, expected):
    _objeto(obj)
    exigir((obj.volume, obj.file_id) == (expected.volume, expected.file_id), Codigo.FISICA, Estado.INCONCLUSIVO)
    exigir(obj.sha256 == expected.sha256, Codigo.HASH, Estado.INCONCLUSIVO)


def _avaliar_observacao(obs, pedido, lab, inicio, fim):
    exigir(type(obs) is ObservacaoModelo and type(obs.pedido) is PedidoModelo)
    p = obs.pedido
    exigir(p.run_id == pedido.run_id, Codigo.EXECUCAO)
    exigir(type(p.papel) is str and p.papel == pedido.papel)
    inteiro(p.repeticao, 1, 2)
    exigir(p.repeticao == pedido.repeticao, Codigo.EXECUCAO)
    exigir(type(p.operacao) is Operacao and p.operacao == Operacao.LER_CONTEUDO, Codigo.DIREITO, Estado.INCONCLUSIVO)
    for value in (p.direito, p.compartilhamento, p.disposicao):
        inteiro(value, 0, 0xFFFFFFFF)
    # FILE_READ_DATA, share completo, OPEN_EXISTING; nenhum GENERIC_READ implícito.
    exigir((p.direito, p.compartilhamento, p.disposicao) == (1, 7, 3), Codigo.DIREITO, Estado.INCONCLUSIVO)
    inteiro(obs.momento)
    exigir(inicio <= obs.momento <= fim, Codigo.TEMPO)
    booleanos(obs.executada, obs.existe, obs.abriu, obs.leu,
              obs.pins_conflitantes_liberados, obs.causas_alternativas_excluidas)
    exigir(obs.executada, Codigo.NAO_EXECUTADO)
    exigir(obs.existe, Codigo.OBJETO, Estado.INCONCLUSIVO)
    _correlacionar(obs.antes, lab.objeto)
    _correlacionar(obs.depois, lab.objeto)
    exigir(type(obs.bytes_lidos) is bytes and len(obs.bytes_lidos) <= len(CONTEUDO))
    inteiro(obs.erro_win32, 0, 0xFFFFFFFF)
    exigir(type(obs.origem_negacao) is str and obs.origem_negacao in ('OBJETO', 'ANCESTRAL', 'INDETERMINADA'))
    exigir(obs.pins_conflitantes_liberados and obs.erro_win32 not in (32, 33), Codigo.COMPARTILHAMENTO, Estado.INCONCLUSIVO)
    if pedido.papel == 'A':
        exigir(obs.abriu and obs.leu and obs.erro_win32 == 0
               and obs.bytes_lidos == CONTEUDO, Codigo.POSITIVO, Estado.INCONCLUSIVO)
        return None
    if obs.abriu:
        # A concessão de FILE_READ_DATA já contradiz a negação de abertura proposta.
        raise Falha(Codigo.ACESSO_B, Estado.REPROVADO)
    exigir(not obs.leu and obs.bytes_lidos == b'', Codigo.CONTEXTO, Estado.INCONCLUSIVO)
    exigir(obs.erro_win32 == 5 and obs.causas_alternativas_excluidas
           and obs.origem_negacao != 'INDETERMINADA', Codigo.CONTEXTO, Estado.INCONCLUSIVO)
    return obs.origem_negacao


def resultado(codigo, estado):
    # Lista positiva de campos. Nunca ecoar objetos, exceções, SID, caminhos ou conteúdo.
    return {'schema': 'DACL02_P0_MODELO@1', 'ambiente': 'MODELO',
            'estado': estado.value if estado != Estado.APROVADO else Estado.NAO_VALIDADO.value,
            'codigo': codigo.value, 'dacl_efetiva_homologada': False,
            'politica_real_aprovada': False, 'ensaio_real_entre_contas_executado': False,
            'backend_real_disponivel': False, 'P1_autorizado': False,
            'politica_integrada_ao_escritor': False}


class CoordenadorModelo:
    def __init__(self):
        self._runs = set()  # Proteção contra reuso nesta instância; não é custódia durável.

    def executar(self, execucao, backend):
        try:
            exigir(type(execucao) is ExecucaoModelo)
            exigir(execucao.ambiente == 'MODELO', Codigo.NATIVO)
            exigir(type(backend) is BackendModelo, Codigo.NATIVO)
            exigir(backend.indice == backend.abertos == backend.fechados == backend.fechamentos_tentados == 0, Codigo.REUSO)
            run = execucao.run_id
            exigir(type(run) is str and re.fullmatch('[0-9a-f]{32}', run) is not None)
            exigir(run not in self._runs, Codigo.REUSO)
            self._runs.add(run)
            inteiro(execucao.inicio)
            inteiro(execucao.fim)
            exigir(execucao.inicio < execucao.fim, Codigo.TEMPO)
            booleanos(execucao.vm_autorizada_somente_no_modelo,
                      execucao.segunda_identidade_disponivel_no_modelo)
            exigir(execucao.vm_autorizada_somente_no_modelo, Codigo.AMBIENTE)
            exigir(execucao.segunda_identidade_disponivel_no_modelo, Codigo.B_AUSENTE)
            p = execucao.politica
            exigir(type(p) is PoliticaModelo)
            exigir(p.run_id == run, Codigo.EXECUCAO)
            booleanos(p.aprovada_somente_no_modelo, p.proprietario_declarado,
                      p.ancestrais_declarados, p.demais_identidades_declaradas)
            exigir(p.versao == 'PROPOSTA_LEITURA@1' and p.leitura_A == 'PERMITIDO' and p.leitura_B == 'NEGADO')
            exigir(p.aprovada_somente_no_modelo and p.proprietario_declarado
                   and p.ancestrais_declarados and p.demais_identidades_declaradas, Codigo.POLITICA)
            exigir(type(execucao.identidades) is tuple and len(execucao.identidades) == 2, Codigo.B_AUSENTE)
            projections = []
            for i, papel in enumerate(('A', 'B')):
                projections.append(projetar_identidade(execucao.identidades[i], run, papel, execucao.inicio, execucao.fim))
            a, b = execucao.identidades
            exigir(a.token.sid != b.token.sid, Codigo.MESMO_SID)
            exigir(a.authentication_id != b.authentication_id, Codigo.TEMPO)
            _laboratorio(execucao.laboratorio, run)
            exigir(len(backend.observacoes) == 4, Codigo.NAO_EXECUTADO)
            last = max(a.momento, b.momento)
            origens = []
            for repeticao in (1, 2):
                for papel in ('A', 'B'):
                    pedido = PedidoModelo(run, papel, repeticao, Operacao.LER_CONTEUDO, 1, 7, 3)
                    with BackendModelo.observar(backend, pedido) as obs:
                        origin = _avaliar_observacao(obs, pedido, execucao.laboratorio, last, execucao.fim)
                        last = obs.momento
                        if origin:
                            origens.append(origin)
            exigir(backend.abertos == backend.fechados == 4, Codigo.FECHAMENTO)
            exigir(origens[0] == origens[1], Codigo.CONTEXTO, Estado.INCONCLUSIVO)
            code = Codigo.ANCESTRAL if origens[0] == 'ANCESTRAL' else Codigo.COERENTE
            out = resultado(code, Estado.NAO_VALIDADO)
            out['projecoes_identidade'] = projections
            out['alcance_somente_no_modelo'] = 'CAMINHO_OBSERVADO' if code == Codigo.ANCESTRAL else 'OBJETO'
        except Falha as error:
            out = resultado(error.codigo, error.estado)
        except Exception:
            out = resultado(Codigo.INSUFICIENTE, Estado.INCONCLUSIVO)
        if type(backend) is BackendModelo:
            out['recursos_modelo'] = BackendModelo.resumo(backend)
        return out
