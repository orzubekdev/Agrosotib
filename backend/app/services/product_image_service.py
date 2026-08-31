"""Product image upload/delete. Ownership of the parent product is the
caller's job (ProductService.get_owned) — this service only deals with the
file itself: validating it and talking to the storage backend.

Security (Phase 6 spec §45): the stored filename is always
`{uuid4}.{extension}` — the client's filename is never used to build a
path, and both the declared content-type *and* the file's magic bytes are
checked, so a relabelled malicious file can't slip through on
content-type alone.
"""

import uuid

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ImageNotFoundError
from app.models.product import Product, ProductImage
from app.services.image_validation import validate_image
from app.services.storage_backends import get_storage_backend


class ProductImageService:
    def __init__(self, db: Session):
        self.db = db
        self.storage = get_storage_backend()
        self.settings = get_settings()

    def upload(self, product: Product, *, content_type: str, content: bytes) -> ProductImage:
        extension = validate_image(
            content_type=content_type,
            content=content,
            max_bytes=self.settings.max_image_size_bytes,
        )
        url = self.storage.save(content, extension)
        next_sort_order = len(product.images)
        # Spec §13 — the first image on a product becomes its main image
        # automatically; a farmer changes that later via `set_primary`.
        image = ProductImage(
            product_id=product.id,
            image_url=url,
            sort_order=next_sort_order,
            is_primary=next_sort_order == 0,
        )
        self.db.add(image)
        self.db.commit()
        return image

    def set_primary(self, product: Product, image_id: uuid.UUID) -> ProductImage:
        target = next((img for img in product.images if img.id == image_id), None)
        if target is None:
            raise ImageNotFoundError("Image not found")
        for img in product.images:
            img.is_primary = img.id == target.id
        self.db.commit()
        return target

    def delete(self, product: Product, image_id: uuid.UUID) -> None:
        image = next((img for img in product.images if img.id == image_id), None)
        if image is None:
            raise ImageNotFoundError("Image not found")
        was_primary = image.is_primary
        self.storage.delete(image.image_url)
        self.db.delete(image)
        self.db.flush()
        if was_primary:
            remaining = [img for img in product.images if img.id != image_id]
            if remaining:
                remaining[0].is_primary = True
        self.db.commit()
