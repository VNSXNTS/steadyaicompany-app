import { api, type AppSettings, type ProviderStatus } from "../lib/api";
import { useState, type FormEvent } from "react";
import { useApi, useToast } from "../lib/hooks";
import { usdFromDollars } from "../lib/format";
import { ErrorNote, Field, Loading, PageHeader, Section, Status } from "../components/ui";

export function Settings() {
  const s = useApi(() => api.get<AppSettings>("/settings"));
  const p = useApi(() => api.get<ProviderStatus>("/providers/status"));
  return (
    <>
      <PageHeader title="Configurações" intro="Os valores vêm das variáveis de ambiente do servidor (.env); chaves e senhas nunca são exibidas." />
      <PasswordForm />
      <Section title="Provedor de IA" actions={<button className="btn btn-small" onClick={p.reload}>Testar agora</button>}>
        {p.loading && !p.data && <Loading />}
        {p.error && <ErrorNote message={p.error} onRetry={p.reload} />}
        {p.data && (
          <p className="m-0"><Status value={p.data.ok ? "completed" : "failed"} label={p.data.ok ? "Disponível" : "Indisponível"} /> — {p.data.provider} / {p.data.model}. {p.data.detail}</p>
        )}
      </Section>
      {s.loading && !s.data && <Loading />}
      {s.error && <ErrorNote message={s.error} onRetry={s.reload} />}
      {s.data && (
        <>
          <Section title="Servidor">
            <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-8 gap-y-2 m-0">
              {[
                ["Provedor de IA", s.data.llm_provider], ["Ollama (URL)", s.data.ollama_url], ["Ollama (modelo)", s.data.ollama_model],
                ["Tentativas por tarefa", String(s.data.max_task_attempts)], ["Orçamento mensal de IA", usdFromDollars(s.data.ai_monthly_budget_usd)],
                ["Banco de dados", s.data.database_dialect], ["Conta do proprietário configurada", s.data.owner_account_configured ? "sim" : "não"],
              ].map(([k, v]) => (<div key={k} className="contents"><dt className="text-muted">{k}</dt><dd className="m-0 num [overflow-wrap:anywhere]">{v}</dd></div>))}
            </dl>
          </Section>
          <Section title="Integrações" note="Estado real de cada integração. “Não implementado” significa que ainda não existe código para ela.">
            <dl className="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-8 gap-y-2 m-0">
              {Object.entries(s.data.integrations).map(([k, v]) => (<div key={k} className="contents"><dt className="text-muted">{k}</dt><dd className="m-0 [overflow-wrap:anywhere]">{v}</dd></div>))}
            </dl>
          </Section>
        </>
      )}
    </>
  );
}

const MIN_PASSWORD = 12;

/** Troca de senha da conta logada. A senha não fica guardada no navegador; ao trocar, as outras sessões caem. */
export function PasswordForm() {
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const problem = next && next.length < MIN_PASSWORD ? `A senha nova precisa de pelo menos ${MIN_PASSWORD} caracteres.`
    : repeat && repeat !== next ? "A repetição não confere com a senha nova."
    : next && next === current ? "A senha nova precisa ser diferente da atual." : null;
  const ready = current && next && repeat && !problem;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!ready) return;
    setBusy(true); setError(null);
    try {
      await api.post("/auth/password", { current_password: current, new_password: next });
      setCurrent(""); setNext(""); setRepeat("");
      toast("Senha trocada. As outras sessões foram encerradas.");
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  }

  return (
    <Section title="Trocar senha" note="Ao trocar, todas as outras sessões abertas são encerradas; esta continua.">
      <form className="grid gap-3 max-w-sm" onSubmit={submit}>
        <Field label="Senha atual"><input className="input" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} /></Field>
        <Field label="Senha nova"><input className="input" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} /></Field>
        <Field label="Repita a senha nova"><input className="input" type="password" autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} /></Field>
        {(problem || error) && <p role="alert" className="m-0 text-sm text-red-700">{problem || error}</p>}
        <div><button className="btn" type="submit" disabled={!ready || busy}>{busy ? "Trocando…" : "Trocar senha"}</button></div>
      </form>
    </Section>
  );
}
