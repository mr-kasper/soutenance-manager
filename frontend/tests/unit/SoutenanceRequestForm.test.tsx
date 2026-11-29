import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import SoutenanceRequestForm from '@/components/SoutenanceRequestForm'
import { submitSoutenanceRequest } from '@/services/api'
import { pdfFile } from '../helpers'

vi.mock('@/services/api', () => ({ submitSoutenanceRequest: vi.fn() }))
const submit = vi.mocked(submitSoutenanceRequest)

const setup = () => {
  const onSubmit = vi.fn()
  const view = render(<SoutenanceRequestForm onSubmit={onSubmit} onCancel={vi.fn()} />)
  const form = view.container.querySelector('form') as HTMLFormElement
  const fill = async (title: string, withFile = true) => {
    fireEvent.change(screen.getByLabelText(/Title/), { target: { value: title } })
    fireEvent.change(screen.getByLabelText(/Domain/), { target: { value: 'Security' } })
    if (withFile) {
      const input = view.container.querySelector('input[type="file"]') as HTMLInputElement
      fireEvent.change(input, { target: { files: [pdfFile('memoire.pdf', 4096)] } })
      await screen.findByText('memoire.pdf')
    }
  }
  return { onSubmit, form, fill }
}

describe('SoutenanceRequestForm', () => {
  beforeEach(() => {
    submit.mockReset()
    vi.spyOn(console, 'error').mockImplementation(() => {})
  })

  it('requires a non-blank title', async () => {
    const { form, fill, onSubmit } = setup()
    await fill('   ', false)
    fireEvent.submit(form)
    expect(await screen.findByText('Please enter a title for your soutenance request')).toBeInTheDocument()
    expect(submit).not.toHaveBeenCalled()
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('requires a PDF', async () => {
    const { form, fill } = setup()
    await fill('Détection d’intrusion', false)
    fireEvent.submit(form)
    expect(await screen.findByText('Please upload your report PDF')).toBeInTheDocument()
    expect(submit).not.toHaveBeenCalled()
  })

  it('sends title, domain and file, then reports the created request', async () => {
    submit.mockResolvedValueOnce({ id: '42', reportId: 7, summary: 'Résumé', similarityScore: 0 })
    const { form, fill, onSubmit } = setup()
    await fill('Détection d’intrusion')
    fireEvent.submit(form)

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1))
    const sent = submit.mock.calls[0][0] as FormData
    expect(sent.get('title')).toBe('Détection d’intrusion')
    expect(sent.get('domain')).toBe('Security')
    expect((sent.get('pdf') as File).name).toBe('memoire.pdf')
    expect(onSubmit.mock.calls[0][0]).toMatchObject({ id: '42', reportId: 7, status: 'pending', domain: 'Security' })
  })

  it('shows backend validation errors (string detail) and keeps the form', async () => {
    submit.mockRejectedValueOnce(new Error('The file is not a valid PDF (missing %PDF- header)'))
    const { form, fill, onSubmit } = setup()
    await fill('Mon mémoire')
    fireEvent.submit(form)
    expect(await screen.findByText('The file is not a valid PDF (missing %PDF- header)')).toBeInTheDocument()
    expect(onSubmit).not.toHaveBeenCalled()
  })

  // BUG-11: when the backend is unreachable the form fakes a successful submission.
  it.fails('BUG-11: does not pretend the request was saved when the backend is down', async () => {
    submit.mockRejectedValueOnce(new Error('Backend server is not running. Please start the backend API server at http://localhost:8000'))
    const { form, fill, onSubmit } = setup()
    await fill('Mon mémoire')
    fireEvent.submit(form)
    await screen.findByText(/Backend/)
    expect(onSubmit).not.toHaveBeenCalled()
  })
})
