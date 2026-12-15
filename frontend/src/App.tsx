import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { TooltipProvider } from '@/components/ui/tooltip'
import { hadSession, loginUrl, scheduleExpiry, signedIn, wasExpired } from '@/lib/api'
import { AuthPage } from '@/pages/Auth'
import { WorkflowsPage } from '@/pages/Workflows'
import { ForgotPasswordPage, ResetPasswordPage } from '@/pages/PasswordReset'
import { ApprovePage } from '@/pages/Approve'
import { CliAuthorizePage } from '@/pages/CliAuthorize'
import { OAuthAuthorizePage } from '@/pages/OAuthAuthorize'
import { ApprovalsPage } from '@/pages/Approvals'
import { CommandPalette } from '@/components/command-palette'
import { DemoBanner } from '@/components/demo-banner'
import { DATASET_SHARE_PAGE, isDatasetSharePage } from '@/lib/dataset-shares'
import { STORAGE_SHARE_PAGE, isStorageSharePage } from '@/lib/storage-shares'

// The editor (React Flow, CodeMirror, dagre) and Settings load as their own chunks.
const DatasetsPage = lazy(() => import('@/pages/Datasets').then(m => ({ default: m.DatasetsPage })))
const StoragePage = lazy(() => import('@/pages/Storage').then(m => ({ default: m.StorageLibraryPage })))
const EditorPage = lazy(() => import('@/pages/Editor').then(m => ({ default: m.EditorPage })))
const SettingsPage = lazy(() => import('@/pages/settings/SettingsPage').then(m => ({ default: m.SettingsPage })))
const PublicChatPage = lazy(() => import('@/pages/PublicChat').then(m => ({ default: m.PublicChatPage })))  // /c/{slug}, no sign-in

const PublicDatasetPage = lazy(() => import('@/pages/PublicDataset').then(m => ({ default: m.PublicDatasetPage })))
const PublicStoragePage = lazy(() => import('@/pages/PublicStorage').then(m => ({ default: m.PublicStoragePage })))

function StudioChrome() {
  const { pathname } = useLocation()
  return isDatasetSharePage(pathname) || isStorageSharePage(pathname) ? null : <><CommandPalette /><DemoBanner /></>
}

function Protected({ children }: { children: React.ReactElement }) {
  const loc = useLocation()
  if (signedIn()) return children
  return <Navigate to={loginUrl(hadSession() || wasExpired(), loc.pathname + loc.search)} replace />
}
scheduleExpiry()
export default function App() {
  return <TooltipProvider delayDuration={300}><BrowserRouter><StudioChrome /><Suspense fallback={null}><Routes>
    <Route path="/login" element={<AuthPage mode="login" />} />
    <Route path="/register" element={<AuthPage mode="register" />} />
    <Route path="/forgot-password" element={<ForgotPasswordPage />} />
    <Route path="/reset-password" element={<ResetPasswordPage />} />
    <Route path="/c/:slug" element={<PublicChatPage />} />
    <Route path={DATASET_SHARE_PAGE} element={<PublicDatasetPage />} />
    <Route path={STORAGE_SHARE_PAGE} element={<PublicStoragePage />} />
    <Route path="/workflows" element={<Protected><WorkflowsPage /></Protected>} />
    <Route path="/datasets/:id?" element={<Protected><DatasetsPage /></Protected>} />
    <Route path="/storage/:id?" element={<Protected><StoragePage /></Protected>} />
    <Route path="/workflows/:id" element={<Protected><EditorPage /></Protected>} />
    <Route path="/approve" element={<Protected><ApprovePage /></Protected>} />
    <Route path="/cli/authorize" element={<Protected><CliAuthorizePage /></Protected>} />
    <Route path="/oauth/authorize" element={<Protected><OAuthAuthorizePage /></Protected>} />
    <Route path="/approvals" element={<Protected><ApprovalsPage /></Protected>} />
    <Route path="/settings/:section?" element={<Protected><SettingsPage /></Protected>} />
    <Route path="*" element={<Navigate to="/workflows" replace />} />
  </Routes></Suspense></BrowserRouter></TooltipProvider>
}
