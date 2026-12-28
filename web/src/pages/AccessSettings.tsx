import { useState, type FormEvent } from "react";
import {
  useAccessRoles,
  useCreateUser,
  useDeleteAccessRole,
  useMe,
  usePermissionCatalogue,
  usePlants,
  useOrgLists,
  useSetUserDepartments,
  useSetUserPlants,
  useResetMfa,
  useResetPassword,
  useSaveAccessRole,
  useUpdateUser,
  useUsers,
} from "../api/hooks";
import type { AccessRole, AccessUser, PermissionInfo } from "../api/types";
import { buttonClass, Field, FormError, ghostButtonClass, inputClass, Panel } from "../components/Form";
import { PageHeader, Pill, tdClass, thClass } from "../components/ui";

export function AccessSettings() {
  const { data: me } = useMe();
  const allowed = me?.permissions.includes("access.manage") ?? false;
  const users = useUsers(allowed);
  const roles = useAccessRoles(allowed);
  const catalogue = usePermissionCatalogue(allowed);
  if (me && !allowed)
    return (
      <p role="alert" className="text-sm">
        You do not have permission to manage users and roles.
      </p>
    );
  return (
    <div className="max-w-5xl space-y-5">
      <PageHeader
        title="Users and roles"
        subtitle="Who can sign in, and what each role lets them do. Access is closed by default: people see only what their roles allow."
      />
      <UsersPanel users={users.data ?? []} roles={roles.data ?? []} meId={me?.id ?? ""} />
      <RolesPanel roles={roles.data ?? []} catalogue={catalogue.data ?? []} />
    </div>
  );
}

