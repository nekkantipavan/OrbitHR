import { Star } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useMyAppraisals, useSaveSelfReview, type MyAppraisalRow } from "../api/hooks";
import { buttonClass, Field, FormError, inputClass, Panel } from "../components/Form";
import { EmptyState, PageHeader, Pill } from "../components/ui";

export function MyAppraisal() {
  const cycles = useMyAppraisals();
  return (
    <div className="max-w-3xl space-y-5">
      <PageHeader title="My appraisal" subtitle="Rate your own year before your manager does. You can change it until the cycle ends or your review is final." />
      <FormError message={cycles.error?.message} />
      {cycles.data?.length === 0 && <EmptyState icon={Star} title="No appraisal cycles yet" text="HR has not started one." />}
      {cycles.data?.map((c) => (
        <Cycle key={c.cycle} row={c} />
      ))}
    </div>
  );
}

function Cycle({ row }: { row: MyAppraisalRow }) {
  const save = useSaveSelfReview(row.cycle);
  const [rating, setRating] = useState(row.self_rating ? String(row.self_rating) : "");
  const [comments, setComments] = useState(row.self_comments);
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate({ rating: Number(rating), comments });
  }
  return (
    <Panel title={`${row.name}: ${row.starts_on} to ${row.ends_on}`}>
      {row.final_rating !== null && (
        <p className="mb-3 text-sm">
          <Pill tone="good">Final</Pill> Your manager rated you {row.final_rating} of 5.{row.final_comments && ` ${row.final_comments}`}
        </p>
      )}
      {row.open ? (
        <form onSubmit={submit} className="space-y-3" noValidate>
          <Field label={`Your rating for ${row.name} (1 to 5)`}>
            <select className={inputClass} value={rating} onChange={(e) => setRating(e.target.value)}>
              <option value="">Choose</option>
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </Field>
          <Field label={`Comments for ${row.name}`}>
            <textarea className={inputClass} rows={4} maxLength={2000} value={comments} onChange={(e) => setComments(e.target.value)} />
          </Field>
          <FormError message={save.error?.message} />
          <button type="submit" className={buttonClass} disabled={save.isPending || !rating}>
            {row.self_rating ? "Update self-review" : "Submit self-review"}
          </button>
          {save.isSuccess && <p role="status" className="text-sm text-good">Saved.</p>}
        </form>
      ) : (
        <p className="text-sm text-ink-soft">
          {row.self_rating ? `You rated yourself ${row.self_rating} of 5. ${row.self_comments}` : "This cycle is closed and you did not submit a self-review."}
        </p>
      )}
    </Panel>
  );
}
