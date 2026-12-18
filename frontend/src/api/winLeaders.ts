import client from './client'
import type { Paginated, WinLeader, WinLeaderCreate } from './types'

export interface WinLeadersQuery {
  search?: string
  limit?: number
  offset?: number
}

export function listWinLeaders(params: WinLeadersQuery = {}) {
  return client.get<Paginated<WinLeader>>('/win-leaders', { params }).then((r) => r.data)
}

export function createWinLeader(payload: WinLeaderCreate) {
  return client.post<WinLeader>('/win-leaders', payload).then((r) => r.data)
}

export function updateWinLeader(id: number, payload: Partial<WinLeaderCreate>) {
  return client.put<WinLeader>(`/win-leaders/${id}`, payload).then((r) => r.data)
}

export function deleteWinLeader(id: number) {
  return client.delete(`/win-leaders/${id}`).then((r) => r.data)
}
