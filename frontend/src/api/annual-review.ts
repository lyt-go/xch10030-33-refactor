/** 年报统计引用 / 外部核对 / 培训页签页转移补审工作流的前端请求封装。 */
import { request } from './client'

export type JsonDict = Record<string, any>

async function send<T = JsonDict>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await request(path, {
    method,
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const text = await response.text()
  const data = text ? (JSON.parse(text) as T) : ({} as T)
  if (!response.ok) {
    const detail = (data as { detail?: string; message?: string }).detail
      ?? (data as { message?: string }).message
      ?? `接口返回 ${response.status}`
    throw new Error(detail)
  }
  return data
}

export function fetchWorkflowState(): Promise<JsonDict> {
  return send<JsonDict>('GET', '/api/annual-review/state')
}

export function recomputeReference(refId: string): Promise<JsonDict> {
  return send<JsonDict>('POST', `/api/annual-review/references/${encodeURIComponent(refId)}/recompute`)
}

export function recomputeReport(reportId: number): Promise<JsonDict> {
  return send<JsonDict>('POST', `/api/annual-review/reports/${reportId}/recompute`)
}

export function adoptReference(reportId: number, refId: string): Promise<JsonDict> {
  return send<JsonDict>('POST', `/api/annual-review/reports/${reportId}/adopt`, { ref_id: refId })
}

export function publishReport(reportId: number, refId?: string): Promise<JsonDict> {
  return send<JsonDict>('POST', `/api/annual-review/reports/${reportId}/publish`, { ref_id: refId ?? null })
}

export function signatureReturn(caseId: string, signoffId?: string): Promise<JsonDict> {
  return send<JsonDict>('POST', `/api/annual-review/cases/${encodeURIComponent(caseId)}/signature-return`,
    { signoff_id: signoffId ?? null })
}

export function calibrationUpdate(caseId: string, roundId: string): Promise<JsonDict> {
  return send<JsonDict>('POST', `/api/annual-review/cases/${encodeURIComponent(caseId)}/calibration-update`,
    { round_id: roundId })
}

export function jointSubmit(caseId: string, roundId: string, signoffId?: string): Promise<JsonDict> {
  return send<JsonDict>('POST', `/api/annual-review/cases/${encodeURIComponent(caseId)}/joint-submit`,
    { round_id: roundId, signoff_id: signoffId ?? null })
}

export function transferSignoff(signoffId: string, targetRoundId: string): Promise<JsonDict> {
  return send<JsonDict>('POST', `/api/annual-review/signoffs/${encodeURIComponent(signoffId)}/transfer`,
    { target_round_id: targetRoundId })
}
