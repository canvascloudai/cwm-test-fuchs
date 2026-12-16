import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { Providers } from "@/lib/client/providers";
import { safeReturnTo } from "@/lib/server/http";
import { getSession } from "@/lib/server/session";

export default async function AuthenticatedLayout({ children }: { children: React.ReactNode }) {
  const current = await getSession();
  if (!current) {
    const returnTo = safeReturnTo((await headers()).get("x-adp-path"));
    redirect(`/auth/login?returnTo=${encodeURIComponent(returnTo)}`);
  }
  return <Providers csrfToken={current.session.csrfToken}>{children}</Providers>;
}
