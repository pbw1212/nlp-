import { useCallback, useEffect, useRef } from 'react'
import type { DataSource, JobResult } from '@/types'

/** Stop polling when the owning page unmounts; this does not cancel the backend job. */
export function useJobSignal() {
  const controller = useRef(new AbortController())
  useEffect(() => {
    const active = new AbortController()
    controller.current = active
    return () => active.abort()
  }, [])
  return useCallback(() => controller.current.signal, [])
}

export async function waitForJob(
  source: Pick<DataSource, 'getJob'>,
  jobId: string,
  signal: AbortSignal,
  timeoutMs = 300_000,
): Promise<JobResult> {
  const deadline = performance.now() + timeoutMs
  const timeout = AbortSignal.timeout(timeoutMs)
  const active = AbortSignal.any([signal, timeout])
  const timeoutError = () => new Error(`等待作业 ${jobId} 超时，后台可能仍在执行。请刷新查看状态，避免重复提交。`)
  while (!active.aborted) {
    let job: JobResult
    try {
      job = await source.getJob(jobId, active)
    } catch (cause) {
      if (timeout.aborted && !signal.aborted) throw timeoutError()
      throw cause
    }
    signal.throwIfAborted()
    if (timeout.aborted) throw timeoutError()
    if (job.state === 'SUCCEEDED' || job.state === 'FAILED') return job
    if (performance.now() >= deadline) {
      throw timeoutError()
    }
    await new Promise<void>((resolve) => {
      const finish = () => {
        window.clearTimeout(timer)
        active.removeEventListener('abort', finish)
        resolve()
      }
      const timer = window.setTimeout(finish, 700)
      active.addEventListener('abort', finish, { once: true })
    })
  }
  signal.throwIfAborted()
  throw timeoutError()
}
