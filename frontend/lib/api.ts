import "server-only";

// Las llamadas se hacen solo desde el servidor: la API key nunca llega al navegador.
const API_URL = process.env.API_URL ?? "http://localhost:8000";
const API_KEY = process.env.API_KEY ?? "";

export type Analysis = {
  score: number;
  track: string;
  skills: string[];
  strengths: string[];
  weaknesses: string[];
  missing_keywords: string[];
  recommendations: string[];
  engine: string;
};

export type Job = {
  id: number;
  source: string;
  url: string;
  title: string;
  company: string;
  location: string | null;
  modality: string | null;
  salary_text: string | null;
  found_at: string;
  is_target_company: boolean;
  heuristic_score: number;
  status: string;
  analysis: Analysis | null;
};

export type Application = {
  id: number;
  job_id: number;
  status: string;
  notes: string | null;
  authorized_at: string;
  submitted_at: string | null;
  updated_at: string;
  job: Job;
};

export type Stats = {
  total_jobs: number;
  filtered: number;
  notified: number;
  applied: number;
  avg_score: number;
  interviews: number;
  tech_tests: number;
  rejections: number;
  offers: number;
  target_companies: { company: string; count: number }[];
  by_source: { source: string; count: number }[];
  jobs_per_day: { date: string; count: number }[];
  score_distribution: { bucket: number; count: number }[];
};

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}/api/v1${path}`, {
    ...init,
    headers: { "X-API-Key": API_KEY, "Content-Type": "application/json", ...init?.headers },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`API ${path} respondió ${res.status}`);
  return res.json() as Promise<T>;
}
