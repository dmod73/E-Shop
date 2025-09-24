import AdminGuard from "@/components/admin/AdminGuard";
import AdminTopbar from "@/components/admin/AdminTopbar";

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AdminGuard>
      <AdminTopbar />
      <div className="mx-auto max-w-5xl p-4">{children}</div>
    </AdminGuard>
  );
}

