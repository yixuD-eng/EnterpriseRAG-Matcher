import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Layout from './components/layout/Layout'
import { MatchingProvider } from './contexts/MatchingContext'
import HomePage from './pages/HomePage'
import MatchingPage from './pages/MatchingPage'
import ProductsPage from './pages/ProductsPage'
import VectorStorePage from './pages/VectorStorePage'

function App() {
  return (
    <BrowserRouter>
      <MatchingProvider>
        <Layout>
          <Routes>
            <Route path="/" element={<HomePage />} />
            <Route path="/matching" element={<MatchingPage />} />
            <Route path="/products" element={<ProductsPage />} />
            <Route path="/vector-store" element={<VectorStorePage />} />
          </Routes>
        </Layout>
      </MatchingProvider>
    </BrowserRouter>
  )
}

export default App
