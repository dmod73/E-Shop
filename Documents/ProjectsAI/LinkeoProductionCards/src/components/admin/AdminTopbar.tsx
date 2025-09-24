"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { onAuthStateChanged, signOut } from "firebase/auth";
import { useRouter } from "next/navigation";
import { auth } from "@/lib/firebase";

/** Topbar del área admin: navegación + email + logout */
export default function AdminTopbar() {
  const [email, setEmail] = useState<string | null>(null);
  const router = useRouter();

  useEffect(() => {
    const unsub = onAuthStateChanged(auth, (u) => setEmail(u?.email ?? null));
    return () => unsub();
  }, []);

  const handleLogout = async () => {
    await signOut(auth);
    router.replace("/admin/login");
  };

  return (
    <header className="sticky top-0 z-20 border-b border-white/10 bg-zinc-900/70 backdrop-blur">
      <div className="mx-auto flex max-w-5xl items-center gap-4 px-4 py-2.5">
        <nav className="flex items-center gap-4 text-sm">
          <Link href="/admin/profiles" className="hover:underline">
            Perfiles
          </Link>
          <Link href="/admin/settings" className="hover:underline">
            Ajustes
          </Link>
        </nav>

        <div className="ml-auto flex items-center gap-3">
          <span className="text-xs text-zinc-300">
            {email ?? "Sin sesión"}
          </span>
          <button
            onClick={handleLogout}
            className="rounded-md bg-zinc-800 px-3 py-1.5 text-sm text-white hover:bg-zinc-700"
          >
            Cerrar sesión
          </button>
        </div>
      </div>
    </header>
  );
}
