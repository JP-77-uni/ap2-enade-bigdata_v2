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
| Redis | Gerenciamento de sessões autenticadas da API |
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

### Mapping e analisador PT-BR

Antes da primeira publicação/indexação no ambiente atualizado, execute:

```bash
scripts/bootstrap-index.sh
```

Antes de executar o bootstrap, pare o consumidor para impedir que mensagens pendentes criem o índice automaticamente:

```bash
docker compose stop streaming
scripts/bootstrap-index.sh
docker compose up -d --build api streaming frontend
```

O script cria `enade-questions-v2` com um shard primário e zero réplicas (configuração coerente com o nó único do laboratório), analisador PT-BR (stemming, stopwords e sinônimos) e mappings explícitos. Se o índice antigo `enade-questions` existir e o novo estiver vazio, realiza `_reindex` preservando os IDs. O índice antigo não é removido. A API e o consumidor estão configurados para usar `enade-questions-v2`. Se o índice v2 já existir com mapping inadequado, o script não o apaga nem o recria automaticamente; interrompa e avalie uma migração para outro nome de índice.

### Amostra manual de 50 questões

Após executar a extração:

```bash
python scripts/create-validation-sample.py
```

A planilha gerada deve ser preenchida após conferência das questões nos PDFs originais. Marque a correção semântica e de segmentação; não trate a amostra aleatória como validada antes dessa revisão.

Para habilitar OCR opcional em páginas digitalizadas, instale também o Tesseract e o idioma português (`tesseract-ocr` e `tesseract-ocr-por`). O OCR não converte automaticamente fórmulas, diagramas ou tabelas para formatos semânticos.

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

O processamento dos PDFs produz registros estruturados, incluindo questões e registros de páginas quando não são identificados marcadores de questões. O coletor foi ampliado para considerar os PDFs vinculados nas páginas oficiais sem restringir a descoberta por palavras-chave de Computação; essa ampliação ainda precisa ser executada e contabilizada no ambiente de entrega. A inferência de curso utiliza o nome do arquivo, a URL e a descrição disponível. A auditoria offline dos 127 registros existentes no manifesto identificou 82 cursos, sem alterar o manifesto ou executar nova coleta.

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
enade-questions-v2
```

A indexação utiliza identificadores determinísticos para evitar duplicações decorrentes de reprocessamentos.

### Tratamento de falhas e Dead Letter Queue (DLQ)

O consumidor utiliza confirmação manual de offsets (`enable.auto.commit=False`).
O offset original somente é confirmado após a indexação bem-sucedida no
Elasticsearch ou após a publicação confirmada de uma mensagem permanente
na fila de mensagens inválidas.

O tópico utilizado para mensagens inválidas é `enade.questions.dlq`.

O tratamento diferencia duas categorias:

- **Falhas permanentes:** mensagens com JSON inválido ou registros rejeitados
  por erros permanentes do Elasticsearch são encaminhados à DLQ.
- **Falhas transitórias:** problemas temporários de conexão ou disponibilidade
  não confirmam o offset, permitindo nova tentativa.

Cada mensagem encaminhada à DLQ contém o tópico, a partição e o offset
originais, a chave original, o conteúdo original codificado em Base64,
o tipo e a descrição do erro e a data da ocorrência.

A publicação na DLQ é confirmada antes do commit do offset original.
Se a publicação falhar, o offset não é confirmado.

A implementação foi validada com cinco testes automatizados do consumidor
e um teste integrado com Kafka e autenticação Kerberos, incluindo o envio
de uma mensagem JSON inválida e a conferência do envelope armazenado na DLQ.


## 8. API REST

A API é implementada com FastAPI e consulta o Elasticsearch utilizando autenticação configurada para o serviço.

### Endpoints

| Método | Endpoint | Descrição |
|---|---|---|
| GET | `/health` | Estado de saúde da API e conexão com Elasticsearch |
| GET | `/api/v1/questions` | Consulta de questões e registros |
| GET | `/api/v1/analytics` | Indicadores agregados, incluindo curso, área e competências ao longo do tempo |
| GET | `/api/v1/analytics/cache` | Hit rate e contadores do cache Redis (professor) |
| GET | `/api/v1/cart` | Lista de questões da sessão |
| POST | `/api/v1/cart/items` | Adiciona registro ao carrinho da sessão |
| DELETE | `/api/v1/cart/items/{document_id}` | Remove item do carrinho |
| DELETE | `/api/v1/cart` | Limpa o carrinho |
| GET | `/api/v1/cart/export?format=json` | Exporta simulado em JSON (professor) |
| GET | `/api/v1/cart/export?format=pdf` | Exporta simulado em PDF (professor) |

### Filtros de consulta

O endpoint de questões disponibiliza filtros por:

- Texto de busca (`q`)
- Ano (`year`)
- Tipo de documento (`document_type`)
- Modalidade (`modality`)
- Tipo de questão (`question_type`)
- Tipo de registro (`record_type`)
- Área (`area`)
- Curso (`course`)
- Competência (`competency`)
- Objeto de conhecimento (`knowledge_object`)

A busca textual utiliza os campos de texto, curso, área, competências e objetos de conhecimento, permitindo recuperar resultados de cursos distintos para um mesmo tema. O endpoint retorna trechos de destaque (`highlights`) quando há termo de busca.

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
- Pesquisa textual com trechos destacados.
- Filtros por ano, classificação, área, curso e competência.
- Carrinho de questões persistido no Redis por sessão.
- Exportação de simulados em PDF e JSON para professores.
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

Serviço utilizado para sessões autenticadas, cache de consultas e carrinho de questões. Sessões e carrinho possuem TTL de 1.800 segundos; o cache de consultas usa TTL configurável (padrão de 60 segundos). A versão global do cache é incrementada após cada indexação confirmada pelo consumidor, invalidando logicamente as respostas antigas. O endpoint `/api/v1/analytics/cache` apresenta hits, misses e hit rate. A política `volatile-ttl` prioriza a remoção de chaves com menor TTL.

O carrinho é isolado pelo identificador da sessão. Alunos só podem adicionar documentos classificados como prova. A exportação PDF/JSON está restrita ao perfil professor.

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

Para preparar o ambiente local de testes, execute na raiz do repositório:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt -r requirements-api.txt -r requirements-streaming.txt pytest
```

