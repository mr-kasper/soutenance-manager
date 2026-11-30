import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import EvaluationForm from '@/components/professor/EvaluationForm'
import { submitEvaluation } from '@/services/api'

vi.mock('@/services/api', () => ({ submitEvaluation: vi.fn() }))
const submit = vi.mocked(submitEvaluation)

const setup = () => {
  const onSubmitSuccess = vi.fn()
  render(<EvaluationForm soutenanceId={12} studentName="Sara Alaoui" onSubmitSuccess={onSubmitSuccess} onCancel={vi.fn()} />)
  const setScore = (value: string) => fireEvent.change(screen.getByLabelText(/Note Finale/), { target: { value } })
  const setComments = (value: string) => fireEvent.change(screen.getByLabelText(/Commentaires/), { target: { value } })
  const submitButton = () => screen.getByRole('button', { name: /Soumettre/ })
  return { onSubmitSuccess, setScore, setComments, submitButton }
}

describe('EvaluationForm', () => {
  beforeEach(() => submit.mockReset())

  it('confirms then submits score and comments', async () => {
    submit.mockResolvedValueOnce({ success: true })
    const { onSubmitSuccess, setScore, setComments, submitButton } = setup()
    setScore('15.5')
    setComments('Très bon travail, méthodologie claire.')
    expect(screen.getByText('15.5/20')).toBeInTheDocument()

    fireEvent.click(submitButton())
    expect(screen.getByText(/Confirmer l/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Confirmer' }))

    await waitFor(() => expect(submit).toHaveBeenCalledWith(12, { score: 15.5, comments: 'Très bon travail, méthodologie claire.' }))
    expect(await screen.findByText('Évaluation Soumise')).toBeInTheDocument()
    await waitFor(() => expect(onSubmitSuccess).toHaveBeenCalled(), { timeout: 2500 })
  })

  it('displays the backend error message', async () => {
    submit.mockRejectedValueOnce(new Error("Vous n'êtes pas assigné à cette soutenance"))
    const { setScore, setComments, submitButton } = setup()
    setScore('12')
    setComments('Commentaire assez long pour passer.')
    fireEvent.click(submitButton())
    fireEvent.click(screen.getByRole('button', { name: 'Confirmer' }))
    expect(await screen.findByText("Vous n'êtes pas assigné à cette soutenance")).toBeInTheDocument()
  })

  it('lets the professor go back from the confirmation step', () => {
    const { setComments, submitButton } = setup()
    setComments('Commentaire assez long pour passer.')
    fireEvent.click(submitButton())
    fireEvent.click(screen.getByRole('button', { name: 'Modifier' }))
    expect(submitButton()).toBeInTheDocument()
    expect(submit).not.toHaveBeenCalled()
  })

  // BUG-11: the error text promises ">= 10 characters" but only the score is validated.
  it.fails('BUG-11: blocks submission when comments are shorter than 10 characters', () => {
    const { setScore, setComments, submitButton } = setup()
    setScore('14')
    setComments('court')
    expect(submitButton()).toBeDisabled()
  })
})
