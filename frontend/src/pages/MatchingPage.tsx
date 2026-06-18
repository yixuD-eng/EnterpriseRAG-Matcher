import { useState, useEffect, useCallback, useRef } from 'react'
import { uploadApi, ParseResult } from '../api/upload'
import { useMatchingContext } from '../contexts/MatchingContext'
import { ParseProgressBar, MatchingProgressBar, ProgressStatus } from '../components/ProgressBar'

// 全局样式用于自定义 range 进度条颜色
const rangeStyle = `
  input[type="range"] {
    -webkit-appearance: none;
    appearance: none;
    height: 6px;
    background: var(--border-warm);
    border-radius: 3px;
    outline: none;
  }
  input[type="range"]::-webkit-slider-thumb {
    -webkit-appearance: none;
    appearance: none;
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: var(--terracotta);
    cursor: pointer;
    border: none;
  }
  input[type="range"]::-moz-range-thumb {
    width: 18px;
    height: 18px;
    border-radius: 50%;
    background: var(--terracotta);
    cursor: pointer;
    border: none;
  }
`

export default function MatchingPage() {
  const [inputMode, setInputMode] = useState<'excel' | 'text'>('excel')
  // LLM模型选择（传递给后端）
  const [selectedLLMModel, setSelectedLLMModel] = useState<'1.5B' | '3B' | '7B'>('1.5B')
  const {
    parseStatus, setParseStatus,
    parsedResult, setParsedResult,
    parseError, setParseError,
    matchingStatus, setMatchingStatus,
    matchingTaskId, matchingTaskStatus,
    matchingError, setMatchingError,
    startMatching, pollStatus,
  } = useMatchingContext()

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
  }, [matchingTaskId, matchingStatus, pollStatus, setMatchingStatus, setMatchingError])

  // 匹配使用的模型 - 用 ref 避免闭包陷阱
  const llmModelRef = useRef(selectedLLMModel)
  useEffect(() => {
    llmModelRef.current = selectedLLMModel
  }, [selectedLLMModel])

  // 开始匹配处理
  const handleStartMatching = useCallback(async () => {
    const items = parsedResult?.items
    if (!parsedResult || !items || items.length === 0) {
      setMatchingError('没有可匹配的产品数据')
      return
    }

    setMatchingStatus('matching')
    setMatchingError('')

    try {
      await startMatching({
        customer_requirements: items.map(item => ({
          name: item.name,
          tech_params: item.tech_params,
          quantity: item.quantity,
          unit: item.unit,
        })),
        keyword_weight: 0.33,
        semantic_weight: 0.33,
        llm_weight: 0.34,
        threshold: 40,
        llm_model: llmModelRef.current,
      })
    } catch (e: any) {
      setMatchingError(e.message || '启动匹配失败')
      setMatchingStatus('error')
    }
  }, [parsedResult, startMatching])

  return (
    <>
      <style>{rangeStyle}</style>
      <div style={{ maxWidth: '1000px', margin: '0 auto' }}>
        <h2 style={{
          fontFamily: 'var(--font-serif)',
          fontSize: '32px',
          marginBottom: 'var(--space-6)',
        }}>
          匹配任务
        </h2>

        {/* 输入方式选择 */}
        <div style={{
          backgroundColor: 'var(--ivory)',
          padding: 'var(--space-6)',
          borderRadius: 'var(--radius-lg)',
          border: '1px solid var(--border-cream)',
          marginBottom: 'var(--space-4)',
        }}>
          <h3 style={{
            fontFamily: 'var(--font-serif)',
            fontSize: '20px',
            marginBottom: 'var(--space-4)',
          }}>
            选择输入方式
          </h3>

          <div style={{ display: 'flex', gap: 'var(--space-4)' }}>
            <button
              onClick={() => setInputMode('excel')}
              style={{
                padding: 'var(--space-3) var(--space-6)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: inputMode === 'excel' ? 'var(--terracotta)' : 'var(--border-warm)',
                color: inputMode === 'excel' ? 'var(--white)' : 'var(--charcoal-warm)',
                fontWeight: 500,
                transition: 'all 0.2s ease',
              }}
            >
              Excel 上传
            </button>
            <button
              onClick={() => setInputMode('text')}
              style={{
                padding: 'var(--space-3) var(--space-6)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: inputMode === 'text' ? 'var(--terracotta)' : 'var(--border-warm)',
                color: inputMode === 'text' ? 'var(--white)' : 'var(--charcoal-warm)',
                fontWeight: 500,
                transition: 'all 0.2s ease',
              }}
            >
              文本输入
            </button>
          </div>

          <div style={{ marginTop: 'var(--space-4)' }}>
            {inputMode === 'excel' ? (
              <ExcelUpload
                parseStatus={parseStatus}
                onParseStart={() => setParseStatus('parsing')}
                onParseSuccess={(result) => {
                  setParsedResult(result)
                  setParseStatus('parsed')
                }}
                onParseError={(error) => {
                  setParseError(error)
                  setParseStatus('error')
                }}
                selectedLLMModel={selectedLLMModel}
                onLLMModelChange={setSelectedLLMModel}
              />
            ) : (
              <TextInput />
            )}
          </div>
        </div>

        {/* 解析结果 */}
        {parseStatus === 'parsed' && parsedResult && (
          <ParseResultCard result={parsedResult} />
        )}

        {/* 解析失败 */}
        {parseStatus === 'error' && parseError && (
          <div style={{
            backgroundColor: 'var(--ivory)',
            padding: 'var(--space-6)',
            borderRadius: 'var(--radius-lg)',
            border: '1px solid var(--border-cream)',
            marginBottom: 'var(--space-4)',
            textAlign: 'center',
          }}>
            <div style={{
              fontSize: '48px',
              marginBottom: 'var(--space-3)',
            }}>
              ✗
            </div>
            <h3 style={{
              fontFamily: 'var(--font-serif)',
              fontSize: '24px',
              marginBottom: 'var(--space-2)',
              color: 'var(--terracotta)',
            }}>
              解析失败
            </h3>
            <div style={{ fontSize: '14px', color: 'var(--charcoal-warm)' }}>
              {parseError}
            </div>
          </div>
        )}

        {/* 解析配置 - 独立卡片 */}
        {inputMode === 'excel' && parseStatus !== 'idle' && parseStatus !== 'parsing' && <ParseConfig />}

        {/* 匹配配置 - 仅解析完成后可操作 */}
        <MatchingConfig
          disabled={parseStatus !== 'parsed'}
          onStartMatching={handleStartMatching}
          matchingStatus={matchingStatus}
          matchingProgress={matchingTaskStatus?.progress}
        />

        {/* 匹配结果 - 仅匹配完成后显示 */}
        {matchingStatus === 'matched' && matchingTaskId && (
          <div style={{
            marginTop: 'var(--space-4)',
            padding: 'var(--space-6)',
            backgroundColor: 'var(--ivory)',
            borderRadius: 'var(--radius-lg)',
            border: '1px solid var(--border-cream)',
          }}>
            <h3 style={{
              fontFamily: 'var(--font-serif)',
              fontSize: '20px',
              marginBottom: 'var(--space-4)',
              color: 'var(--terracotta)',
            }}>
              匹配完成
            </h3>
            <p style={{ color: 'var(--olive-gray)', marginBottom: 'var(--space-4)' }}>
              已生成匹配结果Excel文件，点击下方链接下载
            </p>
            <a
              href={`/api/matching/${matchingTaskId}/report`}
              download
              style={{
                display: 'inline-block',
                padding: 'var(--space-3) var(--space-6)',
                backgroundColor: 'var(--terracotta)',
                color: 'var(--white)',
                borderRadius: 'var(--radius-md)',
                textDecoration: 'none',
                fontWeight: 500,
              }}
            >
              下载匹配结果Excel
            </a>
          </div>
        )}

        {/* 匹配中显示加载状态 */}
        {matchingStatus === 'matching' && (
          <div style={{
            marginTop: 'var(--space-4)',
            padding: 'var(--space-6)',
            backgroundColor: 'var(--ivory)',
            borderRadius: 'var(--radius-lg)',
            border: '1px solid var(--border-cream)',
            textAlign: 'center',
          }}>
            <p style={{ color: 'var(--olive-gray)' }}>匹配进行中，请稍候...</p>
          </div>
        )}

        {/* 匹配错误显示 */}
        {matchingStatus === 'error' && (
          <div style={{
            marginTop: 'var(--space-4)',
            padding: 'var(--space-4)',
            backgroundColor: '#fff0f0',
            borderRadius: 'var(--radius-md)',
            color: '#cc0000',
          }}>
            {matchingError || '匹配失败'}
          </div>
        )}
      </div>
    </>
  )
}

