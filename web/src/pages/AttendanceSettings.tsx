import { useState, type FormEvent } from "react";
import { ApiError } from "../api/client";
import {
  useOrgLists,
  useSaveGeofence,
  useDevices,
  useMe,
  usePolicy,
  useSaveDevice,
  useSavePolicy,
  useUnmatched,
} from "../api/hooks";
import type { AttendancePolicy, Device, Plant } from "../api/types";
import {
  buttonClass,
  Field,
  FormError,
  ghostButtonClass,
  inputClass,
  Panel,
} from "../components/Form";
import { Drawer } from "../components/Drawer";
import { usePlantChoice } from "../components/PlantSelect";
import { clock, dateClock } from "../lib/attendance";
import { PageHeader, Pill } from "../components/ui";

const fieldsOf = (error: unknown): Record<string, string> =>
  error instanceof ApiError ? error.fields : {};

export function AttendanceSettings() {
  const { data: me } = useMe();
  const canManage = me?.permissions.includes("attendance.manage") ?? false;
  const policy = usePolicy();
  const [methods, setMethods] = useState(false);
  if (policy.isError)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to view attendance settings.
      </p>
    );
  return (
    <div className="max-w-4xl space-y-5">
      <PageHeader
        title="Attendance settings"
        subtitle="Grace and working-hour rules, punch devices and badges."
        actions={
          <button
            type="button"
            className={ghostButtonClass}
            onClick={() => setMethods(true)}
          >
            Check-in methods
          </button>
        }
      />
      {methods && (
        <Drawer title="Check-in methods" onClose={() => setMethods(false)}>
          {policy.data && (
            <MethodsPanel policy={policy.data} canManage={canManage} />
          )}
          <GeofencePanel canManage={canManage} />
        </Drawer>
      )}
      {policy.data && (
        <PolicyPanel policy={policy.data} canManage={canManage} />
      )}
      <DevicesPanel canManage={canManage} />
      <UnmatchedPanel />
    </div>
  );
}

const POLICY_FIELDS: {
  key: Exclude<
    keyof AttendancePolicy,
    "allow_biometric" | "allow_rfid" | "allow_qr"
  >;
  label: string;
  help: string;
}[] = [
  {
    key: "grace_minutes",
    label: "Grace period (minutes)",
    help: "Arriving or leaving this close to shift time is not counted late or early.",
  },
  {
    key: "half_day_minutes",
    label: "Half day from (minutes worked)",
    help: "Less than this is absent.",
  },
  {
    key: "full_day_minutes",
    label: "Full day from (minutes worked)",
    help: "Also the working day for shifts without times.",
  },
  {
    key: "overtime_after_minutes",
    label: "Overtime counts from (minutes extra)",
    help: "Smaller amounts of extra time are ignored.",
  },
  {
    key: "weekly_hours",
    label: "Most hours in a week",
    help: "Shown on the compliance report. The Factories Act says 48.",
  },
  {
    key: "daily_hours",
    label: "Most hours in a day",
    help: "Overtime included. Check your state's limit.",
  },
  {
    key: "days_in_row",
    label: "Most days in a row",
    help: "Without a day off.",
  },
  {
    key: "rest_hours",
    label: "Least rest between days (hours)",
    help: "From leaving to coming back.",
  },
  {
    key: "quarter_overtime_hours",
    label: "Most overtime in a quarter (hours)",
    help: "Many states allow more than 75.",
  },
];

