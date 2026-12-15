import { NODE_ICONS } from '@superstep/react/node-icons'
import { type Edge } from '@xyflow/react'
import { Keyboard, MessagesSquare, Redo2, Undo2, Play, Save, Trash2, type LucideIcon, CopyPlus, Network, Maximize, Copy, Scissors, ClipboardPaste, BoxSelect, ZoomIn, ZoomOut, Square } from 'lucide-react'
import i18n from '@/lib/i18n'

export type Field = { name: string; type: string; reducer?: string }
export type LogItem = { type: string; node?: string; label?: string; duration_ms?: number; delta?: any; state?: any; errors?: string[]; error?: any }
/** `desc` is resolved via i18n key `nodes.<type>`. */
export const META: Record<string, { label: string; icon: LucideIcon; color: string; accent: string }> = {
  start: { label: 'Start', icon: NODE_ICONS.start, color: 'bg-node-start-muted text-node-start', accent: 'bg-node-start' },
  llm: { label: 'LLM', icon: NODE_ICONS.llm, color: 'bg-node-llm-muted text-node-llm', accent: 'bg-node-llm' },
  tool: { label: 'Tool/API', icon: NODE_ICONS.tool, color: 'bg-node-tool-muted text-node-tool', accent: 'bg-node-tool' },
  condition: { label: 'Condition', icon: NODE_ICONS.condition, color: 'bg-node-condition-muted text-node-condition', accent: 'bg-node-condition' },
  end: { label: 'End', icon: NODE_ICONS.end, color: 'bg-node-end-muted text-node-end', accent: 'bg-node-end' },
  human: { label: 'Human', icon: NODE_ICONS.human, color: 'bg-node-human-muted text-node-human', accent: 'bg-node-human' },
}
META.join = { label: 'Join', icon: NODE_ICONS.join, color: 'bg-node-join-muted text-node-join', accent: 'bg-node-join' }
META.subgraph = { label: 'Subgraph', icon: NODE_ICONS.subgraph, color: 'bg-node-subgraph-muted text-node-subgraph', accent: 'bg-node-subgraph' }
META.subgraph_exit = META.subgraph
META.mcp = { label: 'MCP tool', icon: NODE_ICONS.mcp, color: 'bg-node-mcp-muted text-node-mcp', accent: 'bg-node-mcp' }
META.retriever = { label: 'Retriever', icon: NODE_ICONS.retriever, color: 'bg-node-retriever-muted text-node-retriever', accent: 'bg-node-retriever' }
META.dataset = { label: 'Dataset', icon: NODE_ICONS.dataset, color: 'bg-node-retriever-muted text-node-retriever', accent: 'bg-node-retriever' }
META.storage = { label: 'Storage', icon: NODE_ICONS.storage, color: 'bg-node-retriever-muted text-node-retriever', accent: 'bg-node-retriever' }
META.foreach = { label: 'For each', icon: NODE_ICONS.foreach, color: 'bg-node-foreach-muted text-node-foreach', accent: 'bg-node-foreach' }
META.decision = { label: 'Decision (Jev)', icon: NODE_ICONS.decision, color: 'bg-node-decision-muted text-node-decision', accent: 'bg-node-decision' }
META.email = { label: 'Send email', icon: NODE_ICONS.email, color: 'bg-node-email-muted text-node-email', accent: 'bg-node-email' }
META.code = { label: 'Code', icon: NODE_ICONS.code, color: 'bg-node-code-muted text-node-code', accent: 'bg-node-code' }
META.agent = { label: 'Agent', icon: NODE_ICONS.agent, color: 'bg-node-agent-muted text-node-agent', accent: 'bg-node-agent' }
/** An Agent node's expanded steps appear in traces only: `ag/__model`, `ag/__tool`, `ag/__tool/1`, `ag/__join`, `ag/__exit`. */
META.agent_model = { ...META.agent, icon: NODE_ICONS.agent_model }
META.agent_tool = { ...META.agent, icon: NODE_ICONS.agent_tool }
META.agent_exit = META.agent
META.agent_join = { ...META.agent, icon: NODE_ICONS.agent_join }
META.agent_handoff = { ...META.agent, icon: NODE_ICONS.agent_handoff }
export const TYPES = ['start', 'llm', 'agent', 'decision', 'retriever', 'dataset', 'storage', 'tool', 'mcp', 'email', 'condition', 'foreach', 'human', 'join', 'subgraph', 'end']
export const INSERTABLE = TYPES.filter(t => t !== 'start' && t !== 'end')
export const RUNTIME = new Set(['llm', 'agent', 'retriever', 'tool', 'mcp', 'human', 'decision'])
/** Reducers per field type: how parallel writes combine. */
export const REDUCERS: Record<string, string[]> = { list: ['replace', 'append'], object: ['replace', 'merge'], number: ['replace', 'add'], integer: ['replace', 'add'] }

