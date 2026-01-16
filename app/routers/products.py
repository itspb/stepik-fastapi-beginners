from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, func

from app.db_depends import get_async_db
from app.schemas import ProductCreate, Product as ProductSchema, Review as ReviewSchema
from app.models.products import Product as ProductModel
from app.models.categories import Category as CategoryModel
from app.models.reviews import Review as ReviewModel
from app.models.users import User as UserModel
from app.auth import require_roles

# Создаём маршрутизатор для товаров
router = APIRouter(
    prefix="/products",
    tags=["products"],
)

@router.get("/", response_model=list[ProductSchema], status_code=200)
async def get_all_products(db: AsyncSession = Depends(get_async_db)):
    """
    Возвращает список всех активных продуктов.
    """
    stmt = (
        select(ProductModel)
        .join(CategoryModel)
        .where(ProductModel.is_active == True, CategoryModel.is_active == True, ProductModel.stock > 0)
    )
    db_result = await db.scalars(stmt)
    products = db_result.all()
    return products

@router.post("/", response_model=ProductSchema, status_code=201)
async def create_product(
    product: ProductCreate,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(require_roles("seller")),
):
    """
    Создаёт новый товар.
    """
    stmt = select(CategoryModel).where(
        CategoryModel.id == product.category_id,
        CategoryModel.is_active == True,
    )
    db_result = await db.scalars(stmt)
    category = db_result.first()
    if category is None:
        raise HTTPException(status_code=400, detail="Category not found or inactive")

    db_category = ProductModel(**product.model_dump(), seller_id=current_user.id)
    db.add(db_category)
    await db.commit()
    return db_category


@router.get("/category/{category_id}", response_model=list[ProductSchema], status_code=200)
async def get_products_by_category(category_id: int, db: AsyncSession = Depends(get_async_db)):
    stmt = select(CategoryModel).where(
        CategoryModel.id == category_id,
        CategoryModel.is_active == True,
    )
    result = await db.scalars(stmt)
    category = result.first()
    if not category:
        raise HTTPException(status_code=404, detail="Category not found or inactive")

    stmt = select(ProductModel).where(
        ProductModel.is_active == True,
        ProductModel.category_id == category_id,
    )
    results = await db.scalars(stmt)
    products = results.all()
    return products


@router.get("/{product_id}", response_model=ProductSchema, status_code=200)
async def get_product(product_id: int, db: AsyncSession = Depends(get_async_db)):
    """
    Возвращает детальную информацию о товаре по его ID.
    """
    stmt = select(ProductModel).where(
        ProductModel.id == product_id,
        ProductModel.is_active == True,
    )
    result = await db.scalars(stmt)
    product = result.first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    category_id = product.category_id
    stmt = select(CategoryModel).where(
        CategoryModel.id == category_id,
        CategoryModel.is_active == True,
    )
    result_ = await db.scalars(stmt)
    category = result_.first()
    if not category:
        raise HTTPException(status_code=400, detail="Category not found or inactive")

    return product


@router.put("/{product_id}", response_model=ProductSchema, status_code=200)
async def update_product(product_id: int, product_create: ProductCreate, db: AsyncSession = Depends(get_async_db)):
    stmt = select(ProductModel).where(ProductModel.id == product_id)
    result = await db.scalars(stmt)
    product = result.first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    category_id = product.category_id
    stmt = select(CategoryModel).where(
        CategoryModel.id == category_id,
        CategoryModel.is_active == True,
    )
    result_ = await db.scalars(stmt)
    category_id = result_.first()
    if category_id is None:
        raise HTTPException(status_code=400, detail="Category not found or inactive")

    update_data = product_create.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(product, field, value)
    await db.commit()
    await db.refresh(product)
    return product

@router.delete("/{product_id}", status_code=200)
async def delete_product(product_id: int, db: AsyncSession = Depends(get_async_db)):
    """
    Удаляет товар по его ID.
    """
    stmt = select(ProductModel).where(
        ProductModel.id == product_id,
        ProductModel.is_active == True,
    )
    result = await db.scalars(stmt)
    product = result.first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    product.is_active = False
    await db.commit()
    return {"status": "success", "message": "Product marked as inactive"}

@router.post("/", response_model=ProductSchema, status_code=status.HTTP_201_CREATED)
async def create_product(
    product: ProductCreate,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(require_roles("seller")),
):
    """
    Создаёт новый товар, привязанный к текущему продавцу (только для 'seller').
    """
    category_result = await db.scalars(
        select(CategoryModel).where(CategoryModel.id == product.category_id, CategoryModel.is_active == True)
    )
    if not category_result.first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found or inactive")
    db_product = ProductModel(**product.model_dump(), seller_id=current_user.id)
    db.add(db_product)
    await db.commit()
    await db.refresh(db_product)  # Для получения id и is_active из базы
    return db_product

@router.put("/{product_id}", response_model=ProductSchema)
async def update_product(
    product_id: int,
    product: ProductCreate,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(require_roles("seller")),
):
    """
    Обновляет товар, если он принадлежит текущему продавцу (только для 'seller').
    """
    result = await db.scalars(select(ProductModel).where(ProductModel.id == product_id, ProductModel.is_active == True))
    db_product = result.first()
    if not db_product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if db_product.seller_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only update your own products")
    category_result = await db.scalars(
        select(CategoryModel).where(CategoryModel.id == product.category_id, CategoryModel.is_active == True)
    )
    if not category_result.first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found or inactive")
    await db.execute(
        update(ProductModel).where(ProductModel.id == product_id).values(**product.model_dump())
    )
    await db.commit()
    await db.refresh(db_product)  # Для консистентности данных
    return db_product

@router.delete("/{product_id}", response_model=ProductSchema)
async def delete_product(
    product_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(require_roles("seller")),
):
    """
    Выполняет мягкое удаление товара, если он принадлежит текущему продавцу (только для 'seller').
    """
    result = await db.scalars(
        select(ProductModel).where(ProductModel.id == product_id, ProductModel.is_active == True)
    )
    product = result.first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found or inactive")
    if product.seller_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only delete your own products")
    await db.execute(
        update(ProductModel).where(ProductModel.id == product_id).values(is_active=False)
    )
    await db.commit()
    await db.refresh(product)  # Для возврата is_active = False
    return product

@router.get("/{product_id}/reviews", response_model=list[ReviewSchema], status_code=status.HTTP_200_OK)
async def get_product_reviews(product_id, db: AsyncSession = Depends(get_async_db)):
    """
    Возвращает отзывы о конкретном товаре
    """
    stmt = select(ReviewModel).where(ReviewModel.product_id == product_id, ReviewModel.is_active == True)
    result = await db.scalars(stmt)
    reviews = result.all()
    if not reviews:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reviews not found")

    return reviews

async def update_product_rating(product_id: int, db: AsyncSession):
    """
    Обновляет рейтинг товара
    """
    stmt_product_avg_rating = select(func.avg(ReviewModel.grade)).where(
        ReviewModel.product_id == product_id,
        ReviewModel.is_active == True,
    )
    product_avg_rating = await db.scalar(stmt_product_avg_rating)
    product = await db.get(ProductModel, product_id)
    product.rating = float(product_avg_rating) if product_avg_rating is not None else 0.0