function PolicyPanel({
  policy,
  canManage,
}: {
  policy: AttendancePolicy;
  canManage: boolean;
}) {
  const save = useSavePolicy();
  const [form, setForm] = useState({ ...policy });
  const errors = fieldsOf(save.error);
  function submit(e: FormEvent) {
    e.preventDefault();
    const { allow_biometric, allow_rfid, allow_qr, ...rules } = form;
    (void allow_biometric, void allow_rfid, void allow_qr);
    save.mutate(rules as AttendancePolicy);
  }
  return (
    <Panel title="Rules for working out a day">
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2" noValidate>
        {POLICY_FIELDS.map((f) => (
          <div key={f.key}>
            <Field label={f.label} error={errors[f.key]}>
              <input
                type="number"
                min={0}
                max={1440}
                step="any"
                className={inputClass}
                value={form[f.key]}
                disabled={!canManage}
                onChange={(e) =>
                  setForm({ ...form, [f.key]: Number(e.target.value) })
                }
              />
            </Field>
            <p className="mt-1 text-xs text-ink-soft">{f.help}</p>
          </div>
        ))}
        {canManage && (
          <div className="sm:col-span-2">
            <button
              type="submit"
              className={buttonClass}
              disabled={save.isPending}
            >
              Save rules
            </button>
            {save.isSuccess && (
              <span role="status" className="ml-3 text-sm text-ink-soft">
                Saved. Days already worked out keep their old figures until they
                are worked out again.
              </span>
            )}
            <FormError
              message={
                save.error instanceof Error && !Object.keys(errors).length
                  ? save.error.message
                  : undefined
              }
            />
          </div>
        )}
      </form>
    </Panel>
  );
}

function DevicesPanel({ canManage }: { canManage: boolean }) {
  const devices = useDevices();
  return (
    <Panel title="Devices">
      <p className="mb-3 text-sm text-ink-soft">
        Each punching device has a code. The gateway sends it with every punch,
        so a device must be listed here before you can see when it last
        reported.
      </p>
      {devices.data?.length === 0 && (
        <p className="text-sm text-ink-soft">No devices yet.</p>
      )}
      {(devices.data ?? []).filter(
        (d) => d.is_active && deviceHealth(d) === "quiet",
      ).length > 0 && (
        <p className="mb-2 text-sm text-danger" role="status">
          {
            (devices.data ?? []).filter(
              (d) => d.is_active && deviceHealth(d) === "quiet",
            ).length
          }{" "}
          device(s) have not sent a punch in over a day. Check power and
          network.
        </p>
      )}
      <ul className="divide-y divide-line text-sm">
        {devices.data?.map((d) => (
          <DeviceRow key={d.id} device={d} canManage={canManage} />
        ))}
      </ul>
      {canManage && <AddDevice />}
    </Panel>
  );
}

function MethodsPanel({
  policy,
  canManage,
}: {
  policy: AttendancePolicy;
  canManage: boolean;
}) {
  const save = useSavePolicy();
  const items = [
    {
      key: "allow_biometric",
      label: "Biometric (fingerprint or face machine)",
    },
    { key: "allow_rfid", label: "RFID or NFC card" },
    { key: "allow_qr", label: "Staff badge QR" },
  ] as const;
  return (
    <section aria-label="Allowed methods">
      <h3 className="mb-2 text-sm font-semibold">Allowed methods</h3>
      <div className="space-y-2 text-sm">
        {items.map((m) => (
          <label key={m.key} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={policy[m.key] !== false}
              disabled={!canManage || save.isPending}
              onChange={(e) =>
                save.mutate({
                  [m.key]: e.target.checked,
                } as unknown as AttendancePolicy)
              }
            />
            {m.label}
          </label>
        ))}
      </div>
      <p className="mt-2 text-xs text-ink-soft">
        A switched-off method keeps its punches on record but they no longer
        count towards a day. Use Process on the attendance page to work out
        earlier days again. Phone check-in is set for each plant below.
      </p>
      <FormError message={save.error?.message} />
    </section>
  );
}

function GeofencePanel({ canManage }: { canManage: boolean }) {
  const { plants } = useOrgLists(true);
  return (
    <Panel title="Phone check-in">
      <p className="mb-3 text-sm text-ink-soft">
        Staff can punch from their phone only inside this circle around the
        plant. It is off unless you switch it on for a plant. Machine punches
        are not affected either way.
      </p>
      <ul className="divide-y divide-line text-sm">
        {plants.map((p) => (
          <GeofenceRow key={p.id} plant={p} canManage={canManage} />
        ))}
      </ul>
    </Panel>
  );
}

