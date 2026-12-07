import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function scoreTone(score: number) {
  if (score >= 80) return "bg-primary/15 text-primary";
  if (score >= 60) return "bg-warn/20 text-[oklch(0.5_0.12_75)]";
  return "bg-muted text-muted-foreground";
}
