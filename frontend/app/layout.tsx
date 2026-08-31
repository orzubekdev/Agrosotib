import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Agrosotib",
  description: "Fermer, xaridor va haydovchilarni birlashtiruvchi B2B marketplace",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="uz">
      <body>{children}</body>
    </html>
  );
}
