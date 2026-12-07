import { cn } from "@/lib/utils";

export function Table({ className, ...props }: React.ComponentProps<"table">) {
  return (
    <div className="w-full overflow-x-auto">
      <table className={cn("w-full text-sm", className)} {...props} />
    </div>
  );
}
export const THead = (p: React.ComponentProps<"thead">) => <thead className="border-b border-border text-left text-xs text-muted-foreground" {...p} />;
export const TBody = (p: React.ComponentProps<"tbody">) => <tbody className="divide-y divide-border" {...p} />;
export const TR = (p: React.ComponentProps<"tr">) => <tr className="hover:bg-muted/50" {...p} />;
export const TH = ({ className, ...p }: React.ComponentProps<"th">) => <th className={cn("px-3 py-2 font-medium", className)} {...p} />;
export const TD = ({ className, ...p }: React.ComponentProps<"td">) => <td className={cn("px-3 py-2.5 align-top", className)} {...p} />;