interface ExcelUploadProps {
  parseStatus: 'idle' | 'parsing' | 'parsed' | 'error'
  onParseStart: () => void
  onParseSuccess: (result: ParseResult) => void
  onParseError: (error: string) => void
  selectedLLMModel: '1.5B' | '3B' | '7B'
  onLLMModelChange: (model: '1.5B' | '3B' | '7B') => void
}

function ExcelUpload({ parseStatus, onParseStart, onParseSuccess, onParseError, selectedLLMModel, onLLMModelChange }: ExcelUploadProps) {
  const [fileName, setFileName] = useState<string | null>(null)
  const [file, setFile] = useState<File | null>(null)
  // 第一级解析方式
  const [parseMethod, setParseMethod] = useState<'smart' | 'ai' | 'text'>('smart')
  // AI视觉解析的模型选择
  const [visionModel, setVisionModel] = useState<'3B' | '7B'>('3B')

  // 解析进度状态
  const [parseProgress, setParseProgress] = useState<ProgressStatus>({
    status: 'idle',
    progress: 0,
    current_step: '',
    message: '',
  })

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFile = e.target.files?.[0]
    if (selectedFile) {
      setFile(selectedFile)
      setFileName(selectedFile.name)
    }
  }

  const handleParse = async () => {
    if (!file) {
      onParseError('请先选择文件')
      return
    }

    onParseStart()
    setParseProgress({ status: 'running', progress: 0, current_step: '初始化...', message: '' })

    try {
      let uploadParseMethod: string = parseMethod
      let aiModelParam: string | undefined

      if (parseMethod === 'ai') {
        aiModelParam = `qwen2.5vl:${visionModel.toLowerCase()}`
      } else if (parseMethod === 'text') {
        uploadParseMethod = 'text_chunked'
        aiModelParam = `qwen2.5:${selectedLLMModel.toLowerCase()}`
      }

      // 步骤1: 创建任务
      setParseProgress({ status: 'running', progress: 5, current_step: '上传文件中...', message: '' })
      const createResponse = await uploadApi.uploadExcel(file, uploadParseMethod, aiModelParam)
      const taskId = createResponse.data.task_id

      // 步骤2: 轮询任务状态
      const maxPollTime = 30 * 60 * 1000 // 30分钟
      const pollInterval = 2000 // 2秒轮询一次
      const startTime = Date.now()

      setParseProgress({ status: 'running', progress: 10, current_step: '解析中...', message: '' })

      while (Date.now() - startTime < maxPollTime) {
        await new Promise(resolve => setTimeout(resolve, pollInterval))

        const statusResponse = await uploadApi.getTaskStatus(taskId)
        const status = statusResponse.data

        // 根据任务状态更新进度
        if (status.status === 'completed') {
          setParseProgress({ status: 'completed', progress: 100, current_step: '解析完成', message: '' })
          const resultResponse = await uploadApi.getTaskResult(taskId)
          onParseSuccess(resultResponse.data)
          return
        } else if (status.status === 'failed') {
          setParseProgress({ status: 'failed', progress: 0, current_step: '', message: '解析失败' })
          onParseError('解析失败')
          return
        } else if (status.status === 'running') {
          // 计算进度: pending=10%, running 根据完成 chunks 估算
          const progress = status.total_chunks > 0
            ? Math.min(10 + (status.completed_chunks / status.total_chunks) * 80, 90)
            : 15
          setParseProgress(prev => ({
            ...prev,
            progress,
            current_step: '解析中...',
          }))
        }
        // pending 或 running，继续等待
      }

      // 超时
      setParseProgress({ status: 'failed', progress: 0, current_step: '', message: '解析超时' })
      onParseError('解析超时')
    } catch (err: any) {
      setParseProgress({ status: 'failed', progress: 0, current_step: '', message: err?.message || '解析失败' })
      onParseError(err?.message || '解析失败')
    }
  }

  // 切换到非LLM选项时，重置子选项
  const handleParseMethodChange = (method: 'smart' | 'ai' | 'text') => {
    setParseMethod(method)
  }

  return (
    <div>
      {/* 文件选择 */}
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--space-4)',
        marginBottom: 'var(--space-4)',
      }}>
        <span style={{
          fontSize: '14px',
          color: 'var(--charcoal-warm)',
          fontWeight: 500,
        }}>
          选择文件
        </span>
        <label style={{
          padding: 'var(--space-2) var(--space-4)',
          borderRadius: 'var(--radius-md)',
          backgroundColor: 'var(--terracotta)',
          border: '1px solid var(--terracotta)',
          color: 'var(--white)',
          fontSize: '14px',
          fontWeight: 500,
          cursor: 'pointer',
          transition: 'all 0.2s ease',
        }}>
          {fileName || '点击选择文件'}
          <input
            type="file"
            accept=".xlsx,.xls"
            style={{ display: 'none' }}
            onChange={handleFileChange}
          />
        </label>
      </div>

      {/* 解析方式 - 第一级 */}
      <div style={{
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--space-4)',
        marginBottom: 'var(--space-3)',
      }}>
        <span style={{
          fontSize: '14px',
          color: 'var(--charcoal-warm)',
          fontWeight: 500,
        }}>
          解析方式
        </span>
        <div style={{ display: 'flex', gap: 'var(--space-3)' }}>
          <button
            onClick={() => handleParseMethodChange('smart')}
            disabled={parseStatus === 'parsing'}
            style={{
              padding: 'var(--space-2) var(--space-6)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: parseMethod === 'smart' ? 'var(--terracotta)' : 'var(--ivory)',
              color: parseMethod === 'smart' ? 'var(--white)' : 'var(--charcoal-warm)',
              fontWeight: 500,
              transition: 'all 0.2s ease',
              border: '1px solid var(--border-warm)',
              cursor: parseStatus === 'parsing' ? 'not-allowed' : 'pointer',
              opacity: parseStatus === 'parsing' ? 0.6 : 1,
            }}
          >
            智能解析
          </button>
          <button
            onClick={() => handleParseMethodChange('ai')}
            disabled={parseStatus === 'parsing'}
            style={{
              padding: 'var(--space-2) var(--space-6)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: parseMethod === 'ai' ? 'var(--terracotta)' : 'var(--ivory)',
              color: parseMethod === 'ai' ? 'var(--white)' : 'var(--charcoal-warm)',
              fontWeight: 500,
              transition: 'all 0.2s ease',
              border: '1px solid var(--border-warm)',
              cursor: parseStatus === 'parsing' ? 'not-allowed' : 'pointer',
              opacity: parseStatus === 'parsing' ? 0.6 : 1,
            }}
          >
            AI 视觉解析
          </button>
          <button
            onClick={() => handleParseMethodChange('text')}
            disabled={parseStatus === 'parsing'}
            style={{
              padding: 'var(--space-2) var(--space-6)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: parseMethod === 'text' ? 'var(--terracotta)' : 'var(--ivory)',
              color: parseMethod === 'text' ? 'var(--white)' : 'var(--charcoal-warm)',
              fontWeight: 500,
              transition: 'all 0.2s ease',
              border: '1px solid var(--border-warm)',
              cursor: parseStatus === 'parsing' ? 'not-allowed' : 'pointer',
              opacity: parseStatus === 'parsing' ? 0.6 : 1,
            }}
          >
            LLM 解析
          </button>
        </div>
      </div>

      {/* AI 模型选择 - AI视觉解析时显示 qwen2.5vl 模型 */}
      {parseMethod === 'ai' && (
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: 'var(--space-4)',
          marginBottom: 'var(--space-4)',
        }}>
          <span style={{
            fontSize: '14px',
            color: 'var(--charcoal-warm)',
            fontWeight: 500,
          }}>
            AI 模型
          </span>
          <div style={{ display: 'flex', gap: 'var(--space-3)' }}>
            <button
              onClick={() => setVisionModel('3B')}
              disabled={parseStatus === 'parsing'}
              style={{
                padding: 'var(--space-2) var(--space-5)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: visionModel === '3B' ? 'var(--terracotta)' : 'var(--ivory)',
                color: visionModel === '3B' ? 'var(--white)' : 'var(--charcoal-warm)',
                fontWeight: 500,
                fontSize: '14px',
                border: '1px solid var(--border-warm)',
                cursor: parseStatus === 'parsing' ? 'not-allowed' : 'pointer',
                opacity: parseStatus === 'parsing' ? 0.6 : 1,
              }}
            >
              Qwen2.5VL-3B
            </button>
            <button
              onClick={() => setVisionModel('7B')}
              disabled={parseStatus === 'parsing'}
              style={{
                padding: 'var(--space-2) var(--space-5)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: visionModel === '7B' ? 'var(--terracotta)' : 'var(--ivory)',
                color: visionModel === '7B' ? 'var(--white)' : 'var(--charcoal-warm)',
                fontWeight: 500,
                fontSize: '14px',
                border: '1px solid var(--border-warm)',
                cursor: parseStatus === 'parsing' ? 'not-allowed' : 'pointer',
                opacity: parseStatus === 'parsing' ? 0.6 : 1,
              }}
            >
              Qwen2.5VL-7B
            </button>
          </div>
        </div>
      )}

      {/* AI 模型选择 - LLM解析时显示 qwen2.5 模型 */}
      {parseMethod === 'text' && (
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: 'var(--space-4)',
          marginBottom: 'var(--space-4)',
        }}>
          <span style={{
            fontSize: '14px',
            color: 'var(--charcoal-warm)',
            fontWeight: 500,
          }}>
            AI 模型
          </span>
          <div style={{ display: 'flex', gap: 'var(--space-3)' }}>
            <button
              onClick={() => onLLMModelChange('1.5B')}
              disabled={parseStatus === 'parsing'}
              style={{
                padding: 'var(--space-2) var(--space-5)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: selectedLLMModel === '1.5B' ? 'var(--terracotta)' : 'var(--ivory)',
                color: selectedLLMModel === '1.5B' ? 'var(--white)' : 'var(--charcoal-warm)',
                fontWeight: 500,
                fontSize: '14px',
                border: '1px solid var(--border-warm)',
                cursor: parseStatus === 'parsing' ? 'not-allowed' : 'pointer',
                opacity: parseStatus === 'parsing' ? 0.6 : 1,
              }}
            >
              Qwen2.5-1.5B
            </button>
            <button
              onClick={() => onLLMModelChange('3B')}
              disabled={parseStatus === 'parsing'}
              style={{
                padding: 'var(--space-2) var(--space-5)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: selectedLLMModel === '3B' ? 'var(--terracotta)' : 'var(--ivory)',
                color: selectedLLMModel === '3B' ? 'var(--white)' : 'var(--charcoal-warm)',
                fontWeight: 500,
                fontSize: '14px',
                border: '1px solid var(--border-warm)',
                cursor: parseStatus === 'parsing' ? 'not-allowed' : 'pointer',
                opacity: parseStatus === 'parsing' ? 0.6 : 1,
              }}
            >
              Qwen2.5-3B
            </button>
            <button
              onClick={() => onLLMModelChange('7B')}
              disabled={parseStatus === 'parsing'}
              style={{
                padding: 'var(--space-2) var(--space-5)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: selectedLLMModel === '7B' ? 'var(--terracotta)' : 'var(--ivory)',
                color: selectedLLMModel === '7B' ? 'var(--white)' : 'var(--charcoal-warm)',
                fontWeight: 500,
                fontSize: '14px',
                border: '1px solid var(--border-warm)',
                cursor: parseStatus === 'parsing' ? 'not-allowed' : 'pointer',
                opacity: parseStatus === 'parsing' ? 0.6 : 1,
              }}
            >
              Qwen2.5-7B
            </button>
          </div>
        </div>
      )}

      {/* 开始解析按钮 */}
      <button
        onClick={handleParse}
        disabled={!file || parseStatus === 'parsing'}
        style={{
          marginTop: 'var(--space-3)',
          padding: 'var(--space-3) var(--space-6)',
          borderRadius: 'var(--radius-md)',
          backgroundColor: (!file || parseStatus === 'parsing') ? 'var(--border-warm)' : 'var(--terracotta)',
          color: 'var(--white)',
          fontSize: '15px',
          fontWeight: 500,
          border: 'none',
          cursor: (!file || parseStatus === 'parsing') ? 'not-allowed' : 'pointer',
          opacity: parseStatus === 'parsing' ? 0.7 : 1,
        }}
      >
        {parseStatus === 'parsing' ? '解析中...' : '开始解析'}
      </button>

      {/* 文件过大提示 */}
      {parseStatus === 'parsing' && file && file.size > 5 * 1024 * 1024 && (
        <div style={{
          marginTop: 'var(--space-3)',
          padding: 'var(--space-3) var(--space-4)',
          backgroundColor: 'var(--parchment)',
          borderRadius: 'var(--radius-md)',
          border: '1px solid var(--border-warm)',
          display: 'flex',
          alignItems: 'center',
          gap: 'var(--space-2)',
        }}>
          <span style={{ fontSize: '16px' }}>⏳</span>
          <span style={{ fontSize: '14px', color: 'var(--olive-gray)' }}>
            文件较大，请耐心等候...
          </span>
        </div>
      )}

      {/* 解析进度条 */}
      {(parseStatus === 'parsing' || parseProgress.status === 'running') && (
        <ParseProgressBar
          status={parseProgress}
          parseMethod={parseMethod}
          fileName={fileName || undefined}
        />
      )}

      {/* 解析失败进度显示 */}
      {parseStatus === 'error' && parseProgress.status === 'failed' && (
        <div style={{
          marginTop: 'var(--space-3)',
          padding: 'var(--space-3)',
          backgroundColor: 'var(--parchment)',
          borderRadius: 'var(--radius-md)',
          border: '1px solid var(--error-crimson)',
        }}>
          <span style={{ color: 'var(--error-crimson)', fontSize: '14px' }}>
            {parseProgress.message || '解析失败'}
          </span>
        </div>
      )}
    </div>
  )
}

