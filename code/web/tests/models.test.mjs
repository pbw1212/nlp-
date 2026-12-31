import assert from 'node:assert/strict'
import test from 'node:test'
import { buildTimeline } from '../src/features/chat/eventModel.ts'
import { waitForJob } from '../src/lib/jobs.ts'

const event = (sequence, event_type, payload = {}, turn_id = 'turn') => ({
  event_id: `event-${sequence}`, sequence, event_type, payload, turn_id, created_at: sequence,
})

for (const [status, expected] of [
  ['SUCCESS', 'SUCCESS'], ['FAILED', 'FAILED'], ['AWAITING_CONFIRMATION', 'WAITING'],
  ['TASK_SELECTION_REQUIRED', 'WAITING'], ['EXECUTION_STATUS_UNKNOWN', 'UNKNOWN'],
  ['CANCELLED', 'CANCELLED'], ['STEP_LIMIT_REACHED', 'FAILED'], [undefined, 'UNKNOWN'],
]) {
  test(`turn status ${status} remains ${expected}`, () => {
    const messages = [{messageId:'msg',turnId:'turn',role:'USER',content:'question',createdAt:0}]
    assert.equal(buildTimeline(messages, [event(1, 'turn.completed', { status })])[0].status, expected)
  })
}

test('approval receipts update the original card across confirmation turns', () => {
  const timeline = buildTimeline([], [
    event(1, 'approval.requested', {pending_action_id:'pending',tool_name:'create_file'}),
    event(2, 'turn.completed', {status:'AWAITING_CONFIRMATION'}),
    event(3, 'approval.completed', {pending_action_id:'pending',decision:'CONFIRM',executed:true}, 'confirm'),
  ])
  assert.equal(timeline[0].items[0].status, 'completed')
  assert.equal(timeline[0].items[0].executed, true)
})

test('thread events do not invent conversation turns', () => {
  assert.deepEqual(buildTimeline([], [event(1, 'thread.resumed', {}, undefined)]), [])
})

test('job deadline reports unknown completion rather than returning success', async () => {
  await assert.rejects(waitForJob({getJob:async () => ({state:'RUNNING'})}, 'job-long', new AbortController().signal, 0), /job-long.*超时/)
})

test('job failures retain the actual error', async () => {
  const result = {state:'FAILED', error:{message:'actual failure'}}
  assert.deepEqual(await waitForJob({getJob:async () => result}, 'job', new AbortController().signal), result)
})

test('aborted page stops watching a backend job', async () => {
  const controller = new AbortController()
  controller.abort()
  let calls = 0
  await assert.rejects(waitForJob({getJob:async () => {calls++; return {state:'RUNNING'}}}, 'job', controller.signal), {name:'AbortError'})
  assert.equal(calls, 0)
})

test('job deadline also aborts an unresponsive HTTP status request', async () => {
  const source = {getJob: (_job, signal) => new Promise((_resolve, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason), {once:true})
  })}
  // Keep the Node event loop alive while AbortSignal.timeout's unref'ed timer runs.
  const keepalive = setTimeout(() => {}, 1000)
  try {
    await assert.rejects(waitForJob(source, 'job-stalled', new AbortController().signal, 10), /job-stalled.*超时/)
  } finally {
    clearTimeout(keepalive)
  }
})
