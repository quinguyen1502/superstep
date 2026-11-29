import { api } from '@/lib/api'
import type { CodeLanguageId } from '@/lib/code-mode'

export type CodeEnvironment = {
  id: string
  name: string
  language: CodeLanguageId
  version: number
  packages: string[]
  status: 'building' | 'ready' | 'failed'
  error?: string | null
}

type Catalog = { enabled: boolean; languages: CodeLanguageId[]; items: CodeEnvironment[] }
type Build = Pick<CodeEnvironment, 'name' | 'language' | 'packages'>
const path = '/api/code/environments'

export const loadCodeEnvironments = (admin = false) => api<Catalog>(admin ? `${path}/admin` : path)
export const buildCodeEnvironment = (json: Build) => api<CodeEnvironment>(path, { method: 'POST', json })
