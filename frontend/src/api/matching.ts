import client from './client'

export interface CustomerRequirement {
  name: string
  tech_params: string
  quantity?: number
  unit?: string
  notes?: string
}

export interface MatchingRequest {
  customer_requirements: CustomerRequirement[]
  keyword_weight: number
  semantic_weight: number
  llm_weight: number
  threshold: number
  llm_model: '1.5B' | '3B' | '7B'
}

export interface MatchingResponse {
  task_id: string
  status: string
  total: number
  created_at: string
}

export interface MatchingStatus {
  task_id: string
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'
  progress: number
  completed: number
  total: number
  error?: string
  started_at?: string
  completed_at?: string
}

export interface MatchingResult {
  customer_product_name: string
  customer_tech_params: string
  matched_product_name: string
  matched_model?: string
  matched_brand?: string
  matched_tech_params: string
  match_score: number
  match_grade: 'high' | 'medium' | 'low'
  match_basis: string
  matched_product_id?: string
}

export const matchingApi = {
  createTask: (data: MatchingRequest) =>
    client.post<MatchingResponse>('/matching/', data),

  getStatus: (taskId: string) =>
    client.get<MatchingStatus>(`/matching/${taskId}`),

  getResults: (taskId: string, minScore?: number) =>
    client.get<MatchingResult[]>(`/matching/${taskId}/results`, {
      params: { min_score: minScore },
    }),

  cancelTask: (taskId: string) =>
    client.post(`/matching/${taskId}/cancel`),
}
