import { useState, useEffect } from 'react'

interface StatusMessage {
  type: 'success' | 'warning' | 'error' | 'info'
  text: string
  timestamp: number
}

export default function StatusBar() {
  const [messages] = useState<StatusMessage[]>([])
  const [contextUsage, setContextUsage] = useState(0)

  // 模拟上下文使用量变化（实际项目中应从后端获取真实数据）
  useEffect(() => {
    // 初始随机值 5-15%
    setContextUsage(Math.floor(Math.random() * 10) + 5)

    // 每30秒刷新一次模拟数据
    const interval = setInterval(() => {
      setContextUsage(prev => {
        const delta = Math.floor(Math.random() * 5) - 2
        return Math.min(100, Math.max(0, prev + delta))
      })
    }, 30000)

    return () => clearInterval(interval)
  }, [])

  const getTypeColor = (type: string) => {
    switch (type) {
      case 'success': return 'var(--terracotta)'
      case 'warning': return '#d97757'
      case 'error': return 'var(--error-crimson)'
      default: return 'var(--olive-gray)'
    }
  }

  const getContextBarColor = () => {
    if (contextUsage < 50) return 'var(--terracotta)'
    if (contextUsage < 80) return '#d97757'
    return 'var(--error-crimson)'
  }

  return (
    <div style={{
      backgroundColor: 'var(--ivory)',
      borderBottom: '1px solid var(--border-cream)',
      padding: 'var(--space-2) var(--space-6)',
      fontSize: '13px',
      display: 'flex',
      justifyContent: 'space-between',
      alignItems: 'center',
    }}>
      {/* 左侧状态信息 */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-4)' }}>
        <span style={{ color: 'var(--terracotta)' }}>● 系统就绪</span>
        {messages.length > 0 ? (
          messages.map((msg, idx) => (
            <span key={idx} style={{ color: getTypeColor(msg.type) }}>
              {msg.type === 'success' && '✅ '}
              {msg.type === 'warning' && '⚠️ '}
              {msg.type === 'error' && '❌ '}
              {msg.text}
            </span>
          ))
        ) : (
          <span style={{ color: 'var(--stone-gray)' }}>欢迎使用 RAG 智能匹配系统</span>
        )}
      </div>

      {/* 右侧上下文使用量 */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-3)' }}>
        <span style={{ color: 'var(--stone-gray)' }}>上下文</span>
        <div style={{
          width: '80px',
          height: '6px',
          backgroundColor: 'var(--border-warm)',
          borderRadius: '3px',
          overflow: 'hidden',
        }}>
          <div style={{
            width: `${contextUsage}%`,
            height: '100%',
            backgroundColor: getContextBarColor(),
            borderRadius: '3px',
            transition: 'width 0.3s ease, background-color 0.3s ease',
          }} />
        </div>
        <span style={{
          color: getContextBarColor(),
          fontWeight: 500,
          minWidth: '36px',
        }}>
          {contextUsage}%
        </span>
      </div>
    </div>
  )
}
