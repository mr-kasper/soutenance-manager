export type SoutenanceStatus = 'pending' | 'accepted' | 'refused' | 'scheduled' | 'evaluated'

export type Domain = 'Web' | 'AI' | 'IoT' | 'Mobile' | 'Security' | 'Data Science' | 'Other'

export type JuryRole = 'president' | 'secretary' | 'examiner' | 'member';

export enum UserRole {
  Student = "student",
  Professor = "professor",
  Manager = "manager",
}

export interface User {
  email: string;
  role: string;
}

export interface JuryMember {
  professorId: string;
  role: JuryRole;
}

export interface SoutenanceRequest {
  id: string
  title: string
  domain: Domain
  status: SoutenanceStatus
  pdfUrl?: string // local blob URL (demo mode only)
  reportId?: number // authenticated download: GET /api/v1/reports/{reportId}/file
  summary?: string
  similarityScore?: number
  createdAt: string
  updatedAt?: string
  scheduledDate?: string
  scheduledTime?: string
  jury?: JuryMember[]
  aiProvider?: 'openrouter' | 'fallback'
}

export interface RequestFormData {
  title: string
  domain: Domain
  pdfFile: File | null
}

export interface Notification {
  id: number;
  message: string;
  type_action: 'ASSIGNMENT' | 'ACCEPTANCE' | 'REFUSAL' | 'DATE_SCHEDULED';
  date_creation: string;
  est_lue: boolean;
}

export interface AssignedSoutenance {
  id: number
  title: string
  studentName: string
  studentEmail: string
  domain: Domain
  status: 'pending' | 'accepted' | 'refused' | 'scheduled' | 'evaluated'
  scheduledDate?: string
  scheduledTime?: string
  defendanceDate?: string
  defendanceTime?: string
  reportId: number
  aiSummary?: string
  aiSimilarityScore?: number
  juryRole: 'president' | 'member' | 'secretary' | 'examiner'
  evaluationScore?: number
  evaluationComments?: string
  evaluationDate?: string
  evaluatedByProfessor?: string
}

export interface ProfessorStats {
  assignedCount: number
  evaluatedCount: number
  pendingCount: number
  scheduledCount: number
}

export interface ProfessorNotification extends Notification {
  defensesId?: number
  studentName?: string
}

export interface EvaluationSubmission {
  soutenanceId: number
  score: number
  comments?: string
  submittedAt: string
  submittedBy: string
}

export interface EvaluationData {
  score: number
  comments: string
}