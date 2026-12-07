"""Interfaces de observação e recursos simulados; nenhuma chamada de SO."""
from contextlib import contextmanager
from enum import Enum
from typing import Protocol

from .contratos import Codigo, Falha, ObservacaoModelo, PedidoModelo, exigir


class InterfaceAgenteAcesso(Protocol):
    def observar(self, pedido: PedidoModelo):
        """Contexto de observação; contrato, não autorização para backend real."""
        ...


class EtapaModelo(str, Enum):
    ABRIR = 'ABRIR'
    OBSERVAR = 'OBSERVAR'
    FECHAR = 'FECHAR'


class BackendRealIndisponivel:
    def __init__(self, *args, **kwargs):
        raise Falha(Codigo.NATIVO)


class BackendModelo:
    def __init__(self, observacoes, *, falha_em=None):
        exigir(type(observacoes) is tuple and len(observacoes) <= 64)
        exigir(all(type(o) is ObservacaoModelo for o in observacoes))
        exigir(falha_em is None or type(falha_em) is EtapaModelo)
        self.observacoes = observacoes
        self.falha_em = falha_em
        self.indice = 0
        self.abertos = 0
        self.fechamentos_tentados = 0
        self.fechados = 0

    @contextmanager
    def observar(self, pedido):
        exigir(type(pedido) is PedidoModelo)
        exigir(self.falha_em != EtapaModelo.ABRIR, Codigo.RECURSO)
        self.abertos += 1
        try:
            exigir(self.falha_em != EtapaModelo.OBSERVAR, Codigo.RECURSO)
            exigir(self.indice < len(self.observacoes), Codigo.NAO_EXECUTADO)
            result = self.observacoes[self.indice]
            self.indice += 1
            # O coordenador valida todos os campos, incluindo run/role/rights.
            yield result
        finally:
            self.fechamentos_tentados += 1
            exigir(self.falha_em != EtapaModelo.FECHAR, Codigo.FECHAMENTO)
            self.fechados += 1

    def resumo(self):
        if any(type(v) is not int or not 0 <= v <= 64 for v in
               (self.abertos, self.fechamentos_tentados, self.fechados)):
            return {'contadores_modelo_inconsistentes': True}
        return {'aberturas_modelo': self.abertos,
                'fechamentos_tentados_modelo': self.fechamentos_tentados,
                'fechamentos_concluidos_modelo': self.fechados}
