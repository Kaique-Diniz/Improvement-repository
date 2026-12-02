"""CLI P0 sem backend real, configuração de laboratório ou acesso a arquivos."""
import argparse
import json
import secrets

from .contratos import Codigo, Estado
from .coordenador import CoordenadorModelo, resultado
from .exemplo import exemplo


class Argumentos(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError('ARGUMENTOS_INVALIDOS')


def main(argv=None):
    try:
        parser = Argumentos(description=__doc__)
        parser.add_argument('--modelo-sintetico', action='store_true', help='Avalia somente exemplo artificial em memória.')
        args = parser.parse_args(argv)
        out = (CoordenadorModelo().executar(*exemplo(secrets.token_hex(16))) if args.modelo_sintetico
               else resultado(Codigo.AMBIENTE, Estado.BLOQUEADO))
    except Exception:
        out = resultado(Codigo.CONTRATO, Estado.BLOQUEADO)
    print(json.dumps(out, ensure_ascii=True, sort_keys=True))
    return 2  # Nunca aprova execução nativa, política ou homologação DACL.


if __name__ == '__main__':
    raise SystemExit(main())
