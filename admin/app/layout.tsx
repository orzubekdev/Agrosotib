import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Optom.uz Admin",
  description: "Optom.uz — B2B marketplace boshqaruv paneli",
  openGraph: {
    title: "Optom.uz Admin",
    description: "Optom.uz — B2B marketplace boshqaruv paneli",
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="uz">
      <body>{children}</body>
    </html>
  );
}
