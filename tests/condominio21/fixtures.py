"""Relatórios Condomínio21 inteiramente fictícios (OTAC / Wish Passeio Castanheiras)."""
from datetime import date
import textwrap
from decimal import Decimal

from conversor.web.demo import pdf
from conversor.readers.condominio21_pdf import CABECALHO

ADM = 'OTAC CONDOMÍNIOS'
NOME_COND = 'CONDOMINIO WISH PASSEIO CASTANHEIRAS'
EMISSAO = date(2026, 10, 10)
RODAPE = 'Condomínio21 Corporate  (SQL Server)  - Group Software - sintetico'
CPF = '11144477735'
OUTRO_CPF = '52998224725'
CNPJ = '11222333000181'
SACADO = 'PESSOA FICTICIA TITULAR'
X_CAB = (45, 240, 280, 340, 400, 440, 480, 530)


def brl(v):
    inteiro, dec = f'{Decimal(v):.2f}'.split('.')
    return f'{int(inteiro):,}'.replace(',', '.') + ',' + dec


def componente(natureza='Taxa de Condomínio', mes='08/2026', venc='10/09/2026', valor='100.00',
               juros='1.00', multa='2.00', correcao='0.50'):
    valor, juros, multa, correcao = map(Decimal, (valor, juros, multa, correcao))
    return dict(natureza=natureza, mes=mes, venc=venc, valor=valor, juros=juros, multa=multa,
                correcao=correcao, projetado=valor + juros + multa + correcao)


def unidade(cabecalho='0101 A', sacados=None):
    """sacados: lista de (nome, [componentes])."""
    return cabecalho, sacados if sacados is not None else [(SACADO, [componente()])]


def _valores(y, c):
    return [(x, y, brl(c[k])) for x, k in zip(X_CAB[3:], ('valor', 'juros', 'multa', 'correcao', 'projetado'))]


def financeiro(unidades=None, *, por_pagina=40, mutar=None, contagem_unidades=None):
    unidades = unidades if unidades is not None else [unidade()]
    linhas, geral, naturezas = [], {k: Decimal(0) for k in ('valor', 'juros', 'multa', 'correcao', 'projetado')}, {}
    for cabecalho, sacados in unidades:
        linhas.append([(45, None, cabecalho)])
        total_u = dict.fromkeys(geral, Decimal(0))
        for nome, comps in sacados:
            linhas.append([(48, None, nome)])
            total_s = dict.fromkeys(geral, Decimal(0))
            for c in comps:
                linhas.append([(48, None, c['natureza']), (240, None, c['mes']), (280, None, c['venc'])]
                              + [(x, None, v) for x, _, v in _valores(None, c)])
                for k in geral:
                    total_s[k] += c[k]; total_u[k] += c[k]; geral[k] += c[k]
                n = naturezas.setdefault(c['natureza'], [Decimal(0), Decimal(0)])
                n[0] += c['valor']; n[1] += c['projetado']
            if len(sacados) > 1:
                linhas.append([(150, None, f"Total '{nome}':")] + [(x, None, v) for x, _, v in _valores(None, total_s)])
        principal = cabecalho.split(',')[0].strip()
        linhas.append([(150, None, f"Total '{principal}':")] + [(x, None, v) for x, _, v in _valores(None, total_u)])
    linhas.append([(150, None, 'Total:')] + [(x, None, v) for x, _, v in _valores(None, geral)])
    for nome, (valor, proj) in naturezas.items():
        linhas.append([(45, None, nome), (340, None, brl(valor)), (530, None, brl(proj))])
    linhas.append([(45, None, 'Total de Unidades Inadimplentes'),
                   (300, None, str(len(unidades) if contagem_unidades is None else contagem_unidades))])
    blocos = [linhas[i:i + por_pagina] for i in range(0, len(linhas), por_pagina)]
    paginas = []
    for pi, bloco in enumerate(blocos, 1):
        conteudo = [(40, 805, ADM), (40, 790, 'UNIDADES INADIMPLENTES'), (40, 775, NOME_COND),
                    (500, 790, EMISSAO.strftime('%d/%m/%Y')), (520, 778, f'Pág: {pi}/{len(blocos)}'),
                    (40, 740, 'Data Base: ' + EMISSAO.strftime('%d/%m/%Y')), (40, 2.9, RODAPE)]
        conteudo += [(x, 688, t) for x, t in zip(X_CAB, CABECALHO)]
        y = 670
        for linha in bloco:
            conteudo += [(x, y, t) for x, _, t in linha]
            y -= 12
        if mutar:
            conteudo = mutar(pi, conteudo)
        paginas.append(conteudo)
    return pdf(paginas)


def proprietario(nome=SACADO, documento='111.444.777-35', telefone='', whatsapp='(16) 99999-0001',
                 celular='', email='titular@example.invalid'):
    return dict(nome=nome, documento=documento, telefone=telefone, whatsapp=whatsapp, celular=celular, email=email)


def cadastro(registros=None, *, por_pagina=30, total=None, condominio=NOME_COND):
    registros = registros if registros is not None else [proprietario()]
    blocos = [registros[i:i + por_pagina] for i in range(0, len(registros), por_pagina)] or [[]]
    paginas = []
    for pi, bloco in enumerate(blocos, 1):
        conteudo = [(277, 805, ADM), (250, 778, 'DADOS GERAIS DE PROPRIETÁRIOS'), (234, 760, condominio),
                    (547, 779, f'Pág: {pi}/{len(blocos)}'), (43, 749, 'Tipo do Endereço: Residencial'),
                    (43, 2.9, RODAPE)]
        conteudo += [(x, 734, t) for x, t in zip((90, 176, 243, 316, 392, 508),
                                                ('Nome', 'Telefone', 'WhatsApp', 'Celular', 'CPF/CNPJ', 'E-Mail'))]
        y = 723
        for r in bloco:
            nome = r['nome']
            # Nomes longos quebram em linhas de ~9 pt, como no relatório original.
            partes = textwrap.wrap(nome, 22)
            conteudo.append((46, y, partes[0]))
            for x, k in ((176, 'telefone'), (239, 'whatsapp'), (316, 'celular'), (406, 'documento'), (457, 'email')):
                if r[k]:
                    conteudo.append((x, y, r[k]))
            for parte in partes[1:]:
                y -= 9
                conteudo.append((46, y, parte))
            y -= 13
        if pi == len(blocos):
            conteudo.append((45, y - 10, f'Total de Proprietários: {len(registros) if total is None else total}'))
        paginas.append(conteudo)
    return pdf(paginas)
