# ENADE Big Data

Plataforma de coleta, processamento, armazenamento, consulta e análise de dados de provas e questões do ENADE, utilizando uma arquitetura de Big Data com processamento distribuído por streaming, mecanismos de busca, API REST e interface web.

## 1. Visão geral

O projeto implementa um pipeline de dados que contempla:

- Coleta de documentos de fontes oficiais do INEP.
- Extração e classificação de informações de arquivos PDF.
- Geração de registros estruturados em JSONL.
- Publicação de registros em tópicos Kafka.
- Consumo e indexação no Elasticsearch.
- Autenticação e autorização com LDAP e Kerberos.
- API REST desenvolvida com FastAPI.
- Interface web desenvolvida com React e Vite.
- Dashboard com indicadores e filtros analíticos.

## 2. Arquitetura

```text
              FONTES OFICIAIS DO INEP
                         |
                         v
                 COLETOR ENADE
                         |
                         v
                 ARQUIVOS PDF
                         |
                         v
               EXTRAÇÃO E PROCESSAMENTO
                         |
                         v
                 QUESTIONS.JSONL
                         |
                         v
                    PRODUCER
                         |
                         v
                  APACHE KAFKA
                         |
                         v
                    CONSUMER
                         |
                         v
                  ELASTICSEARCH
                         |
                         v
                   FASTAPI
                         |
                         v
                FRONTEND REACT
```

### Componentes

| Componente | Responsabilidade |
|---|---|
| Apache Kafka | Mensageria e transporte dos registros |
| Elasticsearch | Indexação, armazenamento e consultas |
| Redis | Serviço de armazenamento em memória disponibilizado pela infraestrutura |
| OpenLDAP | Gerenciamento de identidades |
| Kerberos | Autenticação baseada em tickets |
| Streaming | Publicação e consumo de mensagens |
| FastAPI | API REST |
| React + Vite | Interface web e dashboard |
| Docker Compose | Orquestração dos serviços |

## 3. Tecnologias

- Python 3.11 nas imagens da API e do streaming
- FastAPI
- Uvicorn
- Apache Kafka 3.9.1
- Elasticsearch 8.17.4
- Redis 7.4
- OpenLDAP
- Kerberos
- React 19
- Vite
- Node.js 22
- Nginx
- Docker e Docker Compose

## 4. Estrutura do projeto

```text
.
├── data/
│   ├── pdfs/
│   └── processed/
│       ├── manifest.json
│       └── questions.jsonl
├── frontend/
│   ├── src/
│   ├── nginx/
│   ├── Dockerfile
│   └── package.json
├── infrastructure/
│   ├── kerberos/
│   └── ...
├── scripts/
│   ├── bootstrap-security.sh
│   ├── bootstrap-elasticsearch-security.sh
│   └── test-security.sh
├── src/
│   ├── api/
│   ├── collector/
│   └── streaming/
├── tests/
├── docker-compose.yml
├── docker-compose.override.yml
├── .env.example
├── requirements-api.txt
└── README.md
```

Os diretórios de dados são gerados durante a execução e não fazem parte do versionamento do Git.

## 5. Configuração do ambiente

### Pré-requisitos

- Git
- Docker
- Docker Compose
- Python
- Node.js e npm, para desenvolvimento local do frontend

### Configuração das variáveis

Crie o arquivo de ambiente a partir do modelo:

```bash
cp .env.example .env
```

Configure as senhas e demais parâmetros necessários no arquivo `.env`.

Utilize senhas fortes e valores próprios para o ambiente. Não compartilhe nem versione esse arquivo.

O arquivo `.env.example` contém os nomes das variáveis esperadas pela infraestrutura.

## Fontes oficiais dos dados

- ENADE — provas e gabaritos:
  https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/enade/provas-e-gabaritos
- ENADE das Licenciaturas — provas e gabaritos:
  https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/enade-das-licenciaturas/provas-e-gabaritos

## 6. Infraestrutura Docker

Para iniciar os serviços:

```bash
docker compose up -d
```

Verifique o estado dos containers:

```bash
docker compose ps
```

Consulte os logs:

```bash
docker compose logs --tail=100
```

A infraestrutura utiliza serviços de LDAP, Kerberos, Kafka, Elasticsearch e Redis, além dos containers de API, streaming e frontend.

### Provisionamento de segurança

O projeto disponibiliza scripts de provisionamento:

```bash
scripts/bootstrap-security.sh
```

