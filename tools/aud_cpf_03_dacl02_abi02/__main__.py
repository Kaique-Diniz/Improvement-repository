import argparse
import json
from .sonda import saida, sondar


class Argumentos(argparse.ArgumentParser):
    def error(self, message):raise ValueError('ARGUMENTOS_INVALIDOS')


def main(argv=None):
    try:
        parser = Argumentos(description='ABI-02: somente estruturas ctypes; sem APIs operacionais.')
        parser.add_argument('--modelo-estrutural', action='store_true', help='Medição de host rotulada MODELO; não valida Windows.')
        args = parser.parse_args(argv)
        out = sondar(modelo_estrutural=args.modelo_estrutural)
    except Exception:
        out = saida('ARGUMENTOS_INVALIDOS')
    print(json.dumps(out, ensure_ascii=True, sort_keys=True))
    return 0 if out['correspondencia_estrutural_na_plataforma'] else 2


if __name__ == '__main__':raise SystemExit(main())
