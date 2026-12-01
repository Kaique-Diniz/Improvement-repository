"""CLI de leitura; não cria objetos, contas, evidências ou permissões."""
import argparse
import json
from .preflight import diagnosticar


class Args(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError('ARGUMENTOS_INVALIDOS')


def main(argv=None):
    try:
        parser = Args(description=__doc__)
        parser.add_argument('--area')
        parser.add_argument('--ativo', action='store_true')
        args = parser.parse_args(argv)
        obj = diagnosticar(args.area, ativo=args.ativo)
    except Exception:
        obj = {'schema': 'DACL01_PREFLIGHT@1', 'estado': 'BLOQUEADO',
               'codigo': 'ARGUMENTOS_INVALIDOS', 'portao_B_autorizado': False,
               'dacl_efetiva_homologada': False, 'modo_ativo_habilitado': False}
    print(json.dumps(obj, ensure_ascii=True, sort_keys=True))
    return 2  # preparação atual nunca aprova ensaio entre contas


if __name__ == '__main__':
    raise SystemExit(main())
