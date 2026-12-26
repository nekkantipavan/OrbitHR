import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { App } from "./App";

type Handler = (url: string, init?: RequestInit) => { status?: number; body?: unknown };

function mockApi(handler: Handler) {
  const calls: { url: string; method: string }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      calls.push({ url, method: init?.method ?? "GET" });
      const { status = 200, body = {} } = handler(url, init);
      return new Response(status === 204 ? null : JSON.stringify(body), { status });
    }),
  );
  return calls;
}

function renderApp(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const me = { id: "u1", username: "hr", tenant: { id: "t1", code: "acme", name: "Acme Industries" }, permissions: ["people.view"] };
const person = (over = {}) => ({
  id: "p1", employee_code: "EMP-1", first_name: "Asha", last_name: "Rao", full_name: "Asha Rao",
  workforce_type: "employee", status: "active", joined_on: null,
  current_job: { designation: "Machine Operator", plant: "Main Plant", department: "Production", shift: { id: "s2", code: "MS", name: "Moon shift", colour: "#4a4fc4" }, rotation_pattern: null, rotation_start: null, valid_from: "2024-01-01" },
  ...over,
});

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = "csrftoken=; Max-Age=0";
});

it("sends a signed-out visitor to the sign-in page", async () => {
  mockApi(() => ({ status: 403, body: { detail: "Not authenticated" } }));
  renderApp("/employees");
  expect(await screen.findByRole("heading", { name: /sign in to orbithr/i })).toBeInTheDocument();
});

it("shows the server's message when sign-in fails", async () => {
  document.cookie = "csrftoken=abc";
  mockApi((url) =>
    url.endsWith("/auth/me")
      ? { status: 403, body: {} }
      : { status: 401, body: { detail: "Invalid company, username or password." } },
  );
  renderApp("/login");
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText(/company code/i), "acme");
  await user.type(screen.getByLabelText(/username/i), "hr");
  await user.type(screen.getByLabelText(/password/i), "wrong");
  await user.click(screen.getByRole("button", { name: /^sign in$/i }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Invalid company, username or password.");
});

it("signs in and lands on the employee list with shifts shown", async () => {
  document.cookie = "csrftoken=abc";
  let signedIn = false;
  mockApi((url, init) => {
    if (url.endsWith("/auth/login")) return ((signedIn = true), { body: me });
    if (url.endsWith("/auth/me")) return signedIn ? { body: me } : { status: 403 };
    if (url.includes("/people")) return { body: { count: 1, next: null, previous: null, results: [person()] } };
    throw new Error(`unexpected ${init?.method} ${url}`);
  });
  renderApp("/login");
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText(/company code/i), "acme");
  await user.type(screen.getByLabelText(/username/i), "hr");
  await user.type(screen.getByLabelText(/password/i), "secret-pass-1");
  await user.click(screen.getByRole("button", { name: /^sign in$/i }));
  expect(await screen.findByRole("heading", { name: "Employees" })).toBeInTheDocument();
  expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
  expect(screen.getByTitle("Moon shift")).toHaveTextContent("MS");
});

describe("employee list", () => {
  beforeEach(() => {
    document.cookie = "csrftoken=abc";
  });

  it("tells the user when a search finds nobody", async () => {
    mockApi((url) =>
      url.endsWith("/auth/me") ? { body: me } : { body: { count: 0, next: null, previous: null, results: [] } },
    );
    renderApp("/employees?q=zzz");
    expect(await screen.findByText(/no employee matches “zzz”/i)).toBeInTheDocument();
  });

  it("shows an error with a retry when loading fails", async () => {
    mockApi((url) => (url.endsWith("/auth/me") ? { body: me } : { status: 500, body: { detail: "Server error" } }));
    renderApp("/employees");
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load employees");
    expect(screen.getByRole("button", { name: /try again/i })).toBeInTheDocument();
  });

  it("explains when the user is not allowed to see employees", async () => {
    mockApi((url) => (url.endsWith("/auth/me") ? { body: me } : { status: 403, body: { detail: "No permission" } }));
    renderApp("/employees");
    expect(await screen.findByRole("alert")).toHaveTextContent("don't have permission to view employees");
    expect(screen.queryByRole("button", { name: /try again/i })).not.toBeInTheDocument();
  });

  it("opens the command palette with Ctrl+K and runs a search", async () => {
    const calls = mockApi((url) =>
      url.endsWith("/auth/me") ? { body: me } : { body: { count: 1, next: null, previous: null, results: [person()] } },
    );
    renderApp("/employees");
    await screen.findByText("Asha Rao");
    const user = userEvent.setup();
    await user.keyboard("{Control>}k{/Control}");
    await user.type(await screen.findByRole("combobox", { name: /command/i }), "rao{Enter}");
    await waitFor(() => expect(calls.some((c) => c.url.includes("search=rao"))).toBe(true));
  });
});

