import { useEffect, useState } from 'react'

export interface ProgressStatus {
  status: 'idle' | 'pending' | 'running' | 'completed' | 'failed'
  progress: number       // 0-100
  current_step?: string
  total_steps?: number
  completed_steps?: number
  message?: string
}

interface ProgressBarProps {
  status: ProgressStatus
  title?: string
  showSteps?: boolean
}

/**
 * 进度条组件 - 与前端配色融为一体
 * 使用 design system 的 terracotta 色系
 */
export default function ProgressBar({ status, title, showSteps = true }: ProgressBarProps) {
  const [animatedProgress, setAnimatedProgress] = useState(0)

  // 平滑动画效果
  useEffect(() => {
    const targetProgress = status.status === 'completed' ? 100 :
                          status.status === 'failed' ? 0 : status.progress

    const animate = () => {
      setAnimatedProgress(prev => {
        const diff = targetProgress - prev
        if (Math.abs(diff) < 0.5) return targetProgress
        return prev + diff * 0.15
      })
    }

    const interval = setInterval(animate, 16)
    return () => clearInterval(interval)
  }, [status.progress, status.status])

  const getStatusText = () => {
    switch (status.status) {
      case 'idle':
        return '等待开始'
      case 'pending':
        return '排队中...'
      case 'running':
        return status.current_step || '处理中...'
      case 'completed':
        return '已完成'
      case 'failed':
        return status.message || '处理失败'
      default:
        return ''
    }
  }

  const getProgressColor = () => {
    if (status.status === 'failed') return 'var(--error-crimson)'
    if (status.status === 'completed') return '#4a9d5b' // 成功绿色
    return 'var(--terracotta)'
  }

  const isActive = status.status === 'running' || status.status === 'pending'

  return (
    <div style={{
      backgroundColor: 'var(--ivory)',
      padding: 'var(--space-5)',
      borderRadius: 'var(--radius-lg)',
      border: '1px solid var(--border-cream)',
      marginBottom: 'var(--space-4)',
    }}>
      {title && (
        <div style={{
          fontFamily: 'var(--font-serif)',
          fontSize: '16px',
          fontWeight: 500,
          color: 'var(--near-black)',
          marginBottom: 'var(--space-3)',
        }}>
          {title}
        </div>
      )}

      {/* 进度条轨道 */}
      <div style={{
        height: '8px',
        backgroundColor: 'var(--border-warm)',
        borderRadius: '4px',
        overflow: 'hidden',
        position: 'relative',
      }}>
        {/* 进度填充 */}
        <div style={{
          height: '100%',
          width: `${animatedProgress}%`,
          backgroundColor: getProgressColor(),
          borderRadius: '4px',
          transition: 'width 0.3s ease-out, background-color 0.3s ease',
          position: 'relative',
        }}>
          {/* 动态条纹效果 */}
          {isActive && (
            <div style={{
              position: 'absolute',
              top: 0,
              left: 0,
              right: 0,
              bottom: 0,
              background: `linear-gradient(
                90deg,
                transparent 0%,
                rgba(255,255,255,0.3) 50%,
                transparent 100%
              )`,
              backgroundSize: '200% 100%',
              animation: 'shimmer 1.5s infinite linear',
            }} />
          )}
        </div>
      </div>

      {/* 状态文字和百分比 */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginTop: 'var(--space-2)',
      }}>
        <span style={{
          fontSize: '14px',
          color: status.status === 'failed' ? 'var(--error-crimson)' : 'var(--olive-gray)',
        }}>
          {getStatusText()}
        </span>
        <span style={{
          fontSize: '14px',
          fontWeight: 600,
          color: getProgressColor(),
        }}>
          {Math.round(animatedProgress)}%
        </span>
      </div>

      {/* 步骤指示 (可选) */}
      {showSteps && status.total_steps && status.total_steps > 1 && (
        <div style={{
          marginTop: 'var(--space-2)',
          fontSize: '12px',
          color: 'var(--stone-gray)',
        }}>
          步骤 {status.completed_steps || 0} / {status.total_steps}
        </div>
      )}

      <style>{`
        @keyframes shimmer {
          0% { background-position: -200% 0; }
          100% { background-position: 200% 0; }
        }
      `}</style>
    </div>
  )
}

/**
 * 解析进度条 - 用于 Excel 解析阶段
 */
