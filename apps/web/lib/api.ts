import type { components } from './api.generated'

type Schemas = components['schemas']
export type Session = Schemas['SessionView']
export type Preview = Schemas['Preview']
export type Case = Schemas['CaseView']
export type Capabilities = Schemas['Capabilities']
export type ModelOption = Schemas['ModelOption']
export type IdentityProvider = ModelOption['id']
export type Findings = Schemas['Findings']
export type Finding = Schemas['Finding']
export type Evidence = Schemas['Evidence']
export type Run = Schemas['RunView']
export type RunEvent = Schemas['RunEvent']
export type Simulation = Schemas['Simulation']
export type Identity = Schemas['SignIn']['identity']
export type Decision = Schemas['DecisionInput']

export type Difference = {
  parent_id: string | null
  added: { line_id: string; evidence_id: string }[]
  removed: { line_id: string; evidence_id: string }[]
  changes: { line_id: string; field: string; before: string; after: string; before_evidence_id: string; after_evidence_id: string; review: boolean }[]
}

export type Bid = {
  id: string; supplier: string; bid_key: string; total_vnd?: string; reason?: string
  unit_price: string; warranty_months: string; evidence_ids: string[]; ceiling_refs?: string[]
}
export type Comparison = {
  request: { sku: string; qty: string; warranty_months: string }[]
  ranking: Bid[]; excluded: Bid[]; superseded: Bid[]; tie: boolean
  difference_to_a_vnd: string | null; lowest_quote_id: string | null
}
export type Benchmarks = {
  period: string; sku: string; areas: { region: string; median_vnd: string; count: number; unit: string }[]
  exclusions: Record<string, number>; difference_vnd: string | null; difference_pct: string | null; minimum: number
}
export type Cluster = {
  sku: string; supplier: string; quantity: number; minimum: number; window_days: number
  items: { request_id: string; qty: number; as_of: string; source: string; unit_vnd: number }[]
}

export class ApiError extends Error {
  constructor(message: string, public status: number, public requestId?: string) {
    super(message)
  }
}
async function fetchApi<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response
  try { response = await fetch('/api' + path, { cache: 'no-store', ...init }) }
  catch { throw new ApiError('Không kết nối được FDX. Kiểm tra dịch vụ và thử lại.', 503) }
  if (response.ok) return response.json() as Promise<T>
  const payload = await response.json().catch(() => ({}))
  const fields = Array.isArray(payload.fields) ? ' · ' + payload.fields.join(', ') : ''
  throw new ApiError((payload.message || 'Không hoàn tất thao tác. Vui lòng thử lại.') + fields,
    response.status, payload.request_id)
}

export const api = {
  get: fetchApi,
  post<T>(path: string, body: object, csrf?: string) {
    const isFile = body instanceof FormData
    return fetchApi<T>(path, {
      method: 'POST',
      headers: {
        ...(!isFile && { 'content-type': 'application/json' }),
        ...(csrf && { 'x-fdx-csrf': csrf }),
        ...(path === '/session' && { 'x-fdx-intent': 'open-demo-session' }),
      },
      body: isFile ? body : JSON.stringify(body),
    })
  },
}

export async function sampleFile(name: string) {
  const response = await fetch('/api/samples/' + encodeURIComponent(name))
  if (!response.ok) throw new ApiError('Không tải được tệp mẫu.', response.status)
  return new File([await response.blob()], name, { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })
}

export function fileForm(file: File, fields: Record<string, string> = {}) {
  const form = new FormData()
  form.set('file', file)
  for (const [key, value] of Object.entries(fields)) form.set(key, value)
  return form
}