function UsersPanel({ users, roles, meId }: { users: AccessUser[]; roles: AccessRole[]; meId: string }) {
  const [adding, setAdding] = useState(false);
  return (
    <Panel
      title={`Users (${users.length})`}
      action={
        <button type="button" className={ghostButtonClass} onClick={() => setAdding(!adding)}>
          {adding ? "Close" : "Add user"}
        </button>
      }
    >
      {adding && <AddUser roles={roles} onDone={() => setAdding(false)} />}
      <div className="mt-3 overflow-x-auto">
        <table className="w-full min-w-[40rem] text-left text-sm">
          <thead className="bg-wash">
            <tr>
              <th className={thClass}>Username</th>
              <th className={thClass}>Roles</th>
              <th className={thClass}>Status</th>
              <th className={thClass}>
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <UserRow key={u.id} user={u} roles={roles} isMe={u.id === meId} />
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}

function UserRow({ user, roles, isMe }: { user: AccessUser; roles: AccessRole[]; isMe: boolean }) {
  const update = useUpdateUser();
  const reset = useResetPassword();
  const resetMfa = useResetMfa();
  const [editing, setEditing] = useState(false);
  const [picked, setPicked] = useState<string[]>(user.roles);
  const [password, setPassword] = useState("");
  const [resetting, setResetting] = useState(false);
  const plants = usePlants();
  const setPlants = useSetUserPlants();
  const { units } = useOrgLists(true);
  const setDepartments = useSetUserDepartments();
  const [limitingDepartments, setLimitingDepartments] = useState(false);
  const [chosenDepartments, setChosenDepartments] = useState<string[]>(user.departments ?? []);
  const departmentNames = (user.departments ?? []).map((id) => units.find((u) => u.id === id)?.name ?? "Another department");
  const [limiting, setLimiting] = useState(false);
  const [chosen, setChosen] = useState<string[]>(user.plants ?? []);
  const plantNames = (user.plants ?? []).map((id) => plants.data?.find((p) => p.id === id)?.name ?? "Another plant");
  const error = update.error?.message ?? reset.error?.message ?? setPlants.error?.message ?? setDepartments.error?.message;
  const names = Object.fromEntries(roles.map((r) => [r.code, r.name]));
  return (
    <>
      <tr className="border-t border-line">
        <td className={tdClass}>
          <span className="font-semibold">{user.username}</span>
          {isMe && <span className="ml-2 text-xs text-ink-soft">(you)</span>}
          {user.email && <span className="block text-xs text-ink-soft">{user.email}</span>}
        </td>
        <td className={tdClass}>
          {user.roles.length === 0 ? (
            <span className="text-ink-soft">No roles</span>
          ) : (
            <span className="flex flex-wrap gap-1">
              {user.roles.map((c) => (
                <Pill key={c}>{names[c] ?? c}</Pill>
              ))}
            </span>
          )}
          {plantNames.length > 0 && <span className="mt-1 block text-xs text-ink-soft">Only {plantNames.join(", ")}</span>}
          {departmentNames.length > 0 && <span className="mt-1 block text-xs text-ink-soft">Only the {departmentNames.join(", ")} department</span>}
        </td>
        <td className={tdClass}>
          <Pill tone={user.is_active ? "good" : "soft"}>{user.is_active ? "Active" : "Switched off"}</Pill>
        </td>
        <td className={`${tdClass} space-x-3 whitespace-nowrap text-right`}>
          <button type="button" className="underline" onClick={() => setEditing(!editing)}>
            Roles<span className="sr-only"> for {user.username}</span>
          </button>
          {!isMe && (
            <button type="button" className="underline" onClick={() => setLimiting(!limiting)}>
              Plants<span className="sr-only"> for {user.username}</span>
            </button>
          )}
          {!isMe && (
            <button type="button" className="underline" onClick={() => setLimitingDepartments(!limitingDepartments)}>
              Departments<span className="sr-only"> for {user.username}</span>
            </button>
          )}
          <button type="button" className="underline" onClick={() => setResetting(!resetting)}>
            Reset password<span className="sr-only"> for {user.username}</span>
          </button>
          <button
            type="button"
            className="underline"
            onClick={() => {
              if (window.confirm(`Turn off two-step sign-in for ${user.username}? Use this when they lost their phone.`)) resetMfa.mutate(user.id);
            }}
          >
            Reset two-step<span className="sr-only"> for {user.username}</span>
          </button>
          {!isMe && (
            <button type="button" className="underline" onClick={() => update.mutate({ id: user.id, is_active: !user.is_active })}>
              {user.is_active ? "Switch off" : "Switch on"}
              <span className="sr-only"> {user.username}</span>
            </button>
          )}
        </td>
      </tr>
      {(editing || resetting || limiting || limitingDepartments || error) && (
        <tr>
          <td colSpan={4} className="bg-wash/60 px-4 py-3">
            {editing && (
              <div className="flex flex-wrap items-center gap-4 text-sm">
                {roles.map((r) => (
                  <label key={r.code} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={picked.includes(r.code)}
                      onChange={(e) => setPicked(e.target.checked ? [...picked, r.code] : picked.filter((c) => c !== r.code))}
                    />
                    {r.name}
                  </label>
                ))}
                <button
                  type="button"
                  className={buttonClass}
                  onClick={() => update.mutate({ id: user.id, roles: picked }, { onSuccess: () => setEditing(false) })}
                >
                  Save roles
                </button>
              </div>
            )}
            {limiting && (
              <div className="flex flex-wrap items-center gap-4 text-sm">
                <span className="text-ink-soft">Tick none for every plant.</span>
                {(plants.data ?? []).map((p) => (
                  <label key={p.id} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={chosen.includes(p.id)}
                      onChange={(e) => setChosen(e.target.checked ? [...chosen, p.id] : chosen.filter((x) => x !== p.id))}
                    />
                    {p.name}
                  </label>
                ))}
                <button
                  type="button"
                  className={buttonClass}
                  disabled={setPlants.isPending}
                  onClick={() => setPlants.mutate({ id: user.id, plants: chosen }, { onSuccess: () => setLimiting(false) })}
                >
                  Save plants
                </button>
              </div>
            )}
            {limitingDepartments && (
              <div className="flex flex-wrap items-center gap-4 text-sm">
                <span className="text-ink-soft">Tick none for every department. Sections and lines under a ticked department come with it.</span>
                {units
                  .filter((u) => u.kind === "department")
                  .map((u) => (
                    <label key={u.id} className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        checked={chosenDepartments.includes(u.id)}
                        onChange={(e) => setChosenDepartments(e.target.checked ? [...chosenDepartments, u.id] : chosenDepartments.filter((x) => x !== u.id))}
                      />
                      {u.name}
                    </label>
                  ))}
                <button
                  type="button"
                  className={buttonClass}
                  disabled={setDepartments.isPending}
                  onClick={() => setDepartments.mutate({ id: user.id, departments: chosenDepartments }, { onSuccess: () => setLimitingDepartments(false) })}
                >
                  Save departments
                </button>
              </div>
            )}
            {resetting && (
              <div className="flex flex-wrap items-end gap-3">
                <Field label={`New password for ${user.username}`}>
                  <input type="password" className={inputClass} value={password} onChange={(e) => setPassword(e.target.value)} />
                </Field>
                <button
                  type="button"
                  className={buttonClass}
                  onClick={() =>
                    reset.mutate(
                      { id: user.id, password },
                      {
                        onSuccess: () => {
                          setPassword("");
                          setResetting(false);
                        },
                      },
                    )
                  }
                >
                  Set password
                </button>
              </div>
            )}
            <FormError message={error} />
          </td>
        </tr>
      )}
    </>
  );
}

function AddUser({ roles, onDone }: { roles: AccessRole[]; onDone: () => void }) {
  const create = useCreateUser();
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate({ username, email, password, roles: picked }, { onSuccess: onDone });
  }
  return (
    <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-3" noValidate>
      <Field label="Username">
        <input className={inputClass} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="off" />
      </Field>
      <Field label="Email (optional)">
        <input className={inputClass} value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Field label="Starting password">
        <input type="password" className={inputClass} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" />
      </Field>
      <fieldset className="sm:col-span-3">
        <legend className="text-sm font-medium">Roles</legend>
        <div className="mt-1.5 flex flex-wrap gap-4 text-sm">
          {roles.map((r) => (
            <label key={r.code} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={picked.includes(r.code)}
                onChange={(e) => setPicked(e.target.checked ? [...picked, r.code] : picked.filter((c) => c !== r.code))}
              />
              {r.name}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="sm:col-span-3">
        <button type="submit" className={buttonClass} disabled={create.isPending}>
          Create user
        </button>
        <FormError message={create.error?.message} />
      </div>
    </form>
  );
}

function RolesPanel({ roles, catalogue }: { roles: AccessRole[]; catalogue: PermissionInfo[] }) {
  const [editing, setEditing] = useState<AccessRole | "new" | null>(null);
  return (
    <Panel
      title="Roles"
      action={
        <button type="button" className={ghostButtonClass} onClick={() => setEditing(editing === "new" ? null : "new")}>
          New role
        </button>
      }
    >
      <p className="mb-3 text-sm text-ink-soft">
        Built-in roles are fixed. Make your own role for a particular job, such as a payroll clerk who can view pay but not approve it.
      </p>
      {editing && (
        <RoleEditor key={editing === "new" ? "new" : editing.id} role={editing === "new" ? null : editing} catalogue={catalogue} onDone={() => setEditing(null)} />
      )}
      <ul className="divide-y divide-line text-sm">
        {roles.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span>
              <span className="font-medium">{r.name}</span>{" "}
              <span className="text-ink-soft">
                {r.is_system ? "built in, " : ""}
                {r.permissions.length} permissions
              </span>
            </span>
            {!r.is_system && (
              <button type="button" className="underline" onClick={() => setEditing(r)}>
                Edit<span className="sr-only"> {r.name}</span>
              </button>
            )}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function RoleEditor({ role, catalogue, onDone }: { role: AccessRole | null; catalogue: PermissionInfo[]; onDone: () => void }) {
  const save = useSaveAccessRole();
  const remove = useDeleteAccessRole();
  const [name, setName] = useState(role?.name ?? "");
  const [picked, setPicked] = useState<string[]>(role?.permissions ?? []);
  const groups = new Map<string, PermissionInfo[]>();
  for (const p of catalogue) groups.set(p.key.split(".")[0], [...(groups.get(p.key.split(".")[0]) ?? []), p]);
  return (
    <div className="mb-4 rounded-panel border border-line bg-wash/60 p-4">
      <Field label="Role name">
        <input className={inputClass} value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <div className="mt-3 grid gap-4 sm:grid-cols-2">
        {[...groups].map(([group, items]) => (
          <fieldset key={group}>
            <legend className="text-sm font-semibold capitalize">{group}</legend>
            {items.map((p) => (
              <label key={p.key} className="mt-1 flex items-start gap-2 text-sm">
                <input
                  type="checkbox"
                  className="mt-0.5"
                  checked={picked.includes(p.key)}
                  onChange={(e) => setPicked(e.target.checked ? [...picked, p.key] : picked.filter((k) => k !== p.key))}
                />
                {p.description}
              </label>
            ))}
          </fieldset>
        ))}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          type="button"
          className={buttonClass}
          disabled={save.isPending}
          onClick={() => save.mutate({ id: role?.id, name, permissions: picked }, { onSuccess: onDone })}
        >
          Save role
        </button>
        {role && (
          <button type="button" className={ghostButtonClass} onClick={() => remove.mutate(role.id, { onSuccess: onDone })}>
            Delete role
          </button>
        )}
        <button type="button" className="text-sm underline" onClick={onDone}>
          Cancel
        </button>
      </div>
      <FormError message={save.error?.message ?? remove.error?.message} />
    </div>
  );
}
