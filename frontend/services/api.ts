import axios from 'axios';
import { getToken } from './auth';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

api.interceptors.request.use(
  (config) => {
    const token = getToken();
    if (token) {
      config.headers['Authorization'] = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// Member 3 (BUG-05): reports are no longer public static files. They are
// fetched with the user's token from GET /api/v1/reports/{id}/file and opened
// as a blob URL, so a link can never be shared without authentication.
export const fetchReportBlob = async (reportId: number): Promise<Blob> => {
  try {
    const response = await api.get(`/api/v1/reports/${reportId}/file`, { responseType: 'blob' })
    return response.data
  } catch (error: any) {
    if (error.response?.status === 403) throw new Error('You are not allowed to open this report')
    if (error.response?.status === 404) throw new Error('Report file not found')
    throw new Error('Failed to open report')
  }
}

export const openReportFile = async (reportId: number): Promise<void> => {
  // Open the tab synchronously (popup blockers) and fill it once the blob is ready.
  const target = typeof window !== 'undefined' ? window.open('', '_blank') : null
  try {
    const blob = await fetchReportBlob(reportId)
    const url = URL.createObjectURL(blob)
    if (target) {
      target.location.href = url
    } else if (typeof window !== 'undefined') {
      window.open(url, '_blank', 'noopener')
    }
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (error) {
    target?.close()
    throw error
  }
}


/** Turn a FastAPI `detail` (string, object or validation list) into a readable message. */
export const describeApiError = (detail: unknown, fallback: string): string => {
  if (!detail) return fallback
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail.map((d: any) => d?.msg ?? JSON.stringify(d)).join(' ; ') || fallback
  }
  if (typeof detail === 'object') {
    const obj = detail as { message?: string; conflicts?: { type?: string; professor_id?: number }[] }
    if (obj.message) {
      const parts = (obj.conflicts ?? []).map((c) => c.type?.replace(/_/g, ' ')).filter(Boolean)
      return parts.length ? `${obj.message} (${parts.join(', ')})` : obj.message
    }
    return JSON.stringify(detail)
  }
  return String(detail)
}

export interface SubmitRequestResponse {
  id: string
  reportId?: number
  summary?: string
  similarityScore?: number
  domain?: string
}

export const submitSoutenanceRequest = async (
  formData: FormData
): Promise<SubmitRequestResponse> => {
  try {
    const response = await api.post('/api/v1/students/soutenance-requests', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    })

    return {
      id: response.data.id.toString(),
      reportId: response.data.report?.id,
      summary: response.data.report?.ai_summary,
      similarityScore: response.data.report?.ai_similarity_score,
      domain: response.data.report?.ai_domain,
    }
  } catch (error: any) {
    if (error.code === 'ECONNREFUSED' || error.message?.includes('Network Error') || !error.response) {
      throw new Error('Backend server is not running. Please start the backend API server at http://localhost:8000')
    }
    if (error.response) {
      throw new Error(error.response.data.detail || 'Failed to submit request')
    }
    throw new Error('Network error. Please check your connection.')
  }
}

export const getStudentRequests = async () => {
  try {
    const [response, aiStatusResponse] = await Promise.all([
      api.get('/api/v1/students/soutenance-requests'),
      api.get('/api/v1/students/ai/status').catch(() => null),
    ])
    const aiStatus = aiStatusResponse?.data
    const aiProvider = aiStatus?.summary === 'openrouter'
      ? 'openrouter'
      : 'fallback'
    // Transform backend data to match frontend types
    return response.data.map((defense: any) => ({
      id: defense.id.toString(),
      title: defense.title,
      domain: defense.report?.ai_domain || 'Unknown',
      status: defense.status,
      reportId: defense.report?.id,
      summary: defense.report?.ai_summary,
      similarityScore: defense.report?.ai_similarity_score,
      createdAt: defense.report?.submission_date || new Date().toISOString(),
      aiProvider,
    }))
  } catch (error: any) {
    if (error.response) {
      throw new Error(error.response.data.detail || 'Failed to fetch requests')
    }
    throw new Error('Network error. Please check your connection.')
  }
}

export interface StatsData {
  total_thesis_defenses: number;
  total_students: number;
  total_professors: number;
  thesis_defenses_by_status: {
    refused?: number;
    accepted?: number;
    pending?: number;
    scheduled?: number;
    evaluated?: number;
  };
  monthly_thesis_defenses: {
    month: string;
    count: number;
  }[];
}

export const getDashboardData = async (): Promise<StatsData> => {
  try {
    const response = await api.get('/api/v1/stats/');
    return response.data;
  } catch (error: any) {
    if (error.response) {
      throw new Error(error.response.data.detail || 'Failed to fetch dashboard data');
    }
    throw new Error('Network error. Please check your connection.');
  }
}

export const getDefenses = async () => {
  try {
    const response = await api.get('/api/v1/thesis-defenses/')
    return response.data
  } catch (error: any) {
    if (error.response) {
      throw new Error(error.response.data.detail || 'Failed to fetch defenses')
    }
    throw new Error('Network error. Please check your connection.')
  }
}

export const getProfessorAssignedSoutenances = async () => {
  try {
    const response = await api.get('/api/v1/professors/assigned-soutenances')
    return response.data
  } catch (error: any) {
    throw new Error(error.response?.data?.detail || 'Failed to fetch assigned soutenances')
  }
}

export const getSoutenanceDetail = async (defenseId: number) => {
  try {
    const response = await api.get(`/api/v1/professors/soutenances/${defenseId}`)
    return response.data
  } catch (error: any) {
    throw new Error(error.response?.data?.detail || 'Failed to fetch soutenance detail')
  }
}

export const downloadReport = async (defenseId: number) => {
  try {
    const response = await api.get(`/api/v1/professors/soutenances/${defenseId}/report/download`, {
      responseType: 'blob'
    })
    return response.data
  } catch (error: any) {
    throw new Error('Failed to download report')
  }
}

export const getProfessorNotifications = async () => {
  try {
    const response = await api.get('/api/v1/professors/notifications/')
    return response.data
  } catch (error: any) {
    throw new Error('Failed to fetch notifications')
  }
}

export const markNotificationAsRead = async (notificationId: number) => {
  try {
    await api.patch(`/api/v1/professors/notifications/${notificationId}/read/`)
  } catch (error: any) {
    throw new Error('Failed to mark notification as read')
  }
}

export const submitEvaluation = async (
  soutenanceId: number,
  evaluationData: { score: number; comments: string }
) => {
  try {
    const response = await api.post(
      `/api/v1/professors/soutenances/${soutenanceId}/evaluation`,
      evaluationData
    )
    return response.data
  } catch (error: any) {
    throw new Error(error.response?.data?.detail || 'Failed to submit evaluation')
  }
}

export const getEvaluations = async () => {
  try {
    const response = await api.get('/api/v1/professors/evaluations/')
    return response.data
  } catch (error: any) {
    throw new Error('Failed to fetch evaluations')
  }
}

export const updateDefenseStatus = async (id: number, status: 'pending' | 'accepted' | 'refused') => {
  try {
    const response = await api.patch(`/api/v1/thesis-defenses/${id}`, { status });
    return response.data;
  } catch (error: any) {
    if (error.response) {
      throw new Error(describeApiError(error.response.data?.detail, 'Failed to update defense status'));
    }
    throw new Error('Network error. Please check your connection.');
  }
};

export interface User {
  id: number;
  first_name: string;
  last_name: string;
  email: string;
}

export interface Professor {
  user: User;
  specialty?: string;
}

export const getProfessors = async (): Promise<Professor[]> => {
  try {
    const response = await api.get('/api/v1/professors/');
    return response.data;
  } catch (error: any) {
    if (error.response) {
      throw new Error(error.response.data.detail || 'Failed to fetch professors');
    }
    throw new Error('Network error. Please check your connection.');
  }
};

export interface JurySuggestion {
  professor_id: number;
  name: string;
  reason: string;
}

export const getJurySuggestions = async (defenseId: number): Promise<JurySuggestion[]> => {
  try {
    const response = await api.get(`/api/v1/thesis-defenses/${defenseId}/jury-suggestions`);
    return response.data;
  } catch (error: any) {
    if (error.response) {
      throw new Error(error.response.data.detail || 'Failed to fetch jury suggestions');
    }
    throw new Error('Network error. Please check your connection.');
  }
};

export interface UpdateDefensePayload {
  status?: 'pending' | 'accepted' | 'refused' | 'scheduled' | 'evaluated';
  defense_date?: string;
  defense_time?: string;
  room_id?: number;
}

export const updateDefenseDetails = async (id: number, payload: UpdateDefensePayload) => {
  try {
    const response = await api.patch(`/api/v1/thesis-defenses/${id}`, payload);
    return response.data;
  } catch (error: any) {
    if (error.response) {
      throw new Error(describeApiError(error.response.data?.detail, 'Failed to update defense details'));
    }
    throw new Error('Network error. Please check your connection.');
  }
};

export interface Room {
  id: number;
  name: string;
  location?: string;
  capacity?: number;
  is_active: boolean;
}

export const getRooms = async (): Promise<Room[]> => {
  try {
    const response = await api.get('/api/v1/manager/rooms');
    return response.data;
  } catch (error: any) {
    throw new Error(error.response?.data?.detail || 'Failed to fetch rooms');
  }
};

export interface JuryMemberCreatePayload {
  thesis_defense_id: number;
  professor_id: number;
  role: string;
}

export const assignJuryMember = async (defenseId: number, professorId: number, role: string) => {
  const payload: JuryMemberCreatePayload = {
    thesis_defense_id: defenseId,
    professor_id: professorId,
    role: role,
  };
  try {
    const response = await api.post(`/api/v1/thesis-defenses/${defenseId}/jury`, payload);
    return response.data;
  } catch (error: any) {
    if (error.response) {
      // 409 with a plain string = professor already on this jury (idempotent).
      // 409 with {message, conflicts} = real scheduling conflict -> surface it.
      if (error.response.status === 409 && typeof error.response.data?.detail === 'string') {
        return null;
      }
      throw new Error(describeApiError(error.response.data?.detail, `Failed to assign professor ${professorId}`));
    }
    throw new Error('Network error. Please check your connection.');
  }
};
