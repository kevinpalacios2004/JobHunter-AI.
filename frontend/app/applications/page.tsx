import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api, type Application } from "@/lib/api";
import { updateApplicationStatus } from "../actions";

export const dynamic = "force-dynamic";

const STATUSES = ["documentos_listos", "enviada", "entrevista", "prueba_tecnica", "rechazada", "oferta", "requiere_revision"];

export default async function ApplicationsPage() {
  const apps = await api<Application[]>("/applications");
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Postulaciones</h1>
        <p className="text-sm text-muted-foreground">Registro de fecha, empresa y estado de cada postulación.</p>
      </div>
      <Card>
        <Table>
          <THead><TR><TH>Fecha</TH><TH>Empresa</TH><TH>Cargo</TH><TH>Estado</TH><TH>Notas</TH></TR></THead>
          <TBody>
            {apps.length === 0 && (
              <TR><TD colSpan={5} className="py-8 text-center text-muted-foreground">Aún no hay postulaciones. Toca POSTULARME en Telegram.</TD></TR>
            )}
            {apps.map((a) => (
              <TR key={a.id}>
                <TD className="whitespace-nowrap">{new Date(a.submitted_at ?? a.authorized_at).toLocaleDateString("es-CO")}</TD>
                <TD>{a.job.company}</TD>
                <TD><a href={a.job.url} target="_blank" rel="noreferrer" className="hover:underline">{a.job.title}</a></TD>
                <TD>
                  <form action={updateApplicationStatus} className="flex gap-1">
                    <input type="hidden" name="id" value={a.id} />
                    <select name="status" defaultValue={a.status} className="h-8 rounded-md border border-border bg-card px-2 text-xs">
                      {STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
                    </select>
                    <Button size="sm" variant="outline" type="submit">Guardar</Button>
                  </form>
                </TD>
                <TD className="max-w-xs text-xs text-muted-foreground">{a.notes ?? ""}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
      </Card>
    </div>
  );
}