describe("employee detail", () => {
  const detail = person();
  const baseHandler =
    (permissions: string[], extra: Handler = () => ({ status: 404 })): Handler =>
    (url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions } };
      if (url.endsWith("/people/p1") && (init?.method ?? "GET") === "GET") return { body: detail };
      if (url.endsWith("/people/p1/contacts") && (init?.method ?? "GET") === "GET") return { body: [] };
      return extra(url, init);
    };

  beforeEach(() => {
    document.cookie = "csrftoken=abc";
  });

  it("hides statutory and bank sections from a user without the sensitive permission", async () => {
    mockApi(baseHandler(["people.view"]));
    renderApp("/employees/p1");
    expect(await screen.findByRole("heading", { name: "Asha Rao" })).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "Contacts" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Statutory numbers" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Bank accounts" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add contact" })).not.toBeInTheDocument();
  });

  it("saves statutory numbers and shows the server's validation message", async () => {
    const puts: unknown[] = [];
    mockApi(
      baseHandler(["people.view", "people.sensitive.view", "people.sensitive.manage"], (url, init) => {
        if (url.endsWith("/statutory") && init?.method === "PUT") {
          const body = JSON.parse(String(init.body));
          puts.push(body);
          return body.pan === "BAD"
            ? { status: 400, body: { pan: ["A PAN is 5 letters, 4 digits and 1 letter, like AAAPL1234C."] } }
            : { body: { pan: body.pan, uan: "", pf_number: "", esi_number: "" } };
        }
        if (url.endsWith("/statutory")) return { body: { pan: "", uan: "", pf_number: "", esi_number: "" } };
        if (url.endsWith("/bank-accounts")) return { body: [] };
        return { status: 404 };
      }),
    );
    renderApp("/employees/p1");
    const user = userEvent.setup();
    const pan = await screen.findByLabelText("PAN");
    await user.type(pan, "BAD");
    await user.click(screen.getByRole("button", { name: "Save numbers" }));
    expect(await screen.findByText(/5 letters, 4 digits/)).toBeInTheDocument();
    await user.clear(pan);
    await user.type(pan, "AAAPL1234C");
    await user.click(screen.getByRole("button", { name: "Save numbers" }));
    await waitFor(() => expect(puts).toHaveLength(2));
    expect(puts[1]).toEqual({ pan: "AAAPL1234C" });
  });

  it("shows bank accounts masked and sends the full number only when adding", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi(
      baseHandler(["people.view", "people.sensitive.view", "people.sensitive.manage"], (url, init) => {
        if (url.endsWith("/statutory")) return { body: { pan: "", uan: "", pf_number: "", esi_number: "" } };
        if (url.endsWith("/bank-accounts") && init?.method === "POST") {
          posts.push(JSON.parse(String(init.body)));
          return { status: 201, body: {} };
        }
        if (url.endsWith("/bank-accounts"))
          return {
            body: [{ id: "b1", holder_name: "Asha Rao", bank_name: "State Bank of India", account_number_masked: "XXXXXXXX3456", ifsc: "SBIN0001234", is_primary: true }],
          };
        return { status: 404 };
      }),
    );
    renderApp("/employees/p1");
    expect(await screen.findByText("XXXXXXXX3456")).toBeInTheDocument();
    expect(screen.queryByText("123456783456")).not.toBeInTheDocument();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Account holder"), "Asha Rao");
    await user.type(screen.getByLabelText("Bank name"), "SBI");
    await user.type(screen.getByLabelText("Account number"), "123456783456");
    await user.type(screen.getByLabelText("IFSC"), "SBIN0001234");
    await user.click(screen.getByRole("button", { name: "Add bank account" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0].account_number).toBe("123456783456");
  });

  it("lists documents with a download link and uploads a file as a multipart form", async () => {
    const uploads: FormData[] = [];
    mockApi(
      baseHandler(["people.view", "people.sensitive.view", "people.sensitive.manage"], (url, init) => {
        if (url.endsWith("/statutory")) return { body: { pan: "", uan: "", pf_number: "", esi_number: "" } };
        if (url.endsWith("/bank-accounts")) return { body: [] };
        if (url.endsWith("/documents") && init?.method === "POST") {
          uploads.push(init.body as FormData);
          return { status: 201, body: {} };
        }
        if (url.endsWith("/documents"))
          return {
            body: [{ id: "d1", doc_type: "offer_letter", title: "Offer letter", original_name: "o.pdf", content_type: "application/pdf", size: 2048, expires_on: "2020-01-01", is_expired: true, created_at: "2026-01-01T00:00:00Z" }],
          };
        return { status: 404 };
      }),
    );
    renderApp("/employees/p1");
    const link = await screen.findByRole("link", { name: "Offer letter" });
    expect(link).toHaveAttribute("href", "/api/v1/people/p1/documents/d1/download");
    expect(screen.getByText(/Expired 2020-01-01/)).toBeInTheDocument();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Title"), "PAN card");
    await user.upload(screen.getByLabelText(/^File/), new File(["%PDF-1.4"], "pan.pdf", { type: "application/pdf" }));
    await user.click(screen.getByRole("button", { name: "Upload document" }));
    await waitFor(() => expect(uploads).toHaveLength(1));
    expect(uploads[0].get("title")).toBe("PAN card");
    expect((uploads[0].get("file") as File).name).toBe("pan.pdf");
  });

  it("saves basic details, sending an empty date as null", async () => {
    const patches: Record<string, unknown>[] = [];
    mockApi(
      baseHandler(["people.view", "people.manage"], (url, init) => {
        if (url.endsWith("/people/p1") && init?.method === "PATCH") {
          patches.push(JSON.parse(String(init.body)));
          return { body: { ...detail, first_name: "Asha K" } };
        }
        return { status: 404 };
      }),
    );
    renderApp("/employees/p1");
    const user = userEvent.setup();
    const first = await screen.findByLabelText("First name");
    await user.clear(first);
    await user.type(first, "Asha K");
    await user.click(screen.getByRole("button", { name: "Save details" }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0].first_name).toBe("Asha K");
    expect(patches[0].date_of_birth).toBeNull();
    expect(await screen.findByRole("status")).toHaveTextContent("Saved");
  });

  it("changes the job with the chosen plant, department and date and shows the server's refusal", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi(
      baseHandler(["people.view", "people.manage", "org.view", "shifts.view"], (url, init) => {
        if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
        if (url.endsWith("/designations")) return { body: [{ id: "d1", name: "Shift In-charge" }] };
        if (url.endsWith("/shifts")) return { body: [{ id: "s2", code: "MS", name: "Moon shift", colour: "#4a4fc4", start_time: null, end_time: null, ends_next_day: false, is_active: true }] };
        if (url.endsWith("/rotation-patterns")) return { body: [] };
        if (url.endsWith("/org-units")) return { body: [{ id: "u1", code: "PRD", name: "Production", kind: "department", plant: "pl1", parent: null }] };
        if (url.endsWith("/employment") && init?.method === "POST") {
          posts.push(JSON.parse(String(init.body)));
          return { status: 400, body: { detail: "The new period must start after the current one began." } };
        }
        return { status: 404 };
      }),
    );
    renderApp("/employees/p1");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Effective from"), "2025-04-01");
    await user.selectOptions(screen.getByLabelText("Designation"), "d1");
    await user.selectOptions(screen.getByLabelText("Plant"), "pl1");
    await user.selectOptions(screen.getByLabelText("Department (optional)"), "u1");
    await user.selectOptions(screen.getByLabelText("Shift schedule"), "fixed");
    await user.selectOptions(screen.getByLabelText("Shift"), "s2");
    await user.click(screen.getByRole("button", { name: "Change job" }));
    expect(await screen.findByText(/must start after the current one began/)).toBeInTheDocument();
    expect(posts[0]).toEqual({ effective_from: "2025-04-01", designation: "d1", plant: "pl1", org_unit: "u1", shift: "s2" });
  });

  it("shows no edit forms to a user who may only view", async () => {
    mockApi(baseHandler(["people.view", "org.view"]));
    renderApp("/employees/p1");
    expect(await screen.findByRole("heading", { name: "Asha Rao" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Basic details" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Change job" })).not.toBeInTheDocument();
  });

  it("adds an emergency contact only after asking for a name", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi(
      baseHandler(["people.view", "people.manage"], (url, init) => {
        if (url.endsWith("/contacts") && init?.method === "POST") {
          posts.push(JSON.parse(String(init.body)));
          return { status: 201, body: {} };
        }
        return { status: 404 };
      }),
    );
    renderApp("/employees/p1");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Type"), "emergency");
    expect(screen.getByLabelText("Contact name")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Phone number"), "9876543210");
    await user.type(screen.getByLabelText("Contact name"), "Ravi");
    await user.click(screen.getByRole("button", { name: "Add contact" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toMatchObject({ kind: "emergency", contact_name: "Ravi", value: "9876543210" });
  });
});


describe("shifts and roster", () => {
  const shiftRow = (over = {}) => ({
    id: "s1", code: "SS", name: "Sun shift", colour: "#e0a100", start_time: null, end_time: null,
    ends_next_day: false, is_active: true, ...over,
  });
  const meWith = (permissions: string[]) => ({ ...me, permissions });

  beforeEach(() => {
    document.cookie = "csrftoken=abc";
  });

  it("lists shifts with their colour and 'Times not set', and adds a new shift", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["shifts.view", "shifts.manage", "people.view"]) };
      if (url.endsWith("/shifts") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: shiftRow({ id: "s9", code: "N1" }) };
      }
      if (url.endsWith("/shifts")) return { body: [shiftRow()] };
      if (url.endsWith("/rotation-patterns"))
        return { body: [{ id: "p1", name: "SS and MS swap weekly", is_active: true, step_shifts: [{ id: "s1", code: "SS", colour: "#e0a100" }] }] };
      return { status: 404 };
    });
    renderApp("/settings/shifts");
    expect(await screen.findByText("Sun shift")).toBeInTheDocument();
    expect(screen.getByText("Times not set")).toBeInTheDocument();
    expect(screen.getByText("SS and MS swap weekly")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.type(screen.getAllByLabelText("Code")[0], "N1");
    await user.type(screen.getAllByLabelText("Name")[0], "Night");
    await user.type(screen.getAllByLabelText("Starts at")[0], "22:00");
    await user.type(screen.getAllByLabelText("Ends at")[0], "06:00");
    await user.click(screen.getByRole("button", { name: "Add shift" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toMatchObject({ code: "N1", name: "Night", start_time: "22:00", end_time: "06:00" });
  });

  it("shows no edit controls to someone who may only view shifts", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["shifts.view"]) };
      if (url.endsWith("/shifts")) return { body: [shiftRow()] };
      if (url.endsWith("/rotation-patterns")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/settings/shifts");
    expect(await screen.findByText("Sun shift")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add shift" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit SS" })).not.toBeInTheDocument();
  });

  const rosterBody = {
    plant: { id: "pl1", name: "Main Plant" },
    week_start: "2025-01-06",
    days: ["2025-01-06", "2025-01-07", "2025-01-08", "2025-01-09", "2025-01-10", "2025-01-11", "2025-01-12"],
    shifts: [shiftRow(), shiftRow({ id: "s2", code: "MS", name: "Moon shift", colour: "#4a4fc4" })],
    rows: [
      {
        person: { id: "p1", employee_code: "EMP-1", name: "Asha Rao" },
        designation: "Operator",
        days: ["2025-01-06", "2025-01-07", "2025-01-08", "2025-01-09", "2025-01-10", "2025-01-11", "2025-01-12"].map((d, i) => ({
          date: d,
          shift: i === 3 ? null : { id: "s1", code: "SS", colour: "#e0a100" },
          source: i === 3 ? "override" : "rotation",
          in_plant: true,
        })),
      },
    ],
  };

  it("shows a week of shifts per person and sends a one-day change", async () => {
    const puts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["roster.view", "roster.manage", "org.view", "people.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (url.includes("/roster/overrides") && init?.method === "PUT") {
        puts.push(JSON.parse(String(init.body)));
        return { body: {} };
      }
      if (url.includes("/roster?plant=pl1")) return { body: rosterBody };
      return { status: 404 };
    });
    renderApp("/roster");
    expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
    expect(screen.getAllByTitle("SS")).toHaveLength(6);
    expect(screen.getByText("Off")).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Asha Rao, 2025-01-08" }));
    await user.selectOptions(screen.getByLabelText("Shift for Asha Rao, 2025-01-08"), "s2");
    await waitFor(() => expect(puts).toHaveLength(1));
    expect(puts[0]).toEqual({ person: "p1", date: "2025-01-08", shift: "s2" });
  });

  it("lets a view-only user read the roster but not change it", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["roster.view", "org.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (url.includes("/roster?plant=pl1")) return { body: rosterBody };
      return { status: 404 };
    });
    renderApp("/roster");
    expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Asha Rao, 2025-01-08" })).toBeDisabled();
  });
});
