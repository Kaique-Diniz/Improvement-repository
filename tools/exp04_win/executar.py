"""Testes com UTF-8, integridade e bloqueio separado da homologação de segurança."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from os import fsync, replace
from pathlib import Path
import re
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT))
from tools.exp04.reconstruir import caminho, verificar
from tools.exp04_win.temporarios import TemporarioCurto, ErroTemporario

BASE = '770d062d29c4361d6932592883df9339bb4089bc'
SCOPES = {
    'focados': (['tests/exp04'], 188),
    'seis': (['tests/passaredo', 'tests/oma', 'tests/vero', 'tests/itajuba',
              'tests/beach_parque', 'tests/int02'], 649),
    'completa': (['tests'], 2842),
    'complementares': (['tools/exp04_win/test_ordinal.py', 'tools/exp04_win/test_compatibilidade.py'], None),
    'nativos': (['tools/exp04_win/test_nativo.py'], 7),
}


class Bloqueio(Exception):
    pass


class Argumentos(argparse.ArgumentParser):
    def error(self, _):
        raise Bloqueio('ARGUMENTOS_INVALIDOS')


def fora_git(path):
    p = caminho(path, diretorio=True)
    for node in (p, *p.parents):
        if os.path.lexists(node/'.git'):
            raise Bloqueio('EVIDENCIAS_DENTRO_GIT')
        if sum(os.path.lexists(node/n) for n in ('HEAD', 'objects', 'refs', 'config')) >= 2:
            raise Bloqueio('EVIDENCIAS_DENTRO_GIT')
    return p


def sanitizar(texto, out, temporarios=()):
    for temp in temporarios:
        if temp.raiz is not None:
            texto = texto.replace(str(temp.raiz), '[TEMP-'+temp.escopo+']')
    for value, label in ((str(ROOT), '[CANDIDATA]'), (str(out), '[EVIDENCIAS]'),
                         (os.environ.get('USERPROFILE'), '[PERFIL]'),
                         (os.environ.get('HOME'), '[HOME]')):
        if value:
            texto = texto.replace(value, label)
    return re.sub(r'hostname="[^"]*"', 'hostname="SANITIZADO"', texto)


def sanitizar_xml(path, out, temporarios=()):
    # Operar nos valores decodificados: caminhos com &/Unicode não podem
    # escapar da sanitização nem marcadores podem virar tags inválidas.
    tree = ET.parse(path)
    for node in tree.iter():
        for key, value in list(node.attrib.items()):
            node.set(key, 'SANITIZADO' if key == 'hostname' else sanitizar(value, out, temporarios))
        if node.text:
            node.text = sanitizar(node.text, out, temporarios)
        if node.tail:
            node.tail = sanitizar(node.tail, out, temporarios)
    tree.write(path, encoding='utf-8', xml_declaration=True)


def ler_junit(path):
    root = ET.parse(path).getroot()
    cases = []
    for c in root.iter('testcase'):
        failure = c.find('failure')
        error = c.find('error')
        skipped = c.find('skipped')
        state = 'FALHOU' if failure is not None or error is not None else 'NÃO_VALIDADO' if skipped is not None else 'APROVADO'
        cases.append({'nodeid': c.get('classname', '').replace('.', '/')+'.py::'+c.get('name', ''),
                      'estado': state, 'skip': skipped.get('message', '') if skipped is not None else None,
                      'pendencias': [p.get('value') for p in c.findall('./properties/property')
                                    if p.get('name') == 'seguranca_ntfs']})
    return cases


def resumo(cases, exitcode, expected):
    failed = sum(c['estado'] == 'FALHOU' for c in cases)
    skipped = sum(c['estado'] == 'NÃO_VALIDADO' for c in cases)
    count_ok = expected is None or len(cases) == expected
    ok = exitcode == 0 and not failed and count_ok
    return {'estado_testes': ('NÃO_VALIDADO' if skipped else 'APROVADO') if ok else 'FALHOU',
            'execucao_sem_falhas': ok,
            'coletados': len(cases), 'aprovados': len(cases)-failed-skipped,
            'falhas_ou_erros': failed, 'ignorados': skipped, 'coleta_esperada_confere': count_ok,
            'exitcode_pytest': exitcode, 'casos': cases}



def _matriz(results):
    individual = {}
    for result in results.values():
        individual.update({c['nodeid']: c for c in result['casos']})
    history = json.loads((ROOT/'tools/exp04_win/casos_historicos.json').read_text(encoding='utf-8'))
    matrix = []
    for row in history['casos']:
        observed = individual.get(row['nodeid_correspondente_D2'])
        control = ('NÃO_VALIDADO' if row['grupo'] in ('MODO', 'CHMOD') else observed['estado']) if observed and os.name == 'nt' else 'NÃO_VALIDADO'
        matrix.append({'id': row['id'], 'nodeid': row['nodeid_correspondente_D2'],
                       'vinculo_historico': row['vinculo_com_execucao_EXP04'],
                       'sistema_observado': sys.platform,
                       'estado_teste_observado': observed['estado'] if observed else 'NÃO_VALIDADO',
                       'estado_controle_windows': control,
                       'motivo_skip': observed['skip'] if observed else None,
                       'pendencias': observed['pendencias'] if observed else []})
    return matrix


def _relatorio(results, temporarios, data, n, *, parcial, integridade=None, codigo=None):
    ok = bool(results) and all(r['execucao_sem_falhas'] for r in results.values())
    skipped = any(r['ignorados'] for r in results.values())
    try:
        matrix = _matriz(results)
        matrix_error = None
    except Exception:
        if not parcial:
            raise
        matrix, matrix_error = [], 'MATRIZ_NAO_DISPONIVEL'
    return {'schema': 'EXP04_WIN_EXECUCAO@1', 'sistema': sys.platform,
            'python': sys.version.split()[0], 'pythonutf8_filhos': '1',
            'manifesto_sha256': sha256(data).hexdigest() if data else None, 'hashes': n,
            'integridade_antes_depois': integridade if n is not None else False,
            'integridade_final': integridade, 'parcial': parcial, 'codigo': codigo,
            'estado_execucao': 'FALHOU' if codigo else 'EM_ANDAMENTO' if parcial else 'APROVADO' if ok else 'FALHOU',
            'resultados': results, 'temporarios': [t.registro for t in temporarios],
            'matriz_correspondencias_19': matrix, 'codigo_matriz': matrix_error,
            'estado_testes': ('NÃO_VALIDADO' if skipped else 'APROVADO') if ok else 'NÃO_VALIDADO' if not results else 'FALHOU',
            'estado_seguranca_windows': 'NÃO_VALIDADO',
            'codigo_seguranca': 'EVIDENCIA_INSUFICIENTE; DACL_WINDOWS_NAO_VALIDADA',
            'homologacao_windows_integral': False, 'conversao_real_novos_perfis': 'BLOQUEADA'}


def _salvar_relatorio(out, report):
    # Apenas no out exclusivo desta execução. Checkpoint antecede a limpeza.
    target = out/('.relatorio-'+uuid.uuid4().hex+'.tmp')
    with target.open('x', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=True, indent=2)
        f.write('\n')
        f.flush()
        fsync(f.fileno())
    replace(target, out/'relatorio.json')

def main(argv=None):
    out = None
    out_criado = False
    version = data = vf = None
    temporarios = []
    results = {}
    n = None
    try:
        p = Argumentos(description=__doc__)
        p.add_argument('--versao', required=True, type=Path)
        p.add_argument('--evidencias', required=True, type=Path)
        p.add_argument('--escopo', choices=(*SCOPES, 'todos'), default='todos')
        args = p.parse_args(argv)
        if sys.version_info[:2] != (3, 12):
            raise Bloqueio('PYTHON_312_OBRIGATORIO')
        vf = caminho(args.versao)
        data = vf.read_bytes()
        version = json.loads(data)
        if version['baseline'] != BASE:
            raise Bloqueio('BASELINE_DIVERGENTE')
        git = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], capture_output=True,
                             timeout=20, check=False)
        if git.returncode or git.stdout.decode('ascii').strip() != BASE:
            raise Bloqueio('GIT_CANDIDATA_INVALIDO')
        n = verificar(ROOT, version['arquivos'])
        parent = fora_git(args.evidencias)
        execucao_id = uuid.uuid4().hex
        out = parent/('execucao-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+execucao_id)
        out.mkdir(mode=0o700)
        out_criado = True
        env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1',
                   PYTHONPATH=os.pathsep.join((str(ROOT), str(ROOT/'src'))))
        selected = list(SCOPES) if args.escopo == 'todos' else [args.escopo]
        for name in selected:
            paths, expected = SCOPES[name]
            xml = out/(name+'.xml')
            temp = TemporarioCurto(execucao_id, name, protegidos=(ROOT, out))
            temporarios.append(temp)
            try:
                base = temp.criar()
                cmd = [sys.executable, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider',
                       '--tb=short', '--junitxml='+str(xml), '--basetemp='+str(base), *paths]
                run = subprocess.run(cmd, cwd=ROOT, env=env, capture_output=True, text=True,
                                     encoding='utf-8', errors='replace', check=False)
                (out/(name+'.log')).write_text(sanitizar(run.stdout+'\n'+run.stderr, out, temporarios), encoding='utf-8')
                if not xml.is_file():
                    raise Bloqueio('JUNIT_NAO_GERADO')
                sanitizar_xml(xml, out, temporarios)
                results[name] = resumo(ler_junit(xml), run.returncode, expected)
                _salvar_relatorio(out, _relatorio(results, temporarios, data, n, parcial=True))
            finally:
                temp.limpar()
        if vf.read_bytes() != data:
            raise Bloqueio('MANIFESTO_SUBSTITUIDO')
        verificar(ROOT, version['arquivos'])
        all_pass = all(r['execucao_sem_falhas'] for r in results.values())
        report = _relatorio(results, temporarios, data, n, parcial=False, integridade=True)
        _salvar_relatorio(out, report)
        print(json.dumps({'estado_testes': report['estado_testes'], 'estado_seguranca_windows': 'NÃO_VALIDADO',
                          'hashes': n, 'relatorio': out.name+'/relatorio.json'}, ensure_ascii=True))
        return 2 if not all_pass else 3 if os.name == 'nt' else 0
    except KeyboardInterrupt:
        code = 'EXECUCAO_INTERROMPIDA'
    except (Bloqueio, ErroTemporario) as exc:
        code = exc.codigo if isinstance(exc, ErroTemporario) else str(exc)
    except Exception:
        code = 'EXECUCAO_BLOQUEADA_POR_ERRO_OPERACIONAL'
    integrity = False
    try:
        if version is not None and vf.read_bytes() == data:
            verificar(ROOT, version['arquivos'])
            integrity = True
    except Exception:
        pass
    failure = {'estado': 'FALHOU', 'codigo': code, 'homologacao_windows_integral': False,
               'integridade_final': integrity, 'temporarios': [t.registro for t in temporarios],
               'resultados_parciais': results}
    if out_criado:
        try:
            partial = _relatorio(results, temporarios, data, n, parcial=True, integridade=integrity, codigo=code)
            _salvar_relatorio(out, partial)
            (out/'erro.json').write_text(json.dumps(failure, indent=2)+'\n', encoding='utf-8')
        except Exception:
            failure['codigo_relatorio_parcial'] = 'GRAVACAO_RELATORIO_PARCIAL_FALHOU'
    print(json.dumps(failure))
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