```bash
scripts/bootstrap-elasticsearch-security.sh
```

Execute o provisionamento conforme a ordem e os pré-requisitos definidos nos próprios scripts. Não execute novamente em uma infraestrutura já provisionada sem avaliar seus efeitos.

## 7. Pipeline de dados

O pipeline possui etapas de coleta, extração e publicação.

### Coleta

O módulo de coleta identifica documentos das fontes oficiais do INEP e registra os arquivos e metadados no manifesto.

### Extração

O processamento dos PDFs produz registros estruturados, incluindo questões e registros de páginas quando não são identificados marcadores de questões.

O arquivo principal gerado é:

```text
data/processed/questions.jsonl
```

O manifesto é armazenado em:

```text
data/processed/manifest.json
```

### Publicação Kafka

O produtor publica os registros no tópico:

```text
enade.questions
```

Exemplo de execução no container de streaming:

```bash
docker compose exec -T streaming \
  python -m src.streaming.producer \
  --input /app/data/processed/questions.jsonl
```

### Consumo e indexação

O consumidor lê as mensagens do Kafka e indexa os documentos no Elasticsearch.

O grupo de consumidores utilizado é:

```text
enade-elasticsearch-indexer
```

O índice utilizado é:

```text
enade-questions
```

A indexação utiliza identificadores determinísticos para evitar duplicações decorrentes de reprocessamentos.

## 8. API REST

A API é implementada com FastAPI e consulta o Elasticsearch utilizando autenticação configurada para o serviço.

