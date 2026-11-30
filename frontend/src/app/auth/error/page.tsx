import Link from "next/link";

const MESSAGES: Record<string, string> = {
  state_mismatch: "The sign-in request could not be verified. Please start again.",
  login_expired: "The sign-in request expired. Please start again.",
  token_exchange_failed: "The identity provider rejected the sign-in.",
  no_id_token: "The identity provider did not return an identity.",
};

export default async function AuthError({ searchParams }: { searchParams: Promise<{ reason?: string }> }) {
  const { reason = "" } = await searchParams;
  return (
    <main className="mx-auto mt-24 max-w-md space-y-4 text-center">
      <h1 className="text-xl font-semibold">Sign-in failed</h1>
      <p className="text-zinc-600 dark:text-zinc-400">{MESSAGES[reason] ?? "Something went wrong while signing in."}</p>
      <Link className="underline" href="/auth/login">Try again</Link>
    </main>
  );
}
