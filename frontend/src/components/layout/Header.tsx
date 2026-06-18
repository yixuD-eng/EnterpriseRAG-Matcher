import { Link, useLocation } from 'react-router-dom'

const navItems = [
  { path: '/', label: '首页' },
  { path: '/matching', label: '匹配任务' },
  { path: '/products', label: '产品管理' },
  { path: '/vector-store', label: '向量库' },
]

export default function Header() {
  const location = useLocation()

  return (
    <header style={{
      backgroundColor: 'var(--ivory)',
      borderBottom: '1px solid var(--border-cream)',
      padding: 'var(--space-4) var(--space-6)',
      position: 'sticky',
      top: 0,
      zIndex: 100,
    }}>
      <nav style={{
        display: 'flex',
        alignItems: 'center',
        gap: 'var(--space-8)',
        maxWidth: '1200px',
        margin: '0 auto',
      }}>
        <Link to="/" style={{ textDecoration: 'none' }}>
          <h1 style={{
            fontSize: '20px',
            color: 'var(--near-black)',
            fontFamily: 'var(--font-serif)',
          }}>
            RAG 匹配系统
          </h1>
        </Link>

        <div style={{ display: 'flex', gap: 'var(--space-6)' }}>
          {navItems.map(item => (
            <Link
              key={item.path}
              to={item.path}
              style={{
                color: location.pathname === item.path ? 'var(--terracotta)' : 'var(--olive-gray)',
                fontWeight: location.pathname === item.path ? 500 : 400,
                textDecoration: 'none',
                padding: 'var(--space-2) var(--space-3)',
                borderRadius: 'var(--radius-md)',
                backgroundColor: location.pathname === item.path ? 'var(--border-warm)' : 'transparent',
                transition: 'all 0.2s ease',
              }}
            >
              {item.label}
            </Link>
          ))}
        </div>
      </nav>
    </header>
  )
}
