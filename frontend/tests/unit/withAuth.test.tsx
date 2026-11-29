import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import withAuth from '@/components/withAuth'
import { UserRole } from '@/types/soutenance'
import { loginAs } from '../helpers'

const nav = vi.hoisted(() => ({ push: vi.fn() }))
vi.mock('next/navigation', () => ({ useRouter: () => ({ push: nav.push }) }))

const Page = () => <p>protected content</p>
const DASHBOARD: Record<string, string> = {
  student: '/student',
  professor: '/professor/dashboard',
  manager: '/dashboard',
}
const ROLES = ['student', 'professor', 'manager'] as const

describe('withAuth role matrix', () => {
  beforeEach(() => nav.push.mockReset())

  it('redirects anonymous visitors to /login', async () => {
    const Guarded = withAuth(Page, UserRole.Student)
    render(<Guarded />)
    await waitFor(() => expect(nav.push).toHaveBeenCalledWith('/login'))
    expect(screen.queryByText('protected content')).not.toBeInTheDocument()
  })

  for (const pageRole of ROLES) {
    for (const userRole of ROLES) {
      const allowed = pageRole === userRole
      it(`${userRole} on a ${pageRole} page -> ${allowed ? 'renders' : 'redirects to ' + DASHBOARD[userRole]}`, async () => {
        loginAs(userRole)
        const Guarded = withAuth(Page, pageRole as UserRole)
        render(<Guarded />)
        if (allowed) {
          expect(await screen.findByText('protected content')).toBeInTheDocument()
          expect(nav.push).not.toHaveBeenCalled()
        } else {
          await waitFor(() => expect(nav.push).toHaveBeenCalledWith(DASHBOARD[userRole]))
          expect(screen.queryByText('protected content')).not.toBeInTheDocument()
        }
      })
    }
  }
})
