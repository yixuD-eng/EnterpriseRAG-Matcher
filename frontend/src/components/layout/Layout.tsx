import { ReactNode } from 'react'
import Header from './Header'
import StatusBar from './StatusBar'

interface LayoutProps {
  children: ReactNode
}

export default function Layout({ children }: LayoutProps) {
  return (
    <div style={{ minHeight: '100vh', backgroundColor: 'var(--parchment)' }}>
      <Header />
      <main style={{ padding: '24px', maxWidth: '1200px', margin: '0 auto' }}>
        {children}
      </main>
      <StatusBar />
    </div>
  )
}
