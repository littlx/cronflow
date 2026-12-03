import client from './client'
import type { Paginated, TaskLog } from './types'

export interface LogsQuery {
  limit?: number
  offset?: number
  task_ref?: string
  status?: string
  started_after?: string
  started_before?: string
}

export function listLogs(params: LogsQuery = {}) {
  return client.get<Paginated<TaskLog>>('/logs', { params }).then((r) => r.data)
}

export function clearLogs() {
  return client.post('/logs/clear').then((r) => r.data)
}

export interface LogFileInfo {
  name: string
  size: number
  updated_at: string
}

export interface LogFileContent {
  filename: string
  lines: number
  total_lines: number
  content: string
}

export function listLogFiles() {
  return client.get<{ items: LogFileInfo[] }>('/logs/files').then((r) => r.data.items)
}

export function readLogFile(filename: string, lines = 200) {
  return client.get<LogFileContent>(`/logs/files/${encodeURIComponent(filename)}`, {
    params: { lines },
  }).then((r) => r.data)
}
