import Link from "next/link";

import { UNIT_LABELS } from "@/types/product";
import type { ProductListItem } from "@/types/product";

const CURRENCY = new Intl.NumberFormat("uz-UZ", { maximumFractionDigits: 0 });

export function ProductCard({ product }: { product: ProductListItem }) {
  return (
    <Link
      href={`/products/${product.slug}`}
      className="flex flex-col overflow-hidden rounded-lg border bg-white hover:border-green-600"
    >
      <div className="flex h-36 items-center justify-center bg-neutral-100 text-neutral-400">
        {product.image_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={product.image_url}
            alt={product.name}
            className="h-full w-full object-cover"
          />
        ) : (
          <span className="text-sm">Rasm yo'q</span>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-1 p-3">
        <p className="line-clamp-2 font-medium">{product.name}</p>
        <p className="text-lg font-bold text-green-800">
          {CURRENCY.format(product.price)} so'm
          <span className="text-sm font-normal text-neutral-500"> / {UNIT_LABELS[product.unit]}</span>
        </p>
        <div className="mt-1 flex items-center justify-between text-xs text-neutral-500">
          <span>{product.farmer.business_name}</span>
          <span>★ {product.farmer.rating.toFixed(1)}</span>
        </div>
        <div className="flex items-center justify-between text-xs text-neutral-500">
          <span>
            {product.available_quantity} {UNIT_LABELS[product.unit]} mavjud
          </span>
          {product.distance_km != null && <span>{product.distance_km.toFixed(1)} km</span>}
        </div>
        <div className="mt-1 flex gap-1">
          {product.delivery_available && (
            <span className="rounded bg-blue-50 px-1.5 py-0.5 text-xs text-blue-700">Yetkazib berish</span>
          )}
          {product.pickup_available && (
            <span className="rounded bg-amber-50 px-1.5 py-0.5 text-xs text-amber-700">Olib ketish</span>
          )}
        </div>
      </div>
    </Link>
  );
}