function GeofenceRow({
  plant,
  canManage,
}: {
  plant: Plant;
  canManage: boolean;
}) {
  const save = useSaveGeofence(plant.id);
  const [on, setOn] = useState(!!plant.mobile_checkin);
  const [form, setForm] = useState({
    latitude: plant.latitude ?? "",
    longitude: plant.longitude ?? "",
    radius: plant.geofence_m ? String(plant.geofence_m) : "",
  });
  function here() {
    navigator.geolocation?.getCurrentPosition((pos) =>
      setForm((f) => ({
        ...f,
        latitude: pos.coords.latitude.toFixed(6),
        longitude: pos.coords.longitude.toFixed(6),
      })),
    );
  }
  return (
    <li className="py-3">
      <p className="font-medium">{plant.name}</p>
      {canManage ? (
        <form
          className="mt-2 grid gap-3 sm:grid-cols-4"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate(
              on
                ? {
                    enabled: true,
                    latitude: form.latitude,
                    longitude: form.longitude,
                    geofence_m: Number(form.radius),
                  }
                : { enabled: false },
            );
          }}
        >
          <label className="flex items-center gap-2 sm:col-span-4">
            <input
              type="checkbox"
              checked={on}
              onChange={(e) => setOn(e.target.checked)}
            />
            Allow phone check-in at {plant.name}
          </label>
          {on && (
            <>
              <Field label={`Latitude for ${plant.name}`}>
                <input
                  className={inputClass}
                  value={form.latitude}
                  onChange={(e) =>
                    setForm({ ...form, latitude: e.target.value })
                  }
                />
              </Field>
              <Field label={`Longitude for ${plant.name}`}>
                <input
                  className={inputClass}
                  value={form.longitude}
                  onChange={(e) =>
                    setForm({ ...form, longitude: e.target.value })
                  }
                />
              </Field>
              <Field label={`Radius in metres for ${plant.name}`}>
                <input
                  className={inputClass}
                  inputMode="numeric"
                  value={form.radius}
                  onChange={(e) => setForm({ ...form, radius: e.target.value })}
                />
              </Field>
            </>
          )}
          <div className="flex items-end gap-2">
            {on && (
              <button type="button" className={ghostButtonClass} onClick={here}>
                Use my location
              </button>
            )}
            <button
              type="submit"
              className={buttonClass}
              disabled={save.isPending}
            >
              Save
            </button>
          </div>
          <FormError message={save.error?.message} />
        </form>
      ) : (
        <p className="text-ink-soft">
          {plant.mobile_checkin
            ? `On, within ${plant.geofence_m} metres`
            : "Off"}
        </p>
      )}
    </li>
  );
}

const QUIET_HOURS = 24;

/** Reporting if it punched in the last day, Quiet if longer, Never if no punch has arrived. */
export function deviceHealth(
  device: Device,
  now = Date.now(),
): "reporting" | "quiet" | "never" {
  if (!device.last_seen_at) return "never";
  return now - new Date(device.last_seen_at).getTime() > QUIET_HOURS * 3_600_000
    ? "quiet"
    : "reporting";
}

function DeviceRow({
  device,
  canManage,
}: {
  device: Device;
  canManage: boolean;
}) {
  const save = useSaveDevice(device.id);
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2">
      <span className="font-medium">{device.name}</span>
      <span className="text-ink-soft">
        {device.code}, {device.plant_name}
        {device.kind ? `, ${KIND_LABEL[device.kind] ?? device.kind}` : ""}
        {device.location ? `, ${device.location}` : ""}
      </span>
      <span className={device.last_seen_at ? "text-ink-soft" : "text-danger"}>
        {device.last_seen_at
          ? `Last punch ${dateClock(device.last_seen_at)}`
          : "No punch received yet"}
      </span>
      {device.is_active ? (
        <Pill
          tone={
            { reporting: "good", quiet: "warn", never: "soft" }[
              deviceHealth(device)
            ] as "good" | "warn" | "soft"
          }
        >
          {
            {
              reporting: "Reporting",
              quiet: "Quiet for over a day",
              never: "Never reported",
            }[deviceHealth(device)]
          }
        </Pill>
      ) : (
        <span className="text-ink-soft">Not in use</span>
      )}
      {canManage && (
        <button
          type="button"
          className="ml-auto text-action underline"
          disabled={save.isPending}
          onClick={() => save.mutate({ is_active: !device.is_active })}
        >
          {device.is_active
            ? `Stop using ${device.code}`
            : `Use ${device.code} again`}
        </button>
      )}
    </li>
  );
}