export function ParseProgressBar({
  status,
  parseMethod,
  fileName
}: {
  status: ProgressStatus
  parseMethod: string
  fileName?: string
}) {
  const getStepInfo = () => {
    if (status.status === 'idle') return null

    const stepNames: Record<string, string[]> = {
      ai: ['Excel转图片', 'AI视觉分析', '数据整理'],
      text: ['Excel转文本', 'LLM结构分析', '数据提取'],
      smart: ['智能解析'],
    }

    const steps = stepNames[parseMethod] || ['处理中']
    const currentIdx = Math.min(
      Math.floor(status.progress / (100 / steps.length)),
      steps.length - 1
    )

    return {
      steps,
      currentStep: currentIdx,
      completedSteps: status.status === 'completed' ? steps.length :
                     status.status === 'running' ? currentIdx : 0
    }
  }

  const stepInfo = getStepInfo()

  return (
    <div style={{
      backgroundColor: 'var(--ivory)',
      padding: 'var(--space-5)',
      borderRadius: 'var(--radius-lg)',
      border: '1px solid var(--border-cream)',
      marginBottom: 'var(--space-4)',
    }}>
      {/* 文件名 */}
      {fileName && (
        <div style={{
          fontSize: '13px',
          color: 'var(--stone-gray)',
          marginBottom: 'var(--space-3)',
          display: 'flex',
          alignItems: 'center',
          gap: 'var(--space-2)',
        }}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
            <polyline points="14 2 14 8 20 8"/>
          </svg>
          {fileName}
        </div>
      )}

      {/* 进度条 */}
      <div style={{
        height: '6px',
        backgroundColor: 'var(--border-warm)',
        borderRadius: '3px',
        overflow: 'hidden',
      }}>
        <div style={{
          height: '100%',
          width: `${status.progress}%`,
          backgroundColor: status.status === 'failed' ? 'var(--error-crimson)' :
                          status.status === 'completed' ? '#4a9d5b' : 'var(--terracotta)',
          borderRadius: '3px',
          transition: 'width 0.4s ease-out',
        }} />
      </div>

      {/* 步骤指示器 */}
      {stepInfo && (
        <div style={{
          display: 'flex',
          justifyContent: 'space-between',
          marginTop: 'var(--space-3)',
        }}>
          {stepInfo.steps.map((step, idx) => (
            <div
              key={idx}
              style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: '4px',
              }}
            >
              <div style={{
                width: '20px',
                height: '20px',
                borderRadius: '50%',
                backgroundColor: idx < stepInfo.currentStep ? '#4a9d5b' :
                               idx === stepInfo.currentStep ? 'var(--terracotta)' :
                               'var(--border-warm)',
                color: 'var(--white)',
                fontSize: '11px',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                transition: 'background-color 0.3s ease',
              }}>
                {idx < stepInfo.currentStep ? '✓' : idx + 1}
              </div>
              <span style={{
                fontSize: '11px',
                color: idx === stepInfo.currentStep ? 'var(--terracotta)' : 'var(--stone-gray)',
                fontWeight: idx === stepInfo.currentStep ? 500 : 400,
              }}>
                {step}
              </span>
            </div>
          ))}
        </div>
      )}

      {/* 百分比 */}
      <div style={{
        display: 'flex',
        justifyContent: 'flex-end',
        marginTop: 'var(--space-2)',
      }}>
        <span style={{
          fontSize: '12px',
          color: 'var(--olive-gray)',
        }}>
          {status.status === 'completed' ? '完成' :
           status.status === 'failed' ? '失败' :
           `${status.progress}%`}
        </span>
      </div>
    </div>
  )
}

/**
 * 匹配进度条 - 用于向量匹配阶段
 */
export function MatchingProgressBar({
  status,
  totalItems
}: {
  status: ProgressStatus
  totalItems?: number
}) {
  return (
    <div style={{
      backgroundColor: 'var(--ivory)',
      padding: 'var(--space-5)',
      borderRadius: 'var(--radius-lg)',
      border: '1px solid var(--border-cream)',
      marginBottom: 'var(--space-4)',
    }}>
      {/* 进度条 */}
      <div style={{
        height: '6px',
        backgroundColor: 'var(--border-warm)',
        borderRadius: '3px',
        overflow: 'hidden',
      }}>
        <div style={{
          height: '100%',
          width: `${status.progress}%`,
          backgroundColor: status.status === 'failed' ? 'var(--error-crimson)' :
                          status.status === 'completed' ? '#4a9d5b' : 'var(--terracotta)',
          borderRadius: '3px',
          transition: 'width 0.4s ease-out',
        }} />
      </div>

      {/* 状态描述 */}
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginTop: 'var(--space-3)',
      }}>
        <div>
          <span style={{
            fontSize: '14px',
            fontWeight: 500,
            color: status.status === 'failed' ? 'var(--error-crimson)' : 'var(--near-black)',
          }}>
            {status.status === 'running' && '匹配中'}
            {status.status === 'completed' && '匹配完成'}
            {status.status === 'failed' && '匹配失败'}
            {status.status === 'pending' && '等待开始'}
          </span>
          {totalItems && (
            <span style={{
              fontSize: '12px',
              color: 'var(--stone-gray)',
              marginLeft: 'var(--space-3)',
            }}>
              共 {totalItems} 条产品
            </span>
          )}
        </div>
        <span style={{
          fontSize: '14px',
          fontWeight: 600,
          color: status.status === 'failed' ? 'var(--error-crimson)' :
                 status.status === 'completed' ? '#4a9d5b' : 'var(--terracotta)',
        }}>
          {Math.round(status.progress)}%
        </span>
      </div>
    </div>
  )
}