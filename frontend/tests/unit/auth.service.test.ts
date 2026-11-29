import { beforeEach, describe, expect, it, vi } from 'vitest'
import axios from 'axios'
import { getCurrentUser, getToken, login, logout, registerStudent } from '@/services/auth'
import { makeToken } from '../helpers'

vi.mock('axios', () => ({ default: { post: vi.fn() } }))
const post = vi.mocked(axios.post)

describe('services/auth', () => {
  beforeEach(() => {
    post.mockReset()
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })

  it('logs in with form-encoded credentials and stores token + user', async () => {
    const token = makeToken({ sub: 'sara@example.com', role: 'student', id: 3 })
    post.mockResolvedValueOnce({ data: { access_token: token, token_type: 'bearer' } })

    await login('sara@example.com', 'secret')

    const [url, body, config] = post.mock.calls[0] as [string, URLSearchParams, any]
    expect(url).toMatch(/\/api\/v1\/auth\/login$/)
    expect(body.get('username')).toBe('sara@example.com')
    expect(body.get('password')).toBe('secret')
    expect(config.headers['Content-Type']).toBe('application/x-www-form-urlencoded')
    expect(getToken()).toBe(token)
    expect(getCurrentUser()).toEqual({ email: 'sara@example.com', role: 'student' })
  })

  it('surfaces the backend detail string on failure', async () => {
    post.mockRejectedValueOnce({ response: { data: { detail: 'Incorrect password.' } } })
    await expect(login('a@example.com', 'bad')).rejects.toThrow('Incorrect password.')
    expect(getToken()).toBeNull()
  })

  it('falls back to a generic message without a response', async () => {
    post.mockRejectedValueOnce(new Error('Network Error'))
    await expect(login('a@example.com', 'x')).rejects.toThrow('Login failed. Please try again.')
  })

  it('logout clears the session', () => {
    localStorage.setItem('token', 't')
    localStorage.setItem('user', '{"email":"x","role":"student"}')
    logout()
    expect(getToken()).toBeNull()
    expect(getCurrentUser()).toBeNull()
  })

  it('registerStudent propagates 409 details', async () => {
    post.mockRejectedValueOnce({ response: { data: { detail: 'A user with this email already exists.' } } })
    await expect(
      registerStudent({ first_name: 'a', last_name: 'b', cni: 'c', cne: 'd', email: 'e@example.com', phone: '1', password: 'p' }),
    ).rejects.toThrow('already exists')
  })
})
