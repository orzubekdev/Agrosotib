import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Optom.uz — B2B Marketplace",
  description:
    "Optom.uz — turli sohalardagi mahsulotlarni sotish va xarid qilish uchun zamonaviy marketplace.",
  openGraph: {
    title: "Optom.uz — B2B Marketplace",
    description:
      "Optom.uz — turli sohalardagi mahsulotlarni sotish va xarid qilish uchun zamonaviy marketplace.",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="uz">
      <body>{children}</body>
    </html>
  );
}
