export const dynamic = 'force-dynamic'
export const runtime = 'nodejs'

const allowed = new Set([
  'session', 'capabilities', 'samples', 'cases', 'revisions', 'runs', 'findings', 'evidence',
  'benchmarks', 'request-clusters', 'improvement', 'fpt',
])
const limit = 5 * 1024 * 1024 + 70_000
type Context = { params: Promise<{ segments: string[] }> }

async function forward(request: Request, context: Context): Promise<Response> {
  const { segments } = await context.params
  if (!allowed.has(segments[0]) || segments.some(s => !/^[a-zA-Z0-9_.-]+$/.test(s) || s === '..' || s === '.')) {
    return Response.json({ message: 'Không tìm thấy đường dẫn FDX.' }, { status: 404 })
  }
  const port = Number(process.env.FDX_API_PORT || 8210)
  const target = new URL('/api/' + segments.map(encodeURIComponent).join('/'), 'http://127.0.0.1:' + port)
  target.search = new URL(request.url).search
  const headers = new Headers()
  for (const key of ['cookie', 'content-type', 'x-fdx-intent', 'x-fdx-csrf', 'origin', 'last-event-id']) {
    const value = request.headers.get(key)
    if (value) headers.set(key, value)
  }
  let body: ArrayBuffer | undefined
  if (request.method === 'POST') {
    if (Number(request.headers.get('content-length')) > limit) {
      return Response.json({ message: 'Tệp tối đa 5 MB.' }, { status: 422 })
    }
    body = await request.arrayBuffer()
    if (body.byteLength > limit) return Response.json({ message: 'Tệp tối đa 5 MB.' }, { status: 422 })
  }
  try {
    const upstream = await fetch(target, { method: request.method, headers, body, redirect: 'manual',
      cache: 'no-store', signal: request.signal })
    const result = new Headers({ 'cache-control': 'no-store', 'x-content-type-options': 'nosniff' })
    for (const key of ['content-type', 'content-disposition', 'x-request-id', 'x-accel-buffering']) {
      const value = upstream.headers.get(key)
      if (value) result.set(key, value)
    }
    for (const cookie of upstream.headers.getSetCookie()) result.append('set-cookie', cookie)
    return new Response(upstream.body, { status: upstream.status, headers: result })
  } catch {
    return Response.json({ message: 'API FDX đang ngoại tuyến. Kiểm tra dịch vụ và thử lại.', code: 'offline' },
      { status: 503 })
  }
}

export const GET = forward
export const POST = forward
