import { describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import PDFUpload from '@/components/PDFUpload'
import { pdfFile } from '../helpers'

const selectFile = (container: HTMLElement, file: File) => {
  const input = container.querySelector('input[type="file"]') as HTMLInputElement
  fireEvent.change(input, { target: { files: [file] } })
}

describe('PDFUpload', () => {
  it('accepts a PDF under 10 MB', async () => {
    const onFileSelect = vi.fn()
    const { container } = render(<PDFUpload onFileSelect={onFileSelect} selectedFile={null} />)
    const file = pdfFile('rapport.pdf', 200 * 1024)
    selectFile(container, file)
    await waitFor(() => expect(onFileSelect).toHaveBeenCalledWith(file))
  })

  it('rejects a PDF over 10 MB with a message', async () => {
    const onFileSelect = vi.fn()
    const { container } = render(<PDFUpload onFileSelect={onFileSelect} selectedFile={null} />)
    selectFile(container, pdfFile('big.pdf', 11 * 1024 * 1024))
    expect(await screen.findByText('File size must be less than 10MB')).toBeInTheDocument()
    expect(onFileSelect).not.toHaveBeenCalled()
  })

  it('shows the selected file and lets the user remove it', () => {
    const onFileSelect = vi.fn()
    render(<PDFUpload onFileSelect={onFileSelect} selectedFile={pdfFile('memoire.pdf', 2048)} />)
    expect(screen.getByText('memoire.pdf')).toBeInTheDocument()
    expect(screen.getByText('2 KB')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button'))
    expect(onFileSelect).toHaveBeenCalledWith(null)
  })

  it('never passes a non-PDF file to the form', async () => {
    const onFileSelect = vi.fn()
    const { container } = render(<PDFUpload onFileSelect={onFileSelect} selectedFile={null} />)
    selectFile(container, new File(['hello'], 'notes.txt', { type: 'text/plain' }))
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(onFileSelect).not.toHaveBeenCalled()
  })

  // BUG-11: react-dropzone's `accept` filters the file first, so the custom
  // "Please upload a PDF file only" message is unreachable: the user gets no feedback.
  it.fails('BUG-11: explains why a non-PDF file was rejected', async () => {
    const { container } = render(<PDFUpload onFileSelect={vi.fn()} selectedFile={null} />)
    selectFile(container, new File(['hello'], 'notes.txt', { type: 'text/plain' }))
    expect(await screen.findByText(/PDF/i, { selector: 'p span' }, { timeout: 500 })).toBeInTheDocument()
  })
})
