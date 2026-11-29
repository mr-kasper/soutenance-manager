import { afterEach, describe, expect, it, vi } from 'vitest'

afterEach(() => {
  vi.unstubAllEnvs()
  vi.resetModules()
})

describe('services/api', () => {
  it('maps student requests and exposes the report id instead of a public URL', async () => {
    const { api, getStudentRequests } = await import('@/services/api')
    vi.spyOn(api, 'get').mockImplementation(async (url: string) => {
      if (url.endsWith('/ai/status')) return { data: { summary: 'fallback' } } as any
      return {
        data: [{ id: 3, title: 'T', status: 'pending', report: { id: 9, file_name: 'report_student_1_T_abc.pdf', ai_domain: '{"AI":0.85}', submission_date: '2026-11-01T10:00:00' } }],
      } as any
    })
    const [request] = await getStudentRequests()
    expect(request).toMatchObject({ id: '3', reportId: 9, aiProvider: 'fallback' })
    expect(request.pdfUrl).toBeUndefined()
  })

  it('downloads reports through the authenticated endpoint', async () => {
    const { api, fetchReportBlob } = await import('@/services/api')
    const blob = new Blob(['%PDF-1.4'], { type: 'application/pdf' })
    const get = vi.spyOn(api, 'get').mockResolvedValueOnce({ data: blob } as any)
    await expect(fetchReportBlob(5)).resolves.toBe(blob)
    expect(get).toHaveBeenCalledWith('/api/v1/reports/5/file', { responseType: 'blob' })
  })

  it('turns a 403 on a report into a readable message', async () => {
    const { api, fetchReportBlob } = await import('@/services/api')
    vi.spyOn(api, 'get').mockRejectedValueOnce({ response: { status: 403 } })
    await expect(fetchReportBlob(5)).rejects.toThrow('not allowed')
  })

  it('attaches the bearer token to every request', async () => {
    localStorage.setItem('token', 'abc.def.ghi')
    const { api } = await import('@/services/api')
    const interceptor = (api.interceptors.request as any).handlers[0].fulfilled
    const config = interceptor({ headers: {} })
    expect(config.headers.Authorization).toBe('Bearer abc.def.ghi')
  })

  // BUG-11: docker-compose sets NEXT_PUBLIC_API_BASE_URL, the code reads NEXT_PUBLIC_API_URL.
  it.fails('BUG-11: honours NEXT_PUBLIC_API_BASE_URL from docker-compose', async () => {
    vi.stubEnv('NEXT_PUBLIC_API_URL', '')
    vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', 'http://api.example:8000')
    const { api } = await import('@/services/api')
    expect(api.defaults.baseURL).toBe('http://api.example:8000')
  })
})