const KIND_LABEL: Record<string, string> = {
  biometric: "Biometric",
  rfid: "RFID card",
  qr: "QR scanner",
};

/** A button that opens the add-device form in a side drawer. */
function AddDevice() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className={`${buttonClass} mt-4`}
        onClick={() => setOpen(true)}
      >
        Add device
      </button>
      {open && (
        <Drawer title="Add device" onClose={() => setOpen(false)}>
          <DeviceForm onDone={() => setOpen(false)} />
        </Drawer>
      )}
    </>
  );
}

function DeviceForm({ onDone }: { onDone: () => void }) {
  const save = useSaveDevice();
  const { plant, setPlant, plants } = usePlantChoice();
  const [form, setForm] = useState({
    code: "",
    name: "",
    kind: "biometric",
    location: "",
    notes: "",
  });
  const errors = fieldsOf(save.error);
  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate({ ...form, plant }, { onSuccess: onDone });
  }
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: e.target.value });
  return (
    <form onSubmit={submit} className="space-y-4" noValidate>
      <p className="text-sm text-ink-soft">
        The code is what the gateway sends with each punch. It cannot be changed
        later.
      </p>
      <Field label="Device code" error={errors.code}>
        <input
          className={inputClass}
          value={form.code}
          onChange={set("code")}
        />
      </Field>
      <Field label="Device name" error={errors.name}>
        <input
          className={inputClass}
          value={form.name}
          onChange={set("name")}
        />
      </Field>
      <Field label="Device plant" error={errors.plant}>
        <select
          className={inputClass}
          value={plant}
          onChange={(e) => setPlant(e.target.value)}
        >
          {plants.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Kind" error={errors.kind}>
        <select className={inputClass} value={form.kind} onChange={set("kind")}>
          {Object.entries(KIND_LABEL).map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </select>
      </Field>
      <Field label="Location" error={errors.location}>
        <input
          className={inputClass}
          value={form.location}
          placeholder="Gate 2, near the canteen"
          onChange={set("location")}
        />
      </Field>
      <Field label="Notes" error={errors.notes}>
        <textarea
          className={inputClass}
          rows={3}
          value={form.notes}
          onChange={set("notes")}
        />
      </Field>
      <FormError message={errors.detail} />
      <div className="flex justify-end gap-3">
        <button type="button" className={ghostButtonClass} onClick={onDone}>
          Cancel
        </button>
        <button type="submit" className={buttonClass} disabled={save.isPending}>
          Save
        </button>
      </div>
    </form>
  );
}

function UnmatchedPanel() {
  const { data: me } = useMe();
  const unmatched = useUnmatched(
    me?.permissions.includes("attendance.view") ?? false,
  );
  return (
    <Panel title="Punches nobody owns">
      <p className="mb-3 text-sm text-ink-soft">
        These punches came from a badge that is not on any employee. Add the
        badge on the employee's page and the punches are attached to them
        automatically.
      </p>
      {unmatched.data?.length === 0 && (
        <p className="text-sm text-ink-soft">
          None. Every punch matched an employee.
        </p>
      )}
      <ul className="divide-y divide-line text-sm tabular-nums">
        {unmatched.data?.map((p) => (
          <li key={p.id} className="flex flex-wrap gap-x-4 py-2">
            <span className="font-medium">Badge {p.badge_id}</span>
            <span className="text-ink-soft">
              {dateClock(p.punched_at)} ({clock(p.punched_at)}), device{" "}
              {p.device_code}
            </span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
