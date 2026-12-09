"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "../../lib/auth";
import Shell from "../../components/Shell";
import { Spinner } from "../../components/ui";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  if (loading) return <main className="flex min-h-screen items-center justify-center"><Spinner /></main>;
  if (!user) return null;
  return <Shell>{children}</Shell>;
}
