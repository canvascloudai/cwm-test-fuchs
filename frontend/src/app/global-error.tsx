"use client";

// Replaces Next's default global error page (which uses inline styles the CSP blocks).
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-zinc-50 text-zinc-900">
        <main className="mx-auto mt-24 max-w-md space-y-3 px-4 text-center">
          <h1 className="text-xl font-semibold">Something went wrong</h1>
          <button className="underline" onClick={() => reset()}>Try again</button>
        </main>
      </body>
    </html>
  );
}