function ParseResultCard({ result }: { result: ParseResult }) {
  return (
    <div style={{
      backgroundColor: 'var(--ivory)',
      padding: 'var(--space-6)',
      borderRadius: 'var(--radius-lg)',
      border: '1px solid var(--border-cream)',
      marginBottom: 'var(--space-4)',
      textAlign: 'center',
    }}>
      <div style={{
        fontSize: '48px',
        marginBottom: 'var(--space-3)',
      }}>
        ✓
      </div>
      <h3 style={{
        fontFamily: 'var(--font-serif)',
        fontSize: '24px',
        marginBottom: 'var(--space-2)',
        color: 'var(--terracotta)',
      }}>
        解析成功
      </h3>
      <div style={{ fontSize: '14px', color: 'var(--charcoal-warm)' }}>
        共解析出 <strong>{result.total}</strong> 条客户需求
      </div>
    </div>
  )
}

function ParseConfig() {
  return (
    <div style={{
      backgroundColor: 'var(--ivory)',
      padding: 'var(--space-6)',
      borderRadius: 'var(--radius-lg)',
      border: '1px solid var(--border-cream)',
      marginBottom: 'var(--space-4)',
    }}>
      <h3 style={{
        fontFamily: 'var(--font-serif)',
        fontSize: '20px',
        marginBottom: 'var(--space-4)',
      }}>
        解析配置
      </h3>
      <div style={{ fontSize: '14px', color: 'var(--olive-gray)' }}>
        已完成解析，可开始匹配
      </div>
    </div>
  )
}

