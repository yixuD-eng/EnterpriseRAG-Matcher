import { createContext, useContext, useState, useCallback, ReactNode, useEffect } from 'react'
import { ParseResult } from '../api/upload'
import { matchingApi, MatchingRequest, MatchingStatus, MatchingResult } from '../api/matching'

interface MatchingContextType {
  // 解析相关
  parseStatus: 'idle' | 'parsing' | 'parsed' | 'error'
  setParseStatus: (status: 'idle' | 'parsing' | 'parsed' | 'error') => void
  parsedResult: ParseResult | null
  setParsedResult: (result: ParseResult | null) => void
  parseError: string
  setParseError: (error: string) => void

  // 匹配相关
  matchingStatus: 'idle' | 'matching' | 'matched' | 'error'
  setMatchingStatus: (status: 'idle' | 'matching' | 'matched' | 'error') => void
  matchingTaskId: string | null
  matchingTaskStatus: MatchingStatus | null
  matchingResults: MatchingResult[]
  matchingError: string
  setMatchingError: (error: string) => void

  // 匹配方法
  startMatching: (request: MatchingRequest) => Promise<string | null>
  pollStatus: (id: string) => Promise<MatchingStatus | null>
  clearMatchingState: () => void
}

const MatchingContext = createContext<MatchingContextType | null>(null)

export function MatchingProvider({ children }: { children: ReactNode }) {
  // 解析相关状态
  const [parseStatus, setParseStatus] = useState<'idle' | 'parsing' | 'parsed' | 'error'>('idle')
  const [parsedResult, setParsedResult] = useState<ParseResult | null>(null)
  const [parseError, setParseError] = useState<string>('')

  // 匹配相关状态
  const [matchingStatus, setMatchingStatus] = useState<'idle' | 'matching' | 'matched' | 'error'>('idle')
  const [matchingTaskId, setMatchingTaskId] = useState<string | null>(null)
  const [matchingTaskStatus, setMatchingTaskStatus] = useState<MatchingStatus | null>(null)
  const [matchingResults, setMatchingResults] = useState<MatchingResult[]>([])
  const [matchingError, setMatchingError] = useState<string>('')

  // 轮询匹配状态
  useEffect(() => {
    if (!matchingTaskId || matchingStatus !== 'matching') return

    const interval = setInterval(async () => {
      const status = await pollStatus(matchingTaskId)
      if (status) {
        if (status.status === 'completed') {
          setMatchingStatus('matched')
          clearInterval(interval)
        } else if (status.status === 'failed') {
          setMatchingError('匹配任务失败')
          setMatchingStatus('error')
          clearInterval(interval)
        }
      }
    }, 2000)

    return () => clearInterval(interval)
  }, [matchingTaskId, matchingStatus])

  const startMatching = useCallback(async (request: MatchingRequest): Promise<string | null> => {
    try {
      setMatchingError('')
      const response = await matchingApi.createTask(request)
      setMatchingTaskId(response.data.task_id)
      setMatchingStatus('matching')
      setMatchingTaskStatus({ ...response.data, status: 'pending', progress: 0, completed: 0 })
      return response.data.task_id
    } catch (e: any) {
      setMatchingError(e.message || '启动匹配失败')
      setMatchingStatus('error')
      return null
    }
  }, [])

  const pollStatus = useCallback(async (id: string): Promise<MatchingStatus | null> => {
    try {
      const response = await matchingApi.getStatus(id)
      setMatchingTaskStatus(response.data)

      if (response.data.status === 'completed') {
        const resultsResponse = await matchingApi.getResults(id)
        setMatchingResults(resultsResponse.data)
      }

      return response.data
    } catch (e: any) {
      setMatchingError(e.message || '获取匹配状态失败')
      return null
    }
  }, [])

  const clearMatchingState = useCallback(() => {
    setParseStatus('idle')
    setParsedResult(null)
    setParseError('')
    setMatchingStatus('idle')
    setMatchingTaskId(null)
    setMatchingTaskStatus(null)
    setMatchingResults([])
    setMatchingError('')
  }, [])

  return (
    <MatchingContext.Provider value={{
      parseStatus,
      setParseStatus,
      parsedResult,
      setParsedResult,
      parseError,
      setParseError,
      matchingStatus,
      setMatchingStatus,
      matchingTaskId,
      matchingTaskStatus,
      matchingResults,
      matchingError,
      setMatchingError,
      startMatching,
      pollStatus,
      clearMatchingState,
    }}>
      {children}
    </MatchingContext.Provider>
  )
}

export function useMatchingContext() {
  const context = useContext(MatchingContext)
  if (!context) {
    throw new Error('useMatchingContext must be used within MatchingProvider')
  }
  return context
}