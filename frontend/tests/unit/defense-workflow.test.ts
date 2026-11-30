import { describe, expect, it, vi } from 'vitest'
import {
  acceptAndScheduleDefense,
  canScheduleDefense,
  SCHEDULE_BLOCKED_MESSAGE,
  statusStepsBeforeScheduling,
} from '@/lib/defense-workflow'

const values = {
  defense_date: '2026-12-15',
  defense_time: '09:30',
  room_id: 3,
  jury_members: [
    { professorId: 10, role: 'president' },
    { professorId: 11, role: 'examiner' },
  ],
}

// Records every call in order so we can assert the state-machine path.
const makeDeps = () => {
  const calls: string[] = []
  return {
    calls,
    deps: {
      updateStatus: vi.fn(async (_id: number, status: string) => { calls.push(`status:${status}`) }),
      assignJury: vi.fn(async (_id: number, prof: number, role: string) => { calls.push(`jury:${prof}:${role}`) }),
      updateDetails: vi.fn(async (_id: number, payload: { status: string }) => { calls.push(`details:${payload.status}`) }),
    },
  }
}

describe('statusStepsBeforeScheduling (mirrors backend TRANSITIONS)', () => {
  it.each([
    ['pending', ['accepted']],
    ['refused', ['pending', 'accepted']],
    ['declined', ['pending', 'accepted']],
    ['accepted', []],
    ['scheduled', []],
    [undefined, ['accepted']],
  ])('%s -> %j', (status, expected) => {
    expect(statusStepsBeforeScheduling(status as string | undefined)).toEqual(expected)
  })

  it('refuses evaluated (terminal) defenses', () => {
    expect(() => statusStepsBeforeScheduling('evaluated')).toThrow(SCHEDULE_BLOCKED_MESSAGE)
    expect(canScheduleDefense('evaluated')).toBe(false)
    expect(canScheduleDefense('pending')).toBe(true)
  })
})

describe('acceptAndScheduleDefense', () => {
  it('accepts a pending request BEFORE assigning the jury and scheduling', async () => {
    const { calls, deps } = makeDeps()
    await acceptAndScheduleDefense({ id: 7, status: 'pending', jury_members: [] }, values, deps)

    expect(calls).toEqual(['status:accepted', 'jury:10:president', 'jury:11:examiner', 'details:scheduled'])
    expect(deps.updateDetails).toHaveBeenCalledWith(7, {
      status: 'scheduled', defense_date: '2026-12-15', defense_time: '09:30', room_id: 3,
    })
  })

  it('reopens then accepts a refused request', async () => {
    const { calls, deps } = makeDeps()
    await acceptAndScheduleDefense({ id: 7, status: 'refused' }, values, deps)
    expect(calls.slice(0, 2)).toEqual(['status:pending', 'status:accepted'])
    expect(calls.at(-1)).toBe('details:scheduled')
  })

  it('reschedules an already scheduled defense without a status step and skips existing jury', async () => {
    const { calls, deps } = makeDeps()
    await acceptAndScheduleDefense({ id: 7, status: 'scheduled', jury_members: [{ professor_id: 10 }] }, values, deps)
    expect(deps.updateStatus).not.toHaveBeenCalled()
    expect(calls).toEqual(['jury:11:examiner', 'details:scheduled'])
  })

  it('never sends a request for an evaluated defense', async () => {
    const { deps } = makeDeps()
    await expect(acceptAndScheduleDefense({ id: 7, status: 'evaluated' }, values, deps)).rejects.toThrow(SCHEDULE_BLOCKED_MESSAGE)
    expect(deps.updateStatus).not.toHaveBeenCalled()
    expect(deps.assignJury).not.toHaveBeenCalled()
    expect(deps.updateDetails).not.toHaveBeenCalled()
  })

  it('stops before scheduling when acceptance fails', async () => {
    const { deps } = makeDeps()
    deps.updateStatus.mockRejectedValueOnce(new Error("Invalid transition from 'x' to 'accepted'"))
    await expect(acceptAndScheduleDefense({ id: 7, status: 'pending' }, values, deps)).rejects.toThrow('Invalid transition')
    expect(deps.updateDetails).not.toHaveBeenCalled()
  })
})