### Endpoints

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/health` | Estado de saúde da API e conexão com Elasticsearch |
| GET | `/api/v1/questions` | Consulta de questões e registros |
| GET | `/api/v1/analytics` | Indicadores agregados |

### Filtros de consulta

O endpoint de questões disponibiliza filtros por:

- Texto de busca (`q`)
- Ano (`year`)
- Tipo de documento (`document_type`)
- Modalidade (`modality`)
- Tipo de questão (`question_type`)
- Tipo de registro (`record_type`)

Também disponibiliza paginação por `page` e `per_page`.

Exemplo:

```text
/api/v1/questions?page=1&per_page=10&record_type=question
```

A documentação interativa da API fica disponível pelo Swagger UI no caminho:

```text
/docs
```

## 9. Frontend e dashboard

A interface foi desenvolvida com React e Vite.

Funcionalidades implementadas:

- Consulta de registros.
- Pesquisa textual.
- Filtros por ano e classificação.
- Paginação.
- Indicadores agregados.
- Gráficos por ano.
- Distribuição por modalidade.
- Distribuição por tipo de documento.
- Distribuição por tipo de questão.
- Distribuição por tipo de registro.
- Indicadores de carregamento, erro e ausência de resultados.

A imagem de produção utiliza Nginx para servir os arquivos gerados durante o build.

A interface é disponibilizada pela porta configurada no Docker Compose.

## 10. Segurança

A infraestrutura implementa autenticação e controle de acesso por meio de LDAP, Kerberos, Kafka e Elasticsearch.

### LDAP

Gerenciamento de usuários e grupos, incluindo perfis de aluno e professor.

### Kerberos

Autenticação por tickets e utilização de principals e keytabs para os serviços.

### Kafka

Autenticação SASL/GSSAPI.

**Limitação:** a configuração validada utiliza `SASL_PLAINTEXT`, portanto autentica os clientes, mas não fornece criptografia TLS para o transporte Kafka.

### Elasticsearch

Comunicação HTTPS com certificado de autoridade certificadora e autenticação Kerberos/SPNEGO.

As permissões são separadas por perfil e função de serviço.

### Redis

Serviço protegido por senha, com configuração de memória e política de eviction.

### LDAP

**Limitação:** a configuração validada utiliza `LDAP_TLS=false`; portanto, o transporte LDAP não está protegido por TLS. Para produção, é necessário configurar e validar TLS.

### Princípio de menor privilégio

O usuário de serviço da API utiliza o principal `api-reader`, com permissões de leitura. As operações de escrita são reservadas aos perfis e serviços autorizados.

### Cuidados com credenciais e segredos

As credenciais utilizadas durante o desenvolvimento e os testes devem ser
substituídas por valores exclusivos e seguros antes de qualquer implantação
em produção.

Segredos não devem ser armazenados no repositório. Utilize variáveis de
ambiente e mantenha arquivos sensíveis fora do controle de versão.

## 11. Testes e validação

Os testes automatizados são executados com:

```bash
source .venv/bin/activate
python -m pip install -r requirements-api.txt
python -m unittest discover -s tests -v
```

### Resultado validado

**11 testes aprovados.**

| Suíte | Testes | Resultado |
|---|---:|---|
| API | 6 | Aprovados |
| Pipeline ENADE | 5 | Aprovados |
| Total | 11 | Aprovados |

Também foram executados testes de integração e segurança envolvendo LDAP, Kerberos, Kafka, Elasticsearch, SPNEGO e permissões de leitura e escrita.

O resultado registrado foi:

```text
TODOS OS TESTES DE SEGURANCA PASSARAM.
```

Os testes automatizados da API e do pipeline são distintos dos testes de integração e segurança da infraestrutura.

## 12. Resultados obtidos

Na execução validada do pipeline, foram publicados e indexados **3.884 registros**.

### Registros indexados

| Tipo | Quantidade |
|---|---:|
| Questões | 3.557 |
| Páginas | 327 |
| Total | 3.884 |

### Distribuição por modalidade

| Modalidade | Registros |
|---|---:|
| Regular | 2.219 |
| Licenciaturas | 1.665 |

### Distribuição por tipo de documento

| Tipo | Registros |
|---|---:|
| Gabarito | 3.556 |
| Prova | 328 |

### Distribuição por tipo de questão

| Tipo | Registros |
|---|---:|
| Objetiva | 3.490 |
| Discursiva | 94 |
| Não classificada | 300 |

### Distribuição por ano

| Ano | Registros |
|---|---:|
| 2005 | 53 |
| 2008 | 105 |
| 2011 | 50 |
| 2014 | 178 |
| 2017 | 96 |
| 2019 | 82 |
| 2021 | 469 |
| 2023 | 83 |
| 2024 | 931 |
| 2025 | 321 |
| 2026 | 1.516 |

Os números representam os registros existentes no índice na execução validada, não necessariamente o universo completo de documentos publicados pelo INEP.

## 13. Limitações conhecidas

A coleta ainda é parcial.

Na execução documentada:

- 127 documentos foram identificados.
- 42 documentos foram extraídos.
- 85 downloads falharam.
- Foram gerados 3.884 registros estruturados.

Consequentemente, os resultados não devem ser interpretados como cobertura completa do acervo do ENADE.

O Elasticsearch apresentou estado `yellow` na configuração de nó único, relacionado à réplica não alocada. O shard primário permaneceu ativo e os dados estavam disponíveis.

A configuração de segurança de Kafka e LDAP também requer evolução antes de um ambiente de produção, especialmente quanto à criptografia do transporte.

## 14. Artefatos e versionamento

Os dados gerados são armazenados localmente:

```text
data/pdfs/
data/processed/manifest.json
data/processed/questions.jsonl
```

Esses diretórios são ignorados pelo Git e não são incluídos automaticamente em um clone do repositório.

Para reproduzir o processamento, é necessário gerar novamente os artefatos ou disponibilizá-los por um mecanismo externo de distribuição de dados.

Não coloque PDFs, arquivos processados, keytabs, certificados privados ou credenciais no repositório.

## 15. Desenvolvimento local do frontend

Entre no diretório:

```bash
cd frontend
```

Instale as dependências:

```bash
npm ci
```

Execute o build:

```bash
npm run build
```

Para desenvolvimento:

```bash
npm run dev
```

O build de produção gera os arquivos no diretório `frontend/dist`.

## 16. Estado de validação

Na última validação documentada:

- Infraestrutura Docker iniciada.
- LDAP e Kerberos provisionados.
- Autenticação Kafka SASL/GSSAPI validada.
- Elasticsearch HTTPS e SPNEGO validados.
- Controle de permissões validado.
- 3.884 registros publicados e indexados.
- API respondendo com HTTP 200.
- Analytics respondendo com HTTP 200.
- Frontend respondendo com HTTP 200.
- Build de produção do frontend concluído.
- 11 testes automatizados aprovados.

## 17. Considerações finais

O projeto demonstra uma arquitetura integrada de Big Data aplicada ao processamento de documentos do ENADE, reunindo coleta, transformação, mensageria, indexação, autenticação, API e visualização analítica.

Os resultados demonstram o funcionamento dos componentes e do fluxo de dados na execução validada. A ampliação da cobertura da coleta, a criptografia dos transportes LDAP e Kafka e a disponibilização reproduzível dos dados são pontos importantes para a evolução do projeto.