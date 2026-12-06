import { useCallback, useEffect, useState } from "react";

const API_URL = import.meta.env.VITE_API_URL || "";

const initialFilters = {
  q: "",
  year: "",
  document_type: "",
  modality: "",
  question_type: "",
  record_type: "question",
  area: "",
  course: "",
  competency: ""
};

async function apiRequest(path, options = {}) {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    credentials: "include",
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers
    }
  });

  const body = await response.json().catch(() => ({}));

  if (!response.ok) {
    const error = new Error(
      body.detail || `Falha na solicitação (HTTP ${response.status}).`
    );
    error.status = response.status;
    throw error;
  }

  return body;
}

function BarChart({ title, items = [] }) {
  const max = Math.max(1, ...items.map((item) => item.count));

  return (
    <article className="chart-card">
      <h3>{title}</h3>
      {items.length === 0 && (
        <p className="chart-empty">Sem dados disponíveis.</p>
      )}
      {items.map((item) => (
        <div className="bar-row" key={String(item.label)}>
          <div className="bar-label">
            <span>{item.label}</span>
            <strong>{item.count.toLocaleString("pt-BR")}</strong>
          </div>
          <div className="bar-track">
            <div
              className="bar-fill"
              style={{ width: `${(item.count / max) * 100}%` }}
            />
          </div>
        </div>
      ))}
    </article>
  );
}

function renderHighlighted(item) {
  const fragments = item.highlights?.text;
  if (!fragments?.length) return item.text || "Texto não disponível.";
  const fragment = fragments[0];
  const parts = fragment.split(/(<mark>|<\/mark>)/g);
  let highlighted = false;
  return parts.map((part, index) => {
    if (part === "<mark>") { highlighted = true; return null; }
    if (part === "</mark>") { highlighted = false; return null; }
    return highlighted ? <mark key={index}>{part}</mark> : <span key={index}>{part}</span>;
  });
}

