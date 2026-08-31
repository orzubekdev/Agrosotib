"use client";

import { useEffect, useState } from "react";

import { ConfirmButton } from "@/components/ConfirmButton";
import { ApiError, apiFetch } from "@/lib/api";
import type { ProductCategory } from "@/types/catalog";

const EMPTY_FORM = {
  name: "",
  description: "",
  parent_id: "",
  image_url: "",
  sort_order: 0,
};

export default function CategoriesPage() {
  const [categories, setCategories] = useState<ProductCategory[]>([]);
  const [form, setForm] = useState(EMPTY_FORM);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load() {
    apiFetch<ProductCategory[]>("/admin/categories").then(setCategories);
  }

  useEffect(load, []);

  function startEdit(c: ProductCategory) {
    setEditingId(c.id);
    setForm({
      name: c.name,
      description: c.description ?? "",
      parent_id: c.parent_id ?? "",
      image_url: c.image_url ?? "",
      sort_order: c.sort_order,
    });
  }

  function resetForm() {
    setEditingId(null);
    setForm(EMPTY_FORM);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    const body = {
      name: form.name,
      description: form.description || null,
      parent_id: form.parent_id || null,
      image_url: form.image_url || null,
      sort_order: Number(form.sort_order),
    };
    try {
      if (editingId) {
        await apiFetch(`/admin/categories/${editingId}`, {
          method: "PATCH",
          body,
        });
      } else {
        await apiFetch("/admin/categories", { method: "POST", body });
      }
      resetForm();
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    }
  }

  async function remove(id: string) {
    try {
      await apiFetch(`/admin/categories/${id}`, { method: "DELETE" });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "O'chirib bo'lmadi");
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Kategoriyalar</h1>

      {error && (
        <p className="rounded bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </p>
      )}

      <form
        onSubmit={submit}
        className="flex flex-wrap items-end gap-2 rounded-lg border bg-white p-4"
      >
        <label className="text-sm">
          Nomi
          <input
            required
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            className="mt-1 block rounded border px-3 py-2"
          />
        </label>
        <label className="text-sm">
          Ota kategoriya
          <select
            value={form.parent_id}
            onChange={(e) => setForm({ ...form, parent_id: e.target.value })}
            className="mt-1 block rounded border px-3 py-2"
          >
            <option value="">— Yo'q —</option>
            {categories
              .filter((c) => c.id !== editingId)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
          </select>
        </label>
        <label className="text-sm">
          Tavsif
          <input
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            className="mt-1 block rounded border px-3 py-2"
          />
        </label>
        <label className="text-sm">
          Tartib
          <input
            type="number"
            value={form.sort_order}
            onChange={(e) =>
              setForm({ ...form, sort_order: Number(e.target.value) })
            }
            className="mt-1 block w-20 rounded border px-3 py-2"
          />
        </label>
        <button
          type="submit"
          className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white hover:bg-green-800"
        >
          {editingId ? "Saqlash" : "Qo'shish"}
        </button>
        {editingId && (
          <button
            type="button"
            onClick={resetForm}
            className="rounded border px-4 py-2 text-sm font-medium hover:bg-neutral-50"
          >
            Bekor qilish
          </button>
        )}
      </form>

      <div className="overflow-x-auto rounded-lg border bg-white">
        <table className="w-full text-sm">
          <thead className="border-b bg-neutral-50 text-left text-neutral-500">
            <tr>
              <th className="px-4 py-2">Nomi</th>
              <th className="px-4 py-2">Ota kategoriya</th>
              <th className="px-4 py-2">Holat</th>
              <th className="px-4 py-2">Amallar</th>
            </tr>
          </thead>
          <tbody>
            {categories.map((c) => (
              <tr key={c.id} className="border-b last:border-0">
                <td className="px-4 py-2 font-medium">{c.name}</td>
                <td className="px-4 py-2 text-neutral-500">
                  {categories.find((p) => p.id === c.parent_id)?.name ?? "—"}
                </td>
                <td className="px-4 py-2">{c.is_active ? "Faol" : "Nofaol"}</td>
                <td className="px-4 py-2">
                  <div className="flex gap-2">
                    <button
                      onClick={() => startEdit(c)}
                      className="rounded border px-3 py-1.5 text-sm font-medium hover:bg-neutral-50"
                    >
                      Tahrirlash
                    </button>
                    <ConfirmButton
                      label="O'chirish"
                      confirmText="Kategoriyani o'chirishni tasdiqlaysizmi?"
                      onConfirm={() => remove(c.id)}
                    />
                  </div>
                </td>
              </tr>
            ))}
            {categories.length === 0 && (
              <tr>
                <td
                  colSpan={4}
                  className="px-4 py-6 text-center text-neutral-400"
                >
                  Kategoriyalar yo'q
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
