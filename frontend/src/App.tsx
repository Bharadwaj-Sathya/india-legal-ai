import { Routes, Route, Navigate } from 'react-router-dom'
import Layout from './components/Layout'
import HomePage from './pages/HomePage'
import ChatPage from './pages/ChatPage'

// Placeholder until the page is built
function ComingSoon({ title }: { title: string }) {
  return (
    <main className="flex flex-1 animate-rise flex-col items-center justify-center text-center">
      <h1 className="text-2xl font-semibold">{title}</h1>
      <p className="mt-2 text-sm text-muted-foreground">This page is coming soon.</p>
    </main>
  )
}

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<HomePage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/browse-laws" element={<ComingSoon key="browse" title="Browse Laws" />} />
        <Route path="/compare-laws" element={<ComingSoon key="compare" title="Compare Laws" />} />
        <Route path="/saved" element={<ComingSoon key="saved" title="Saved" />} />
        <Route path="/history" element={<ComingSoon key="history" title="History" />} />
        <Route path="/laws/:id" element={<ComingSoon key="law" title="Law Detail" />} />
      </Route>
      <Route path="*" element={<Navigate to="/" />} />
    </Routes>
  )
}
