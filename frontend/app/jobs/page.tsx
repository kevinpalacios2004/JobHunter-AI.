import { ScoreBadge } from "@/components/score-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api, type Job } from "@/lib/api";
import { ignoreJob, prepareApplication } from "../actions";

export const dynamic = "force-dynamic";

export default async function JobsPage({ searchParams }: { searchParams: Promise<{ min?: string; target?: string }> }) {
  const sp = await searchParams;
  const min = Number(sp.min ?? 0);
  const qs = new URLSearchParams({ limit: "100", min_score: String(min), target_only: sp.target === "1" ? "true" : "false" });
  const { items, total } = await api<{ items: Job[]; total: number }>(`/jobs?${qs}`);

  return (
    <div className="space-y-4">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Vacantes</h1>
          <p className="text-sm text-muted-foreground">{total} vacantes</p>
        </div>
        <form className="flex items-center gap-2 text-sm">
          <select name="min" defaultValue={String(min)} className="h-9 rounded-md border border-border bg-card px-2">
            <option value="0">Todas</option><option value="60">≥ 60%</option><option value="80">≥ 80%</option>
          </select>
          <label className="flex items-center gap-1"><input type="checkbox" name="target" value="1" defaultChecked={sp.target === "1"} /> Solo empresas objetivo</label>
          <Button variant="outline" type="submit">Filtrar</Button>
        </form>
      </div>
      <Card>
        <Table>
          <THead><TR><TH>Compat.</TH><TH>Cargo</TH><TH>Empresa</TH><TH>Ubicación</TH><TH>Salario</TH><TH>Estado</TH><TH /></TR></THead>
          <TBody>
            {items.map((j) => (
              <TR key={j.id}>
                <TD><ScoreBadge score={j.analysis?.score ?? j.heuristic_score} /></TD>
                <TD>
                  <a href={j.url} target="_blank" rel="noreferrer" className="font-medium hover:underline">{j.title}</a>
                  <div className="mt-0.5 text-xs text-muted-foreground capitalize">{j.source.replace("_", " ")} · {new Date(j.found_at).toLocaleDateString("es-CO")}</div>
                  {j.analysis?.missing_keywords?.length ? (
                    <div className="mt-1 text-xs text-muted-foreground">Faltan: {j.analysis.missing_keywords.slice(0, 5).join(", ")}</div>
                  ) : null}
                </TD>
                <TD>{j.company} {j.is_target_company && <Badge variant="accent" className="ml-1">Objetivo</Badge>}</TD>
                <TD>{j.location ?? "—"}{j.modality ? <div className="text-xs text-muted-foreground">{j.modality}</div> : null}</TD>
                <TD className="whitespace-nowrap">{j.salary_text ?? "—"}</TD>
                <TD><Badge variant="secondary">{j.status}</Badge></TD>
                <TD className="whitespace-nowrap">
                  <form className="flex gap-1">
                    <Button size="sm" formAction={prepareApplication.bind(null, j.id)}>Preparar</Button>
                    <Button size="sm" variant="ghost" formAction={ignoreJob.bind(null, j.id)}>Ignorar</Button>
                  </form>
                </TD>
              </TR>
            ))}
          </TBody>
        </Table>
      </Card>
    </div>
  );
}
