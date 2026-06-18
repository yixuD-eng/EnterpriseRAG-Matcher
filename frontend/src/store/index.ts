import { create } from 'zustand'

interface MatchingState {
  taskId: string | null
  status: 'idle' | 'pending' | 'running' | 'completed' | 'failed'
  progress: number
  results: any[]
  error: string | null
}

interface ProductState {
  products: any[]
  loading: boolean
}

export const useMatchingStore = create<MatchingState>(() => ({
  taskId: null,
  status: 'idle',
  progress: 0,
  results: [],
  error: null,
}))

export const useProductStore = create<ProductState>(() => ({
  products: [],
  loading: false,
}))
