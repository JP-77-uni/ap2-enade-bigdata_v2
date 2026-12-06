import { useCallback, useEffect, useState } from "react";

const API_URL = import.meta.env.VITE_API_URL || "";

const initialFilters = {
  q: "",
  year: "",
  document_type: "",
  modality: "",
  question_type: "",
  record_type: ""
};

function App() {
  const [filters, setFilters] = useState(initialFilters);
  const [draft, setDraft] = useState(initialFilters);
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ total: 0, pages: 0, items: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [apiStatus, setApiStatus] = useState("checking");

  const checkHealth = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/health`);
      if (!response.ok) throw new Error("API indisponível");
      setApiStatus("online");
    } catch {
      setApiStatus("offline");
    }
  }, []);

  const searchQuestions = useCallback(async () => {
    setLoading(true);
    setError("");

    const params = new URLSearchParams({
      page: String(page),
      per_page: "10"
    });

    Object.entries(filters).forEach(([key, value]) => {
      if (value !== "") params.set(key, value);
    });

    try {
      const response = await fetch(
        `${API_URL}/api/v1/questions?${params.toString()}`
      );

      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Não foi possível consultar as questões.");
      }

      setData(await response.json());
    } catch (err) {
      setError(err.message || "Falha de comunicação com a API.");
      setData({ total: 0, pages: 0, items: [] });
    } finally {
      setLoading(false);
    }
  }, [filters, page]);

  useEffect(() => {
    checkHealth();
    const interval = setInterval(checkHealth, 30000);
    return () => clearInterval(interval);
  }, [checkHealth]);

  useEffect(() => {
    searchQuestions();
  }, [searchQuestions]);

  function updateDraft(event) {
    setDraft({ ...draft, [event.target.name]: event.target.value });
  }

  function applyFilters(event) {
    event.preventDefault();
    setPage(1);
    setFilters({ ...draft });
  }

  function clearFilters() {
    setDraft(initialFilters);
    setFilters(initialFilters);
    setPage(1);
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="/">
          <span className="brand-mark">E</span>
          <span>ENADE <strong>BIG DATA</strong></span>
        </a>
        <div className="api-indicator">
          <span className={`status-dot ${apiStatus}`} />
          API {apiStatus === "online" ? "conectada" : apiStatus === "offline" ? "indisponível" : "verificando"}
        </div>
      </header>

      <section className="hero">
        <div className="eyebrow">PLATAFORMA DE PESQUISA ACADÊMICA</div>
        <h1>Explore o conhecimento<br /><span>do ENADE.</span></h1>
        <p>Pesquise provas, questões e gabaritos em uma única plataforma.</p>
        <div className="hero-stats">
          <div><strong>{data.total.toLocaleString("pt-BR")}</strong><span>registros encontrados</span></div>
          <div><strong>{data.pages}</strong><span>páginas nesta busca</span></div>
        </div>
      </section>

      <section className="workspace">
        <form className="search-panel" onSubmit={applyFilters}>
          <div className="panel-heading">
            <div>
              <span className="eyebrow">ACERVO DIGITAL</span>
              <h2>Consultar questões</h2>
            </div>
            <span className="filter-symbol">⌕</span>
          </div>

          <label className="field search-field">
            <span>Busca textual</span>
            <input
              name="q"
              value={draft.q}
              onChange={updateDraft}
              placeholder="Digite um tema, conteúdo ou palavra-chave..."
            />
          </label>

          <div className="filter-grid">
            <label className="field">
              <span>Ano</span>
              <input name="year" type="number" min="2000" max="2100"
                value={draft.year} onChange={updateDraft} placeholder="Ex.: 2023" />
            </label>
            <label className="field">
              <span>Tipo de documento</span>
              <select name="document_type" value={draft.document_type} onChange={updateDraft}>
                <option value="">Todos</option>
                <option value="prova">Prova</option>
                <option value="gabarito">Gabarito</option>
              </select>
            </label>
            <label className="field">
              <span>Modalidade</span>
              <select name="modality" value={draft.modality} onChange={updateDraft}>
                <option value="">Todas</option>
                <option value="regular">Regular</option>
              </select>
            </label>
            <label className="field">
              <span>Tipo de questão</span>
              <select name="question_type" value={draft.question_type} onChange={updateDraft}>
                <option value="">Todos</option>
                <option value="objetiva">Objetiva</option>
                <option value="discursiva">Discursiva</option>
              </select>
            </label>
            <label className="field">
              <span>Tipo de registro</span>
              <select name="record_type" value={draft.record_type} onChange={updateDraft}>
                <option value="">Todos</option>
                <option value="question">Questão</option>
                <option value="page">Página</option>
              </select>
            </label>
          </div>

          <div className="form-actions">
            <button className="button button-primary" type="submit">Pesquisar questões <span>→</span></button>
            <button className="button button-ghost" type="button" onClick={clearFilters}>Limpar filtros</button>
          </div>
        </form>

        <section className="results-section">
          <div className="results-heading">
            <div>
              <span className="eyebrow">RESULTADOS</span>
              <h2>Acervo encontrado</h2>
            </div>
            <span className="result-count">{data.total.toLocaleString("pt-BR")} registros</span>
          </div>

          {loading && <div className="message">Carregando registros...</div>}
          {!loading && error && <div className="message error">{error}</div>}
          {!loading && !error && data.items.length === 0 &&
            <div className="message">Nenhum registro encontrado. Experimente alterar os filtros.</div>}

          <div className="results-list">
            {!loading && !error && data.items.map((item, index) => (
              <article className="question-card" key={item.id || index}>
                <div className="card-topline">
                  <span className="record-tag">{item.record_type || "registro"}</span>
                  <span className="record-year">{item.year || "Ano não informado"}</span>
                </div>
                <h3>
                  {item.question_number
                    ? `Questão ${item.question_number}`
                    : item.source_file || "Registro do ENADE"}
                </h3>
                <p className="question-text">{item.text || "Texto não disponível."}</p>
                <div className="metadata">
                  {item.document_type && <span>{item.document_type}</span>}
                  {item.question_type && <span>{item.question_type}</span>}
                  {item.modality && <span>{item.modality}</span>}
                  {item.page_start && <span>Página {item.page_start}{item.page_end && item.page_end !== item.page_start ? `–${item.page_end}` : ""}</span>}
                </div>
                <div className="source-link">
                  {item.source_url
                    ? <a href={item.source_url} target="_blank" rel="noreferrer">Consultar documento original ↗</a>
                    : <span>Fonte não disponível</span>}
                </div>
              </article>
            ))}
          </div>

          {!loading && !error && data.pages > 1 && (
            <nav className="pagination" aria-label="Paginação">
              <button disabled={page <= 1} onClick={() => setPage(page - 1)}>← Anterior</button>
              <span>Página <strong>{page}</strong> de {data.pages}</span>
              <button disabled={page >= data.pages} onClick={() => setPage(page + 1)}>Próxima →</button>
            </nav>
          )}
        </section>
      </section>

      <footer>
        <span>ENADE BIG DATA</span>
        <span>Pesquisa acadêmica · Dados rastreáveis às fontes oficiais</span>
        <a href={`${API_URL}/docs`} target="_blank" rel="noreferrer">Documentação da API ↗</a>
      </footer>
    </main>
  );
}

export default App;
