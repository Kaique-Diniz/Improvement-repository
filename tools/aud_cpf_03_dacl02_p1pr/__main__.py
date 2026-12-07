"""P1-PR bloqueado; opções somente para modelos em memória."""
import argparse
import json
import secrets
from .custodia import SessaoModelo, saida
from .exemplo import exemplo


def ativar_real(*args, **kwargs):
    raise RuntimeError('BACKEND_REAL_BLOQUEADO_P1PR')


class Argumentos(argparse.ArgumentParser):
    def error(self, message):raise ValueError('ARGUMENTOS_INVALIDOS')


def main(argv=None):
    try:
        parser = Argumentos(description=__doc__)
        parser.add_argument('--modelo-sintetico', action='store_true')
        args = parser.parse_args(argv)
        out = SessaoModelo().avaliar(*exemplo(secrets.token_hex(16))) if args.modelo_sintetico else saida('BACKEND_REAL_BLOQUEADO_P1PR')
    except Exception:
        out = saida('ARGUMENTOS_INVALIDOS')
    print(json.dumps(out, ensure_ascii=True, sort_keys=True))
    return 2


if __name__ == '__main__':raise SystemExit(main())