function TextInput() {
  return (
    <div style={{ marginTop: 'var(--space-4)' }}>
      <textarea
        placeholder="请输入客户需求..."
        style={{
          width: '100%',
          minHeight: '150px',
          padding: 'var(--space-3)',
          borderRadius: 'var(--radius-md)',
          border: '1px solid var(--border-warm)',
          fontSize: '15px',
          resize: 'vertical',
        }}
      />
    </div>
  )
}

function MatchingConfig({
  disabled = false,
  onStartMatching,
  matchingStatus,
  matchingProgress
}: {
  disabled?: boolean
  onStartMatching?: () => void
  matchingStatus?: 'idle' | 'matching' | 'matched' | 'error'
  matchingProgress?: number
}) {
  const progressValue = matchingProgress ?? 0

  return (
    <div style={{
      backgroundColor: 'var(--ivory)',
      padding: 'var(--space-6)',
      borderRadius: 'var(--radius-lg)',
      border: disabled ? '1px dashed var(--border-warm)' : '1px solid var(--border-cream)',
      opacity: disabled ? 0.6 : 1,
    }}>
      <h3 style={{
        fontFamily: 'var(--font-serif)',
        fontSize: '20px',
        marginBottom: 'var(--space-4)',
      }}>
        匹配配置
      </h3>

      {/* 匹配进度条 */}
      {matchingStatus === 'matching' && (
        <MatchingProgressBar
          status={{
            status: 'running',
            progress: progressValue,
            current_step: '向量匹配中...',
          }}
          totalItems={undefined}
        />
      )}

      <div style={{
        display: 'grid',
        gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
        gap: 'var(--space-4)',
      }}>
        <ConfigSlider label="关键词权重" value={33} disabled={disabled} />
        <ConfigSlider label="语义相似度权重" value={33} disabled={disabled} />
        <ConfigSlider label="LLM 判读权重" value={34} disabled={disabled} />
      </div>

      <div style={{ marginTop: 'var(--space-4)' }}>
        <label style={{ color: 'var(--olive-gray)', fontSize: '14px' }}>
          匹配率阈值: 40%
        </label>
        <input
          type="range"
          min="0"
          max="100"
          defaultValue="40"
          disabled={disabled}
          style={{ width: '100%', opacity: disabled ? 0.5 : 1 }}
        />
      </div>

      <div style={{ marginTop: 'var(--space-4)' }}>
        <label style={{ color: 'var(--olive-gray)', fontSize: '14px' }}>
          LLM 模型
        </label>
        <select
          disabled={disabled}
          style={{
            width: '100%',
            padding: 'var(--space-2) var(--space-3)',
            borderRadius: 'var(--radius-md)',
            border: '1px solid var(--border-warm)',
            marginTop: 'var(--space-2)',
            opacity: disabled ? 0.5 : 1,
          }}
        >
          <option value="1.5B">qwen2.5:1.5b (超快)</option>
          <option value="3B">qwen2.5:3b (快速)</option>
          <option value="7B-Q4">qwen2.5:7b-q4_k_m (精准)</option>
        </select>
      </div>

      <button
        disabled={disabled}
        onClick={onStartMatching}
        style={{
          marginTop: 'var(--space-6)',
          padding: 'var(--space-3) var(--space-8)',
          borderRadius: 'var(--radius-md)',
          backgroundColor: disabled ? 'var(--border-warm)' : 'var(--terracotta)',
          color: 'var(--white)',
          fontSize: '16px',
          fontWeight: 500,
          border: 'none',
          cursor: disabled ? 'not-allowed' : 'pointer',
          opacity: disabled ? 0.5 : 1,
        }}
      >
        开始匹配
      </button>
    </div>
  )
}

function ConfigSlider({ label, value, disabled = false }: { label: string; value: number; disabled?: boolean }) {
  return (
    <div>
      <label style={{
        color: 'var(--olive-gray)',
        fontSize: '14px',
        display: 'block',
        marginBottom: 'var(--space-2)',
      }}>
        {label}: {value}%
      </label>
      <input
        type="range"
        min="0"
        max="100"
        defaultValue={value}
        disabled={disabled}
        style={{ width: '100%', opacity: disabled ? 0.5 : 1 }}
      />
    </div>
  )
}
