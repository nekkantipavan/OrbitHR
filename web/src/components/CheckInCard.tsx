import { useState } from "react";
import { useCheckIn, useCheckInEnabled } from "../api/hooks";
import { buttonClass, FormError } from "./Form";

/** Punch from the phone. The browser shares the position; the server decides whether it is inside the plant's circle. */
export function CheckInCard() {
  const allowed = useCheckInEnabled(true);
  const checkIn = useCheckIn();
  const [problem, setProblem] = useState("");
  const [done, setDone] = useState("");

  function press() {
    setProblem("");
    setDone("");
    if (!navigator.geolocation) {
      setProblem("This phone or browser cannot share its location.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) =>
        checkIn.mutate(
          {
            latitude: pos.coords.latitude.toFixed(6),
            longitude: pos.coords.longitude.toFixed(6),
          },
          {
            onSuccess: (r) =>
              setDone(
                `Punched at ${new Date(r.punched_at).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" })}.`,
              ),
          },
        ),
      () =>
        setProblem(
          "Allow location access in your browser to punch from your phone.",
        ),
      { enableHighAccuracy: true, timeout: 15000 },
    );
  }

  if (!allowed.data?.enabled) return null;
  return (
    <section
      aria-label="Check in"
      className="mb-5 flex flex-wrap items-center gap-3 rounded-panel border border-line bg-surface p-4"
    >
      <div className="mr-auto">
        <h2 className="text-base font-semibold">Punch from your phone</h2>
        <p className="text-sm text-ink-soft">
          Works only when you are at your plant.
        </p>
      </div>
      <button
        type="button"
        className={buttonClass}
        disabled={checkIn.isPending}
        onClick={press}
      >
        Check in or out
      </button>
      {done && (
        <p role="status" className="w-full text-sm text-good">
          {done}
        </p>
      )}
      <FormError message={problem || checkIn.error?.message} />
    </section>
  );
}
