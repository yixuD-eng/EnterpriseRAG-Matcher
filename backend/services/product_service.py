"""
产品服务
"""
from typing import List, Optional
import json
from pathlib import Path

from backend.models.product import Product, ProductCreate, ProductUpdate
from backend.core.embedding import get_embedder
from backend.core.vector_store import get_vector_store
from backend.utils.logger import setup_logger

logger = setup_logger("service.product")

# 产品数据文件
PRODUCTS_FILE = Path("data/products.json")


class ProductService:
    """产品管理服务"""

    def __init__(self):
        self._products: dict[str, Product] = {}
        self._load_products()

    def _load_products(self):
        """从文件加载产品数据"""
        if PRODUCTS_FILE.exists():
            try:
                with open(PRODUCTS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for p in data:
                        self._products[p["id"]] = Product(**p)
                logger.info(f"加载 {len(self._products)} 个产品")
            except Exception as e:
                logger.error(f"加载产品失败: {e}")

    def _save_products(self):
        """保存产品数据到文件"""
        try:
            PRODUCTS_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(PRODUCTS_FILE, "w", encoding="utf-8") as f:
                data = []
                for p in self._products.values():
                    d = p.model_dump()
                    # 序列化 datetime
                    for key, value in d.items():
                        if hasattr(value, 'isoformat'):
                            d[key] = value.isoformat()
                    data.append(d)
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存产品失败: {e}")

    def _sync_to_vector_store(self, product: Product):
        """同步产品到向量数据库"""
        try:
            embedder = get_embedder()
            vector_store = get_vector_store()

            text = f"{product.name}。{product.brand or ''} {product.model or ''}。{product.tech_params}"
            embedding = embedder.encode_single(text)

            vector_store.add_product(
                product_id=product.id,
                text=text,
                embedding=embedding,
                metadata={
                    "name": str(product.name) if product.name else "",
                    "brand": str(product.brand) if product.brand else "",
                    "model": str(product.model) if product.model else "",
                },
            )
            logger.debug(f"同步到向量库: {product.id}")
        except Exception as e:
            logger.error(f"同步向量库失败: {e}")

    def list_products(
        self,
        category: Optional[str] = None,
        brand: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Product]:
        """获取产品列表"""
        products = list(self._products.values())

        if category:
            products = [p for p in products if p.category == category]
        if brand:
            products = [p for p in products if p.brand == brand]

        return products[skip : skip + limit]

    def count_products(self, category: Optional[str] = None, brand: Optional[str] = None) -> int:
        """统计产品数量"""
        return len(self.list_products(category=category, brand=brand, skip=0, limit=999999))

    def get_product(self, product_id: str) -> Optional[Product]:
        """获取单个产品"""
        return self._products.get(product_id)

    def create_product(self, product_data: ProductCreate) -> Product:
        """创建产品"""
        product = Product(**product_data.model_dump())
        self._products[product.id] = product
        self._save_products()
        self._sync_to_vector_store(product)
        logger.info(f"创建产品: {product.id} - {product.name}")
        return product

    def update_product(self, product_id: str, product_data: ProductUpdate) -> Optional[Product]:
        """更新产品"""
        if product_id not in self._products:
            return None

        product = self._products[product_id]
        update_data = product_data.model_dump(exclude_unset=True)

        for key, value in update_data.items():
            if value is not None:
                setattr(product, key, value)

        self._products[product_id] = product
        self._save_products()

        # 重新同步到向量库
        self._sync_to_vector_store(product)

        logger.info(f"更新产品: {product_id}")
        return product

    def delete_product(self, product_id: str) -> bool:
        """删除产品"""
        if product_id not in self._products:
            return False

        del self._products[product_id]
        self._save_products()

        # 从向量库删除
        try:
            vector_store = get_vector_store()
            vector_store.delete_product(product_id)
        except Exception as e:
            logger.error(f"删除向量失败: {e}")

        logger.info(f"删除产品: {product_id}")
        return True

    def bulk_import(self, products: List[Product]) -> int:
        """批量导入产品"""
        count = 0
        for product in products:
            if product.id not in self._products:
                self._products[product.id] = product
                self._sync_to_vector_store(product)
                count += 1

        if count > 0:
            self._save_products()
            logger.info(f"批量导入 {count} 个产品")

        return count

    def resync_all_to_vector_store(self) -> dict:
        """重新同步所有产品到向量库"""
        from backend.core.vector_store import get_vector_store
        store = get_vector_store()

        synced = 0
        failed = 0
        errors = []

        for product in self._products.values():
            try:
                self._sync_to_vector_store(product)
                synced += 1
            except Exception as e:
                failed += 1
                errors.append(f"{product.id}: {str(e)}")

        return {
            "total": len(self._products),
            "synced": synced,
            "failed": failed,
            "errors": errors,
        }
