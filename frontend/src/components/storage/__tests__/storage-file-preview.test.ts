import { describe, expect, it } from 'vitest'
import { fileExtensionBadge, fileKind } from '../storage-file-icon'
import { parseDelimited, previewMode } from '../storage-file-preview-dialog'

describe('storage file icon and preview helpers', () => {
  it('classifies files by extension with MIME fallback', () => {
    expect(fileKind('quarterly-report.csv', 'application/octet-stream')).toBe('spreadsheet')
    expect(fileKind('meeting-notes.txt', 'text/plain')).toBe('text')
    expect(fileKind('architecture.pdf', 'application/pdf')).toBe('pdf')
    expect(fileKind('workflow.json', 'application/json')).toBe('code')
    expect(fileKind('mockup.png', 'image/png')).toBe('image')
    expect(fileKind('clip.mp4', 'video/mp4')).toBe('video')
    expect(fileKind('voice.mp3', 'audio/mpeg')).toBe('audio')
    expect(fileKind('bundle.zip', 'application/zip')).toBe('archive')
    expect(fileKind('binary.bin', 'application/octet-stream')).toBe('other')
    expect(fileKind('no-ext', 'text/csv')).toBe('spreadsheet')
  })

  it('formats uppercase extension badges with kind fallbacks', () => {
    expect(fileExtensionBadge('report.csv', 'text/csv')).toBe('.CSV')
    expect(fileExtensionBadge('README.md', 'text/markdown')).toBe('.MD')
    expect(fileExtensionBadge('untitled', 'image/png')).toBe('IMG')
    expect(fileExtensionBadge('archive.tar.gz', 'application/gzip')).toBe('.GZ')
  })

  it('chooses appropriate preview modes', () => {
    expect(previewMode('data.csv', 'application/octet-stream')).toBe('csv')
    expect(previewMode('rows.tsv', 'text/tab-separated-values')).toBe('tsv')
    expect(previewMode('cfg.json', 'application/json')).toBe('json')
    expect(previewMode('notes.txt', 'text/plain')).toBe('text')
    expect(previewMode('index.html', 'text/html')).toBe('text')
    expect(previewMode('photo.webp', 'image/webp')).toBe('image')
    expect(previewMode('spec.pdf', 'application/pdf')).toBe('pdf')
    expect(previewMode('sound.wav', 'audio/wav')).toBe('audio')
    expect(previewMode('demo.webm', 'video/webm')).toBe('video')
    expect(previewMode('archive.zip', 'application/zip')).toBe('unsupported')
  })

  it('parses CSV/TSV with quoted commas, escaped quotes, and row caps', () => {
    const csv = 'name,note\r\n"Alice, A.","Says ""hi"""\r\nBob,Plain\r\n'
    expect(parseDelimited(csv, ',', 200)).toEqual({
      rows: [
        ['name', 'note'],
        ['Alice, A.', 'Says "hi"'],
        ['Bob', 'Plain'],
      ],
      truncatedRows: false,
    })

    const tsv = 'a\tb\n1\t2\n3\t4\n'
    expect(parseDelimited(tsv, '\t', 2)).toEqual({
      rows: [
        ['a', 'b'],
        ['1', '2'],
      ],
      truncatedRows: true,
    })
  })
})