/** For each edges: `each` enters the loop body, `done` leaves after the last item. */
export const LOOP_LABELS = ['each', 'done']

export const styleEdges = (es: any[]): Edge[] => es.map(e => e.conditional ? { ...e, animated: true, style: { strokeDasharray: '6 4' }, labelBgPadding: [6, 3], labelBgBorderRadius: 4 } : e)
export function defaultInput(state: Field[]) {
  return JSON.stringify(Object.fromEntries(state.map(f => [f.name, f.type === 'list' ? [{ role: 'user', content: i18n.t('samples.greeting') }] : f.type === 'number' || f.type === 'integer' ? 0 : f.type === 'boolean' ? false : f.type === 'object' ? {} : 'hello'])), null, 2)
}
export const DEFAULTS: Record<string, any> = {
  start: { label: 'Start' }, end: { label: 'End' },
  llm: { label: 'LLM', model: 'gpt-4o-mini', prompt: '', output_field: '' }, // prompt comes from i18n `samples.prompt` on drop
  agent: { label: 'Agent', model: 'gpt-4o-mini', system_prompt: '', prompt: '', output_field: '', max_rounds: 5, tools: [] }, // prompt: i18n `samples.agentPrompt`
  tool: { label: 'Tool', mode: 'function', function: 'lookup_order', method: 'GET', url: '', body: '', output_field: '' },
  condition: { label: 'Condition', field: '', default: '' },
  decision: { label: 'Decision', credential_id: '', model: 'jev-latest', text: '{{state.message}}', output_field: '',
    questions: [{ id: 'q1', type: 'choice', instructions: '', options: [{ label: '', description: '' }, { label: '', description: '' }], field: '' }] },
  email: { label: 'Send email', credential_id: '', to: '', cc: '', bcc: '', reply_to: '', subject: '', body: '', format: 'text', output_field: '' },
  foreach: { label: 'For each', items_field: '', item_field: '', index_field: '', max_items: 100 },
  human: { label: 'Approval', prompt: '', output_field: '' },
  mcp: { label: 'MCP tool', server_id: '', tool: '', arguments: {}, output_field: '' },
  dataset: { label: 'Dataset', dataset_id: '', operation: 'find_rows', fields: [], arguments: { limit: 10, filters: [] }, output_field: '' },
  storage: { label: 'Storage', collection_id: '', operation: 'read_file', source: 'file', file_id: '', field: '', filename: '', content: '', query: '', limit: 20, output_field: '' },
  retriever: { label: 'Retriever', knowledge_base_id: '', query: '{{state.message}}', top_k: 4, output_field: '' },
  join: { label: 'Join' }, subgraph: { label: 'Subgraph', workflow_id: '' }, // response (text, or approved / rejected) goes to output_field
}
/** The prompt a dropped LLM or Agent node starts with, in the UI language. */
export const samplePrompt = (type: string) => type === 'llm' ? { prompt: i18n.t('samples.prompt', { var: '{{state.message}}' }) }
  : type === 'agent' ? { prompt: i18n.t('samples.agentPrompt', { var: '{{state.message}}' }) } : {}

/** Where registry actions appear in the editor's ⋯ menu (others stay keyboard/palette only), with stable ids for tests. */
export const MENU_OF: Record<string, 'arrange' | 'help' | undefined> = { layout: 'arrange', fitView: 'arrange', cheatsheet: 'help' }
export const MENU_IDS: Record<string, string> = { layout: 'layout-btn', fitView: 'fit-btn', cheatsheet: 'shortcuts-btn' }
export const ACTION_ICONS: Record<string, LucideIcon> = { layout: Network, fitView: Maximize, cheatsheet: Keyboard, chat: MessagesSquare, save: Save, run: Play, stop: Square, undo: Undo2, redo: Redo2, delete: Trash2, copy: Copy, cut: Scissors, paste: ClipboardPaste, duplicate: CopyPlus, selectAll: BoxSelect, zoomIn: ZoomIn, zoomOut: ZoomOut }
