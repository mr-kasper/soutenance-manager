/**
 * Accept-then-schedule workflow for the Manager "Requests" tab.
 *
 * The backend state machine (backend/app/api/thesis_defense.py) only allows:
 *   pending  -> accepted | refused
 *   accepted -> scheduled | refused
 *   refused  -> pending
 *   scheduled -> pending | evaluated | refused   (scheduled -> scheduled = reschedule)
 *   evaluated -> (terminal)
 *
 * The "Accept" modal used to PATCH `status: "scheduled"` directly, which the
 * backend rejects for pending/refused/evaluated requests. This helper walks the
 * legal path: record the acceptance first, assign the jury, then schedule.
 */

export type DefenseStatus = 'pending' | 'accepted' | 'refused' | 'scheduled' | 'evaluated'

export interface ScheduleValues {
  defense_date: string // yyyy-MM-dd
  defense_time: string // HH:mm
  room_id: number
  jury_members: { professorId: number; role: string }[]
}

export interface DefenseLike {
  id: number
  status?: string | null
  jury_members?: { professor_id: number }[] | null
}

export interface SchedulePayload {
  status: 'scheduled'
  defense_date: string
  defense_time: string
  room_id: number
}

export interface WorkflowDeps {
  updateStatus: (id: number, status: 'pending' | 'accepted') => Promise<unknown>
  assignJury: (defenseId: number, professorId: number, role: string) => Promise<unknown>
  updateDetails: (id: number, payload: SchedulePayload) => Promise<unknown>
}

export const SCHEDULE_BLOCKED_MESSAGE =
  'Cette soutenance est déjà évaluée : elle ne peut plus être acceptée ni replanifiée.'

export const normalizeStatus = (status?: string | null): DefenseStatus => {
  const s = (status ?? 'pending').toLowerCase()
  if (s === 'declined') return 'refused'
  return (['pending', 'accepted', 'refused', 'scheduled', 'evaluated'].includes(s) ? s : 'pending') as DefenseStatus
}

/** Status changes needed before `scheduled` is a legal target. */
export const statusStepsBeforeScheduling = (status?: string | null): ('pending' | 'accepted')[] => {
  switch (normalizeStatus(status)) {
    case 'pending':
      return ['accepted']
    case 'refused':
      return ['pending', 'accepted']
    case 'accepted':
    case 'scheduled':
      return []
    case 'evaluated':
    default:
      throw new Error(SCHEDULE_BLOCKED_MESSAGE)
  }
}

export const canScheduleDefense = (status?: string | null): boolean => normalizeStatus(status) !== 'evaluated'

/**
 * 1. accept (or reopen + accept) the request,
 * 2. assign the jury members that are not already on the jury,
 * 3. PATCH status=scheduled with date/time/room (backend checks conflicts with the full jury).
 */
export async function acceptAndScheduleDefense(
  defense: DefenseLike,
  values: ScheduleValues,
  deps: WorkflowDeps,
): Promise<void> {
  const steps = statusStepsBeforeScheduling(defense.status)
  for (const step of steps) {
    await deps.updateStatus(defense.id, step)
  }

  const alreadyAssigned = new Set((defense.jury_members ?? []).map((jm) => jm.professor_id))
  for (const member of values.jury_members) {
    if (!alreadyAssigned.has(member.professorId)) {
      await deps.assignJury(defense.id, member.professorId, member.role)
    }
  }

  await deps.updateDetails(defense.id, {
    status: 'scheduled',
    defense_date: values.defense_date,
    defense_time: values.defense_time,
    room_id: values.room_id,
  })
}
