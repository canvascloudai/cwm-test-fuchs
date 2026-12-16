import { redirect } from "next/navigation";
import { getSession } from "@/lib/server/session";

export default async function Home() {
  const current = await getSession();
  redirect(current ? "/select-organization" : "/auth/login");
}