function LoginScreen({ onLogin }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSubmitting(true);

    try {
      await onLogin(username.trim(), password);
    } catch (err) {
      setError(err.message || "Não foi possível realizar o login.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="login-shell">
      <section className="login-card">
        <a className="brand login-brand" href="/">
          <span className="brand-mark">E</span>
          <span>ENADE <strong>BIG DATA</strong></span>
        </a>

        <span className="eyebrow">PLATAFORMA DE PESQUISA ACADÊMICA</span>
        <h1>Acesse o acervo <span>ENADE.</span></h1>
        <p className="login-description">
          Entre com suas credenciais institucionais para consultar provas,
          questões e recursos disponíveis ao seu perfil.
        </p>

        <form className="login-form" onSubmit={handleSubmit}>
          <label className="field">
            <span>Usuário</span>
            <input
              autoComplete="username"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              placeholder="Seu usuário LDAP"
              required
              maxLength={64}
            />
          </label>

          <label className="field">
            <span>Senha</span>
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              placeholder="Sua senha"
              required
              maxLength={256}
            />
          </label>

          {error && <div className="message error">{error}</div>}

          <button
            className="button button-primary login-submit"
            type="submit"
            disabled={submitting}
          >
            {submitting ? "Autenticando..." : "Entrar na plataforma"}
            {!submitting && <span>→</span>}
          </button>
        </form>

        <div className="login-security">
          <span className="status-dot online" />
          Autenticação institucional LDAP
        </div>
      </section>
    </main>
  );
}

function App() {
  const [user, setUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [logoutLoading, setLogoutLoading] = useState(false);
  const [filters, setFilters] = useState(initialFilters);
  const [draft, setDraft] = useState(initialFilters);
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ total: 0, pages: 0, items: [] });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [apiStatus, setApiStatus] = useState("checking");
  const [analytics, setAnalytics] = useState(null);
  const [analyticsError, setAnalyticsError] = useState("");
  const [cacheMetrics, setCacheMetrics] = useState(null);
  const [cart, setCart] = useState([]);
  const [cartError, setCartError] = useState("");
  const [cartBusy, setCartBusy] = useState(false);

  const isProfessor = user?.role === "professor";

  const checkHealth = useCallback(async () => {
    try {
      const response = await fetch(`${API_URL}/health`);
      if (!response.ok) throw new Error("API indisponível");
      setApiStatus("online");
    } catch {
      setApiStatus("offline");
    }
  }, []);

  const restoreSession = useCallback(async () => {
    try {
      const currentUser = await apiRequest("/api/v1/auth/me");
      setUser(currentUser);
    } catch {
      setUser(null);
    } finally {
      setAuthLoading(false);
    }
  }, []);

  useEffect(() => {
    restoreSession();
    checkHealth();

    const interval = setInterval(checkHealth, 30000);
    return () => clearInterval(interval);
  }, [restoreSession, checkHealth]);

  async function handleLogin(username, password) {
    const result = await apiRequest("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password })
    });

    setFilters(initialFilters);
    setDraft(initialFilters);
    setPage(1);
    setData({ total: 0, pages: 0, items: [] });
    setAnalytics(null);
    setCart([]);
    setError("");
    setUser({
      username: result.username,
      role: result.role
    });
  }

  async function handleLogout() {
    setLogoutLoading(true);
    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST" });
    } catch (err) {
      setError(err.message || "Não foi possível encerrar a sessão.");
    } finally {
      setUser(null);
      setAnalytics(null);
      setCart([]);
      setData({ total: 0, pages: 0, items: [] });
      setLogoutLoading(false);
    }
  }

  const searchQuestions = useCallback(async () => {
    if (!user) return;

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
      const result = await apiRequest(
        `/api/v1/questions?${params.toString()}`
      );
      setData(result);
    } catch (err) {
      if (err.status === 401) {
        setUser(null);
        setData({ total: 0, pages: 0, items: [] });
        setAnalytics(null);
        setError("Sua sessão expirou. Entre novamente.");
      } else {
        setError(err.message || "Falha de comunicação com a API.");
        setData({ total: 0, pages: 0, items: [] });
      }
    } finally {
      setLoading(false);
    }
  }, [user, filters, page]);

  const loadCart = useCallback(async () => {
    if (!user) return;
    try {
      const result = await apiRequest("/api/v1/cart");
      setCart(result.items || []);
      setCartError("");
    } catch (err) {
      setCartError(err.message || "Não foi possível carregar o carrinho.");
    }
  }, [user]);

  useEffect(() => { loadCart(); }, [loadCart]);

  async function addToCart(item) {
    setCartBusy(true);
    try {
      await apiRequest("/api/v1/cart/items", {
        method: "POST",
        body: JSON.stringify({ document_id: item.id })
      });
      await loadCart();
    } catch (err) {
      setCartError(err.message || "Não foi possível adicionar a questão.");
    } finally {
      setCartBusy(false);
    }
  }

  async function removeFromCart(item) {
    try {
      await apiRequest(`/api/v1/cart/items/${encodeURIComponent(item.id)}`, { method: "DELETE" });
      await loadCart();
    } catch (err) {
      setCartError(err.message || "Não foi possível remover a questão.");
    }
  }

  async function clearCart() {
    try {
      await apiRequest("/api/v1/cart", { method: "DELETE" });
      setCart([]);
    } catch (err) {
      setCartError(err.message || "Não foi possível limpar o carrinho.");
    }
  }

  async function exportCart(format) {
    try {
      const response = await fetch(`${API_URL}/api/v1/cart/export?format=${format}`, { credentials: "include" });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || `Falha na exportação (HTTP ${response.status}).`);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = format === "pdf" ? "simulado-enade.pdf" : "simulado-enade.json";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setCartError(err.message || "Não foi possível exportar o simulado.");
    }
  }

  useEffect(() => {
    if (!user || !isProfessor) {
      setAnalytics(null);
      setAnalyticsError("");
      setCacheMetrics(null);
      return;
    }

    let active = true;

    async function loadAnalytics() {
      setAnalyticsError("");
      const params = new URLSearchParams();

      ["year", "modality", "document_type", "area", "course"].forEach((key) => {
        if (filters[key]) params.set(key, filters[key]);
      });

      try {
        const [result, cacheResult] = await Promise.all([
          apiRequest(`/api/v1/analytics?${params.toString()}`),
          apiRequest("/api/v1/analytics/cache")
        ]);
        if (active) {
          setAnalytics(result);
          setCacheMetrics(cacheResult);
        }
      } catch (err) {
        if (!active) return;

        if (err.status === 401) {
          setUser(null);
          setAnalytics(null);
          setCacheMetrics(null);
        } else {
          setAnalyticsError(err.message);
          setAnalytics(null);
          setCacheMetrics(null);
        }
      }
    }

    loadAnalytics();
    return () => {
      active = false;
    };
  }, [user, isProfessor, filters]);

  useEffect(() => {
    if (user) searchQuestions();
  }, [user, searchQuestions]);

  function updateDraft(event) {
    const { name, value } = event.target;
    setDraft((current) => ({ ...current, [name]: value }));
  }

  function applyFilters(event) {
    event.preventDefault();

    const nextFilters = { ...draft };
    if (!isProfessor && nextFilters.document_type === "gabarito") {
      nextFilters.document_type = "";
    }

    setPage(1);
    setFilters(nextFilters);
  }

  function clearFilters() {
    setDraft(initialFilters);
    setFilters(initialFilters);
    setPage(1);
  }

  if (authLoading) {
    return (
      <main className="login-shell">
        <div className="message">Verificando sua sessão...</div>
      </main>
    );
  }

  if (!user) {
    return <LoginScreen onLogin={handleLogin} />;
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="/">
          <span className="brand-mark">E</span>
          <span>ENADE <strong>BIG DATA</strong></span>
        </a>

        <div className="header-actions">
          <div className="user-identity">
            <strong>{user.username}</strong>
            <span className={`role-tag ${isProfessor ? "professor" : "student"}`}>
              {isProfessor ? "Professor" : "Aluno"}
            </span>
          </div>

          <div className="api-indicator">
            <span className={`status-dot ${apiStatus}`} />
            API {apiStatus === "online" ? "conectada" : apiStatus === "offline" ? "indisponível" : "verificando"}
          </div>

          <button
            className="button button-ghost logout-button"
            onClick={handleLogout}
            disabled={logoutLoading}
          >
            {logoutLoading ? "Saindo..." : "Sair"}
          </button>
        </div>
      </header>

      <section className="hero">
        <div className="eyebrow">PLATAFORMA DE PESQUISA ACADÊMICA</div>
        <h1>Explore o conhecimento<br /><span>do ENADE.</span></h1>
        <p>
          {isProfessor
            ? "Pesquise provas, questões, gabaritos e indicadores do acervo."
            : "Pesquise provas e questões disponíveis para consulta acadêmica."}
        </p>
        <div className="hero-stats">
          <div>
            <strong>{data.total.toLocaleString("pt-BR")}</strong>
            <span>registros encontrados</span>
          </div>
          <div>
            <strong>{data.pages}</strong>
            <span>páginas nesta busca</span>
          </div>
        </div>
      </section>

      {isProfessor && (
        <section className="dashboard">
          <div className="results-heading dashboard-heading">
            <div>
              <span className="eyebrow">VISÃO GERAL DO ACERVO</span>
              <h2>Dashboard ENADE</h2>
            </div>
            <span className="result-count">Indicadores para professores</span>
          </div>

          {analyticsError && (
            <div className="message error">{analyticsError}</div>
          )}
          {!analytics && !analyticsError && (
            <div className="message">Carregando indicadores...</div>
          )}

          {analytics && (
            <>
              <div className="metric-grid">
                <article className="metric-card">
                  <span>Registros encontrados</span>
                  <strong>{analytics.total_records.toLocaleString("pt-BR")}</strong>
                </article>
                <article className="metric-card">
                  <span>Questões extraídas</span>
                  <strong>{analytics.total_questions.toLocaleString("pt-BR")}</strong>
                </article>
                <article className="metric-card">
                  <span>Páginas extraídas</span>
                  <strong>{analytics.total_pages.toLocaleString("pt-BR")}</strong>
                </article>
                <article className="metric-card">
                  <span>Tipos de documento</span>
                  <strong>{analytics.by_document_type.length}</strong>
                </article>
                <article className="metric-card">
                  <span>Hit rate Redis</span>
                  <strong>{cacheMetrics ? `${(cacheMetrics.hit_rate * 100).toFixed(1)}%` : "—"}</strong>
                </article>
              </div>

              <div className="charts-grid">
                <BarChart title="Registros por ano" items={analytics.by_year} />
                <BarChart title="Registros por modalidade" items={analytics.by_modality} />
                <BarChart title="Documentos" items={analytics.by_document_type} />
                <BarChart title="Tipos de questão" items={analytics.by_question_type} />
                <BarChart title="Tipos de registro" items={analytics.by_record_type} />
                <BarChart title="Registros por área" items={analytics.by_area || []} />
                <BarChart title="Registros por curso" items={analytics.by_course || []} />
                <BarChart
                  title="Competências por ano"
                  items={(analytics.competencies_over_time || []).flatMap((bucket) =>
                    (bucket.competencies?.buckets || []).map((entry) => ({
                      label: `${bucket.key} · ${entry.key}`,
                      count: entry.doc_count
                    }))
                  )}
                />
              </div>
            </>
          )}
        </section>
      )}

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
              <input
                name="year"
                type="number"
                min="2000"
                max="2100"
                value={draft.year}
                onChange={updateDraft}
                placeholder="Ex.: 2023"
              />
            </label>

            <label className="field">
              <span>Tipo de documento</span>
              <select
                name="document_type"
                value={draft.document_type}
                onChange={updateDraft}
              >
                <option value="">Todos</option>
                <option value="prova">Prova</option>
                {isProfessor && <option value="gabarito">Gabarito</option>}
              </select>
            </label>

            <label className="field">
              <span>Modalidade</span>
              <select name="modality" value={draft.modality} onChange={updateDraft}>
                <option value="">Todas</option>
                <option value="regular">Regular</option>
                <option value="licenciaturas">Licenciaturas</option>
              </select>
            </label>

            <label className="field">
              <span>Área</span>
              <input name="area" value={draft.area} onChange={updateDraft} placeholder="Ex.: Computação" />
            </label>

            <label className="field">
              <span>Curso</span>
              <input name="course" value={draft.course} onChange={updateDraft} placeholder="Ex.: Sistemas de Informação" />
            </label>

            <label className="field">
              <span>Competência</span>
              <input name="competency" value={draft.competency} onChange={updateDraft} placeholder="Competência" />
            </label>

            <label className="field">
              <span>Tipo de questão</span>
              <select
                name="question_type"
                value={draft.question_type}
                onChange={updateDraft}
              >
                <option value="">Todos</option>
                <option value="objetiva">Objetiva</option>
                <option value="discursiva">Discursiva</option>
              </select>
            </label>

            <label className="field">
              <span>Tipo de registro</span>
              <select
                name="record_type"
                value={draft.record_type}
                onChange={updateDraft}
              >
                <option value="">Todos</option>
                <option value="question">Questão</option>
                <option value="page">Página</option>
              </select>
            </label>
          </div>

          <div className="form-actions">
            <button className="button button-primary" type="submit">
              Pesquisar questões <span>→</span>
            </button>
            <button className="button button-ghost" type="button" onClick={clearFilters}>
              Limpar filtros
            </button>
          </div>
        </form>

        <section className="cart-panel">
          <div className="results-heading">
            <div>
              <span className="eyebrow">SEU SIMULADO</span>
              <h2>Carrinho de questões ({cart.length})</h2>
            </div>
            <div className="form-actions">
              <button className="button button-ghost" type="button" onClick={clearCart} disabled={!cart.length}>Limpar</button>
              {isProfessor && <>
                <button className="button button-ghost" type="button" onClick={() => exportCart("json")} disabled={!cart.length}>Exportar JSON</button>
                <button className="button button-primary" type="button" onClick={() => exportCart("pdf")} disabled={!cart.length}>Exportar PDF</button>
              </>}
            </div>
          </div>
          {cartError && <div className="message error">{cartError}</div>}
          {cart.length === 0 ? <p className="message">Adicione questões aos resultados para montar seu simulado.</p> : (
            <div className="cart-items">
              {cart.map((item) => <div className="cart-item" key={item.id}>
                <span>{item.question_number ? `Questão ${item.question_number}` : item.source_file} · {item.year || "Ano não informado"}</span>
                <button className="button button-ghost" type="button" onClick={() => removeFromCart(item)}>Remover</button>
              </div>)}
            </div>
          )}
        </section>

        <section className="results-section">
          <div className="results-heading">
            <div>
              <span className="eyebrow">RESULTADOS</span>
              <h2>Acervo encontrado</h2>
            </div>
            <span className="result-count">
              {data.total.toLocaleString("pt-BR")} registros
            </span>
          </div>

          {error && <div className="message error">{error}</div>}
          {loading && <div className="message">Carregando registros...</div>}

          {!loading && !error && data.items.length === 0 && (
            <div className="message">
              Nenhum registro encontrado. Experimente alterar os filtros.
            </div>
          )}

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

                <p className="question-text">
                  {renderHighlighted(item)}
                </p>

                <div className="metadata">
                  {item.document_type && <span>{item.document_type}</span>}
                  {item.question_type && <span>{item.question_type}</span>}
                  {item.modality && <span>{item.modality}</span>}
                  {item.page_start && (
                    <span>
                      Página {item.page_start}
                      {item.page_end && item.page_end !== item.page_start
                        ? `–${item.page_end}`
                        : ""}
                    </span>
                  )}
                </div>

                <div className="form-actions">
                  <button className="button button-ghost" type="button" disabled={cartBusy || cart.some((entry) => entry.id === item.id)} onClick={() => addToCart(item)}>
                    {cart.some((entry) => entry.id === item.id) ? "No carrinho" : "Adicionar ao carrinho"}
                  </button>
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
              <button disabled={page <= 1} onClick={() => setPage(page - 1)}>
                ← Anterior
              </button>
              <span>Página <strong>{page}</strong> de {data.pages}</span>
              <button disabled={page >= data.pages} onClick={() => setPage(page + 1)}>
                Próxima →
              </button>
            </nav>
          )}
        </section>
      </section>

      <footer>
        <span>ENADE BIG DATA</span>
        <span>Pesquisa acadêmica · Dados rastreáveis às fontes oficiais</span>
        <a href={`${API_URL}/docs`} target="_blank" rel="noreferrer">
          Documentação da API ↗
        </a>
      </footer>
    </main>
  );
}

export default App;
