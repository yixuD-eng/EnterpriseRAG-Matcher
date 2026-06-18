import { useState, useCallback } from 'react'
import { matchingApi, MatchingRequest, MatchingStatus, MatchingResult } from '../api/matching'

export function useMatching() {
  const [taskId, setTaskId] = useState<string | null>(null)
  const [status, setStatus] = useState<MatchingStatus | null>(null)
  const [results, setResults] = useState<MatchingResult[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const startMatching = async (request: MatchingRequest) => {
    setLoading(true)
    setError(null)
    try {
      const response = await matchingApi.createTask(request)
      setTaskId(response.data.task_id)
      setStatus({ ...response.data, status: 'pending', progress: 0, completed: 0 })
      return response.data.task_id
    } catch (e: any) {
      setError(e.message)
      throw e
    } finally {
      setLoading(false)
    }
  }

  const pollStatus = useCallback(async (id: string) => {
    try {
      const response = await matchingApi.getStatus(id)
      setStatus(response.data)

      if (response.data.status === 'completed') {
        const resultsResponse = await matchingApi.getResults(id)
        setResults(resultsResponse.data)
      }

      return response.data
    } catch (e: any) {
      setError(e.message)
      return null
    }
  }, [])

  return {
    taskId,
    status,
    results,
    loading,
    error,
    startMatching,
    pollStatus,
  }
}
