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

describe('services/api - manager scheduling helpers', () => {
  it('turns a 409 conflict object into a readable message', async () => {
    const { describeApiError } = await import('@/services/api')
    expect(describeApiError({ message: 'Scheduling conflict detected', conflicts: [{ type: 'room_conflict' }] }, 'x'))
      .toBe('Scheduling conflict detected (room conflict)')
    expect(describeApiError("Invalid transition from 'pending' to 'scheduled'", 'x')).toBe("Invalid transition from 'pending' to 'scheduled'")
    expect(describeApiError([{ msg: 'field required' }], 'x')).toBe('field required')
    expect(describeApiError(undefined, 'fallback')).toBe('fallback')
  })

  it('PATCHes the defense without a trailing slash and surfaces conflict details', async () => {
    const { api, updateDefenseDetails } = await import('@/services/api')
    const patch = vi.spyOn(api, 'patch').mockRejectedValueOnce({
      response: { status: 409, data: { detail: { message: 'Scheduling conflict detected', conflicts: [{ type: 'jury_conflict' }] } } },
    })
    await expect(updateDefenseDetails(5, { status: 'scheduled' })).rejects.toThrow('Scheduling conflict detected (jury conflict)')
    expect(patch).toHaveBeenCalledWith('/api/v1/thesis-defenses/5', { status: 'scheduled' })
  })

  it('treats a duplicate jury member as already assigned but reports real conflicts', async () => {
    const { api, assignJuryMember } = await import('@/services/api')
    const post = vi.spyOn(api, 'post')
      .mockRejectedValueOnce({ response: { status: 409, data: { detail: 'Professor already assigned to this jury.' } } })
      .mockRejectedValueOnce({ response: { status: 409, data: { detail: { message: 'Scheduling conflict detected', conflicts: [] } } } })
    await expect(assignJuryMember(5, 10, 'president')).resolves.toBeNull()
    await expect(assignJuryMember(5, 11, 'examiner')).rejects.toThrow('Scheduling conflict detected')
    expect(post).toHaveBeenCalledWith('/api/v1/thesis-defenses/5/jury', { thesis_defense_id: 5, professor_id: 10, role: 'president' })
  })

  it('loads professor defenses from the backend endpoint (no trailing slash)', async () => {
    const { api, getProfessorAssignedSoutenances } = await import('@/services/api')
    const get = vi.spyOn(api, 'get').mockResolvedValueOnce({ data: [{ id: 1 }] } as any)
    await expect(getProfessorAssignedSoutenances()).resolves.toEqual([{ id: 1 }])
    expect(get).toHaveBeenCalledWith('/api/v1/professors/assigned-soutenances')
  })
})
