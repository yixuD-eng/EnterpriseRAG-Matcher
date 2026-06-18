import { useState, useRef, useEffect, useCallback } from 'react'
import client from '../api/client'

interface Product {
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

export default function ProductsPage() {
  const [products, setProducts] = useState<Product[]>([])
  const [loading, setLoading] = useState(true)
  const [showAddForm, setShowAddForm] = useState(false)
  const [editingProduct, setEditingProduct] = useState<Product | null>(null)
  const [uploading, setUploading] = useState(false)
  const [uploadMessage, setUploadMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null)
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
  const fileInputRef = useRef<HTMLInputElement>(null)

  const fetchProducts = useCallback(async () => {
    try {
      const response = await client.get('/products/')
      setProducts(response.data.items || [])
    } catch (err) {
      console.error('获取产品列表失败', err)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    fetchProducts()
  }, [fetchProducts])

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return

    setUploading(true)
    setUploadMessage(null)

    const formData = new FormData()
    formData.append('file', file)

    try {
      const response = await client.post('/products/import-excel', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setUploadMessage({
        type: 'success',
        text: response.data.message || `成功导入 ${response.data.imported} 个产品`,
      })
      // 刷新产品列表
      await fetchProducts()
    } catch (err: any) {
      setUploadMessage({
        type: 'error',
        text: err.response?.data?.detail || '上传失败，请重试',
      })
    } finally {
      setUploading(false)
      if (fileInputRef.current) {
        fileInputRef.current.value = ''
      }
    }
  }

  const handleDelete = async (productId: string) => {
    if (!confirm('确定要删除该产品吗？')) return
    try {
      await client.delete(`/products/${productId}`)
      await fetchProducts()
    } catch (err: any) {
      alert(err.response?.data?.detail || '删除失败')
    }
  }

  const handleBatchDelete = async () => {
    if (selectedIds.size === 0) {
      alert('请先选择要删除的产品')
      return
    }
    if (!confirm(`确定要删除选中的 ${selectedIds.size} 个产品吗？`)) return
    try {
      await client.post('/products/batch-delete', Array.from(selectedIds))
      setSelectedIds(new Set())
      await fetchProducts()
    } catch (err: any) {
      alert(err.response?.data?.detail || '批量删除失败')
    }
  }

  const toggleSelectAll = () => {
    if (selectedIds.size === products.length) {
      setSelectedIds(new Set())
    } else {
      setSelectedIds(new Set(products.map(p => p.id)))
    }
  }

  const toggleSelect = (id: string) => {
    const newSet = new Set(selectedIds)
    if (newSet.has(id)) {
      newSet.delete(id)
    } else {
      newSet.add(id)
    }
    setSelectedIds(newSet)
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
          产品管理
        </h2>

        <div style={{ display: 'flex', gap: 'var(--space-3)' }}>
          <input
            type="file"
            ref={fileInputRef}
            accept=".xlsx,.xls"
            onChange={handleFileUpload}
            style={{ display: 'none' }}
          />
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            style={{
              padding: 'var(--space-3) var(--space-6)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: uploading ? 'var(--border-warm)' : 'var(--olive-gray)',
              color: 'var(--white)',
              fontWeight: 500,
              cursor: uploading ? 'not-allowed' : 'pointer',
            }}
          >
            {uploading ? '导入中...' : '上传Excel'}
          </button>

          <button
            onClick={() => setShowAddForm(true)}
            style={{
              padding: 'var(--space-3) var(--space-6)',
              borderRadius: 'var(--radius-md)',
              backgroundColor: 'var(--terracotta)',
              color: 'var(--white)',
              fontWeight: 500,
            }}
          >
            添加产品
          </button>

          {selectedIds.size > 0 && (
            <button
              onClick={handleBatchDelete}
              style={{
                padding: 'var(--space-3) var(--space-6)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: 'var(--error-crimson)',
                color: 'var(--white)',
                fontWeight: 500,
              }}
            >
              批量删除 ({selectedIds.size})
            </button>
          )}
        </div>
      </div>

      {uploadMessage && (
        <div style={{
          padding: 'var(--space-3) var(--space-4)',
          borderRadius: 'var(--radius-md)',
          marginBottom: 'var(--space-4)',
          backgroundColor: uploadMessage.type === 'success' ? 'var(--ivory)' : '#fef2f2',
          border: `1px solid ${uploadMessage.type === 'success' ? 'var(--terracotta)' : 'var(--error-crimson)'}`,
          color: uploadMessage.type === 'success' ? 'var(--charcoal-warm)' : 'var(--error-crimson)',
        }}>
          {uploadMessage.text}
        </div>
      )}

      {/* 产品列表 */}
      <div style={{
        backgroundColor: 'var(--ivory)',
        borderRadius: 'var(--radius-lg)',
        border: '1px solid var(--border-cream)',
        overflow: 'hidden',
      }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr style={{ backgroundColor: 'var(--border-warm)' }}>
              <th style={{ ...thStyle, width: '40px' }}>
                <input
                  type="checkbox"
                  checked={products.length > 0 && selectedIds.size === products.length}
                  onChange={toggleSelectAll}
                  style={{ cursor: 'pointer' }}
                />
              </th>
              <th style={thStyle}>产品名称</th>
              <th style={thStyle}>品牌</th>
              <th style={thStyle}>型号</th>
              <th style={thStyle}>技术参数</th>
              <th style={thStyle}>操作</th>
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
            ) : products.length === 0 ? (
              <tr>
                <td colSpan={5} style={{
                  padding: 'var(--space-8)',
                  textAlign: 'center',
                  color: 'var(--stone-gray)',
                }}>
                  暂无产品数据
                </td>
              </tr>
            ) : (
              products.map((product) => (
                <tr key={product.id} style={{ borderBottom: '1px solid var(--border-cream)' }}>
                  <td style={{ ...tdStyle, width: '40px' }}>
                    <input
                      type="checkbox"
                      checked={selectedIds.has(product.id)}
                      onChange={() => toggleSelect(product.id)}
                      style={{ cursor: 'pointer' }}
                    />
                  </td>
                  <td style={tdStyle}>{product.name}</td>
                  <td style={tdStyle}>{product.brand || '-'}</td>
                  <td style={tdStyle}>{product.model || '-'}</td>
                  <td style={{ ...tdStyle, maxWidth: '300px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {product.tech_params || '-'}
                  </td>
                  <td style={tdStyle}>
                    <button
                      onClick={() => setEditingProduct(product)}
                      style={{
                        padding: 'var(--space-1) var(--space-3)',
                        borderRadius: 'var(--radius-sm)',
                        backgroundColor: 'transparent',
                        color: 'var(--olive-gray)',
                        border: '1px solid var(--olive-gray)',
                        cursor: 'pointer',
                        fontSize: '13px',
                        marginRight: '8px',
                      }}
                    >
                      编辑
                    </button>
                    <button
                      onClick={() => handleDelete(product.id)}
                      style={{
                        padding: 'var(--space-1) var(--space-3)',
                        borderRadius: 'var(--radius-sm)',
                        backgroundColor: 'transparent',
                        color: 'var(--error-crimson)',
                        border: '1px solid var(--error-crimson)',
                        cursor: 'pointer',
                        fontSize: '13px',
                      }}
                    >
                      删除
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* 添加产品弹窗 */}
      {showAddForm && (
        <AddProductModal
          onClose={() => setShowAddForm(false)}
          onSuccess={async () => {
            setShowAddForm(false)
            await fetchProducts()
          }}
        />
      )}

      {/* 编辑产品弹窗 */}
      {editingProduct && (
        <EditProductModal
          product={editingProduct}
          onClose={() => setEditingProduct(null)}
          onSuccess={async () => {
            setEditingProduct(null)
            await fetchProducts()
          }}
        />
      )}
    </div>
  )
}

function AddProductModal({ onClose, onSuccess }: { onClose: () => void; onSuccess: () => void }) {
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const formData = new FormData(form)

    setSubmitting(true)
    try {
      await client.post('/products/', {
        name: formData.get('name'),
        brand: formData.get('brand') || undefined,
        model: formData.get('model') || undefined,
        tech_params: formData.get('tech_params'),
        market_price: formData.get('market_price') ? Number(formData.get('market_price')) : undefined,
        channel_price: formData.get('channel_price') ? Number(formData.get('channel_price')) : undefined,
      })
      onSuccess()
    } catch (err: any) {
      alert(err.response?.data?.detail || '添加失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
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
        width: '500px',
        maxHeight: '80vh',
        overflow: 'auto',
      }}>
        <h3 style={{
          fontFamily: 'var(--font-serif)',
          fontSize: '24px',
          marginBottom: 'var(--space-6)',
        }}>
          添加产品
        </h3>

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <input name="name" placeholder="产品名称 *" style={inputStyle} required />
          <input name="brand" placeholder="品牌" style={inputStyle} />
          <input name="model" placeholder="型号" style={inputStyle} />
          <textarea
            name="tech_params"
            placeholder="技术参数 *"
            style={{ ...inputStyle, minHeight: '100px' }}
            required
          />
          <input name="market_price" placeholder="市场价" type="number" step="0.01" style={inputStyle} />
          <input name="channel_price" placeholder="渠道价" type="number" step="0.01" style={inputStyle} />

          <div style={{ display: 'flex', gap: 'var(--space-3)', justifyContent: 'flex-end', marginTop: 'var(--space-4)' }}>
            <button
              type="button"
              onClick={onClose}
              style={{
                padding: 'var(--space-2) var(--space-4)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: 'var(--border-warm)',
                color: 'var(--charcoal-warm)',
              }}
            >
              取消
            </button>
            <button
              type="submit"
              disabled={submitting}
              style={{
                padding: 'var(--space-2) var(--space-4)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: submitting ? 'var(--border-warm)' : 'var(--terracotta)',
                color: 'var(--white)',
                cursor: submitting ? 'not-allowed' : 'pointer',
              }}
            >
              {submitting ? '保存中...' : '保存'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

function EditProductModal({ product, onClose, onSuccess }: { product: Product; onClose: () => void; onSuccess: () => void }) {
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const form = e.currentTarget
    const formData = new FormData(form)

    setSubmitting(true)
    try {
      await client.put(`/products/${product.id}`, {
        name: formData.get('name'),
        brand: formData.get('brand') || undefined,
        model: formData.get('model') || undefined,
        tech_params: formData.get('tech_params'),
        market_price: formData.get('market_price') ? Number(formData.get('market_price')) : undefined,
        channel_price: formData.get('channel_price') ? Number(formData.get('channel_price')) : undefined,
      })
      onSuccess()
    } catch (err: any) {
      alert(err.response?.data?.detail || '更新失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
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
        width: '500px',
        maxHeight: '80vh',
        overflow: 'auto',
      }}>
        <h3 style={{
          fontFamily: 'var(--font-serif)',
          fontSize: '24px',
          marginBottom: 'var(--space-6)',
        }}>
          编辑产品
        </h3>

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-4)' }}>
          <input name="name" defaultValue={product.name} placeholder="产品名称 *" style={inputStyle} required />
          <input name="brand" defaultValue={product.brand || ''} placeholder="品牌" style={inputStyle} />
          <input name="model" defaultValue={product.model || ''} placeholder="型号" style={inputStyle} />
          <textarea
            name="tech_params"
            defaultValue={product.tech_params}
            placeholder="技术参数 *"
            style={{ ...inputStyle, minHeight: '100px' }}
            required
          />
          <input name="market_price" defaultValue={product.market_price || ''} placeholder="市场价" type="number" step="0.01" style={inputStyle} />
          <input name="channel_price" defaultValue={product.channel_price || ''} placeholder="渠道价" type="number" step="0.01" style={inputStyle} />

          <div style={{ display: 'flex', gap: 'var(--space-3)', justifyContent: 'flex-end', marginTop: 'var(--space-4)' }}>
            <button
              type="button"
              onClick={onClose}
              style={{
                padding: 'var(--space-2) var(--space-4)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: 'var(--border-warm)',
                color: 'var(--charcoal-warm)',
              }}
            >
              取消
            </button>
            <button
              type="submit"
              disabled={submitting}
              style={{
                padding: 'var(--space-2) var(--space-4)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: submitting ? 'var(--border-warm)' : 'var(--terracotta)',
                color: 'var(--white)',
                cursor: submitting ? 'not-allowed' : 'pointer',
              }}
            >
              {submitting ? '保存中...' : '保存'}
            </button>
          </div>
        </form>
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

const inputStyle = {
  padding: 'var(--space-3)',
  borderRadius: 'var(--radius-md)',
  border: '1px solid var(--border-warm)',
  fontSize: '15px',
  width: '100%',
}
