export const descriptions = {
  get_line: 'Read the assigned quote line, known or missing commercial terms, and its source.',
  get_contract_terms: 'Read eligible contract ceilings, dates, and quantity tiers for the assigned line.',
  get_purchase_history: 'Read comparable recent purchase orders and reasons for visible exclusions.',
  get_price_breakdown: 'Read the stored net price, selected reference, exact gap, and applied policy.',
  get_product_record: 'Read the assigned FPT product observation, original name, and explicit identity fields.',
  get_identity_candidates: 'Read authorized catalogue candidates, distinguishing attributes, and evidence IDs.',
} as const

export type ToolName = keyof typeof descriptions
const linePattern = /^[A-Za-z][A-Za-z0-9_-]{0,31}$/
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/
const relay = 'http://127.0.0.1:8611/internal/v1/tools/'
const maxBytes = 65_536

function object(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export async function readEvidence(tool: ToolName, args: unknown): Promise<string> {
  const fail = (error: string) => JSON.stringify({ error })
  if (!Object.hasOwn(descriptions, tool) || !object(args) || Object.keys(args).length !== 1 ||
      typeof args.line_id !== 'string' || !linePattern.test(args.line_id)) {
    return fail('invalid_input')
  }
  const credential = process.env.FDX_LOOKUP_TOKEN
  if (!credential) return fail('lookup_unavailable')
  try {
    const response = await fetch(relay + tool, {
      method: 'POST',
      headers: { authorization: 'Bearer ' + credential, 'content-type': 'application/json' },
      body: JSON.stringify(args),
      redirect: 'error',
      signal: AbortSignal.timeout(5000),
    })
    if (!response.ok || !response.body) return fail('lookup_denied')
    const reader = response.body.getReader()
    const decoder = new TextDecoder('utf-8', { fatal: true })
    let size = 0
    let text = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      size += value.byteLength
      if (size > maxBytes) {
        await reader.cancel()
        return fail('invalid_reply')
      }
      text += decoder.decode(value, { stream: true })
    }
    const result: unknown = JSON.parse(text + decoder.decode())
    if (!object(result) || Object.keys(result).length !== 6 || result.version !== '1.0.0' ||
        result.line_id !== args.line_id || typeof result.revision_id !== 'string' || !uuid.test(result.revision_id) ||
        !Array.isArray(result.evidence_ids) || result.evidence_ids.some(id => typeof id !== 'string' || !uuid.test(id)) ||
        !object(result.facts) || !Array.isArray(result.exclusions) || !result.exclusions.every(object)) {
      return fail('invalid_reply')
    }
    return JSON.stringify(result)
  } catch {
    return fail('lookup_unavailable')
  }
}
