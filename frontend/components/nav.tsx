import Link from "next/link";
import { Briefcase, LayoutDashboard, Send } from "lucide-react";

const links = [
  { href: "/", label: "Resumen", icon: LayoutDashboard },
  { href: "/jobs", label: "Vacantes", icon: Briefcase },
  { href: "/applications", label: "Postulaciones", icon: Send },
];

export function Nav() {
  return (
    <header className="border-b border-border bg-card">
      <div className="mx-auto flex max-w-6xl items-center gap-6 px-6 py-3">
        <span className="font-semibold tracking-tight">JobHunter <span className="text-primary">AI</span></span>
        <nav className="flex gap-1">
          {links.map(({ href, label, icon: Icon }) => (
            <Link key={href} href={href} className="flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm hover:bg-muted">
              <Icon className="size-4" /> {label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
