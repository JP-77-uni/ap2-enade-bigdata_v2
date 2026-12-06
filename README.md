# ENADE Big Data

## Fase 3 — Coleta e extração

Pipeline Python para descobrir documentos oficiais do ENADE, baixar PDFs e extrair questões e metadados.

### Dependências
```bash
python3 -m pip install -r requirements.txt
```

### Execução
```bash
python3 -m src.collector.enade_pipeline collect
python3 -m src.collector.enade_pipeline extract
```

### Testes
```bash
python3 -m compileall -q src tests
python3 -m unittest discover -s tests -v
```

### Saídas locais
- data/pdfs/: PDFs coletados.
- data/processed/manifest.json: manifesto da coleta.
- data/processed/questions.jsonl: registros extraídos.
- metricas/: métricas e amostra de registros.

### Rastreabilidade
Os registros incluem arquivo, URL, SHA-256 e páginas de origem.

### Cobertura registrada
Na execução validada, 127 documentos foram identificados; 42 foram extraídos e 85 tiveram falha de download. A cobertura é parcial.

### Fontes oficiais
- https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/enade/provas-e-gabaritos
- https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/enade-das-licenciaturas/provas-e-gabaritos
