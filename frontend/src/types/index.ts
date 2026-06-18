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

export interface CustomerRequirement {
  name: string
  tech_params: string
}

export interface MatchingResult {
  customer_name: string
  customer_tech_params: string
  product_name: string
  product_model?: string
  product_brand?: string
  product_tech_params: string
  score: number
  match_reason: string
}

export interface MatchingTask {
  id: string
  status: 'pending' | 'processing' | 'completed' | 'failed'
  progress?: number
  results?: MatchingResult[]
  error?: string
}

export interface MatchingConfig {
  keyword_weight: number
  semantic_weight: number
  llm_weight: number
  threshold_low: number
  threshold_high: number
  llm_model?: string
}

export interface UploadResponse {
  success: boolean
  data?: CustomerRequirement[]
  error?: string
}
