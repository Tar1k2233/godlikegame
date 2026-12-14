import { Header } from "@/components/Header";
import { requireAdmin } from "@/lib/supabase/server";

export default async function AdminLayout({ children }: LayoutProps<"/admin">) {
  const { profile } = await requireAdmin();
  return (
    <>
      <Header profile={profile} />
      {children}
    </>
  );
}
