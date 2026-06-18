import client from './client'

export interface Product {
  id: string
  name: string
  brand?: string
  model?: string
  category?: string
  tech_params: string
  unit?: string
  market_price?: number
  channel_price?: number
  created_at: string
  updated_at: string
}

export interface ProductList {
  items: Product[]
  total: number
  skip: number
  limit: number
}

export const productsApi = {
  list: (params?: { category?: string; brand?: string; skip?: number; limit?: number }) =>
    client.get<ProductList>('/products/', { params }),

  get: (productId: string) =>
    client.get<Product>(`/products/${productId}`),

  create: (data: Omit<Product, 'id' | 'created_at' | 'updated_at'>) =>
    client.post<Product>('/products/', data),

  update: (productId: string, data: Partial<Product>) =>
    client.put<Product>(`/products/${productId}`, data),

  delete: (productId: string) =>
    client.delete(`/products/${productId}`),
}
