"use client";

import { useEffect, useState, type ReactNode } from "react";
import {
  onAuthStateChanged,
  getIdTokenResult,
  signOut,
  type User,
} from "firebase/auth";
import { useRouter, usePathname } from "next/navigation";
import { auth } from "@/lib/firebase";

/**
 * Guarda de cliente para todo /admin:
 * - Espera a que Firebase Auth cargue
 * - Verifica el claim 'admin' del token
 * - Si no hay sesión o no es admin → redirige a /admin/login (y hace signOut si no-admin)
 * - Permite ver /admin/login sin redirección para evitar bucles
 */
export default function AdminGuard({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [allowed, setAllowed] = useState(false);

  const router = useRouter();
  const pathname = usePathname();
  const isLoginRoute = pathname?.startsWith("/admin/login");

  useEffect(() => {
    const unsub = onAuthStateChanged(auth, async (user: User | null) => {
      if (!user) {
        setAllowed(false);
        setReady(true);
        if (!isLoginRoute) router.replace("/admin/login");
        return;
      }

      try {
        const token = await getIdTokenResult(user, true);
        const isAdmin = !!token.claims?.admin;

        setAllowed(isAdmin);
        setReady(true);

        if (!isAdmin) {
          await signOut(auth);
          if (!isLoginRoute) router.replace("/admin/login");
        }
      } catch {
        // Error al obtener/verificar token → tratar como no autorizado
        setAllowed(false);
        setReady(true);
        if (!isLoginRoute) router.replace("/admin/login");
      }
    });

    return () => unsub();
  }, [router, isLoginRoute]);

  if (!ready) {
    return (
      <div className="container" style={{ padding: 24 }}>
        <div className="card">Verificando sesión…</div>
      </div>
    );
  }

  // Permite la pantalla de login aunque no haya claims admin
  return allowed || isLoginRoute ? <>{children}</> : null;
}
