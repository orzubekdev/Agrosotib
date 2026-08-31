"""Farmer/product favoriting for buyers.

Adding a favorite is idempotent — POSTing the same target twice just returns
the existing row (Phase 5 spec §16: "eng yaxshi UX uchun idempotent
variantni ko'rib chiq"). A concurrent duplicate insert is caught via the
partial-unique-index IntegrityError and resolved the same way, so it's safe
under races too. Removing a favorite that doesn't exist 404s — that's a
genuine "nothing to delete" case, not a race worth hiding.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import FarmerNotFoundError, FavoriteNotFoundError, ProductNotFoundError
from app.models.buyer import BuyerProfile
from app.models.farmer import FarmerProfile
from app.models.favorite import Favorite
from app.models.product import Product
from app.repositories.farmer_repository import FarmerProfileRepository
from app.repositories.favorite_repository import FavoriteRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.favorite import FavoriteFarmerRead, FavoriteProductRead
from app.schemas.pagination import Page


class FavoriteService:
    def __init__(self, db: Session):
        self.db = db
        self.favorites = FavoriteRepository(db)
        self.farmers = FarmerProfileRepository(db)
        self.products = ProductRepository(db)

    def add_farmer_favorite(self, buyer: BuyerProfile, farmer_id: uuid.UUID) -> Favorite:
        if self.farmers.get(farmer_id) is None:
            raise FarmerNotFoundError("Farmer not found")

        existing = self.favorites.get_farmer_favorite(buyer.id, farmer_id)
        if existing is not None:
            return existing

        favorite = Favorite(buyer_id=buyer.id, farmer_id=farmer_id)
        self.db.add(favorite)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            existing = self.favorites.get_farmer_favorite(buyer.id, farmer_id)
            if existing is not None:
                return existing
            raise
        return favorite

    def remove_farmer_favorite(self, buyer: BuyerProfile, farmer_id: uuid.UUID) -> None:
        favorite = self.favorites.get_farmer_favorite(buyer.id, farmer_id)
        if favorite is None:
            raise FavoriteNotFoundError("Favorite not found")
        self.favorites.delete(favorite)
        self.db.commit()

    def add_product_favorite(self, buyer: BuyerProfile, product_id: uuid.UUID) -> Favorite:
        if self.products.get(product_id) is None:
            raise ProductNotFoundError("Product not found")

        existing = self.favorites.get_product_favorite(buyer.id, product_id)
        if existing is not None:
            return existing

        favorite = Favorite(buyer_id=buyer.id, product_id=product_id)
        self.db.add(favorite)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            existing = self.favorites.get_product_favorite(buyer.id, product_id)
            if existing is not None:
                return existing
            raise
        return favorite

    def remove_product_favorite(self, buyer: BuyerProfile, product_id: uuid.UUID) -> None:
        favorite = self.favorites.get_product_favorite(buyer.id, product_id)
        if favorite is None:
            raise FavoriteNotFoundError("Favorite not found")
        self.favorites.delete(favorite)
        self.db.commit()

    def list_farmer_favorites(
        self, buyer: BuyerProfile, *, page: int, page_size: int
    ) -> Page[FavoriteFarmerRead]:
        favorites, total = self.favorites.list_farmer_favorites(
            buyer.id, page=page, page_size=page_size
        )
        farmer_ids = [f.farmer_id for f in favorites]
        farmers = (
            {
                f.id: f
                for f in self.db.scalars(
                    select(FarmerProfile).where(FarmerProfile.id.in_(farmer_ids))
                )
            }
            if farmer_ids
            else {}
        )

        items = [
            FavoriteFarmerRead(
                id=fav.id,
                farmer_id=fav.farmer_id,
                business_name=farmers[fav.farmer_id].business_name,
                rating=float(farmers[fav.farmer_id].rating),
                verification_status=farmers[fav.farmer_id].verification_status,
                created_at=fav.created_at,
            )
            for fav in favorites
            if fav.farmer_id in farmers
        ]
        return Page.of(items, page=page, page_size=page_size, total=total)

    def list_product_favorites(
        self, buyer: BuyerProfile, *, page: int, page_size: int
    ) -> Page[FavoriteProductRead]:
        favorites, total = self.favorites.list_product_favorites(
            buyer.id, page=page, page_size=page_size
        )
        product_ids = [f.product_id for f in favorites]
        products = (
            {p.id: p for p in self.db.scalars(select(Product).where(Product.id.in_(product_ids)))}
            if product_ids
            else {}
        )

        items = [
            FavoriteProductRead(
                id=fav.id,
                product_id=fav.product_id,
                name=products[fav.product_id].name,
                price=float(products[fav.product_id].price),
                unit=products[fav.product_id].unit,
                status=products[fav.product_id].status,
                created_at=fav.created_at,
            )
            for fav in favorites
            if fav.product_id in products
        ]
        return Page.of(items, page=page, page_size=page_size, total=total)
