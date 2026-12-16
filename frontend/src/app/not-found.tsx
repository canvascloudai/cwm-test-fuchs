import { headers } from "next/headers";
import Link from "next/link";

// Rendered per request (reading headers opts out of static prerendering) so Next.js can
// attach the CSP nonce to its scripts; a prerendered 404 would be blocked by the policy.
export default async function NotFound() {
  await headers();
  return (
    <main className="mx-auto mt-24 max-w-md space-y-3 px-4 text-center">
      <h1 className="text-xl font-semibold">Not found</h1>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">The page does not exist or you do not have access to it.</p>
      <Link className="underline" href="/">Go to start</Link>
    </main>
  );
}
