UPDATE jobs AS job
SET status='running', locked_at=now(), attempts=attempts+1
WHERE job.id = (
  SELECT candidate.id
  FROM jobs AS candidate
  WHERE candidate.status='queued' AND candidate.run_after <= now()
    AND NOT EXISTS (
      SELECT 1
      FROM jobs AS earlier
      WHERE earlier.document_id=candidate.document_id
        AND earlier.id<candidate.id
        AND earlier.status <> 'done'
    )
  ORDER BY candidate.run_after, candidate.id
  FOR UPDATE OF candidate SKIP LOCKED
  LIMIT 1
)
RETURNING job.*;