Gere uma chave temporária para os testes e execute:

```bash
export SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
python -m pytest -vv
```

### Resultado validado

**28 testes automatizados na suíte**, além de 10 subtestes. Na auditoria isolada do código, os 28 testes passaram com stubs para dependências externas indisponíveis no ambiente de auditoria; a execução integrada no Codespace deve ser repetida após a reconstrução dos containers.

| Suíte | Testes | Resultado |
|---|---:|---|
| API | 14 | Aprovados na execução isolada |
| Pipeline ENADE | 8 | Aprovados |
| Consumidor Kafka | 6 | Aprovados na execução isolada |
| Total | 28 | Aprovados na execução isolada |

Também foram executados testes de integração e segurança envolvendo LDAP, Kerberos, Kafka, Elasticsearch, SPNEGO e permissões de leitura e escrita.

O resultado registrado foi:

```text
TODOS OS TESTES DE SEGURANCA PASSARAM.
```

Os testes automatizados da API e do pipeline são distintos dos testes de integração e segurança da infraestrutura.

### Teste de autorização por perfil

Foram realizados testes de autenticação LDAP e autorização na API:

| Perfil | Autenticação | Acesso a `/api/v1/analytics` |
|---|---:|---:|
| Aluno | HTTP 200 | HTTP 403 |
| Professor | HTTP 200 | HTTP 200 |

O teste demonstra que usuários autenticados como alunos não podem acessar
o endpoint de análise, enquanto professores possuem autorização para
consultá-lo. O acesso não autorizado retorna HTTP 403 (Forbidden).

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

### Desempenho da API

Foi realizado um teste com 100 requisições sequenciais à API, sem cache
de consultas.

| Métrica | Resultado |
|---|---:|
| Requisições realizadas | 100 |
| Latência mínima | 8,90 ms |
| Latência média | 20,38 ms |
| p50 | 17,86 ms |
| p95 | 34,26 ms |
| p99 | 41,92 ms |
| Latência máxima | 131,60 ms |

**Limitações da avaliação:** o teste histórico foi sequencial, não concorrente. A instrumentação para vazão de ingestão e o endpoint de hit rate foram adicionados posteriormente; os novos valores ainda precisam ser coletados no ambiente integrado. Portanto, os resultados históricos não comprovam o atendimento integral aos requisitos de desempenho sob carga concorrente.

## 13. Limitações conhecidas

A coleta documentada anteriormente é parcial e não representa a cobertura completa do acervo do ENADE. Na execução de referência, foram processados 127 documentos, com 3.071 páginas e 3.884 registros estruturados (3.557 questões e 327 registros de página). O coletor foi alterado para não filtrar os links por termos de Computação; a coleta ampliada ainda precisa ser executada para produzir novas contagens verificáveis.

