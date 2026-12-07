"""Ensaio Chromium sintético, separado do pytest; usa somente software instalado.

python -B -m tests.mvp_fun01.run_browser --evidencias <diretorio-novo-fora-Git>
Não inicia preview público e não instala navegador/dependências.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import urllib.request


def main():
    parser = argparse.ArgumentParser(description='MVP-FUN-01 Chromium sintético local')
    parser.add_argument('--evidencias', type=Path, required=True)
    parser.add_argument('--chromium', default=shutil.which('chromium'))
    args = parser.parse_args()
    node = shutil.which('node')
    if not node or not args.chromium:
        raise SystemExit('BROWSER_OU_NODE_NAO_DISPONIVEL_NAO_INSTALAR')
    root = Path(__file__).resolve().parents[2]
    output = args.evidencias.absolute()
    if output.is_relative_to(root) or any((p / '.git').exists() for p in (output, *output.parents)):
        raise SystemExit('EVIDENCIAS_DEVEM_FICAR_FORA_DO_GIT')
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    from conversor.web.demo import documentos_demo
    financial = output / 'financeiro_inteiramente_sintetico.pdf'
    financial.write_bytes(documentos_demo()['inadimplencia'])
    results = []
    from tests.int02.fixtures import caso
    c = caso('passaredo', nome_cad='Outra Pessoa Integralmente Ficticia')
    fin = output/'passaredo_sintetico.xlsx'; fin.write_bytes(c.financeiro)
    cad = output/'cadastro_sintetico.xlsx'; cad.write_bytes(c.cadastro)
    (output/'UX_FIXTURES.json').write_text(json.dumps({'passaredo_financeiro':str(fin),'passaredo_cadastro':str(cad),'data_ref':str(c.ref)}),encoding='utf-8')
    for scenario in ('fun01',):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
        url = f'http://127.0.0.1:{port}'
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=str(root/'src')+os.pathsep+str(root),
                   MVP_VAL01_CENARIO=scenario, CHROMIUM_EXECUTABLE=args.chromium)
        with (output / ('SERVIDOR_' + scenario + '.log')).open('wb') as log:
            process = subprocess.Popen([sys.executable, '-B', '-m', 'uvicorn',
                'conversor.web.ephemeral:criar_app_efemero', '--factory', '--host', '127.0.0.1',
                '--port', str(port), '--no-access-log', '--log-level', 'warning'],
                cwd=root, env=env, stdout=log, stderr=log)
            try:
                ready = False
                for _ in range(50):
                    if process.poll() is not None: break
                    try:
                        with urllib.request.urlopen(url, timeout=1) as r:
                            ready = r.status == 200
                        if ready: break
                    except OSError: time.sleep(0.1)
                if not ready: raise RuntimeError('SERVIDOR_SINTETICO_NAO_INICIOU')
                run = subprocess.run([node, str(Path(__file__).with_name('ui_cases.cjs')),
                    url, scenario, str(output), str(financial)], cwd=root, env=env,
                    capture_output=True, timeout=240)
                (output / ('BROWSER_' + scenario + '.log')).write_bytes(run.stdout + run.stderr)
                if run.returncode: raise RuntimeError('BROWSER_SINTETICO_FALHOU_' + scenario)
                results.append(json.loads((output / ('CHROMIUM_' + scenario + '.json')).read_text(encoding='utf-8')))
            finally:
                if process.poll() is None:
                    process.terminate()
                    try: process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill(); process.wait(timeout=5)
    (output/'RESULTADOS_CHROMIUM.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'cenarios': len(results), 'resultado': 'APROVADO_SINTETICO_LINUX',
                      'Windows_nativo': 'NAO_EXECUTADO'}))


if __name__ == '__main__': main()
