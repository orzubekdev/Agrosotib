"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { STATUS_LABELS } from "@/types/product";
import type { FarmerProduct, ProductStatus } from "@/types/product";
import { ApiError, apiFetch } from "@/lib/api";
import {
  type AttributeRow,
  ProductAttributesEditor,
  attributesToRows,
  rowsToAttributes,
} from "@/components/ProductAttributesEditor";

export default function EditProductPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const fileInput = useRef<HTMLInputElement>(null);

  const [product, setProduct] = useState<FarmerProduct | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [price, setPrice] = useState("");
  const [availableQuantity, setAvailableQuantity] = useState("");
  const [minimumOrderQuantity, setMinimumOrderQuantity] = useState("");
  const [attributeRows, setAttributeRows] = useState<AttributeRow[]>([]);

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load() {
    apiFetch<FarmerProduct>(`/farmer/products/${id}`)
      .then((p) => {
        setProduct(p);
        setName(p.name);
        setDescription(p.description ?? "");
        setPrice(String(p.price));
        setAvailableQuantity(String(p.available_quantity));
        setMinimumOrderQuantity(String(p.minimum_order_quantity));
        setAttributeRows(attributesToRows(p.attributes));
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Xatolik"))
      .finally(() => setLoading(false));
  }

  useEffect(load, [id]);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const updated = await apiFetch<FarmerProduct>(`/farmer/products/${id}`, {
        method: "PUT",
        body: {
          name,
          description,
          price: Number(price),
          available_quantity: Number(availableQuantity),
          minimum_order_quantity: Number(minimumOrderQuantity),
          attributes: rowsToAttributes(attributeRows),
        },
      });
      setProduct(updated);
      setMessage("Saqlandi");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  async function setStatus(status: ProductStatus) {
    setError(null);
    try {
      const updated = await apiFetch<FarmerProduct>(`/farmer/products/${id}/status`, {
        method: "PATCH",
        body: { status },
      });
      setProduct(updated);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    }
  }

  async function uploadImage(file: File) {
    setUploading(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const token = window.localStorage.getItem("agrosotib_access_token");
      const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";
      const response = await fetch(`${base}/farmer/products/${id}/images`, {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : undefined,
        body: formData,
      });
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        throw new ApiError(response.status, data?.error?.code ?? "UNKNOWN", data?.error?.message ?? "Xatolik");
      }
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Rasm yuklashda xatolik");
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function deleteImage(imageId: string) {
    await apiFetch(`/farmer/products/${id}/images/${imageId}`, { method: "DELETE" });
    load();
  }

  if (loading) return <p className="text-neutral-500">Yuklanmoqda...</p>;
  if (!product) return <p className="text-red-600">{error ?? "Mahsulot topilmadi"}</p>;

  return (
    <div className="max-w-xl">
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-bold">{product.name}</h1>
        <span className="rounded-full bg-neutral-100 px-2.5 py-1 text-xs font-medium">
          {STATUS_LABELS[product.status]}
        </span>
      </div>

      {message && <p className="mb-3 rounded bg-green-50 px-3 py-2 text-sm text-green-700">{message}</p>}
      {error && <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      <div className="mb-6 rounded-lg border bg-white p-4">
        <p className="mb-2 text-sm font-medium">Rasmlar</p>
        <div className="mb-3 flex flex-wrap gap-2">
          {product.images.map((img) => (
            <div key={img.id} className="relative h-20 w-20 overflow-hidden rounded border">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={img.image_url} alt="" className="h-full w-full object-cover" />
              <button
                onClick={() => deleteImage(img.id)}
                className="absolute right-0 top-0 rounded-bl bg-red-600 px-1 text-xs text-white"
              >
                ×
              </button>
            </div>
          ))}
        </div>
        <input
          ref={fileInput}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          disabled={uploading}
          onChange={(e) => e.target.files?.[0] && uploadImage(e.target.files[0])}
        />
        <p className="mt-1 text-xs text-neutral-500">JPG, PNG yoki WEBP, maksimal 5MB.</p>
      </div>

      <div className="mb-6 flex gap-2">
        <button
          onClick={() => setStatus("ACTIVE")}
          disabled={product.status === "ACTIVE"}
          className="rounded border px-3 py-1.5 text-sm disabled:opacity-40"
        >
          Faollashtirish
        </button>
        <button
          onClick={() => setStatus("INACTIVE")}
          disabled={product.status === "INACTIVE"}
          className="rounded border px-3 py-1.5 text-sm disabled:opacity-40"
        >
          Nofaol qilish
        </button>
      </div>

      <form onSubmit={save} className="flex flex-col gap-3">
        <label className="text-sm font-medium">
          Nomi
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            value={name}
            onChange={(e) => setName(e.target.value)}
            minLength={2}
            required
          />
        </label>
        <label className="text-sm font-medium">
          Tavsif
          <textarea
            className="mt-1 w-full rounded border px-3 py-2"
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        <div className="grid grid-cols-3 gap-3">
          <label className="text-sm font-medium">
            Narx
            <input
              className="mt-1 w-full rounded border px-3 py-2"
              type="number"
              step="0.01"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
            />
          </label>
          <label className="text-sm font-medium">
            Miqdor
            <input
              className="mt-1 w-full rounded border px-3 py-2"
              type="number"
              step="0.01"
              value={availableQuantity}
              onChange={(e) => setAvailableQuantity(e.target.value)}
            />
          </label>
          <label className="text-sm font-medium">
            Min. buyurtma
            <input
              className="mt-1 w-full rounded border px-3 py-2"
              type="number"
              step="0.01"
              value={minimumOrderQuantity}
              onChange={(e) => setMinimumOrderQuantity(e.target.value)}
            />
          </label>
        </div>

        <ProductAttributesEditor rows={attributeRows} onChange={setAttributeRows} />

        <div className="flex gap-2">
          <button
            type="submit"
            disabled={saving}
            className="rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {saving ? "Saqlanmoqda..." : "Saqlash"}
          </button>
          <button
            type="button"
            onClick={() => router.push("/farmer/products")}
            className="rounded border px-4 py-2 text-sm font-medium"
          >
            Ortga
          </button>
        </div>
      </form>
    </div>
  );
}
