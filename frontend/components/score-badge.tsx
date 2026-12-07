import { cn, scoreTone } from "@/lib/utils";

export function ScoreBadge({ score }: { score: number }) {
  return <span className={cn("rounded-md px-2 py-0.5 font-mono text-xs font-semibold tabular-nums", scoreTone(score))}>{score}%</span>;
}
