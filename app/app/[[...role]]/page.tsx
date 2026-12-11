import { notFound } from "next/navigation";
import { Workspace } from "../../components/workspace";

export default async function Page({ params }: { params: Promise<{ role?: string[] }> }) {
  const { role = [] } = await params;
  const view = role[0] ?? "admin";
  if (role.length > 1 || (view !== "admin" && view !== "doctor" && view !== "nurse" && view !== "patient")) {
    notFound();
  }
  return <Workspace role={view} />;
}
