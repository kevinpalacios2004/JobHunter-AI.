import { JobsPerDayChart, ScoreDistributionChart } from "@/components/charts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { api, type Stats } from "@/lib/api";
import { runSearch } from "./actions";

export const dynamic = "force-dynamic";

function Kpi({ label, value, hint }: { label: string; value: string | number; hint?: string }) {
  return (
    <Card>
      <CardHeader><CardTitle>{label}</CardTitle></CardHeader>
      <CardContent>
        <div className="text-3xl font-semibold tabular-nums">{value}</div>
        {hint && <p className="mt-1 text-xs text-muted-foreground">{hint}</p>}
      </CardContent>
    </Card>
  );
}

export default async function DashboardPage() {
  const s = await api<Stats>("/dashboard/stats");
  return (
    <div className="space-y-6">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Resumen</h1>
          <p className="text-sm text-muted-foreground">Búsqueda automática cada 2 horas. Las alertas llegan a Telegram.</p>
        </div>
        <form action={runSearch}><Button type="submit">Buscar ahora</Button></form>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Kpi label="Vacantes encontradas" value={s.total_jobs} />
        <Kpi label="Vacantes filtradas" value={s.filtered} hint="Superan el puntaje mínimo" />
        <Kpi label="Postuladas" value={s.applied} />
        <Kpi label="Compatibilidad promedio" value={`${s.avg_score}%`} />
        <Kpi label="Entrevistas" value={s.interviews} />
        <Kpi label="Pruebas técnicas" value={s.tech_tests} />
        <Kpi label="Rechazos" value={s.rejections} />
        <Kpi label="Ofertas" value={s.offers} />
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Vacantes nuevas por día (30 días)</CardTitle></CardHeader>
          <CardContent><JobsPerDayChart data={s.jobs_per_day} /></CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Distribución de compatibilidad</CardTitle></CardHeader>
          <CardContent><ScoreDistributionChart data={s.score_distribution} /></CardContent>
        </Card>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Empresas objetivo con vacantes</CardTitle></CardHeader>
          <CardContent>
            {s.target_companies.length === 0 ? (
              <p className="text-sm text-muted-foreground">Aún no hay vacantes de tus empresas objetivo.</p>
            ) : (
              <ul className="space-y-1.5 text-sm">
                {s.target_companies.map((c) => (
                  <li key={c.company} className="flex justify-between"><span>{c.company}</span><span className="tabular-nums text-muted-foreground">{c.count}</span></li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Vacantes por fuente</CardTitle></CardHeader>
          <CardContent>
            <ul className="space-y-1.5 text-sm">
              {s.by_source.map((r) => (
                <li key={r.source} className="flex justify-between capitalize"><span>{r.source.replace("_", " ")}</span><span className="tabular-nums text-muted-foreground">{r.count}</span></li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
