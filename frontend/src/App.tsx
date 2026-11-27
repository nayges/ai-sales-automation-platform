import { useEffect, useState } from 'react'
import { Route, Routes } from 'react-router-dom'
import { api } from './api'
import { Layout } from './components/Layout'
import Approvals from './pages/Approvals'
import Crm from './pages/Crm'
import Dashboard from './pages/Dashboard'
import Evaluation from './pages/Evaluation'
import FollowUps from './pages/FollowUps'
import LeadDetail from './pages/LeadDetail'
import Leads from './pages/Leads'
import Settings from './pages/Settings'
import type { Meta } from './types'

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [metaError, setMetaError] = useState('')
  useEffect(() => { api.meta().then(setMeta).catch((e) => setMetaError(e.message)) }, [])
  return (
    <Layout meta={meta} metaError={metaError}>
      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/leads" element={<Leads meta={meta} />} />
        <Route path="/leads/:id" element={<LeadDetail />} />
        <Route path="/approvals" element={<Approvals />} />
        <Route path="/crm" element={<Crm meta={meta} />} />
        <Route path="/follow-ups" element={<FollowUps />} />
        <Route path="/evaluation" element={<Evaluation />} />
        <Route path="/settings" element={<Settings meta={meta} />} />
        <Route path="*" element={<p className="text-slate-600">Page not found.</p>} />
      </Routes>
    </Layout>
  )
}