A extração utiliza texto digital dos PDFs por meio do PyMuPDF e possui fallback opcional de OCR com Tesseract para páginas com pouco texto, desde que os pacotes Python e os idiomas do Tesseract estejam instalados. O pipeline também registra a presença de imagens e desenhos. Isso não equivale à conversão semântica de fórmulas, diagramas e tabelas para LaTeX, Mermaid ou Markdown, que permanece pendente. A identificação e a classificação das questões são baseadas em padrões textuais; por isso, podem ocorrer registros não classificados ou segmentações que exigem validação.

A inferência de área e curso depende dos metadados textuais presentes nos links e descrições oficiais; não é garantida quando esses dados não aparecem na fonte. Os campos de competências e objetos de conhecimento permanecem vazios até que exista extração validada ou anotação manual. A API passou a oferecer filtros para esses campos, mas os filtros só produzem resultados úteis quando os metadados estiverem preenchidos. O destaque, carrinho e exportação foram implementados no código, mas precisam ser exercitados no ambiente integrado atualizado.

A rotina de extração foi alterada para gerar uma amostra de até 50 questões, excluindo registros de página, e o script `scripts/create-validation-sample.py` gera uma planilha CSV reproduzível com campos para validação manual de segmentação e conteúdo. A amostra ainda precisa ser preenchida e revisada por uma pessoa; sua geração não constitui, por si só, evidência de acurácia semântica.

O teste de desempenho registrado anteriormente para a API foi sequencial. A instrumentação de duração e documentos por segundo foi adicionada ao extrator, produtor e consumidor, mas as novas medições ainda precisam ser coletadas após a atualização. Também é necessário executar teste concorrente da API e registrar os valores do endpoint de métricas de cache; não se deve substituir os resultados históricos por valores não medidos.

Na execução validada, o Elasticsearch apresentou estado `yellow` devido à réplica não alocada na configuração de nó único. O shard primário permaneceu ativo e os dados estavam disponíveis.

A infraestrutura de referência utiliza um único broker Kafka e Elasticsearch em modo `single-node`. Essa configuração simplifica a execução do protótipo, mas não oferece alta disponibilidade nem redundância entre nós. O Kafka integrado utiliza `SASL_PLAINTEXT`, que autentica os clientes, mas não cifra o tráfego. A configuração LDAP está com `LDAP_TLS=false`, sem criptografia TLS no transporte LDAP. Essas duas lacunas de transporte permanecem abertas e não devem ser apresentadas como segurança plenamente atendida.

Essas limitações devem ser consideradas na interpretação dos resultados. Permanecem como trabalho necessário a validação semântica manual de pelo menos 50 questões, a conversão de fórmulas/diagramas/tabelas para formatos estruturados, o enriquecimento validado de competências e objetos de conhecimento, a coleta ampliada, os testes de carga e resiliência reais e a adoção de TLS nos transportes Kafka e LDAP.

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

Na execução de referência anterior às últimas alterações:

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
- Suíte atual com 28 testes automatizados e 10 subtestes; execução isolada aprovada com stubs para dependências externas não disponíveis no ambiente de auditoria.
- Cache de consultas, carrinho e exportação implementados no código; validação integrada após rebuild ainda pendente.
- Índice `enade-questions-v2` e script de migração/analisador preparados; execução de `scripts/bootstrap-index.sh` ainda pendente.
- TLS no transporte Kafka e LDAP permanece pendente.

## 17. Considerações finais

O projeto demonstra uma arquitetura integrada de Big Data aplicada ao processamento de documentos do ENADE, reunindo coleta, transformação, mensageria, indexação, autenticação, API e visualização analítica.

Os resultados demonstram o funcionamento dos componentes e do fluxo de dados na execução validada. A ampliação da cobertura da coleta, a criptografia dos transportes LDAP e Kafka e a disponibilização reproduzível dos dados são pontos importantes para a evolução do projeto.
## 18. Preparação da entrega

O roteiro do vídeo de demonstração com duração máxima de cinco minutos está em `docs/roteiro-video.md`. O checklist de validação funcional, segurança, métricas, relatório, vídeo e submissão está em `docs/checklist-entrega.md`. O vídeo deve ser gravado com a execução final real; não apresente funcionalidades ou métricas que ainda não tenham sido verificadas no ambiente integrado.

Antes da submissão, execute `scripts/preflight-submission.sh` em um ambiente com as dependências instaladas. O script verifica sintaxe, testes, build do frontend, configuração Docker Compose, limite de páginas e arquivos sensíveis versionados. Ele não substitui os testes integrados com serviços reais nem a validação manual da amostra.

<!-- EVIDENCIAS-VALIDACAO-2026-12-06 -->
## Evidências de validação — 06/12/2026

### Testes automatizados
- Suíte Python: **28 testes aprovados**.
- Subtestes adicionais: **10 aprovados**.
- Verificação de dependências (`pip check`): sem dependências quebradas.
- Compilação sintática Python (`compileall`): aprovada.
- Sintaxe dos scripts Bash (`bash -n`): aprovada.
- Configuração Docker Compose (`docker compose config -q`): aprovada.

