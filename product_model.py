from typing import Optional
from pydantic import BaseModel

class ProductModel(BaseModel):
    product: str
    cost: float
    stock: Optional[int] = None
