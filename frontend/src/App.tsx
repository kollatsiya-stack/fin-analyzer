import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { AiPage } from './pages/AiPage'
import { FinmodelPage } from './pages/FinmodelPage'
import { ImportPage } from './pages/ImportPage'
import { MappingPage } from './pages/MappingPage'
import { SourcePage } from './pages/SourcePage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<FinmodelPage />} />
          <Route path="/sales" element={<SourcePage kind="sales" />} />
          <Route path="/production" element={<SourcePage kind="production" />} />
          <Route path="/warehouse" element={<SourcePage kind="warehouse" />} />
          <Route path="/services" element={<SourcePage kind="services" />} />
          <Route path="/bank" element={<SourcePage kind="bank" />} />
          <Route path="/import" element={<ImportPage />} />
          <Route path="/nsi" element={<MappingPage />} />
          <Route path="/mapping" element={<MappingPage />} />
          <Route path="/ai" element={<AiPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
