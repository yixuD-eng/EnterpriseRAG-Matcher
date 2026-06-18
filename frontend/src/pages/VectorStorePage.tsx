import { useState, useEffect, useCallback } from 'react'
import client from '../api/client'

interface VectorItem {
  id: string
  document: string
  metadata: {
    name?: string
    brand?: string
    model?: string
    [key: string]: any
  }
}

export default function VectorStorePage() {
  const [vectors, setVectors] = useState<VectorItem[]>([])
  const [loading, setLoading] = useState(true)
  const [total, setTotal] = useState(0)
  const [collectionName, setCollectionName] = useState('')
  const [showClearConfirm, setShowClearConfirm] = useState(false)
  const [syncing, setSyncing] = useState(false)

  const fetchVectors = useCallback(async () => {
    try {
      const response = await client.get('/vector-store/list', {
        params: { limit: 100 }
      })
      setVectors(response.data.items || [])
      setTotal(response.data.total)
    } catch (err) {
      console.error('获取向量列表失败', err)
    } finally {
      setLoading(false)
    }
  }, [])

  const fetchStats = useCallback(async () => {
    try {
      const response = await client.get('/vector-store/stats')
      setTotal(response.data.count)
      setCollectionName(response.data.collection_name)
    } catch (err) {
      console.error('获取向量统计失败', err)
    }
  }, [])

  useEffect(() => {
    fetchVectors()
    fetchStats()
  }, [fetchVectors, fetchStats])

  const handleClearVectors = async () => {
    try {
      await client.delete('/vector-store/clear')
      setVectors([])
      setTotal(0)
      setShowClearConfirm(false)
    } catch (err: any) {
      alert(err.response?.data?.detail || '清空失败')
    }
  }

  return (
    <div style={{ maxWidth: '1200px', margin: '0 auto' }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: 'var(--space-6)',
      }}>
        <h2 style={{
          fontFamily: 'var(--font-serif)',
          fontSize: '32px',
        }}>
          向量库管理
        </h2>

        <div style={{ display: 'flex', gap: 'var(--space-3)' }}>
          <span style={{
            padding: 'var(--space-3) var(--space-4)',
            backgroundColor: 'var(--border-cream)',
            borderRadius: 'var(--radius-md)',
            fontSize: '14px',
            color: 'var(--stone-gray)',
          }}>
            Collection: {collectionName || 'products'}
          </span>
          <span style={{
            padding: 'var(--space-3) var(--space-4)',
            backgroundColor: 'var(--ivory)',
            border: '1px solid var(--border-cream)',
            borderRadius: 'var(--radius-md)',
            fontSize: '14px',
            color: 'var(--charcoal-warm)',
          }}>
            向量总数: <strong>{total}</strong>
          </span>
          <button
            onClick={async () => {
              setSyncing(true)
              try {
                await client.post('/products/resync-vectors')
                await fetchVectors()
                await fetchStats()
              } catch (err) {
                console.error('同步失败', err)
              } finally {
                setSyncing(false)
              }
            }}
            disabled={syncing}
            style={{
              padding: 'var(--space-3) var(--space-6)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: syncing ? 'var(--border-warm)' : 'var(--olive-gray)',
              color: 'var(--white)',
              fontWeight: 500,
              cursor: syncing ? 'not-allowed' : 'pointer',
            }}
          >
            {syncing ? '同步中...' : '同步产品到向量库'}
          </button>
          <button
            onClick={() => setShowClearConfirm(true)}
            disabled={total === 0}
            style={{
              padding: 'var(--space-3) var(--space-6)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: total === 0 ? 'var(--border-warm)' : 'var(--error-crimson)',
              color: 'var(--white)',
              fontWeight: 500,
              cursor: total === 0 ? 'not-allowed' : 'pointer',
            }}
          >
            清空向量库
          </button>
        </div>
      </div>

      {/* 清空确认弹窗 */}
      {showClearConfirm && (
        <div style={{
          position: 'fixed',
          top: 0,
          left: 0,
          right: 0,
          bottom: 0,
          backgroundColor: 'rgba(0,0,0,0.5)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 1000,
        }}>
          <div style={{
            backgroundColor: 'var(--white)',
            padding: 'var(--space-8)',
            borderRadius: 'var(--radius-xl)',
            width: '400px',
            textAlign: 'center',
          }}>
            <h3 style={{
              fontFamily: 'var(--font-serif)',
              fontSize: '20px',
              marginBottom: 'var(--space-4)',
              color: 'var(--error-crimson)',
            }}>
              确认清空向量库
            </h3>
            <p style={{ color: 'var(--stone-gray)', marginBottom: 'var(--space-6)' }}>
              此操作将删除所有 {total} 条向量数据，且无法恢复！
            </p>
            <div style={{ display: 'flex', gap: 'var(--space-3)', justifyContent: 'center' }}>
              <button
                onClick={() => setShowClearConfirm(false)}
                style={{
                  padding: 'var(--space-2) var(--space-6)',
                  borderRadius: 'var(--radius-md)',
                  backgroundColor: 'var(--border-warm)',
                  color: 'var(--charcoal-warm)',
                }}
              >
                取消
              </button>
              <button
                onClick={handleClearVectors}
                style={{
                  padding: 'var(--space-2) var(--space-6)',
                  borderRadius: 'var(--radius-md)',
                  backgroundColor: 'var(--error-crimson)',
                  color: 'var(--white)',
                }}
              >
                确认清空
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 向量列表 */}
      <div style={{
        backgroundColor: 'var(--ivory)',
        borderRadius: 'var(--radius-lg)',
        border: '1px solid var(--border-cream)',
        overflow: 'hidden',
      }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr style={{ backgroundColor: 'var(--border-warm)' }}>
              <th style={thStyle}>ID</th>
              <th style={thStyle}>产品名称</th>
              <th style={thStyle}>品牌</th>
              <th style={thStyle}>型号</th>
              <th style={thStyle}>文档内容</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={5} style={{
                  padding: 'var(--space-8)',
                  textAlign: 'center',
                  color: 'var(--stone-gray)',
                }}>
                  加载中...
                </td>
              </tr>
            ) : vectors.length === 0 ? (
              <tr>
                <td colSpan={5} style={{
                  padding: 'var(--space-8)',
                  textAlign: 'center',
                  color: 'var(--stone-gray)',
                }}>
                  暂无向量数据
                </td>
              </tr>
            ) : (
              vectors.map((vector) => (
                <tr key={vector.id} style={{ borderBottom: '1px solid var(--border-cream)' }}>
                  <td style={{ ...tdStyle, maxWidth: '120px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {vector.id}
                  </td>
                  <td style={{ ...tdStyle, maxWidth: '150px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {vector.metadata?.name || '-'}
                  </td>
                  <td style={{ ...tdStyle, maxWidth: '80px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {vector.metadata?.brand || '-'}
                  </td>
                  <td style={{ ...tdStyle, maxWidth: '100px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {vector.metadata?.model || '-'}
                  </td>
                  <td style={{ ...tdStyle, maxWidth: '400px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {vector.document || '-'}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

const thStyle = {
  padding: 'var(--space-3) var(--space-4)',
  textAlign: 'left' as const,
  fontSize: '14px',
  fontWeight: 500,
  color: 'var(--charcoal-warm)',
  borderBottom: '1px solid var(--border-cream)',
}

const tdStyle = {
  padding: 'var(--space-3) var(--space-4)',
  fontSize: '14px',
  color: 'var(--charcoal-warm)',
}