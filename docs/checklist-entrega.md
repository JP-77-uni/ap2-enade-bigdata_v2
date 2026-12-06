# Checklist final da entrega ENADE Big Data

## Código e infraestrutura

- [ ] Confirmar que o ZIP de atualização foi aplicado à branch correta e revisar `git diff`.
- [ ] Criar `.env` a partir de `.env.example` e substituir todos os valores de exemplo.
- [ ] Confirmar que `.env`, keytabs, certificados privados, senhas e PDFs não estão versionados.
- [ ] Executar `scripts/bootstrap-security.sh` e `scripts/bootstrap-elasticsearch-security.sh` conforme os pré-requisitos.
- [ ] Parar o consumidor, executar `scripts/bootstrap-index.sh` e confirmar o índice `enade-questions-v2`.
- [ ] Reconstruir API, streaming e frontend.
- [ ] Executar coleta e extração ampliadas; registrar documentos, páginas, questões e falhas.
- [ ] Gerar a amostra de 50 questões e revisar manualmente cada questão contra o PDF original.
- [ ] Executar a suíte de testes com as dependências reais instaladas.
- [ ] Validar login LDAP, perfil aluno, perfil professor e HTTP 403 em rota restrita.
- [ ] Validar que aluno não consulta gabaritos nem os adiciona ao carrinho.
- [ ] Validar busca interdisciplinar com resultados de cursos distintos e highlight.
- [ ] Repetir uma consulta e medir cache hit; registrar hits, misses e hit rate.
- [ ] Validar carrinho, persistência de sessão, remoção e exportação PDF/JSON.
- [ ] Registrar throughput de extração/publicação/consumo, lag Kafka e latências p50/p95/p99.
- [ ] Executar e documentar um experimento real de falha e recuperação (Elasticsearch/consumidor).
- [ ] Registrar explicitamente que Kafka e LDAP ainda usam transporte sem TLS enquanto essa configuração não for alterada e testada.

## Relatório e submissão

- [ ] Atualizar tabelas e números do relatório com a execução final, não com os números históricos de referência.
- [ ] Manter o PDF em no máximo 12 páginas e conferir o modelo SBC.
- [ ] Incluir limitações não resolvidas: conversão semântica de fórmulas/diagramas/tabelas, competências/objetos de conhecimento não anotados, TLS e resiliência não demonstrados.
- [ ] Gravar o vídeo seguindo `docs/roteiro-video.md`, com duração máxima de cinco minutos.
- [ ] Publicar o vídeo em link acessível ao docente.
- [ ] Confirmar acesso público ou conceder acesso ao professor no GitHub.
- [ ] Fazer `git diff --check`, revisar `git status`, commit e push.
- [ ] Confirmar no sistema da disciplina o prazo efetivo: o enunciado transcrito indica 29/11/2026 23h59, enquanto o aviso informado pelo estudante indica 06/12/2026 23h55.
