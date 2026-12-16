import Link from "next/link";
import { LogoutButton } from "../../logout-button";
import { NAV } from "./nav";
import { loadOrg } from "./org";

export default async function OrgLayout({ children, params }: { children: React.ReactNode; params: Promise<{ orgSlug: string }> }) {
  const { orgSlug } = await params;
  const org = await loadOrg(orgSlug);
  return (
    <div className="flex min-h-screen">
      <aside className="w-60 shrink-0 border-r border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-950">
        <Link href="/select-organization" className="block text-xs uppercase tracking-wide text-zinc-500 hover:underline">Switch organization</Link>
        <p className="mt-1 truncate font-semibold" title={org.name}>{org.name}</p>
        <nav className="mt-6 space-y-1" aria-label="Main">
          {NAV.map((item) => (
            <Link key={item.slug} href={`/o/${org.slug}/${item.slug}`}
              className="flex items-center justify-between rounded-md px-2 py-1.5 text-sm hover:bg-zinc-100 dark:hover:bg-zinc-800">
              <span>{item.label}</span>
              {item.milestone ? <span className="text-[10px] text-zinc-400">{item.milestone}</span> : null}
            </Link>
          ))}
        </nav>
      </aside>
      <div className="flex-1">
        <header className="flex items-center justify-end gap-4 border-b border-zinc-200 px-6 py-3 dark:border-zinc-800">
          <span className="text-sm text-zinc-500">{org.my_role.replace("org_", "")}</span>
          <LogoutButton />
        </header>
        <main className="mx-auto max-w-5xl p-6">{children}</main>
      </div>
    </div>
  );
}
