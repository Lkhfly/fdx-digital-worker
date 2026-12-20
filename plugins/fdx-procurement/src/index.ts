import type { Context } from '@deepseek-ai/cordis'
import { defineTool } from '@deepseek-ai/dsh-tools'
import { descriptions, readEvidence, type ToolName } from './gateway.js'

export const name = 'fdx-procurement-tools'
export const inject = ['tools']

export function apply(ctx: Context) {
  const requested = (process.env.FDX_ALLOWED_TOOLS ?? '').split(',').filter(Boolean)
  const selected = new Set(requested)
  for (const entry of selected) {
    if (!Object.hasOwn(descriptions, entry)) throw new Error('Unrecognized FDX registration')
    const tool = entry as ToolName
    ctx.tools.register(defineTool({
      name: tool,
      description: descriptions[tool],
      parameters: {
        line_id: { type: 'string', required: true, description: 'The assigned quote line ID' },
      },
      output: {
        schema: { type: 'string' },
        render: (_args, value) => [{ type: 'text', text: value }],
      },
      async execute(args) {
        return readEvidence(tool, args)
      },
    }))
  }
}
