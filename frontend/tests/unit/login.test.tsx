import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import LoginPage from '@/app/login/page'
import { getCurrentUser, login } from '@/services/auth'

const nav = vi.hoisted(() => ({ push: vi.fn(), params: new URLSearchParams() }))
vi.mock('next/navigation', () => ({
  useRouter: () => ({ push: nav.push }),
  useSearchParams: () => nav.params,
}))
vi.mock('@/services/auth', () => ({
  login: vi.fn(),
  getCurrentUser: vi.fn(),
  getToken: () => null,
  logout: vi.fn(),
}))

const signIn = async (role: string, redirect?: string) => {
  nav.params = new URLSearchParams(redirect ? { redirect } : {})
  vi.mocked(login).mockResolvedValueOnce({ access_token: 't', token_type: 'bearer' })
  vi.mocked(getCurrentUser).mockReturnValue({ email: `${role}@example.com`, role })
  render(<LoginPage />)
  fireEvent.change(await screen.findByLabelText('Email Address'), { target: { value: `${role}@example.com` } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'Str0ng!Passw0rd' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  await waitFor(() => expect(nav.push).toHaveBeenCalled())
  return nav.push.mock.calls[0][0]
}

describe('Login page redirects', () => {
  beforeEach(() => {
    nav.push.mockReset()
    vi.mocked(login).mockReset()
  })

  it.each([
    ['student', '/student'],
    ['professor', '/professor/dashboard'],
    ['manager', '/dashboard'],
  ])('sends a %s to %s', async (role, target) => {
    expect(await signIn(role)).toBe(target)
    expect(login).toHaveBeenCalledWith(`${role}@example.com`, 'Str0ng!Passw0rd')
  })

  it('honours an internal ?redirect= path', async () => {
    expect(await signIn('student', '/student?page=history')).toBe('/student?page=history')
  })

  it('shows the backend error message', async () => {
    nav.params = new URLSearchParams()
    vi.mocked(login).mockRejectedValueOnce(new Error('Incorrect password.'))
    render(<LoginPage />)
    fireEvent.change(await screen.findByLabelText('Email Address'), { target: { value: 'a@example.com' } })
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'x' } })
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Incorrect password.')).toBeInTheDocument()
    expect(nav.push).not.toHaveBeenCalled()
  })

  // BUG-11: no open-redirect guard on ?redirect=
  it.fails('BUG-11: ignores an absolute external redirect', async () => {
    expect(await signIn('student', 'https://evil.example/phishing')).toBe('/student')
  })

  it.fails('BUG-11: ignores a protocol-relative redirect', async () => {
    expect(await signIn('student', '//evil.example')).toBe('/student')
  })
})
