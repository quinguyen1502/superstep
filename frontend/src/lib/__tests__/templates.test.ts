import { describe, expect, it } from 'vitest'
import { fileName, filterTemplates, previewLayout, readTemplateFile, type Template } from '../templates'

const n = (id: string, x: number, y: number) => ({ id, type: 'llm', position: { x, y } })

describe('previewLayout', () => {
  it('fits nodes inside the box with padding', () => {
    const p = previewLayout([n('a', 0, 0), n('b', 1000, 0), n('c', 500, 400)], 240, 96, 12)
    for (const v of Object.values(p)) { expect(v.x).toBeGreaterThanOrEqual(12); expect(v.x).toBeLessThanOrEqual(228); expect(v.y).toBeGreaterThanOrEqual(12); expect(v.y).toBeLessThanOrEqual(84) }
    expect(p.a.x).toBeLessThan(p.c.x); expect(p.c.x).toBeLessThan(p.b.x)
  })
  it('centres a single row and handles empty / single node', () => {
    const p = previewLayout([n('a', 0, 50), n('b', 100, 50)])
    expect(p.a.y).toBe(48)
    expect(previewLayout([])).toEqual({})
    expect(previewLayout([n('x', 5, 5)]).x).toEqual({ x: 120, y: 48 })
  })
})

describe('files', () => {
  it('slugs file names', () => {
    expect(fileName('My  Bot / v2')).toBe('my-bot-v2.template.json')
    expect(fileName('Ĩ')).toBe('template.template.json')
  })
  it('parses JSON or throws invalid-json', async () => {
    expect(await readTemplateFile(new File(['{"a":1}'], 'a.json'))).toEqual({ a: 1 })
    await expect(readTemplateFile(new File(['nope'], 'a.json'))).rejects.toThrow('invalid-json')
  })
})

const ITEMS: Template[] = [
  { id: 'builtin-chatbot', name: 'Chatbot', description: 'Simple bot', scope: 'builtin', mine: false, tests: 1, category: 'starter', requires: [], nodes: [], edges: [] },
  { id: 'builtin-ticket-intake', name: 'Ticket intake to Dataset', description: 'Insert rows', scope: 'builtin', mine: false, tests: 2, category: 'data', requires: ['dataset'], nodes: [], edges: [] },
  { id: 'tpl-user-1', name: 'Café triage', description: 'Route incoming résumé notes', scope: 'user', mine: true, deletable: true, tests: 0, category: null, requires: ['storage', 'code'], nodes: [], edges: [] },
  { id: 'tpl-org-1', name: 'Team approval', description: 'Slack flow', scope: 'org', mine: false, tests: 0, category: null, requires: ['channel'], nodes: [], edges: [] },
]

describe('filterTemplates', () => {
  const textOf = (tp: Template) => ({ name: tp.name, description: tp.description })

  it('filters by scope and category', () => {
    expect(filterTemplates(ITEMS, { query: '', scope: 'all', category: 'all' }, textOf)).toHaveLength(4)
    expect(filterTemplates(ITEMS, { query: '', scope: 'user', category: 'all' }, textOf).map(t => t.id)).toEqual(['tpl-user-1'])
    expect(filterTemplates(ITEMS, { query: '', scope: 'builtin', category: 'data' }, textOf).map(t => t.id)).toEqual(['builtin-ticket-intake'])
    expect(filterTemplates(ITEMS, { query: '', scope: 'org', category: 'data' }, textOf)).toEqual([])
  })

  it('matches query across name, description, and requirement labels with diacritic folding', () => {
    expect(filterTemplates(ITEMS, { query: 'cafe triage', scope: 'all', category: 'all' }, textOf).map(t => t.id)).toEqual(['tpl-user-1'])
    expect(filterTemplates(ITEMS, { query: 'resume notes', scope: 'all', category: 'all' }, textOf).map(t => t.id)).toEqual(['tpl-user-1'])
    expect(filterTemplates(ITEMS, { query: 'Structured Table', scope: 'all', category: 'all' }, textOf, r => r === 'dataset' ? 'Structured Table' : r).map(t => t.id)).toEqual(['builtin-ticket-intake'])
    expect(filterTemplates(ITEMS, { query: 'missing', scope: 'all', category: 'all' }, textOf)).toEqual([])
  })
})
