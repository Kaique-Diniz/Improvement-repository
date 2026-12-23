"""Relatório Condomínio21 A4 (AUTO GESTÃO) e planilha de contatos inteiramente fictícios."""
from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook

from conversor.web.demo import pdf
from conversor.readers.condominio21_pdf import CABECALHO
from .fixtures import brl, componente

NOME_COND = 'Condomínio Edifício Dr. Boghos Boghossian - Fase I'
EMISSAO = date(2026, 10, 14)
RODAPE = 'Condomínio21 Corporate  (SQL Server)  - Group Software - sintetico'
SACADO = 'PESSOA FICTICIA TITULAR'
X_CAB = (37, 240, 270, 330, 400, 440, 480, 530)
X_VAL = (330, 400, 440, 480, 530)
CHAVES = ('valor', 'juros', 'multa', 'correcao', 'projetado')


def cota(mes='08/2026', venc='10/09/2026', valor='500.00', **kw):
    return componente('COTA CONDOMÍNIAL', mes=mes, venc=venc, valor=valor, **kw)


def acordo(parcela='01/05', mes='08/2026', venc='12/09/2026', valor='300.00', **kw):
    return componente(f'ACORDO ({parcela})', mes=mes, venc=venc, valor=valor, **kw)


def unidade(cabecalho='01-011', sacados=None):
    return cabecalho, sacados if sacados is not None else [(SACADO, [cota()])]


def _valores(c):
    return [(x, brl(c[k])) for x, k in zip(X_VAL, CHAVES)]


def financeiro(unidades=None, *, por_pagina=40, mutar=None, total_resumo=None, condominio=NOME_COND):
    unidades = unidades if unidades is not None else [unidade()]
    linhas, geral, naturezas = [], dict.fromkeys(CHAVES, Decimal(0)), {}
    for cabecalho, sacados in unidades:
        linhas.append([(37, cabecalho)])
        total_u = dict.fromkeys(CHAVES, Decimal(0))
        for nome, comps in sacados:
            linhas.append([(40, nome)])
            total_s = dict.fromkeys(CHAVES, Decimal(0))
            for c in comps:
                linhas.append([(40, c['natureza']), (240, c['mes']), (270, c['venc'])] + _valores(c))
                for k in CHAVES:
                    total_s[k] += c[k]; total_u[k] += c[k]; geral[k] += c[k]
                n = naturezas.setdefault(c['natureza'], [Decimal(0), Decimal(0)])
                n[0] += c['valor']; n[1] += c['projetado']
            if len(sacados) > 1:
                linhas.append([(150, f"Total '{nome}':")] + _valores(total_s))
        linhas.append([(150, f"Total '{cabecalho}':")] + _valores(total_u))
    linhas.append([(150, 'Total:')] + _valores(geral))
    for nome, (valor, proj) in naturezas.items():
        linhas.append([(37, nome), (330, brl(valor)), (530, brl(proj))])
    fechamento = total_resumo if total_resumo is not None else (geral['valor'], geral['projetado'])
    linhas.append([(330, brl(fechamento[0])), (530, brl(fechamento[1]))])
    blocos = [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]
    paginas = []
    for pi, bloco in enumerate(blocos, 1):
        conteudo = [(37, 800, 'UNIDADES INADIMPLENTES'), (37, 785, condominio),
                    (500, 800, EMISSAO.strftime('%d/%m/%Y')), (520, 788, f'Pág: {pi}/{len(blocos)}'),
                    (37, 760, 'Data Base: ' + EMISSAO.strftime('%d/%m/%Y')), (37, 12.8, RODAPE)]
        conteudo += [(x, 705, t) for x, t in zip(X_CAB, CABECALHO)]
        y = 690
        for linha in bloco:
            conteudo += [(x, y, t) for x, t in linha]
            y -= 12
        if mutar:
            conteudo = mutar(pi, conteudo)
        paginas.append(conteudo)
    return pdf(paginas)


def contato(unidade='01-011', nome=SACADO, cpf='111.444.777-35', telefone='(11) 99999-0001',
            email='titular@example.invalid'):
    return (unidade, nome, cpf, telefone, email)


def contatos(registros=None, *, titulo='Relatório de contatos ', extra=None):
    wb = Workbook(); ws = wb.active
    ws.append([titulo]); ws.append([])
    ws.append(['bloco/apto. ', 'Proprietário/Inquilino', 'CPF', 'TELEFONE', 'E-MAIL'])
    for r in registros if registros is not None else [contato()]:
        ws.append(list(r))
    if extra:
        ws[extra[0]] = extra[1]
    out = BytesIO(); wb.save(out)
    return out.getvalue()
