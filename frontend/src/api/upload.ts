import client from './client'

export interface ParseResult {
  filename: string
  parse_method: string
  total: number
  items: Array<{
    name: string
    tech_params: string
    quantity?: number
    unit?: string
  }>
}

export interface TaskStatus {
  task_id: string
  status: 'pending' | 'running' | 'completed' | 'failed' | 'cancelled'
  progress: number
  total_chunks: number
  completed_chunks: number
  created_at: string
  started_at?: string
  completed_at?: string
}

export interface TaskCreated {
  task_id: string
  status: string
  message: string
}

export const uploadApi = {
  // 创建解析任务（立即返回 task_id）
  uploadExcel: (file: File, parseMethod: string = 'smart', aiModel?: string) => {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('parse_method', parseMethod)
    if (aiModel) formData.append('ai_model', aiModel)

    return client.post<TaskCreated>('/upload/excel', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  // 获取任务状态
  getTaskStatus: (taskId: string) => {
    return client.get<TaskStatus>(`/upload/${taskId}/status`)
  },

  // 获取任务结果
  getTaskResult: (taskId: string) => {
    return client.get<ParseResult>(`/upload/${taskId}/result`)
  },

  parseText: (text: string, productName?: string) =>
    client.post<ParseResult>('/upload/text', { text, product_name: productName }),
}
