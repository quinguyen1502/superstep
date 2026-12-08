import {
  File,
  FileArchive,
  FileAudio,
  FileCode,
  FileImage,
  FileSpreadsheet,
  FileText,
  FileVideo,
  type LucideIcon,
} from 'lucide-react'
import { cn } from '@/lib/utils'

export type StorageFileKind =
  | 'spreadsheet'
  | 'pdf'
  | 'code'
  | 'text'
  | 'image'
  | 'audio'
  | 'video'
  | 'archive'
  | 'other'

const SPREADSHEET_EXT = new Set(['csv', 'tsv', 'xls', 'xlsx'])
const CODE_EXT = new Set([
  'json', 'yaml', 'yml', 'xml', 'js', 'mjs', 'cjs', 'ts', 'tsx', 'jsx',
  'py', 'html', 'htm', 'css', 'scss', 'sql', 'sh', 'bash', 'toml', 'ini',
  'env', 'go', 'rs', 'java', 'c', 'cpp', 'h',
])
const TEXT_EXT = new Set(['txt', 'md', 'markdown', 'log', 'doc', 'docx', 'rtf'])
const IMAGE_EXT = new Set(['png', 'jpg', 'jpeg', 'webp', 'gif', 'svg', 'avif', 'bmp', 'ico'])
const AUDIO_EXT = new Set(['mp3', 'wav', 'ogg', 'm4a', 'flac', 'aac'])
const VIDEO_EXT = new Set(['mp4', 'webm', 'mov', 'mkv', 'avi'])
const ARCHIVE_EXT = new Set(['zip', 'tar', 'gz', 'tgz', '7z', 'rar', 'bz2', 'xz'])

const CODE_MIMES = new Set([
  'application/json',
  'application/xml',
  'text/xml',
  'application/yaml',
  'text/yaml',
  'application/x-yaml',
  'application/javascript',
  'text/javascript',
])

const KIND_STYLE: Record<StorageFileKind, { icon: LucideIcon; chip: string; fallbackLabel: string }> = {
  spreadsheet: { icon: FileSpreadsheet, chip: 'bg-success/15 text-success', fallbackLabel: 'CSV' },
  pdf: { icon: FileText, chip: 'bg-destructive/15 text-destructive', fallbackLabel: 'PDF' },
  text: { icon: FileText, chip: 'bg-info/15 text-info', fallbackLabel: 'TXT' },
  code: { icon: FileCode, chip: 'bg-warning/15 text-warning', fallbackLabel: 'CODE' },
  image: { icon: FileImage, chip: 'bg-primary/10 text-primary', fallbackLabel: 'IMG' },
  audio: { icon: FileAudio, chip: 'bg-secondary text-secondary-foreground', fallbackLabel: 'AUDIO' },
  video: { icon: FileVideo, chip: 'bg-secondary text-secondary-foreground', fallbackLabel: 'VIDEO' },
  archive: { icon: FileArchive, chip: 'bg-muted text-muted-foreground', fallbackLabel: 'ZIP' },
  other: { icon: File, chip: 'bg-muted text-muted-foreground', fallbackLabel: 'FILE' },
}

export function fileExtension(name: string): string {
  const base = name.split('/').pop()?.trim() ?? ''
  const dot = base.lastIndexOf('.')
  if (dot <= 0 || dot === base.length - 1) return ''
  return base.slice(dot + 1).toLowerCase()
}

export function fileKind(name: string, contentType: string): StorageFileKind {
  const ext = fileExtension(name)
  const mime = contentType.split(';')[0].trim().toLowerCase()
  if (SPREADSHEET_EXT.has(ext) || mime.includes('csv') || mime.includes('tab-separated-values') || mime.includes('spreadsheet')) {
    return 'spreadsheet'
  }
  if (ext === 'pdf' || mime === 'application/pdf') return 'pdf'
  if (CODE_EXT.has(ext) || CODE_MIMES.has(mime)) return 'code'
  if (TEXT_EXT.has(ext) || mime.startsWith('text/')) return 'text'
  if (IMAGE_EXT.has(ext) || mime.startsWith('image/')) return 'image'
  if (AUDIO_EXT.has(ext) || mime.startsWith('audio/')) return 'audio'
  if (VIDEO_EXT.has(ext) || mime.startsWith('video/')) return 'video'
  if (ARCHIVE_EXT.has(ext) || mime.includes('zip') || mime.includes('tar') || mime.includes('gzip') || mime.includes('archive') || mime.includes('compressed')) {
    return 'archive'
  }
  return 'other'
}

export function fileExtensionBadge(name: string, contentType: string): string {
  const ext = fileExtension(name)
  if (ext) return `.${ext.slice(0, 6).toUpperCase()}`
  return KIND_STYLE[fileKind(name, contentType)].fallbackLabel
}

export function StorageFileIcon({ name, contentType, size = 'md' }: {
  name: string
  contentType: string
  size?: 'md' | 'lg'
}) {
  const { icon: Icon, chip } = KIND_STYLE[fileKind(name, contentType)]
  return <div aria-hidden="true"
    className={cn('inline-flex shrink-0 items-center justify-center rounded-md', size === 'lg' ? 'size-9' : 'size-8', chip)}>
    <Icon aria-hidden="true" className="size-4" />
  </div>
}
