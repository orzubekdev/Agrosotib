"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiFetch } from "@/lib/api";
import {
  type AttributeRow,
  ProductAttributesEditor,
  rowsToAttributes,
} from "@/components/ProductAttributesEditor";
import type { Farm } from "@/types/farmer";
import type { Category, FarmerProduct } from "@/types/product";

export default function NewProductPage() {
  const router = useRouter();
  const [categories, setCategories] = useState<Category[]>([]);
  const [farms, setFarms] = useState<Farm[]>([]);

  const [name, setName] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [farmId, setFarmId] = useState("");
  const [description, setDescription] = useState("");
  const [price, setPrice] = useState("");
  const [unit, setUnit] = useState("KG");
  const [availableQuantity, setAvailableQuantity] = useState("");
  const [minimumOrderQuantity, setMinimumOrderQuantity] = useState("");
  const [harvestDate, setHarvestDate] = useState("");
  const [attributeRows, setAttributeRows] = useState<AttributeRow[]>([]);
  const [deliveryAvailable, setDeliveryAvailable] = useState(true);
  const [pickupAvailable, setPickupAvailable] = useState(true);

  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<Category[]>("/categories", { auth: false }).then((cats) => {
      setCategories(cats);
      if (cats[0]) setCategoryId(cats[0].id);
    });
    apiFetch<Farm[]>("/farmer/farms").then(setFarms);
  }, []);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const product = await apiFetch<FarmerProduct>("/farmer/products", {
        method: "POST",
        body: {
          name,
          category_id: categoryId,
          farm_id: farmId || null,
          description: description || null,
          price: Number(price),
          unit,
          available_quantity: Number(availableQuantity),
          minimum_order_quantity: Number(minimumOrderQuantity),
          harvest_date: harvestDate || null,
          attributes: rowsToAttributes(attributeRows),
          delivery_available: deliveryAvailable,
          pickup_available: pickupAvailable,
        },
      });
      router.push(`/farmer/products/${product.id}/edit`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Xatolik yuz berdi");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="max-w-xl">
      <h1 className="mb-4 text-xl font-bold">Yangi mahsulot qo'shish</h1>

      {error && <p className="mb-3 rounded bg-red-50 px-3 py-2 text-sm text-red-700">{error}</p>}

      <form onSubmit={create} className="flex flex-col gap-3">
        <label className="text-sm font-medium">
          Mahsulot nomi
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            value={name}
            onChange={(e) => setName(e.target.value)}
            minLength={2}
            maxLength={150}
            required
          />
        </label>

        <label className="text-sm font-medium">
          Kategoriya
          <select
            className="mt-1 w-full rounded border px-3 py-2"
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value)}
            required
          >
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>

        <label className="text-sm font-medium">
          Xo'jalik (ixtiyoriy)
          <select
            className="mt-1 w-full rounded border px-3 py-2"
            value={farmId}
            onChange={(e) => setFarmId(e.target.value)}
          >
            <option value="">— Tanlanmagan —</option>
            {farms.map((f) => (
              <option key={f.id} value={f.id}>
                {f.name}
              </option>
            ))}
          </select>
        </label>

        <label className="text-sm font-medium">
          Tavsif
          <textarea
            className="mt-1 w-full rounded border px-3 py-2"
            rows={3}
            maxLength={2000}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>

        <div className="grid grid-cols-2 gap-3">
          <label className="text-sm font-medium">
            Narx (so'm)
            <input
              className="mt-1 w-full rounded border px-3 py-2"
              type="number"
              min="1"
              step="0.01"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              required
            />
          </label>
          <label className="text-sm font-medium">
            O'lchov birligi
            <select
              className="mt-1 w-full rounded border px-3 py-2"
              value={unit}
              onChange={(e) => setUnit(e.target.value)}
            >
              <option value="KG">kg</option>
              <option value="TON">tonna</option>
              <option value="LITER">litr</option>
              <option value="PIECE">dona</option>
              <option value="BOX">quti</option>
            </select>
          </label>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <label className="text-sm font-medium">
            Mavjud miqdor
            <input
              className="mt-1 w-full rounded border px-3 py-2"
              type="number"
              min="0"
              step="0.01"
              value={availableQuantity}
              onChange={(e) => setAvailableQuantity(e.target.value)}
              required
            />
          </label>
          <label className="text-sm font-medium">
            Minimal buyurtma
            <input
              className="mt-1 w-full rounded border px-3 py-2"
              type="number"
              min="0.01"
              step="0.01"
              value={minimumOrderQuantity}
              onChange={(e) => setMinimumOrderQuantity(e.target.value)}
              required
            />
          </label>
        </div>

        <label className="text-sm font-medium">
          Hosil sanasi (ixtiyoriy)
          <input
            className="mt-1 w-full rounded border px-3 py-2"
            type="date"
            value={harvestDate}
            onChange={(e) => setHarvestDate(e.target.value)}
          />
        </label>

        <ProductAttributesEditor rows={attributeRows} onChange={setAttributeRows} />

        <div className="flex gap-4">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={pickupAvailable}
              onChange={(e) => setPickupAvailable(e.target.checked)}
            />
            Olib ketish mavjud
          </label>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={deliveryAvailable}
              onChange={(e) => setDeliveryAvailable(e.target.checked)}
            />
            Yetkazib berish mavjud
          </label>
        </div>

        <p className="text-xs text-neutral-500">
          Hisobingiz tasdiqlangan (APPROVED) va faol bo'lsagina mahsulot darhol e'lon qilinadi (ACTIVE);
          aks holda qoralama (DRAFT) sifatida saqlanadi.
        </p>

        <button
          type="submit"
          disabled={saving}
          className="w-fit rounded bg-green-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
        >
          {saving ? "Saqlanmoqda..." : "Mahsulotni saqlash"}
        </button>
      </form>
    </div>
  );
}
