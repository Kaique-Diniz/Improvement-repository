"""P1-A passivo: somente modelos; nenhuma opção de agente nativo real."""
import argparse
import json
import secrets
from .agente import bloqueado, MotorModelo
from .exemplo import exemplo


class Argumentos(argparse.ArgumentParser):
    def error(self, message):raise ValueError('ARGUMENTOS_INVALIDOS')


def main(argv=None):
    try:
        parser = Argumentos(description=__doc__)
        parser.add_argument('--modelo-sintetico', action='store_true')
        args = parser.parse_args(argv)
        out = bloqueado()
        if args.modelo_sintetico:
            run = secrets.token_hex(16)
            out['resultados_modelo'] = [MotorModelo().executar(*exemplo(run, p)) for p in ('A', 'B')]
            out.update(estado='NAO_VALIDADO', codigo='MODELOS_AVALIADOS_SEM_ATIVACAO_NATIVA')
    except Exception:
        out = bloqueado('ARGUMENTOS_INVALIDOS')
    print(json.dumps(out, ensure_ascii=True, sort_keys=True))
    return 2


if __name__ == '__main__':raise SystemExit(main())
