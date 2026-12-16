import { getSession } from "@/lib/server/session";

export async function LogoutButton() {
  const current = await getSession();
  return (
    <form action="/auth/logout" method="post">
      <input type="hidden" name="csrf" value={current?.session.csrfToken ?? ""} />
      <button type="submit" className="text-sm text-zinc-600 hover:underline dark:text-zinc-400">Sign out</button>
    </form>
  );
}
