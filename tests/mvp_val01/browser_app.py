"""Servidor APENAS de teste; cenários sintéticos fixos, sem endpoint de manipulação.

Usado pelo ensaio Chromium local. Nunca importar isto na aplicação do produto.
"""
import os
from openpyxl import load_workbook
from conversor.web import ephemeral, service


def criar():
    cenario = os.environ.get('MVP_VAL01_CENARIO', 'normal')
    if cenario not in ('normal', 'ressalva', 'critico'):
        raise ValueError('CENARIO_SINTETICO_INVALIDO')
    if cenario == 'critico':
        original = service.escrever_xlsx
        def adulterar(*args, **kwargs):
            original(*args, **kwargs)
            book = load_workbook(args[2]); book['Dados']['A1'] = 'CABECALHO_SINTETICO_ADVERSARIAL'
            book.save(args[2]); book.close()
        service.escrever_xlsx = adulterar
    if cenario == 'ressalva':
        original = service.validar_conversao
        def revisar(*args, **kwargs):
            # Entrada artificial do conferidor, não uma mudança da seleção.
            kwargs['decisoes'] = (*kwargs['decisoes'], {'id': 'BOLETO_APENAS_SINTETICO_EM_REVISAO',
                'situacao': 'revisao', 'bloqueios': ['PENDENCIA_SINTETICA']})
            return original(*args, **kwargs)
        service.validar_conversao = revisar
    return ephemeral.criar_app_efemero()
