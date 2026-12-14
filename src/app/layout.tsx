import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Квести",
  description: "Квести та завдання для дітей",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="uk" className="h-full antialiased">
      <body className="min-h-full bg-amber-50 text-slate-800">
        <main className="mx-auto w-full max-w-2xl p-4">{children}</main>
      </body>
    </html>
  );
}
