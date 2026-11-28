import { AlertCircle, CheckCircle2, Loader2, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { watchJob, type Job } from '../api'
import { jobFraction, jobLabel } from '../format'

interface Props {
  initial: Job
  onDone: (job: Job) => void
  onDismiss: () => void
}

/** One analysis in progress, followed live over Server-Sent Events. */
export function JobRow({ initial, onDone, onDismiss }: Props) {
  const [job, setJob] = useState(initial)

  useEffect(
    () =>
      watchJob(initial.id, (j) => {
        setJob(j)
        if (j.state === 'done') onDone(j)
      }),
    // follow this job id once; onDone is read at completion time
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [initial.id],
  )

  const failed = job.state === 'error'
  return (
    <li className="flex items-center gap-4 rounded-xl border border-line bg-surface px-5 py-4">
      {failed ? (
        <AlertCircle className="shrink-0 text-danger" aria-hidden />
      ) : job.state === 'done' ? (
        <CheckCircle2 className="shrink-0 text-accent" aria-hidden />
      ) : (
        <Loader2 className="shrink-0 animate-spin text-accent" aria-hidden />
      )}
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium">{job.title || 'New song'}</p>
        <p className={failed ? 'text-danger' : 'text-muted'}>{jobLabel(job)}</p>
        {!failed && (
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-2" aria-hidden>
            <div
              className="h-full rounded-full bg-accent transition-[width] duration-300"
              style={{ width: `${Math.round(jobFraction(job) * 100)}%` }}
            />
          </div>
        )}
      </div>
      {(failed || job.state === 'done') && (
        <button onClick={onDismiss} className="rounded-lg p-2 text-muted hover:text-ink" aria-label="Dismiss">
          <X aria-hidden />
        </button>
      )}
    </li>
  )
}
