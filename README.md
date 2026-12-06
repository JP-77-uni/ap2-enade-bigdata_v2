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


## Frontend — Fase 6

Interface React 19 + Vite para consulta ao acervo ENADE.

Funcionalidades: filtros por texto, ano, tipo de documento, modalidade, tipo de questão e registro; paginação; metadados e links das fontes; indicador de disponibilidade da API.

### Execução

`docker compose up -d api frontend`

Frontend: http://localhost:8080

API: http://localhost:8000

Documentação: http://localhost:8000/docs

O Nginx encaminha as requisições do frontend para a API. A API utiliza identidade técnica de leitura do Elasticsearch. Esta fase não implementa autenticação individual.

### Desenvolvimento

`cd frontend && npm ci && npm run dev`

## Dashboard e Analytics — Fase 7

Dashboard integrado à interface React para visualização dos indicadores do acervo ENADE.

### Indicadores
- Total de registros, questões e páginas.
- Distribuição por ano.
- Distribuição por modalidade.
- Distribuição por tipo de documento.
- Distribuição por tipo de questão.
- Distribuição por tipo de registro.

### API de Analytics

`GET /api/v1/analytics`

Filtros opcionais: `year`, `modality` e `document_type`.

Exemplos:
- `http://localhost:8000/api/v1/analytics`
- `http://localhost:8000/api/v1/analytics?year=2014`

As agregações são consultadas diretamente no Elasticsearch por meio da identidade técnica de leitura da API.

### Validação
Na execução integrada validada:
- 568 registros indexados.
- 465 questões.
- 103 páginas.
- Filtro do ano 2014: 178 registros.
- Testes automatizados: 5 aprovados.
