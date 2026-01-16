from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.reviews import Review as ReviewModel
from app.routers.products import update_product_rating
from app.schemas import Review as ReviewSchema, ReviewCreate
from app.db_depends import get_async_db
from app.models.users import User as UserModel
from app.models.products import Product as ProductModel
from app.auth import require_roles, get_current_user

# Создаём маршрутизатор с префиксом и тегом
router = APIRouter(
    prefix="/reviews",
    tags=["reviews"],
)


@router.get("/", response_model=list[ReviewSchema], status_code=status.HTTP_200_OK)
async def get_all_reviews(db: AsyncSession = Depends(get_async_db)):
    """
    Возвращает список всех активных отзывов
    """
    result = await db.scalars(select(ReviewModel).where(ReviewModel.is_active == True))
    reviews = result.all()
    return reviews

@router.post("/", response_model=ReviewSchema, status_code=status.HTTP_201_CREATED)
async def create_review(
    review_create: ReviewCreate,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(require_roles("buyer")),
):
    """
    Добавление нового отзыва о товаре
    """
    stmt_product = select(ProductModel).where(
        ProductModel.id == review_create.product_id,
        ProductModel.is_active == True,
    )
    product = await db.scalar(stmt_product)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found or inactive")

    db_review = ReviewModel(**review_create.model_dump(), user_id=current_user.id)
    db.add(db_review)
    await update_product_rating(product.id, db)
    await db.commit()
    return db_review

@router.delete("/{review_id}", status_code=status.HTTP_200_OK)
async def delete_review(
    review_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(get_current_user),
) -> str:
    """
    Выполняет мягкое удаление отзыва, если пользователь автор отзыва или админ
    """
    stmt = select(ReviewModel).where(
        ReviewModel.id == review_id,
        ReviewModel.is_active == True,
    )
    review = await db.scalar(stmt)
    if not review:
        raise HTTPException(status_code=404, detail="Review not found")

    if not (current_user.role == "admin" or current_user.id == review.user_id):
        raise HTTPException(status_code=403, detail="Only review author or admin can perform this action")

    review.is_active = False
    await db.flush()
    await update_product_rating(review.product_id, db)
    await db.commit()
    return '{"message": "Review deleted"}'
