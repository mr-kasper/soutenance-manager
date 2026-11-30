import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import ProfessorDashboard from '@/components/professor/ProfessorDashboard'
import { getProfessorAssignedSoutenances } from '@/services/api'
import { MOCK_ASSIGNED_SOUTENANCES } from '@/data/mockProfessorData'

vi.mock('@/services/api', () => ({
  getProfessorAssignedSoutenances: vi.fn(),
  getProfessorNotifications: vi.fn().mockResolvedValue([]),
  markNotificationAsRead: vi.fn(),
  downloadReport: vi.fn(),
  getSoutenanceDetails: vi.fn(),
  submitEvaluation: vi.fn(),
}))
const fetchAssigned = vi.mocked(getProfessorAssignedSoutenances)

const fromDb = [
  {
    id: 41, title: 'Smart grid forecasting', studentName: 'Sara Alaoui', studentEmail: 'sara@example.com',
    domain: 'Informatique', status: 'scheduled', scheduledDate: '2026-12-15', scheduledTime: '09:30', juryRole: 'president',
  },
  {
    id: 42, title: 'Edge AI for agriculture', studentName: 'Youssef B.', studentEmail: 'y@example.com',
    domain: 'Non spécifié', status: 'evaluated', juryRole: 'examiner',
  },
]

describe('ProfessorDashboard', () => {
  beforeEach(() => fetchAssigned.mockReset())

  it('renders the defenses returned by the backend API', async () => {
    fetchAssigned.mockResolvedValueOnce(fromDb as any)
    render(<ProfessorDashboard />)

    expect(await screen.findByText('Smart grid forecasting')).toBeInTheDocument()
    expect(screen.getByText('Edge AI for agriculture')).toBeInTheDocument()
    expect(fetchAssigned).toHaveBeenCalledTimes(1)
  })

  it('never falls back to the static mock list when the API fails', async () => {
    fetchAssigned.mockRejectedValueOnce(new Error('Not authenticated'))
    render(<ProfessorDashboard />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Not authenticated')
    for (const mock of MOCK_ASSIGNED_SOUTENANCES) {
      expect(screen.queryByText(mock.title)).not.toBeInTheDocument()
    }
  })

  it('retries the API call from the error banner', async () => {
    fetchAssigned.mockRejectedValueOnce(new Error('Network error')).mockResolvedValueOnce(fromDb as any)
    render(<ProfessorDashboard />)

    fireEvent.click(await screen.findByRole('button', { name: 'Réessayer' }))
    await waitFor(() => expect(screen.getByText('Smart grid forecasting')).toBeInTheDocument())
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(fetchAssigned).toHaveBeenCalledTimes(2)
  })
})
