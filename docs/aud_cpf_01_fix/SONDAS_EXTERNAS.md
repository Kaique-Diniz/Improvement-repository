# Sondas externas da auditoria

As sondas permanecem fora da candidata. A cópia de `test_auditoria_independente.py` mudou exclusivamente a expectativa de `191.0` sem léxico: aceito → rejeitado, conforme autorização explícita do usuário nesta tarefa. O original foi preservado. A reprodução primária das duas frações foi incorporada sem mudar entradas/asserção ao novo teste permanente.

45 controles anteriores não mudaram. O 46º agora exige prova exata; a recuperação com léxico comprovado é exercitada nos novos testes positivos. Os testes privados de proveniência usam somente leitura de anexos autorizados e não publicam os anexos. A suíte de três barreiras B não mudou.

Para repetir as sondas neste workspace: `PYTHONPATH=src:. /workspace/work/win01a-venv/bin/python -B -m pytest ../sondas/test_auditoria_independente_revisada.py ../sondas/test_bloqueio_exportacao.py -c pyproject.toml -q -p no:cacheprovider --tb=short`. Esses arquivos externos terão seus hashes no manifesto e as cópias publicadas serão sanitizadas. Fora deste workspace, os três casos privados dependem do anexo autorizado, que deve permanecer sob custódia privada; sua ausência não autoriza substituir fontes nem promover hashes.

As cópias em `sondas/` deste diretório documentam exatamente os scripts executados externamente. Não são integradas ao produto nem ao runner. Os caminhos locais de índice de anexos são referências técnicas, não contêm os documentos nem credenciais. O manifesto permite autenticar as cópias.
