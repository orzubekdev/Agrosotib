import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Agrosotib Admin",
  description: "Agrosotib admin panel",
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
