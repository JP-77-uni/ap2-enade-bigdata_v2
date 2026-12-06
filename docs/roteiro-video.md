# Roteiro do vídeo de demonstração (até 5 minutos)

> Grave a execução real da versão final. Não use capturas antigas nem declare resultados que não tenham sido reproduzidos no ambiente gravado.

| Tempo | Demonstração | Evidência esperada |
|---|---|---|
| 0:00–0:25 | Apresentar o problema e a arquitetura: coletor → Kafka → consumidor → Elasticsearch → FastAPI/Redis → React | Mostrar os serviços ativos no `docker compose ps` |
| 0:25–0:55 | Mostrar o acervo e a rastreabilidade de uma questão | Ano, curso/área quando identificados, arquivo PDF e página de origem |
| 0:55–1:35 | Fazer busca textual interdisciplinar (por exemplo, “ética”) sem fixar curso | Resultados de cursos diferentes, quando os metadados do acervo permitirem; destacar o termo no texto |
| 1:35–2:05 | Repetir exatamente a mesma consulta | Mostrar `cache.hit` na resposta e o hit rate em `/api/v1/analytics/cache` ou no dashboard |
| 2:05–2:45 | Entrar como aluno e tentar acessar `/api/v1/analytics` | Login LDAP com HTTP 200 e tentativa restrita com HTTP 403; demonstrar que gabaritos não aparecem |
| 2:45–3:25 | Entrar como professor | Mostrar analytics e acesso aos registros autorizados, incluindo gabaritos |
| 3:25–4:10 | Adicionar questões ao carrinho e consultar a lista | Mostrar persistência do carrinho na sessão e remoção de um item |
| 4:10–4:35 | Exportar o simulado em PDF e JSON | Abrir os dois arquivos gerados |
| 4:35–5:00 | Mostrar `/health`, `/docs` e encerrar | Saúde dos serviços e documentação OpenAPI |

## Preparação antes da gravação

1. Executar a coleta e a extração atualizadas; registrar os totais reais.
2. Executar `scripts/bootstrap-index.sh` e confirmar que API e consumidor usam `enade-questions-v2`.
3. Reconstruir os serviços com `docker compose up -d --build`.
4. Confirmar o login de aluno e professor, a negação 403, o cache, o carrinho e as duas exportações.
5. Escolher uma busca que realmente retorne cursos distintos. Se os metadados de curso estiverem vazios, não afirmar que a busca interdisciplinar foi comprovada.
6. Cronometrar o vídeo e manter a duração abaixo de cinco minutos.
