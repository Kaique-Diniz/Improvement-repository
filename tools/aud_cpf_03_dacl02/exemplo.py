"""Exemplo exclusivamente sintético e em memória, sem arquivos ou identidades reais."""
from hashlib import sha256
from pathlib import PureWindowsPath

from tools.aud_cpf_03_dacl01.tokens import Identidade
from .acesso import BackendModelo
from .contratos import (ComponenteModelo, ExecucaoModelo, IdentidadeModelo,
                        LaboratorioModelo, ObjetoModelo, ObservacaoModelo,
                        Operacao, PedidoModelo, PoliticaModelo)
from .coordenador import CONTEUDO, SENTINELA


def exemplo(run):
    # Marcadores de SID estritamente de MODELO: não consultados do computador.
    a = IdentidadeModelo(run, 'A', Identidade(b'SID_SOMENTE_MODELO_A', False, False, False, True, True),
                         True, 1, (101, 0), 2)
    b = IdentidadeModelo(run, 'B', Identidade(b'SID_SOMENTE_MODELO_B', False, False, False, True, True),
                         True, 2, (102, 0), 2)
    obj = ObjetoModelo(10, b'FILE_ID_MODELO01', sha256(CONTEUDO).hexdigest())
    root = PureWindowsPath('C:/LAB_DACL02') / run
    paths = (*reversed(root.parents), root, root/'amostra.json', root/'manifesto.json')
    components = tuple(ComponenteModelo(str(p), diretorio=i < len(paths)-2) for i, p in enumerate(paths))
    lab = LaboratorioModelo(str(root), components, ('amostra.json', 'manifesto.json'),
                            str(root/'amostra.json'), True, obj, CONTEUDO, SENTINELA, SENTINELA)
    policy = PoliticaModelo(run, 'PROPOSTA_LEITURA@1', True, True, True, True)
    execution = ExecucaoModelo('MODELO', run, 1, 10, True, True, (a, b), policy, lab)
    observations = []
    for repeat in (1, 2):
        for role in ('A', 'B'):
            allowed = role == 'A'
            pedido = PedidoModelo(run, role, repeat, Operacao.LER_CONTEUDO, 1, 7, 3)
            observations.append(ObservacaoModelo(pedido, 2+len(observations)+1, True, True, obj, obj,
                                allowed, allowed, CONTEUDO if allowed else b'', 0 if allowed else 5,
                                True, True, 'OBJETO'))
    return execution, BackendModelo(tuple(observations))