### Testes da infraestrutura em execução
- API: endpoint `/health` respondeu HTTP 200.
- API: confirmou conexões com Elasticsearch e Redis.
- Frontend: respondeu HTTP 200.
- Elasticsearch: conexão autenticada confirmada; versão 8.17.4.
- Redis: comando `PING` respondeu `PONG`.
- Kafka: serviço em execução; listagem de tópicos ainda requer validação conclusiva.
- Streaming: logs anteriores registraram documentos indexados e confirmados até o offset 2859 da partição 0.

### Estado e pendências
- O consumidor de streaming foi pausado intencionalmente durante a preparação do índice e a atualização dos serviços.
- A nova imagem do consumidor ainda precisa ser iniciada e testada.
- A existência, o mapeamento e a quantidade de documentos nos índices Elasticsearch precisam de validação.
- Os testes funcionais integrados de pesquisa, filtros, carrinho, exportação e analytics ainda precisam ser executados.
- Os resultados acima representam evidências obtidas no ambiente de desenvolvimento em 06/12/2026; não constituem, isoladamente, validação de produção.

### Revalidação da suíte automatizada — 06/12/2026

- Resultado: **28 testes aprovados**, sem falhas.
- Subtestes: **10 aprovados**.
- Tempo de execução: 1,13 s.
- Os testes foram executados no ambiente virtual Python 3.12, com `PYTHONPATH` apontando para a raiz do projeto.
- Os filtros de área, curso, competências e objetos de conhecimento foram alinhados ao mapeamento real do índice `enade-questions-v2`.
- Permaneceram 8 avisos de dependências/depreciação, sem impacto na aprovação.

### Validação da API reconstruída — 06/12/2026

- Imagem Docker `enade-bigdata-api` reconstruída com sucesso.
- Container da API reiniciado com `docker compose up -d --no-deps api`.
- Endpoint `GET /health`: **HTTP 200**.
- Elasticsearch: conexão confirmada.
- Redis: conexão confirmada.
- Autenticação Kerberos: `api-reader/api-reader`.
- Uvicorn: inicialização da aplicação concluída.
- Aviso observado: incompatibilidade reportada entre `requests` e `urllib3`; não impediu a inicialização nem o health check.

### Validação dos dados do índice — 06/12/2026

- Índice consultado: `enade-questions-v2`.
- Contagem autenticada: **3.884 documentos**.
- Shards: 1 total, 1 sucesso, 0 falhas.
- Consulta realizada diretamente ao Elasticsearch por HTTPS com autenticação.


### Auditoria dos metadados do índice — 06/12/2026

Consulta de agregações executada diretamente no Elasticsearch, índice
`enade-questions-v2`:

- Total: 3.884 documentos.
- Registros `question`: 3.557.
- Registros `page`: 327.
- Documentos com `area`: 0.
- Documentos com `course`: 0.
- Documentos com `competencies`: 0.
- Tipos de documento: `gabarito` (3.556) e `prova` (328).
- Perfis de origem: `exam` (3.262), `answer_key` (326),
  `unknown` (173) e `answer_standard` (123).
- Consulta concluída com 1 shard bem-sucedido e nenhum shard com falha.

**Conclusão:** os filtros por área, curso e competências ainda não podem
ser validados funcionalmente com os dados atualmente indexados. É necessário
validar o enriquecimento na coleta e a reindexação antes de declarar esses
filtros como alimentados por dados reais.

### Auditoria da inferência de cursos — 06/12/2026

Foi realizada uma auditoria offline dos 127 registros de
`data/processed/manifest.json`, utilizando `filename`, `url` e
`description` como entradas para a função `infer_course`.

| Curso inferido | PDFs |
|---|---:|
| Ciência da Computação | 30 |
| Engenharia de Computação | 24 |
| Análise e Desenvolvimento de Sistemas | 10 |
| Redes de Computadores | 9 |
| Gestão da Tecnologia da Informação | 7 |
| Sistemas de Informação | 2 |
| **Total identificado** | **82** |

- PDFs auditados: 127.
- Cursos identificados: 82 (64,6%).
- Sem curso identificado: 45 (35,4%).

Os registros genéricos, como `COMPUTACAO.pdf`, permanecem sem classificação
quando não há evidência suficiente para identificar o curso.

Esta auditoria foi realizada em memória. Não alterou o manifesto, não
reextraiu PDFs e não reindexou documentos no Elasticsearch. Portanto,
os 82 resultados ainda não representam documentos enriquecidos no índice.
