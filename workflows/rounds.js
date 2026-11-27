export const meta = {
  name: 'rounds',
  description: 'Run Hamstercule rounds unattended: survey, plan, brief, prove, verify, audit, advise, until the budget ends',
  whenToUse: 'After /hamstercule:setup, to run prove-verify rounds in the background. Args: {root, ham, max_batches?}',
  phases: [
    { title: 'Control', detail: 'ham step: validate outputs, apply effects, issue the next tasks' },
    { title: 'survey', detail: 'literature reviewers before round 1' },
    { title: 'plan', detail: 'orchestrator assigns directions to prover slots' },
    { title: 'literature', detail: 'targeted reviews requested by the plan' },
    { title: 'brief', detail: 'one summarizer per prover' },
    { title: 'prove', detail: 'provers draft in parallel' },
    { title: 'verify', detail: 'each draft alone, then all side by side' },
    { title: 'audit', detail: 'extract verified fragments and dead ends' },
    { title: 'ledger_verify', detail: 'each proposed ledger entry, in isolation' },
    { title: 'advise', detail: 'process advisor updates standing instructions' },
    { title: 'compare', detail: 'select the strongest verified result' },
    { title: 'write', detail: 'final report' },
    { title: 'final_audit', detail: 'check the report against the ledger' },
  ],
}

// All state lives in <root>/.hamstercule, owned by the `ham` CLI. This script has no file access, so one cheap
// control agent per batch runs `ham step` and relays which tasks to run; the script then fans those tasks out.
// Do not resume this workflow from a run id: start it again instead. `ham step` continues from the files.
if (!args || !args.root || !args.ham) throw new Error('args must be {root, ham, max_batches?}')
const { root, ham } = args
const maxBatches = args.max_batches || 80

const STEP = {
  type: 'object',
  properties: {
    done: { type: 'boolean' },
    status: { type: 'string' },
    round: { type: 'integer' },
    phase: { type: 'string' },
    note: { type: 'string' },
    tasks: {
      type: 'array',
      items: {
        type: 'object',
        properties: { id: { type: 'string' }, model: { type: 'string' }, effort: { type: 'string' } },
        required: ['id'],
      },
    },
  },
  required: ['done', 'status', 'round', 'phase', 'tasks'],
}

const control = `You are a relay. Run exactly this one command with the Bash tool, with a timeout of 600000 ms:

${ham} -C ${root} step --json

It prints a single JSON object. Return it through StructuredOutput: copy done, status, round, phase and note as
printed, and for tasks return one object per element of the printed tasks array holding only its id, model and
effort (leave model and effort out when they are null). Run nothing else, read no files, and do not run the
command a second time: it changes state. If the command fails or prints anything other than one JSON object,
return done=true, status="relay_error", round=0, phase="", tasks=[], and put the output in note.`

let last = null
for (let i = 1; i <= maxBatches; i++) {
  const step = await agent(control, { schema: STEP, label: `ham step ${i}`, phase: 'Control', effort: 'low' })
  if (!step) {
    log('the control agent returned nothing; stopping. Run `ham status` to see where the run stands.')
    break
  }
  last = step
  if (step.done || step.tasks.length === 0) break
  log(`round ${step.round}, ${step.phase}: ${step.tasks.length} task(s)`)
  await parallel(step.tasks.map(t => () =>
    agent(`Read ${root}/.hamstercule/prompts/${t.id}.md and follow it exactly.`, {
      label: t.id,
      phase: step.phase,
      ...(t.model ? { model: t.model } : {}),
      ...(t.effort ? { effort: t.effort } : {}),
    })))
}
if (last && !last.done) log(`stopped after ${maxBatches} batches with the run still going; start the workflow again to continue`)
return last
