// Same-origin proxy: the browser calls /api/v1/* on the front's domain and this
// forwards to FastAPI. BACKEND_URL is read at runtime (no rebuild, no CORS,
// works with an internal-only backend host).
import type { NextRequest } from 'next/server';

export const dynamic = 'force-dynamic';

const BACKEND_URL = (process.env.BACKEND_URL ?? 'http://localhost:8000').replace(/\/$/, '');
const REQUEST_HOP_HEADERS = ['host', 'connection', 'content-length', 'transfer-encoding', 'keep-alive', 'upgrade', 'expect'];
// fetch already decoded the body, so length/encoding from upstream no longer apply.
const RESPONSE_DROP_HEADERS = ['content-encoding', 'content-length', 'transfer-encoding', 'connection'];

type Context = { params: Promise<{ path: string[] }> };

async function proxy(request: NextRequest, context: Context): Promise<Response> {
  const { path } = await context.params;
  const target = `${BACKEND_URL}/api/v1/${path.map(encodeURIComponent).join('/')}${request.nextUrl.search}`;

  const headers = new Headers(request.headers);
  for (const name of REQUEST_HOP_HEADERS) headers.delete(name);
  const hasBody = request.method !== 'GET' && request.method !== 'HEAD';

  let upstream: Response;
  try {
    upstream = await fetch(target, {
      method: request.method,
      headers,
      body: hasBody ? request.body : undefined,
      redirect: 'manual', // keep 307s (S3 / external media) for the browser to follow
      cache: 'no-store',
      ...(hasBody ? { duplex: 'half' } : {}),
    } as RequestInit);
  } catch {
    return Response.json({ detail: 'El frontend no pudo conectar con el backend (BACKEND_URL).' }, { status: 502 });
  }

  const responseHeaders = new Headers(upstream.headers);
  for (const name of RESPONSE_DROP_HEADERS) responseHeaders.delete(name);
  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE };
