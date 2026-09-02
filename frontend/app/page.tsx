import Link from "next/link";

export default function HomePage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4">
      <h1 className="text-3xl font-bold">Optom.uz</h1>
      <p className="text-neutral-500">
        Turli sohalardagi mahsulotlarni sotish va xarid qilish uchun B2B marketplace.
      </p>
      <Link
        href="/login"
        className="rounded bg-blue-700 px-5 py-2.5 font-medium text-white hover:bg-blue-800"
      >
        Kirish
      </Link>
    </main>
  );
}
