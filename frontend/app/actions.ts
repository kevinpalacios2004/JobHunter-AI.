"use server";

import { revalidatePath } from "next/cache";
import { api } from "@/lib/api";

export async function ignoreJob(jobId: number) {
  await api(`/jobs/${jobId}/ignore`, { method: "POST" });
  revalidatePath("/jobs");
}

export async function prepareApplication(jobId: number) {
  // Solo prepara documentos. El envío real siempre lo confirmas tú.
  await api(`/jobs/${jobId}/apply`, { method: "POST" });
  revalidatePath("/applications");
}

export async function updateApplicationStatus(formData: FormData) {
  const id = Number(formData.get("id"));
  const status = String(formData.get("status"));
  await api(`/applications/${id}`, { method: "PATCH", body: JSON.stringify({ status }) });
  revalidatePath("/applications");
  revalidatePath("/");
}

export async function runSearch() {
  await api(`/search/run`, { method: "POST" });
}
