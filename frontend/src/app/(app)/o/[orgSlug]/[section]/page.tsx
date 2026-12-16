import { notFound } from "next/navigation";
import { Card } from "@/components/ui/card";
import { NAV } from "../nav";

/** Sections on the roadmap but not built yet render an explicit, honest placeholder. */
export default async function PlannedSection({ params }: { params: Promise<{ section: string }> }) {
  const { section } = await params;
  const item = NAV.find((n) => n.slug === section && n.milestone);
  if (!item) notFound();
  return (
    <Card>
      <h1 className="text-xl font-semibold">{item.label}</h1>
      <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">{item.purpose}.</p>
      <p className="mt-4 text-sm">Not available yet — planned for milestone <strong>{item.milestone}</strong> (see IMPLEMENTATION_ROADMAP.md).</p>
    </Card>
  );
}
