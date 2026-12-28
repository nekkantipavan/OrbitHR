import { ExportCsv } from "./components/ExportCsv";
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

it("signs in, lands on the dashboard, and the people list shows shifts", async () => {
  document.cookie = "csrftoken=abc";
  let signedIn = false;
  mockApi((url, init) => {
    if (url.endsWith("/auth/login")) return ((signedIn = true), { body: me });
    if (url.endsWith("/auth/me")) return signedIn ? { body: me } : { status: 403 };
    if (url.includes("/people")) return { body: { count: 1, next: null, previous: null, results: [person()] } };
    if (url.includes("/plants") || url.includes("/leave-requests") || url.includes("/payroll-runs")) return { body: [] };
    throw new Error(`unexpected ${init?.method} ${url}`);
  });
  renderApp("/login");
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText(/company code/i), "acme");
  await user.type(screen.getByLabelText(/username/i), "hr");
  await user.type(screen.getByLabelText(/password/i), "secret-pass-1");
  await user.click(screen.getByRole("button", { name: /^sign in$/i }));
  expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: "People" }));
  expect(await screen.findByRole("heading", { name: "People" })).toBeInTheDocument();
  expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
  expect(screen.getByTitle("Moon shift")).toHaveTextContent("MS");
});

describe("employee list", () => {
  beforeEach(() => {
    document.cookie = "csrftoken=abc";
  });

  it("shows each person's type and joining date", async () => {
    mockApi((url) =>
      url.endsWith("/auth/me")
        ? { body: me }
        : { body: { count: 1, next: null, previous: null, results: [person({ workforce_type: "contract_labour", joined_on: "2024-03-05" })] } },
    );
    renderApp("/employees");
    expect(await screen.findByText("Contract labour")).toBeInTheDocument();
    expect(screen.getByText("05 Mar 2024")).toBeInTheDocument();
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

  it("lets HR add a photo and shows nothing for a viewer", async () => {
    const puts: string[] = [];
    mockApi(
      baseHandler(["people.view", "people.manage"], (url, init) => {
        if (url.endsWith("/people/p1/photo") && init?.method === "PUT") {
          puts.push(url);
          return { body: { has_photo: true } };
        }
        return { status: 404 };
      }),
    );
    renderApp("/employees/p1");
    const input = await screen.findByLabelText(/Photo file for/);
    await userEvent.setup().upload(input, new File(["x"], "me.png", { type: "image/png" }));
    await waitFor(() => expect(puts).toHaveLength(1));
  });

  it("gives a viewer no photo controls", async () => {
    mockApi(baseHandler(["people.view"]));
    renderApp("/employees/p1");
    await screen.findByRole("heading", { name: /Asha/ });
    expect(screen.queryByLabelText(/Photo file for/)).not.toBeInTheDocument();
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
    renderApp("/employees/p1?tab=records");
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
    renderApp("/employees/p1?tab=records");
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
    renderApp("/employees/p1?tab=documents");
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

  it("adds an employee with their first job and opens their page", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi(
      baseHandler(["people.view", "people.manage", "org.view"], (url, init) => {
        if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
        if (url.endsWith("/designations")) return { body: [{ id: "d1", name: "Shift In-charge" }] };
        if (url.endsWith("/org-units")) return { body: [] };
        if (url.endsWith("/people") && init?.method === "POST") {
          posts.push(JSON.parse(String(init.body)));
          return { status: 201, body: person() };
        }
        return { status: 404 };
      }),
    );
    renderApp("/employees/new");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Employee code"), "E9");
    await user.type(screen.getByLabelText("First name"), "Neha");
    await user.selectOptions(screen.getByLabelText("Plant"), "pl1");
    await user.selectOptions(screen.getByLabelText("Designation"), "d1");
    await user.click(screen.getByRole("button", { name: "Add employee" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toMatchObject({ employee_code: "E9", first_name: "Neha", joined_on: null });
    expect(posts[0].job).toEqual({ designation: "d1", plant: "pl1", org_unit: null });
    expect(await screen.findByRole("heading", { name: "Asha Rao" })).toBeInTheDocument();
  });

  it("assigns assets from the employee profile and marks it returned", async () => {
    const posts: string[] = [];
    mockApi(
      baseHandler(["people.view", "assets.view", "assets.manage"], (url, init) => {
        if (url.endsWith("/people/p1")) return { body: person() };
        if (url.endsWith("/people/p1/assets") && init?.method === "POST") {
          posts.push(String(init.body));
          return { status: 201, body: {} };
        }
        if (url.endsWith("/people/p1/assets"))
          return {
            body: [
              { id: "i1", asset: { id: "a2", tag: "PH-009", kind: "Phone", make_model: "" }, issued_on: "2025-01-06", returned_on: null, note: "", condition_back: "" },
            ],
          };
        if (url.endsWith("/assets"))
          return { body: [{ id: "a1", tag: "LT-001", kind: "Laptop", make_model: "Dell", serial_no: "", notes: "", status: "in_stock", holder: null, issue_id: null }] };
        if (url.endsWith("/asset-issues/i1/return") && init?.method === "POST") {
          posts.push("return");
          return { body: {} };
        }
        return { status: 404 };
      }),
    );
    renderApp("/employees/p1");
    const user = userEvent.setup();
    await screen.findByRole("option", { name: /LT-001/ });
    await user.selectOptions(screen.getByLabelText("Or issue from stock"), "a1");
    await user.click(screen.getByRole("button", { name: "Issue" }));
    await waitFor(() => expect(posts[0]).toContain('"asset":"a1"'));
    await user.click(await screen.findByRole("button", { name: "Mark returned PH-009" }));
    await waitFor(() => expect(posts).toContain("return"));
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

  it("warns when the planned rest between two shifts is too short", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["roster.view", "attendance.view", "org.view", "people.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (url.includes("/attendance/roster-rest"))
        return { body: { required: 8, warnings: [{ person: { id: "p1", employee_code: "EMP-1", name: "Asha Rao" }, date: "2025-01-07", rest_hours: 0, required: 8 }] } };
      if (url.includes("/roster?plant=pl1")) return { body: rosterBody };
      return { status: 404 };
    });
    renderApp("/roster");
    const note = await screen.findByRole("status");
    expect(note).toHaveTextContent("Less than 8 hours of rest between shifts");
    expect(note).toHaveTextContent("Asha Rao on 2025-01-07: 0 hours");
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

describe("attendance", () => {
  const meWith = (permissions: string[]) => ({ ...me, permissions });
  const plants = { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
  const daily = {
    plant: { id: "pl1", name: "Main Plant" },
    date: "2025-01-06",
    summary: { present: 1, half_day: 0, absent: 0, off: 0, missing_punch: 1, not_processed: 0 },
    rows: [
      {
        person: { id: "p1", employee_code: "EMP-1", name: "Asha Rao" },
        designation: "Operator",
        status: "present",
        shift: { id: "s1", code: "GS", colour: "#5b6b78" },
        first_in: "2025-01-06T03:25:00Z",
        last_out: "2025-01-06T12:15:00Z",
        punch_count: 2,
        worked_minutes: 530,
        late_minutes: 0,
        early_out_minutes: 0,
        overtime_minutes: 50,
        regularised: false,
      },
      {
        person: { id: "p2", employee_code: "EMP-2", name: "Ravi Kumar" },
        designation: "Operator",
        status: "missing_punch",
        shift: { id: "s1", code: "GS", colour: "#5b6b78" },
        first_in: "2025-01-06T03:30:00Z",
        last_out: null,
        punch_count: 1,
        worked_minutes: 0,
        late_minutes: 0,
        early_out_minutes: 0,
        overtime_minutes: 0,
        regularised: false,
      },
    ],
  };

  beforeEach(() => {
    document.cookie = "csrftoken=abc";
  });

  it("shows each person's day in India time, with a count per status", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "org.view"]) };
      if (url.endsWith("/plants")) return plants;
      if (url.includes("/attendance?plant=pl1")) return { body: daily };
      return { status: 404 };
    });
    renderApp("/attendance");
    expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
    expect(screen.getByText("08:55")).toBeInTheDocument();
    expect(screen.getByText("17:45")).toBeInTheDocument();
    expect(screen.getByText("8h 50m")).toBeInTheDocument();
    expect(screen.getAllByText("Missing punch").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Work out this day" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Correct / })).not.toBeInTheDocument();
  });

  it("works out a day on request", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "attendance.manage", "org.view"]) };
      if (url.endsWith("/plants")) return plants;
      if (url.endsWith("/attendance/process")) {
        posts.push(JSON.parse(String(init?.body)));
        return { body: { date: "2025-01-06", people: 2 } };
      }
      if (url.includes("/attendance?plant=pl1")) return { body: daily };
      return { status: 404 };
    });
    renderApp("/attendance");
    const user = userEvent.setup();
    await screen.findByText("Asha Rao");
    await user.click(screen.getByRole("button", { name: "Work out this day" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Worked out 2 people");
    expect(posts[0]).toMatchObject({ plant: "pl1" });
  });

  it("sends a correction with India-time stamps and says it waits for approval", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "attendance.regularise", "org.view"]) };
      if (url.endsWith("/plants")) return plants;
      if (url.endsWith("/regularisations") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: {} };
      }
      if (url.includes("/attendance?plant=pl1")) return { body: daily };
      return { status: 404 };
    });
    renderApp("/attendance");
    const user = userEvent.setup();
    await screen.findByText("Ravi Kumar");
    await user.click(screen.getByRole("button", { name: "Correct EMP-2" }));
    expect(screen.getByLabelText("In time")).toHaveValue("09:00");
    await user.type(screen.getByLabelText("Out time"), "17:00");
    await user.type(screen.getByLabelText("Reason"), "Forgot to punch out");
    await user.click(screen.getByRole("button", { name: "Send for approval" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toMatchObject({
      person: "p2",
      reason: "Forgot to punch out",
      requested_in: expect.stringMatching(/T09:00:00\+05:30$/),
      requested_out: expect.stringMatching(/T17:00:00\+05:30$/),
    });
  });

  const correction = (over = {}) => ({
    id: "c1",
    person: { id: "p2", employee_code: "EMP-2", name: "Ravi Kumar" },
    date: "2025-01-06",
    requested_in: "2025-01-06T03:30:00Z",
    requested_out: "2025-01-06T11:30:00Z",
    reason: "Forgot to punch out",
    status: "pending",
    requested_by_id: "someone-else",
    decided_by_id: null,
    decided_at: null,
    decision_note: "",
    ...over,
  });

  it("lets an approver approve someone else's request", async () => {
    const posts: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "attendance.approve"]) };
      if (url.includes("/decide")) {
        posts.push({ url, body: JSON.parse(String(init?.body)) });
        return { body: correction({ status: "approved" }) };
      }
      if (url.includes("/regularisations")) return { body: [correction()] };
      return { status: 404 };
    });
    renderApp("/attendance/corrections");
    const user = userEvent.setup();
    expect(await screen.findByText("Forgot to punch out")).toBeInTheDocument();
    expect(screen.getByText(/09:00 to 17:00/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Note (optional)"), "Checked the gate log");
    await user.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0].url).toContain("/regularisations/c1/decide");
    expect(posts[0].body).toEqual({ decision: "approve", note: "Checked the gate log" });
  });

  it("does not offer to decide a request the signed-in user raised", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "attendance.approve"]) };
      if (url.includes("/regularisations")) return { body: [correction({ requested_by_id: "u1" })] };
      return { status: 404 };
    });
    renderApp("/attendance/corrections");
    expect(await screen.findByText(/someone else has to decide it/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("totals overtime for the range", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "org.view"]) };
      if (url.endsWith("/plants")) return plants;
      if (url.includes("/attendance/overtime?plant=pl1"))
        return {
          body: {
            plant: { id: "pl1", name: "Main Plant" },
            from: "2025-01-01",
            to: "2025-01-31",
            rows: [
              { person: { id: "p1", employee_code: "EMP-1", name: "Asha Rao" }, overtime_minutes: 150, days: 3 },
              { person: { id: "p2", employee_code: "EMP-2", name: "Ravi Kumar" }, overtime_minutes: 90, days: 2 },
            ],
          },
        };
      return { status: 404 };
    });
    renderApp("/attendance/overtime");
    expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
    expect(screen.getByText("2h 30m")).toBeInTheDocument();
    expect(screen.getByText("4h")).toBeInTheDocument(); // the total
  });

  it("edits the rules, lists devices with when they last reported, and adds a device", async () => {
    const posts: { url: string; method: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "attendance.manage", "org.view"]) };
      if (url.endsWith("/plants")) return plants;
      if (url.endsWith("/attendance/policy")) {
        if (init?.method === "PATCH") {
          posts.push({ url, method: "PATCH", body: JSON.parse(String(init.body)) });
          return { body: {} };
        }
        return { body: { grace_minutes: 10, half_day_minutes: 240, full_day_minutes: 480, overtime_after_minutes: 30 } };
      }
      if (url.endsWith("/devices") && init?.method === "POST") {
        posts.push({ url, method: "POST", body: JSON.parse(String(init.body)) });
        return { status: 201, body: {} };
      }
      if (url.endsWith("/devices"))
        return {
          body: [
            { id: "d1", code: "gate-1", name: "Main gate", plant: "pl1", plant_name: "Main Plant", is_active: true, last_seen_at: "2025-01-06T03:30:00Z" },
            { id: "d2", code: "gate-2", name: "Side gate", plant: "pl1", plant_name: "Main Plant", is_active: true, last_seen_at: null },
          ],
        };
      if (url.endsWith("/attendance/unmatched-punches"))
        return { body: [{ id: "x1", badge_id: "B-777", device_code: "gate-1", method: "rfid", punched_at: "2025-01-06T03:30:00Z" }] };
      return { status: 404 };
    });
    renderApp("/settings/attendance");
    const user = userEvent.setup();
    expect(await screen.findByText("Main gate")).toBeInTheDocument();
    expect(screen.getByText("Last punch 06 Jan, 09:00")).toBeInTheDocument();
    expect(screen.getByText("No punch received yet")).toBeInTheDocument();
    expect(screen.getByText("Badge B-777")).toBeInTheDocument();

    const grace = screen.getByLabelText("Grace period (minutes)");
    await user.clear(grace);
    await user.type(grace, "5");
    await user.click(screen.getByRole("button", { name: "Save rules" }));
    await waitFor(() => expect(posts.some((p) => p.method === "PATCH")).toBe(true));
    expect(posts.find((p) => p.method === "PATCH")?.body).toMatchObject({ grace_minutes: 5, full_day_minutes: 480 });

    await user.click(screen.getByRole("button", { name: "Add device" }));
    await user.type(await screen.findByLabelText("Device code"), "gate-3");
    await user.type(screen.getByLabelText("Device name"), "Stores gate");
    await user.selectOptions(screen.getByLabelText("Kind"), "rfid");
    await user.type(screen.getByLabelText("Location"), "Gate 2");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(posts.some((p) => p.method === "POST")).toBe(true));
    expect(posts.find((p) => p.method === "POST")?.body).toMatchObject({ code: "gate-3", name: "Stores gate", plant: "pl1", kind: "rfid", location: "Gate 2" });
  });

  it("shows settings read-only to someone who may only view", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "org.view"]) };
      if (url.endsWith("/plants")) return plants;
      if (url.endsWith("/attendance/policy"))
        return { body: { grace_minutes: 10, half_day_minutes: 240, full_day_minutes: 480, overtime_after_minutes: 30 } };
      if (url.endsWith("/devices")) return { body: [] };
      if (url.endsWith("/attendance/unmatched-punches")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/settings/attendance");
    expect(await screen.findByLabelText("Grace period (minutes)")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Save rules" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add device" })).not.toBeInTheDocument();
  });

  it("adds a badge on the employee's page", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view", "attendance.view", "attendance.manage"]) };
      if (url.endsWith("/people/p1/badges") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: {} };
      }
      if (url.endsWith("/people/p1/badges")) return { body: [{ id: "b1", badge_id: "B-E1", is_active: true, created_at: "2025-01-01T00:00:00Z" }] };
      if (url.endsWith("/people/p1")) return { body: person() };
      if (url.includes("/contacts")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/employees/p1?tab=attendance");
    const user = userEvent.setup();
    expect(await screen.findByText("B-E1")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Badge or card number"), "B-NEW");
    await user.click(screen.getByRole("button", { name: "Add badge" }));
    await waitFor(() => expect(posts).toEqual([{ badge_id: "B-NEW" }]));
  });
});

describe("leave", () => {
  const meWith = (permissions: string[]) => ({ ...me, permissions });
  const type = (over = {}) => ({ id: "t1", code: "CL", name: "Casual", is_paid: true, annual_days: "12.0", is_active: true, ...over });
  const request = (over = {}) => ({
    id: "r1",
    person: { id: "p1", employee_code: "EMP-1", name: "Asha Rao" },
    leave_type: { id: "t1", code: "CL", name: "Casual" },
    start_date: "2025-01-06",
    end_date: "2025-01-08",
    half_day: false,
    days: "3.0",
    reason: "Family function",
    status: "pending",
    requested_by_id: "someone-else",
    decided_by_id: null,
    decided_at: null,
    decision_note: "",
    ...over,
  });

  beforeEach(() => {
    document.cookie = "csrftoken=abc";
  });

  it("sends a request for a chosen employee and shows how many working days it uses", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["leave.view", "leave.request", "people.view"]) };
      if (url.includes("/people?")) return { body: { count: 1, next: null, previous: null, results: [person()] } };
      if (url.endsWith("/leave-types")) return { body: [type(), type({ id: "t2", code: "OLD", name: "Old type", is_active: false })] };
      if (url.includes("/leave-requests/preview")) return { body: { days: "2.0", year: 2025 } };
      if (url.endsWith("/leave-requests") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: request() };
      }
      if (url.includes("/leave-requests")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/leave");
    const user = userEvent.setup();
    await screen.findByText("No leave requests here.");
    await user.click(screen.getByRole("button", { name: "New leave request" }));
    await user.selectOptions(await screen.findByLabelText("Employee"), "p1");
    await user.selectOptions(screen.getByLabelText("Leave type"), "t1");
    expect(screen.queryByRole("option", { name: "Old type" })).not.toBeInTheDocument();
    expect(await screen.findByRole("status")).toHaveTextContent("uses 2.0 working days");
    await user.type(screen.getByLabelText("Reason"), "Family function");
    await user.click(screen.getByRole("button", { name: "Send request" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toMatchObject({ person: "p1", leave_type: "t1", half_day: false, reason: "Family function" });
  });

  it("lets an approver approve someone else's request with a note", async () => {
    const posts: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["leave.view", "leave.approve"]) };
      if (url.includes("/decide")) {
        posts.push({ url, body: JSON.parse(String(init?.body)) });
        return { body: request({ status: "approved" }) };
      }
      if (url.includes("/leave-requests")) return { body: [request()] };
      return { status: 404 };
    });
    renderApp("/leave");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: /Approvals/ }));
    expect(await screen.findByText(/Casual, 2025-01-06 to 2025-01-08, 3.0 days/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Note (optional)"), "Enjoy");
    await user.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0].url).toContain("/leave-requests/r1/decide");
    expect(posts[0].body).toEqual({ decision: "approve", note: "Enjoy" });
  });

  it("does not offer to decide a request the signed-in user raised, and lets them cancel it", async () => {
    const cancels: string[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["leave.view", "leave.approve", "leave.request"]) };
      if (url.includes("/cancel") && init?.method === "POST") {
        cancels.push(url);
        return { body: request({ status: "cancelled" }) };
      }
      if (url.includes("/people?")) return { body: { count: 0, next: null, previous: null, results: [] } };
      if (url.endsWith("/leave-types")) return { body: [] };
      if (url.includes("/leave-requests")) return { body: [request({ requested_by_id: "u1" })] };
      return { status: 404 };
    });
    renderApp("/leave");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: /Approvals/ }));
    expect(await screen.findByText(/someone else has to decide it/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Applied" }));
    await user.click(await screen.findByRole("button", { name: "Cancel request for EMP-1, 2025-01-06" }));
    await waitFor(() => expect(cancels).toHaveLength(1));
  });

  it("shows a view-only user the requests without any form or buttons", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["leave.view"]) };
      if (url.includes("/leave-requests")) return { body: [request()] };
      return { status: 404 };
    });
    renderApp("/leave");
    expect(await screen.findByText("Family function")).toBeInTheDocument();
    expect(screen.queryByText("New leave request")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Cancel request/ })).not.toBeInTheDocument();
  });

  it("adds a leave type with no limit", async () => {
    const posts: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["leave.view", "leave.manage", "org.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (init?.method === "POST") {
        posts.push({ url, body: JSON.parse(String(init.body)) });
        return { status: 201, body: {} };
      }
      if (url.endsWith("/leave-types")) return { body: [type()] };
      return { status: 404 };
    });
    renderApp("/settings/leave");
    const user = userEvent.setup();
    expect(await screen.findByText(/12.0 days a year/)).toBeInTheDocument();

    await user.type(screen.getByLabelText("Type code"), "LOP");
    await user.type(screen.getByLabelText("Type name"), "Loss of pay");
    await user.click(screen.getByLabelText("Paid leave"));
    await user.click(screen.getByRole("button", { name: "Add leave type" }));
    await waitFor(() => expect(posts.some((p) => p.url.endsWith("/leave-types"))).toBe(true));
    expect(posts.find((p) => p.url.endsWith("/leave-types"))?.body).toEqual({ code: "LOP", name: "Loss of pay", annual_days: null, is_paid: false });
  });

  it("sets a leave type to earn one twelfth each month", async () => {
    const patches: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["leave.view", "leave.manage", "org.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (init?.method === "PATCH") {
        patches.push(JSON.parse(String(init.body)));
        return { body: {} };
      }
      if (url.endsWith("/leave-types")) return { body: [type()] };
      return { status: 404 };
    });
    renderApp("/settings/leave");
    const user = userEvent.setup();
    await screen.findByText(/12.0 days a year/);
    await user.click(screen.getByText(/Rules for/));
    await user.selectOptions(screen.getByLabelText("When days are earned"), "monthly");
    await user.click(screen.getByRole("button", { name: /Save rules for/ }));
    await waitFor(() => expect(patches).toHaveLength(1));
    expect(patches[0]).toMatchObject({ accrual: "monthly" });
  });

  it("limits a user to chosen plants", async () => {
    const calls: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["access.manage", "org.view"]) };
      if (url.endsWith("/users/u2/plants")) {
        calls.push(JSON.parse(String(init?.body)));
        return { body: { plants: ["p1"] } };
      }
      if (url.endsWith("/users")) return { body: [{ id: "u2", username: "asha", email: "", is_active: true, person_id: null, roles: [], plants: [] }] };
      if (url.endsWith("/plants")) return { body: [{ id: "p1", code: "P1", name: "Main Plant", state: "Telangana" }] };
      if (url.endsWith("/roles") || url.endsWith("/permissions")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/settings/access");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^Plants\s*for\s*asha$/ }));
    await user.click(await screen.findByLabelText("Main Plant"));
    await user.click(screen.getByRole("button", { name: "Save plants" }));
    await waitFor(() => expect(calls).toEqual([{ plants: ["p1"] }]));
  });

  it("lists users and roles, adds a user and builds a custom role", async () => {
    const calls: { method: string; url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["access.manage"]) };
      if (init?.method && init.method !== "GET") {
        calls.push({ method: init.method, url, body: init.body ? JSON.parse(String(init.body)) : undefined });
        return { status: 201, body: {} };
      }
      if (url.endsWith("/users")) return { body: [{ id: "u1", username: "hr", email: "", is_active: true, person_id: null, roles: ["hr_admin"] }, { id: "u2", username: "asha", email: "asha@example.com", is_active: false, person_id: null, roles: [] }] };
      if (url.endsWith("/roles")) return { body: [{ id: "r1", code: "hr_admin", name: "HR administrator", is_system: true, permissions: ["people.view"] }, { id: "r2", code: "viewer", name: "Viewer", is_system: true, permissions: [] }] };
      if (url.endsWith("/permissions")) return { body: [{ key: "payroll.view", description: "View payroll" }, { key: "people.view", description: "View employees" }] };
      return { status: 404 };
    });
    renderApp("/settings/access");
    const user = userEvent.setup();
    expect(await screen.findByText("asha", { selector: "span.font-semibold" })).toBeInTheDocument();
    expect(screen.getByText("Switched off")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Switch off hr/ })).not.toBeInTheDocument(); // not your own login

    await user.click(screen.getByRole("button", { name: "Add user" }));
    await user.type(screen.getByLabelText("Username"), "newbie");
    await user.type(screen.getByLabelText("Starting password"), "Plant-Floor-2026!");
    await user.click(screen.getByLabelText("Viewer"));
    await user.click(screen.getByRole("button", { name: "Create user" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/users"))).toBe(true));
    expect(calls.find((c) => c.url.endsWith("/users"))?.body).toEqual({ username: "newbie", email: "", password: "Plant-Floor-2026!", roles: ["viewer"] });

    await user.click(screen.getByRole("button", { name: "New role" }));
    await user.type(screen.getByLabelText("Role name"), "Payroll clerk");
    await user.click(screen.getByLabelText("View payroll"));
    await user.click(screen.getByRole("button", { name: "Save role" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/roles"))).toBe(true));
    expect(calls.find((c) => c.url.endsWith("/roles"))?.body).toEqual({ name: "Payroll clerk", permissions: ["payroll.view"] });
  });

  it("refuses the users page to someone who cannot manage access", async () => {
    mockApi((url) => (url.endsWith("/auth/me") ? { body: meWith(["people.view"]) } : { status: 403 }));
    renderApp("/settings/access");
    expect(await screen.findByText(/do not have permission to manage users and roles/)).toBeInTheDocument();
  });

  it("shows the month's holidays on a calendar and adds one for every plant", async () => {
    const today = new Date();
    const thisMonthDay = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-15`;
    const posts: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["leave.view", "leave.manage", "org.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (init?.method === "POST") {
        posts.push({ url, body: JSON.parse(String(init.body)) });
        return { status: 201, body: {} };
      }
      if (url.includes("/holidays")) return { body: [{ id: "h1", date: thisMonthDay, name: "Founders Day", plant: null, plant_name: null }] };
      return { status: 404 };
    });
    renderApp("/holidays");
    const user = userEvent.setup();
    expect(await screen.findByText("Founders Day", { selector: "p" })).toBeInTheDocument();
    expect(screen.getByRole("complementary", { name: "Holidays this month" })).toHaveTextContent("Founders Day");
    expect(screen.getByRole("gridcell", { name: thisMonthDay })).toHaveTextContent("Founders Day");
    expect(screen.getByText(/All plants/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Add holiday" }));
    await user.type(screen.getByLabelText("Holiday name"), "Independence Day");
    await user.clear(screen.getByLabelText("Holiday date"));
    await user.type(screen.getByLabelText("Holiday date"), "2025-08-15");
    await user.click(screen.getByRole("button", { name: "Save holiday" }));
    await waitFor(() => expect(posts.some((p) => p.url.endsWith("/holidays"))).toBe(true));
    expect(posts.find((p) => p.url.endsWith("/holidays"))?.body).toEqual({ date: "2025-08-15", name: "Independence Day", plant: null });
  });

  it("shows the attendance report totals per person for a plant", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "org.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (url.includes("/attendance/report"))
        return {
          body: {
            plant: { id: "pl1", name: "Main Plant" },
            from: "2026-12-01",
            to: "2026-12-31",
            days: 31,
            totals: { present: 20, absent: 2, staff: 1, marked: 22, late_days: 3, late_minutes: 45 },
            rows: [
              { person: { id: "p1", employee_code: "EMP-0001", name: "Asha Rao" }, present: 20, half_day: 0, absent: 2, off: 0, missing_punch: 0, leave: 0, holiday: 0, marked: 22, late_days: 3, late_minutes: 45 },
            ],
          },
        };
      return { status: 404 };
    });
    renderApp("/attendance/report");
    expect(await screen.findByText("Asha Rao")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Reports" })).toBeInTheDocument();
  });

  it("asks to choose an employee before showing a month on the attendance calendar", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "people.view"]) };
      if (url.includes("/people")) return { body: { count: 0, results: [] } };
      return { status: 404 };
    });
    renderApp("/attendance/calendar");
    expect(await screen.findByText("Choose an employee", { selector: "h2, h3, p" })).toBeInTheDocument();
  });

  it("shows holidays read-only to someone who may only view", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["leave.view"]) };
      if (url.endsWith("/plants")) return { body: [] };
      if (url.includes("/holidays")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/holidays");
    expect(await screen.findByText("No holidays this month")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add holiday" })).not.toBeInTheDocument();
  });

  it("shows leave settings read-only to someone who may only view", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["leave.view", "org.view"]) };
      if (url.endsWith("/plants")) return { body: [] };
      if (url.endsWith("/leave-types")) return { body: [type()] };
      if (url.includes("/holidays")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/settings/leave");
    expect(await screen.findByText("Casual")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add leave type" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add holiday" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Stop using CL" })).not.toBeInTheDocument();
  });

  it("shows leave balances on the employee page", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view", "leave.view"]) };
      if (url.endsWith("/people/p1/leave-balances"))
        return {
          body: [
            { leave_type: { id: "t1", code: "CL", name: "Casual" }, quota: "12.0", used: "2.0", pending: "1.0", remaining: "9.0" },
            { leave_type: { id: "t3", code: "LOP", name: "Loss of pay" }, quota: null, used: "0.0", pending: "0.0", remaining: null },
          ],
        };
      if (url.endsWith("/people/p1")) return { body: person() };
      if (url.includes("/contacts")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/employees/p1?tab=leave");
    expect(await screen.findByText(/9.0 left of 12.0, 2.0 taken, 1.0 waiting/)).toBeInTheDocument();
    expect(screen.getByText(/No yearly limit, 0.0 taken/)).toBeInTheDocument();
  });
});

describe("payroll", () => {
  const meWith = (permissions: string[]) => ({ ...me, permissions });
  const plants = [{ id: "pl1", code: "P1", name: "Main Plant", state: "Telangana" }];
  const slipRow = (over = {}) => ({
    id: "s1",
    person: { id: "p1", employee_code: "EMP-1", name: "Asha Rao" },
    paid_days: "28.0", lop_days: "3.0", gross: "1445200.00", deductions: "1710.00", net: "1443490.00", employer_cost: "1960.00", warnings: 0,
    ...over,
  });
  const run = (over = {}) => ({
    id: "r1", year: 2025, month: 1, plant: { id: "pl1", name: "Main Plant" }, status: "draft",
    created_by_id: "someone", generated_by_id: "someone", generated_at: "2025-02-01T10:00:00Z", approved_by_id: null, approved_at: null,
    summary: { payslips: 1, gross: "1445200.00", net: "1443490.00", no_salary: [], unresolved: 0, missing_rules: [] },
    ...over,
  });

  beforeEach(() => {
    document.cookie = "csrftoken=abc";
  });

  it("creates a payroll run for a plant and month and lists runs with their state", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["payroll.view", "payroll.manage", "org.view"]) };
      if (url.endsWith("/plants")) return { body: plants };
      if (url.endsWith("/payroll-runs") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: run() };
      }
      if (url.endsWith("/payroll-runs")) return { body: [run({ generated_at: null, summary: {} }), run({ id: "r0", month: 12, year: 2024, status: "approved" })] };
      return { status: 404 };
    });
    renderApp("/payroll");
    const user = userEvent.setup();
    expect(await screen.findByRole("link", { name: "January 2025, Main Plant" })).toBeInTheDocument();
    expect(screen.getByText("Not built yet")).toBeInTheDocument();
    expect(screen.getByText("Approved")).toBeInTheDocument();
    await screen.findByRole("option", { name: "Main Plant" });
    await user.clear(screen.getByLabelText("Month"));
    await user.type(screen.getByLabelText("Month"), "2025-01");
    await user.click(screen.getByRole("button", { name: "Create run" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toEqual({ year: 2025, month: 1, plant: "pl1" });
  });

  it("builds a run accepting unsettled days and shows the payslips in rupees", async () => {
    const builds: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["payroll.view", "payroll.manage"]) };
      if (url.endsWith("/payroll-runs/r1/generate")) {
        builds.push(JSON.parse(String(init?.body)));
        return { body: run() };
      }
      if (url.endsWith("/payroll-runs/r1")) return { body: { ...run({ summary: { payslips: 1, gross: "1445200.00", net: "1443490.00", no_salary: ["EMP-9"], unresolved: 1, missing_rules: ["pt"] } }), payslips: [slipRow()] } };
      return { status: 404 };
    });
    renderApp("/payroll/r1");
    const user = userEvent.setup();
    expect(await screen.findByRole("heading", { name: "January 2025, Main Plant" })).toBeInTheDocument();
    expect(screen.getByText("₹14,45,200.00", { selector: "td" })).toBeInTheDocument();
    expect(screen.getByText(/No salary is set for: EMP-9/)).toBeInTheDocument();
    expect(screen.getByText(/No rule is in force this month for: Professional Tax/)).toBeInTheDocument();
    await user.click(screen.getByLabelText("Accept unsettled days as unpaid"));
    await user.click(screen.getByRole("button", { name: "Build again" }));
    await waitFor(() => expect(builds).toHaveLength(1));
    expect(builds[0]).toEqual({ allow_unresolved: true });
    expect(screen.queryByRole("button", { name: "Approve run" })).not.toBeInTheDocument(); // no approve permission
  });

  it("offers approval to someone who did not prepare the run, and not to the person who did", async () => {
    const approvals: string[] = [];
    const make = (preparedBy: string) =>
      mockApi((url, init) => {
        if (url.endsWith("/auth/me")) return { body: meWith(["payroll.view", "payroll.approve"]) };
        if (url.endsWith("/approve") && init?.method === "POST") {
          approvals.push(url);
          return { body: run({ status: "approved" }) };
        }
        if (url.endsWith("/payroll-runs/r1")) return { body: { ...run({ created_by_id: preparedBy, generated_by_id: preparedBy }), payslips: [slipRow()] } };
        return { status: 404 };
      });

    make("u1"); // the signed-in user prepared it
    const first = renderApp("/payroll/r1");
    expect(await screen.findByText(/someone else has to approve it/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve run" })).not.toBeInTheDocument();
    first.unmount();

    make("someone-else");
    renderApp("/payroll/r1");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Approve run" }));
    await waitFor(() => expect(approvals).toHaveLength(1));
  });

  it("shows a payslip with earnings, deductions, net pay and the warnings", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["payroll.view"]) };
      if (url.endsWith("/payslips/s1"))
        return {
          body: {
            ...slipRow({ gross: "16000.00", deductions: "1710.00", net: "14290.00" }),
            run: run(), days_in_month: 31,
            snapshot: { warnings: ["No Professional Tax rule for Telangana, so none was worked out."], unresolved_days: ["2025-01-10"], rules: {} },
            lines: [
              { code: "BASIC", name: "Basic", kind: "earning", amount: "12000.00", basis: "Fixed" },
              { code: "PF_EE", name: "Provident Fund (employee)", kind: "deduction", amount: "1440.00", basis: "12% of 12000" },
              { code: "PF_ER", name: "Provident Fund (employer)", kind: "employer", amount: "1440.00", basis: "" },
            ],
          },
        };
      return { status: 404 };
    });
    renderApp("/payroll/payslips/s1");
    expect(await screen.findByRole("heading", { name: "Payslip for Asha Rao, January 2025" })).toBeInTheDocument();
    expect(screen.getByText("Net pay ₹14,290.00")).toBeInTheDocument();
    expect(screen.getByText("Gross ₹16,000.00")).toBeInTheDocument();
    expect(screen.getByText("Provident Fund (employee)")).toBeInTheDocument();
    expect(screen.getByText(/Paid by the employer on top/)).toBeInTheDocument();
    expect(screen.getByText(/No Professional Tax rule for Telangana/)).toBeInTheDocument();
    expect(screen.getByText(/Unsettled days counted as unpaid: 2025-01-10/)).toBeInTheDocument();
  });

  it("offers PDF downloads only once a run is approved", async () => {
    const make = (status: string) =>
      mockApi((url) => {
        if (url.endsWith("/auth/me")) return { body: meWith(["payroll.view"]) };
        if (url.endsWith("/payroll-runs/r1")) return { body: { ...run({ status }), payslips: [slipRow()] } };
        return { status: 404 };
      });
    make("draft");
    const draft = renderApp("/payroll/r1");
    expect(await screen.findByText("Draft", { selector: "span" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Download all payslips/ })).not.toBeInTheDocument();
    draft.unmount();

    make("approved");
    renderApp("/payroll/r1");
    expect(await screen.findByRole("link", { name: "Download all payslips (PDF)" })).toHaveAttribute("href", "/api/v1/payroll-runs/r1/payslips.pdf");
  });

  it("shows the bank file for an approved run, with who is left out, only to people who may see bank details", async () => {
    const make = (perms: string[]) =>
      mockApi((url) => {
        if (url.endsWith("/auth/me")) return { body: meWith(perms) };
        if (url.endsWith("/payroll-runs/r1")) return { body: { ...run({ status: "approved" }), payslips: [slipRow()] } };
        if (url.endsWith("/return-files")) return { body: { pf: { count: 3, skipped: [{ employee_code: "EMP-4", reason: "No UAN on file" }] }, esi: { count: 0, skipped: [] } } };
        if (url.endsWith("/bank-advice")) return { body: { count: 2, total: "21000.00", skipped: [{ employee_code: "EMP-9", reason: "No bank account on file" }] } };
        return { status: 404 };
      });
    make(["payroll.view"]);
    const without = renderApp("/payroll/r1");
    expect(await screen.findByText("Approved", { selector: "span" })).toBeInTheDocument();
    expect(screen.queryByText("Bank transfer file")).not.toBeInTheDocument();
    without.unmount();

    make(["payroll.view", "people.sensitive.view"]);
    renderApp("/payroll/r1");
    expect(await screen.findByText(/2 people to pay, ₹21,000.00 in total/)).toBeInTheDocument();
    expect(screen.getByText(/EMP-9: No bank account on file/)).toBeInTheDocument();
    expect(await screen.findByText(/Provident Fund \(ECR text file\): 3 people/)).toBeInTheDocument();
    expect(screen.getByText(/EMP-4: No UAN on file/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download pf-ecr.txt" })).toHaveAttribute("href", "/api/v1/payroll-runs/r1/pf-ecr.txt");
    expect(screen.queryByRole("link", { name: "Download esi-return.csv" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download bank file (CSV)" })).toHaveAttribute("href", "/api/v1/payroll-runs/r1/bank-advice.csv");
  });

  it("shows loans on the employee page and adds one", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view", "payroll.view", "payroll.manage"]) };
      if (url.endsWith("/people/p1/loans") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: {} };
      }
      if (url.endsWith("/people/p1/loans"))
        return { body: [{ id: "l1", amount: "5000.00", instalment: "1000.00", starts_on: "2025-01-01", note: "Festival advance", recovered: "1000.00", outstanding: "4000.00", status: "active" }] };
      if (url.endsWith("/people/p1")) return { body: person() };
      return { body: [] };
    });
    renderApp("/employees/p1?tab=payroll");
    const user = userEvent.setup();
    expect(await screen.findByText(/₹4,000.00 left/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Loan amount"), "8000");
    await user.type(screen.getByLabelText("Monthly instalment"), "2000");
    await user.type(screen.getByLabelText("First deduction in"), "2025-03");
    await user.click(screen.getByRole("button", { name: "Add loan" }));
    await waitFor(() => expect(posts).toEqual([{ amount: "8000", instalment: "2000", starts_on: "2025-03-01", note: "" }]));
  });

  it("shows bonus and gratuity for a plant", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["payroll.view", "org.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (url.includes("/payroll-reports/bonus")) return { body: { total: "583.00", rows: [{ employee_code: "EMP-1", name: "Asha Rao", days: "31.0", wage: "7000.00", bonus: "583.00" }] } };
      if (url.includes("/payroll-reports/gratuity")) return { body: { total: "0.00", rows: [{ employee_code: "EMP-1", name: "Asha Rao", joined: "2024-01-01", years: 1, eligible: false, wage: "12000.00", amount: "0.00" }] } };
      return { status: 404 };
    });
    renderApp("/payroll/reports");
    const user = userEvent.setup();
    expect(await screen.findByText("₹583.00", { selector: "td" })).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Gratuity" }));
    expect(await screen.findByText("Not yet eligible")).toBeInTheDocument();
  });

  it("adds an income tax rule with rate slabs", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["payroll.view", "payroll.manage"]) };
      if (init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: {} };
      }
      if (url.endsWith("/pay-components") || url.endsWith("/statutory-rules")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/settings/payroll");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Rule"), "tds");
    await user.type(screen.getByLabelText("Effective from (first of a month)"), "2025-04-01");
    await user.type(screen.getByLabelText("Standard deduction (a year)"), "75000");
    await user.type(screen.getByLabelText("No tax up to taxable income of"), "500000");
    await user.type(screen.getByLabelText("Cess (%)"), "4");
    await user.type(screen.getByLabelText(/Slabs, one per line/), "0, 400000, 0{enter}400000, , 5");
    await user.click(screen.getByRole("button", { name: "Add rule version" }));
    await waitFor(() =>
      expect(posts).toEqual([
        { kind: "tds", state: "", effective_from: "2025-04-01", rules: { standard_deduction: "75000", rebate_limit: "500000", cess_rate: "4", slabs: [{ from: 0, to: 400000, rate: 0 }, { from: 400000, to: null, rate: 5 }] } },
      ]),
    );
  });

  it("changes your own password and catches a mistyped one", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith([]) };
      if (url.endsWith("/auth/password")) {
        posts.push(JSON.parse(String(init?.body)));
        return { status: 204 };
      }
      return { status: 404 };
    });
    renderApp("/account");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Current password"), "old-pass-123");
    await user.type(screen.getByLabelText("New password"), "Plant-Floor-2026!");
    await user.type(screen.getByLabelText("New password again"), "Plant-Floor-2027!");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(screen.getByText("The two new passwords are not the same.")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("New password again"));
    await user.type(screen.getByLabelText("New password again"), "Plant-Floor-2026!");
    await user.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText("Password changed.")).toBeInTheDocument();
    expect(posts).toEqual([{ current_password: "old-pass-123", new_password: "Plant-Floor-2026!" }]);
  });

  it("shows the org chart of a plant", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view", "org.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (url.includes("/org-chart")) return { body: { total: 1, unassigned: [], units: [{ id: "u1", name: "Production", kind: "department", parent: null, people: [{ id: "p1", employee_code: "EMP-1", name: "Asha Rao", designation: "Machine Operator" }] }] } };
      return { status: 404 };
    });
    renderApp("/org-chart");
    expect(await screen.findByRole("link", { name: "Asha Rao" })).toHaveAttribute("href", "/employees/p1");
  });

  it("records an exit only after a second press", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view", "people.manage"]) };
      if (url.endsWith("/people/p1/exit")) {
        posts.push(JSON.parse(String(init?.body)));
        return { body: {} };
      }
      if (url.endsWith("/people/p1")) return { body: person() };
      return { body: [] };
    });
    renderApp("/employees/p1");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Last working day"), "2025-01-15");
    await user.click(screen.getByRole("button", { name: "Record exit" }));
    expect(posts).toEqual([]);
    await user.click(screen.getByRole("button", { name: "Confirm exit" }));
    await waitFor(() => expect(posts).toEqual([{ last_working_day: "2025-01-15" }]));
  });

  it("lists what is waiting for approval", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view"]) };
      if (url.endsWith("/approvals")) return { body: { count: 1, items: [{ kind: "leave", id: "x1", who: "E1 Asha", summary: "Leave 2025-01-07 to 2025-01-07", link: "/leave" }] } };
      return { status: 404 };
    });
    renderApp("/approvals");
    expect(await screen.findByText("E1 Asha")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open/ })).toHaveAttribute("href", "/leave");
  });

  it("approves a claim someone else entered", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["expenses.view", "expenses.approve"]) };
      if (url.endsWith("/expense-claims/c1/decide")) {
        posts.push(JSON.parse(String(init?.body)));
        return { body: {} };
      }
      if (url.endsWith("/expense-claims")) return { body: [{ id: "c1", person: { id: "p1", employee_code: "E1", name: "Asha" }, spent_on: "2025-01-10", category: "Travel", amount: "450.00", description: "", status: "pending", requested_by_id: "someone" }] };
      return { status: 404 };
    });
    renderApp("/expenses");
    await userEvent.setup().click(await screen.findByRole("button", { name: "Approve" }));
    await waitFor(() => expect(posts).toEqual([{ decision: "approve" }]));
  });

  it("attaches a certificate to a training attendance row", async () => {
    const uploads: string[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["training.view", "training.manage"]) };
      if (url.endsWith("/training-attendance/t1/certificate") && init?.method === "POST") {
        uploads.push("file");
        return { body: {} };
      }
      if (url.endsWith("/training-attendance")) return { body: [{ id: "t1", who: "E1 Asha", session_title: "Fire safety", completed: true, has_certificate: false }, { id: "t2", who: "E2 Ravi", session_title: "Fire safety", completed: true, has_certificate: true }] };
      return { body: [] };
    });
    renderApp("/training");
    const user = userEvent.setup();
    const link = await screen.findByRole("link", { name: "Certificate" });
    expect(link).toHaveAttribute("href", "/api/v1/training-attendance/t2/certificate");
    const inputs = document.querySelectorAll<HTMLInputElement>('input[type="file"]');
    await user.upload(inputs[0], new File(["%PDF-1.4"], "c.pdf", { type: "application/pdf" }));
    await waitFor(() => expect(uploads).toEqual(["file"]));
  });

  it("attaches a receipt to a pending claim and links the one already there", async () => {
    const uploads: string[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["expenses.view", "expenses.request"]) };
      if (url.endsWith("/expense-claims/c1/receipt") && init?.method === "POST") {
        uploads.push((init.body as FormData).get("file") instanceof File ? "file" : "none");
        return { body: {} };
      }
      if (url.endsWith("/expense-claims")) {
        const base = { person: { id: "p1", employee_code: "E1", name: "Asha" }, spent_on: "2025-01-10", category: "Travel", amount: "450.00", description: "", status: "pending", requested_by_id: "someone" };
        return { body: [{ ...base, id: "c1" }, { ...base, id: "c2", has_receipt: true, receipt_name: "bill.pdf" }] };
      }
      return { body: { count: 0, next: null, previous: null, results: [] } };
    });
    renderApp("/expenses");
    const user = userEvent.setup();
    await screen.findByRole("link", { name: "Receipt" });
    expect(screen.getByRole("link", { name: "Receipt" })).toHaveAttribute("href", "/api/v1/expense-claims/c2/receipt");
    const inputs = document.querySelectorAll<HTMLInputElement>('input[type="file"]');
    expect(inputs).toHaveLength(2);
    await user.upload(inputs[0], new File(["%PDF-1.4"], "bill.pdf", { type: "application/pdf" }));
    await waitFor(() => expect(uploads).toEqual(["file"]));
  });

  it("adds a job opening, leaving empty boxes out, and moves a candidate along", async () => {
    const calls: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["hiring.view", "hiring.manage"]) };
      if (init?.method === "POST" || init?.method === "PATCH") {
        calls.push([init.method, url.replace(/^.*\/v1/, ""), JSON.parse(String(init.body))]);
        return { status: 201, body: {} };
      }
      if (url.endsWith("/openings")) return { body: [] };
      if (url.endsWith("/candidates")) return { body: [{ id: "c1", name: "Ravi", opening_title: "Fitter", stage: "applied" }] };
      if (url.endsWith("/plants")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/hiring");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Job title"), "Fitter");
    await user.click(screen.getByRole("button", { name: "Add to openings" }));
    await user.selectOptions(await screen.findByLabelText("Stage of Ravi, Fitter"), "interview");
    await waitFor(() =>
      expect(calls).toEqual([
        ["POST", "/openings", { title: "Fitter" }],
        ["PATCH", "/candidates/c1", { stage: "interview" }],
      ]),
    );
  });

  it("keeps POSH complaints from anyone outside the committee", async () => {
    mockApi((url) => (url.endsWith("/auth/me") ? { body: meWith(["people.view"]) } : { status: 403 }));
    renderApp("/posh");
    expect(await screen.findByText("Only the POSH committee can see this.")).toBeInTheDocument();
  });

  it("shows in the top bar how many things wait for you", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view"]) };
      if (url.endsWith("/approvals")) return { body: { count: 3, items: [] } };
      return { status: 404 };
    });
    renderApp("/account");
    expect(await screen.findByRole("link", { name: "3 waiting for your approval" })).toHaveAttribute("href", "/approvals");
  });

  it("offers a spreadsheet of the claims on screen, and nothing when there are none", async () => {
    let rows = [{ id: "c1", person: { id: "p1", employee_code: "E1", name: "Asha" }, spent_on: "2025-01-10", category: "Travel", amount: "450.00", description: "", status: "pending", requested_by_id: "x", has_receipt: false }];
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["expenses.view"]) };
      if (url.endsWith("/expense-claims")) return { body: rows };
      return { status: 404 };
    });
    const first = renderApp("/expenses");
    expect(await screen.findByRole("button", { name: "Export CSV" })).toBeInTheDocument();
    first.unmount();
    rows = [];
    renderApp("/expenses");
    expect(await screen.findByText("No claims yet.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Export CSV" })).not.toBeInTheDocument();
  });

  it("shows an employee their own payslips with a download link", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...meWith([]), person_id: "p1" } };
      if (url.endsWith("/me/payslips"))
        return { body: [{ id: "s1", net: "10560.00", run: { month: 1, year: 2025 }, lines: [{ code: "BASIC", name: "Basic", kind: "earning", amount: "12000.00" }] }] };
      return { status: 404 };
    });
    renderApp("/my-payslips");
    expect(await screen.findByRole("link", { name: "Download PDF" })).toHaveAttribute("href", "/api/v1/me/payslips/s1/pdf");
    expect(screen.getByText("Basic")).toBeInTheDocument();
  });

  it("lists crossed working-time limits and shows the muster roll", async () => {
    const who = { id: "p1", employee_code: "E1", name: "Asha" };
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["attendance.view", "org.view"]) };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (url.includes("/attendance/compliance")) return { body: { findings: [{ person: who, rule: "week_hours", date: "2025-01-06", value: 59, limit: 48 }] } };
      if (url.includes("/attendance/muster")) return { body: { days: 2, rows: [{ person: who, marks: ["P", "A"], present: 1, absent: 1, leave: 0, overtime_minutes: 0 }] } };
      return { status: 404 };
    });
    const first = renderApp("/attendance/compliance");
    expect(await screen.findByText(/59 hours in the week \(limit 48\)/)).toBeInTheDocument();
    first.unmount();
    renderApp("/attendance/muster");
    expect(await screen.findByText("E1 Asha")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeInTheDocument();
  });

  it("adds a Labour Welfare Fund rule with its months and state", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["payroll.view", "payroll.manage"]) };
      if (init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: {} };
      }
      if (url.endsWith("/pay-components") || url.endsWith("/statutory-rules")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/settings/payroll");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Rule"), "lwf");
    await user.type(screen.getByLabelText("Effective from (first of a month)"), "2025-01-01");
    await user.type(screen.getByLabelText("State"), "Telangana");
    await user.type(screen.getByLabelText(/Months taken/), "6, 12");
    await user.type(screen.getByLabelText("Employee amount"), "2");
    await user.type(screen.getByLabelText("Employer amount"), "5");
    await user.click(screen.getByRole("button", { name: "Add rule version" }));
    await waitFor(() =>
      expect(posts).toEqual([
        { kind: "lwf", state: "Telangana", effective_from: "2025-01-01", rules: { employee_amount: "2", employer_amount: "5", months: [6, 12] } },
      ]),
    );
  });

  it("adds a pay component and a Professional Tax rule from the settings page", async () => {
    const posts: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["payroll.view", "payroll.manage"]) };
      if (init?.method === "POST") {
        posts.push({ url, body: JSON.parse(String(init.body)) });
        return { status: 201, body: {} };
      }
      if (url.endsWith("/pay-components")) return { body: [{ id: "c1", code: "BASIC", name: "Basic", kind: "earning", pf_wage: true, esi_wage: true, prorate: true, sort_order: 100, is_active: true }] };
      if (url.endsWith("/statutory-rules")) return { body: [{ id: "q1", kind: "pf", state: "", effective_from: "2020-01-01", rules: { wage_ceiling: 15000, employee_rate: "12" } }] };
      return { status: 404 };
    });
    renderApp("/settings/payroll");
    const user = userEvent.setup();
    expect(await screen.findByText(/BASIC, Earning, PF wage, ESI wage/)).toBeInTheDocument();
    expect(screen.getByText(/from 2020-01-01: wage ceiling 15000, employee rate 12/)).toBeInTheDocument();

    await user.type(screen.getByLabelText("Component code"), "canteen");
    await user.type(screen.getByLabelText("Component name"), "Canteen");
    await user.selectOptions(screen.getByLabelText("Kind"), "deduction");
    await user.click(screen.getByLabelText("Reduced for unpaid days"));
    await user.click(screen.getByRole("button", { name: "Add component" }));
    await waitFor(() => expect(posts.some((p) => p.url.endsWith("/pay-components"))).toBe(true));
    expect(posts.find((p) => p.url.endsWith("/pay-components"))?.body).toEqual({
      code: "canteen", name: "Canteen", kind: "deduction", pf_wage: false, esi_wage: false, prorate: false,
    });

    await user.selectOptions(screen.getByLabelText("Rule"), "pt");
    await user.type(screen.getByLabelText("Effective from (first of a month)"), "2025-04-01");
    await user.type(screen.getByLabelText("State"), "Telangana");
    await user.type(screen.getByLabelText(/^Slabs, one per line/), "0, 15000, 0{Enter}15000, , 200");
    await user.click(screen.getByRole("button", { name: "Add rule version" }));
    await waitFor(() => expect(posts.some((p) => p.url.endsWith("/statutory-rules"))).toBe(true));
    expect(posts.find((p) => p.url.endsWith("/statutory-rules"))?.body).toEqual({
      kind: "pt", state: "Telangana", effective_from: "2025-04-01",
      rules: { slabs: [{ from: 0, to: 15000, amount: 0 }, { from: 15000, to: null, amount: 200 }] },
    });

    posts.length = 0;
    await user.selectOptions(screen.getByLabelText("Rule"), "ot");
    await user.clear(screen.getByLabelText("Effective from (first of a month)"));
    await user.type(screen.getByLabelText("Effective from (first of a month)"), "2025-04-01");
    await user.type(screen.getByLabelText("Pay multiple (2 means double)"), "2");
    await user.type(screen.getByLabelText("Days a month for the hourly wage"), "26");
    await user.type(screen.getByLabelText("Hours in a day"), "8");
    await user.click(screen.getByRole("button", { name: "Add rule version" }));
    await waitFor(() => expect(posts.some((p) => p.url.endsWith("/statutory-rules"))).toBe(true));
    expect(posts.find((p) => p.url.endsWith("/statutory-rules"))?.body).toEqual({
      kind: "ot", state: "", effective_from: "2025-04-01",
      rules: { multiplier: "2", days_divisor: "26", hours_per_day: "8" },
    });
  });

  it("shows salary history on the employee page and saves a new salary", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view", "payroll.view", "payroll.manage"]) };
      if (url.endsWith("/people/p1/salary") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: {} };
      }
      if (url.endsWith("/people/p1/salary"))
        return { body: [{ id: "a1", valid_from: "2024-01-01", valid_to: null, pf_applicable: true, esi_applicable: false, pt_applicable: true, monthly_gross: "16000.00",
          lines: [{ component: { id: "c1", code: "BASIC", name: "Basic", kind: "earning" }, amount: "12000.00" }] }] };
      if (url.endsWith("/pay-components")) return { body: [{ id: "c1", code: "BASIC", name: "Basic", kind: "earning", pf_wage: true, esi_wage: true, prorate: true, sort_order: 1, is_active: true }, { id: "c2", code: "OLD", name: "Old", kind: "earning", pf_wage: false, esi_wage: false, prorate: true, sort_order: 2, is_active: false }] };
      if (url.endsWith("/people/p1")) return { body: person() };
      return { body: [] };
    });
    renderApp("/employees/p1?tab=payroll");
    const user = userEvent.setup();
    expect(await screen.findByText(/From 2024-01-01, current: ₹16,000.00 a month/)).toBeInTheDocument();
    expect(screen.getByText(/no ESI/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Amount for Old")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Salary from"), "2025-04-01");
    await user.type(screen.getByLabelText("Amount for Basic"), "13000");
    await user.click(screen.getByLabelText("ESI applies"));
    await user.click(screen.getByRole("button", { name: "Save salary" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toEqual({ valid_from: "2025-04-01", lines: [{ component: "c1", amount: "13000" }], pf_applicable: true, esi_applicable: false, pt_applicable: true });
  });

  it("starts a salary from a saved structure", async () => {
    const posts: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view", "payroll.view", "payroll.manage"]) };
      if (url.endsWith("/people/p1/salary") && init?.method === "POST") {
        posts.push(JSON.parse(String(init.body)));
        return { status: 201, body: {} };
      }
      if (url.endsWith("/salary-structures"))
        return { body: [{ id: "s1", name: "Operator grade A", pf_applicable: true, esi_applicable: false, pt_applicable: true,
          lines: [{ component: { id: "c1", code: "BASIC", name: "Basic" }, amount: "12000.00" }] }] };
      if (url.endsWith("/pay-components")) return { body: [{ id: "c1", code: "BASIC", name: "Basic", kind: "earning", pf_wage: true, esi_wage: true, prorate: true, sort_order: 1, is_active: true }] };
      if (url.endsWith("/people/p1")) return { body: person() };
      return { body: [] };
    });
    renderApp("/employees/p1?tab=payroll");
    const user = userEvent.setup();
    await screen.findByRole("option", { name: "Operator grade A" });
    await user.selectOptions(screen.getByLabelText("Start from a structure"), "s1");
    await user.type(screen.getByLabelText("Salary from"), "2025-04-01");
    await user.click(screen.getByRole("button", { name: "Save salary" }));
    await waitFor(() => expect(posts).toHaveLength(1));
    expect(posts[0]).toEqual({ valid_from: "2025-04-01", lines: [{ component: "c1", amount: "12000.00" }], pf_applicable: true, esi_applicable: false, pt_applicable: true });
  });

  it("hides payroll from people without the permission", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["people.view"]) };
      if (url.includes("/people")) return { body: { count: 0, next: null, previous: null, results: [] } };
      return { status: 403 };
    });
    renderApp("/employees");
    await screen.findByRole("heading", { name: "People" });
    expect(screen.queryByRole("link", { name: "Payroll" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Payroll settings" })).not.toBeInTheDocument();
  });
});

describe("self-service", () => {
  it("lets a linked employee see their balance and ask for leave", async () => {
    const posts: string[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, person_id: "p1", permissions: [] } };
      if (url.endsWith("/me/leave") && init?.method === "POST") {
        posts.push(String(init.body));
        return { status: 201, body: {} };
      }
      if (url.endsWith("/me/leave"))
        return {
          body: {
            balances: [{ leave_type: { id: "t1", code: "CL", name: "Casual" }, quota: "12.0", used: "2.0", pending: "0.0", remaining: "10.0" }],
            requests: [],
            types: [{ id: "t1", code: "CL", name: "Casual" }],
          },
        };
      return { status: 404 };
    });
    renderApp("/my-leave");
    const user = userEvent.setup();
    expect(await screen.findByText("10.0")).toBeInTheDocument();
    await screen.findByRole("option", { name: "Casual" });
    await user.selectOptions(screen.getByLabelText("Leave type"), "t1");
    await user.type(screen.getByLabelText("From"), "2025-01-06");
    await user.click(screen.getByRole("button", { name: "Ask for leave" }));
    await waitFor(() => expect(posts[0]).toContain('"leave_type":"t1"'));
  });
});

describe("checklists", () => {
  it("starts an onboarding checklist and ticks a task", async () => {
    const calls: string[] = [];
    let started = false;
    mockApi((url, init) => {
      if (url.endsWith("/auth/me"))
        return {
          body: {
            ...me,
            permissions: [
              "people.view",
              "checklists.view",
              "checklists.manage",
            ],
          },
        };
      if (url.endsWith("/people/p1")) return { body: person() };
      if (url.endsWith("/people/p1/contacts")) return { body: [] };
      if (url.includes("/people/p1/checklist") && init?.method === "POST") {
        started = true;
        calls.push("start");
        return { status: 201, body: {} };
      }
      if (url.includes("/people/p1/checklist"))
        return {
          body: {
            kind: "onboarding",
            tasks: started
              ? [{ id: "k1", title: "Issue equipment", done_on: null }]
              : [],
          },
        };
      if (url.endsWith("/checklist-tasks/k1/toggle")) {
        calls.push("toggle");
        return { body: {} };
      }
      return { status: 404 };
    });
    renderApp("/employees/p1?tab=onboarding");
    const user = userEvent.setup();
    await user.click(
      await screen.findByRole("button", { name: "Start onboarding checklist" }),
    );
    await user.click(
      await screen.findByRole("checkbox", { name: "Issue equipment" }),
    );
    await waitFor(() => expect(calls).toEqual(["start", "toggle"]));
  });
});

describe("helpdesk", () => {
  it("lets an employee raise a question", async () => {
    const posts: string[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, person_id: "p1", permissions: [] } };
      if (url.endsWith("/me/tickets") && init?.method === "POST") {
        posts.push(String(init.body));
        return { status: 201, body: {} };
      }
      if (url.endsWith("/me/tickets")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/help");
    const user = userEvent.setup();
    await screen.findByText("You have not asked anything yet.");
    await user.type(screen.getByLabelText("Subject"), "Wrong PF");
    await user.click(screen.getByRole("button", { name: "Send to HR" }));
    await waitFor(() => expect(posts[0]).toContain('"subject":"Wrong PF"'));
  });

  it("shows HR the open tickets", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["helpdesk.view", "helpdesk.manage"] } };
      if (url.includes("/tickets?status=open"))
        return {
          body: [
            {
              id: "t1", person: { id: "p1", employee_code: "E1", name: "Asha Rao" }, category: "Payroll", subject: "Wrong PF",
              body: "x", status: "open", priority: "high", created_at: "2025-01-02T00:00:00Z", resolved_at: null,
            },
          ],
        };
      return { status: 404 };
    });
    renderApp("/helpdesk");
    expect(await screen.findByText("Wrong PF")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
  });
});

describe("my updates", () => {
  it("lists what happened to the employee's own requests", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, person_id: "p1", permissions: [] } };
      if (url.endsWith("/me/updates"))
        return { body: { unread: 1, items: [{ kind: "leave", at: "2025-01-06T10:00:00Z", text: "Your Casual leave from 2025-01-06 was approved.", link: "/my-leave" }] } };
      return { status: 404 };
    });
    renderApp("/updates");
    expect(await screen.findByText(/Casual leave from 2025-01-06 was approved/)).toBeInTheDocument();
  });
});

describe("id card", () => {
  it("shows the card with the active badge number", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["people.view", "attendance.view"] } };
      if (url.endsWith("/people/p1")) return { body: person() };
      if (url.endsWith("/people/p1/contacts")) return { body: [] };
      if (url.endsWith("/people/p1/badges")) return { body: [{ id: "b1", badge_id: "RF-9001", is_active: true, created_at: "2025-01-01T00:00:00Z" }] };
      return { status: 404 };
    });
    renderApp("/employees/p1?tab=idcard");
    expect(await screen.findByLabelText("ID card")).toBeInTheDocument();
    expect(await screen.findByText("RF-9001")).toBeInTheDocument();
  });
});

describe("tax statement", () => {
  it("shows an employee's year of approved pay", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, person_id: "p1", permissions: [] } };
      if (url.endsWith("/me/payslips")) return { body: [] };
      if (url.includes("/me/tax-statement"))
        return {
          body: {
            financial_year: "2024-25",
            months: [{ year: 2025, month: 1, gross: "12000.00", pf: "1440.00", tds: "0.00", deductions: "1440.00", net: "10560.00" }],
            totals: { gross: "12000.00", pf: "1440.00", tds: "0.00", deductions: "1440.00", net: "10560.00" },
            note: "not the official Form 16",
          },
        };
      return { status: 404 };
    });
    renderApp("/my-payslips");
    expect(await screen.findByText("Tax statement")).toBeInTheDocument();
    expect(await screen.findByText(/not the official Form 16/)).toBeInTheDocument();
  });
});

describe("two-step sign-in", () => {
  it("asks for the code when the server says it is needed", async () => {
    const bodies: Record<string, string>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { status: 401, body: {} };
      if (url.endsWith("/auth/login")) {
        const body = JSON.parse(String(init?.body));
        bodies.push(body);
        if (!body.code) return { status: 401, body: { detail: "Enter the code from your authenticator app.", mfa_required: true } };
        return { body: { ...me } };
      }
      return { status: 404 };
    });
    renderApp("/login");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Company code"), "acme");
    await user.type(screen.getByLabelText("Username"), "hr");
    await user.type(screen.getByLabelText("Password"), "x");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await user.type(await screen.findByLabelText("Authenticator code"), "123456");
    await user.click(screen.getByRole("button", { name: "Sign in" }));
    await waitFor(() => expect(bodies[1]?.code).toBe("123456"));
  });
});

describe("mark many", () => {
  it("sends the chosen people for approval", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["attendance.view", "attendance.regularise", "people.view"] } };
      if (url.endsWith("/regularisations/bulk")) {
        posts.push(JSON.parse(String(init?.body)));
        return { status: 201, body: { created: 1, skipped: [] } };
      }
      if (url.includes("/people?")) return { body: { count: 1, next: null, previous: null, results: [person()] } };
      return { status: 404 };
    });
    renderApp("/attendance/mark-many");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("checkbox"));
    await user.type(screen.getByLabelText("Reason"), "Device down");
    await user.click(screen.getByRole("button", { name: "Send 1 for approval" }));
    await waitFor(() => expect(posts[0]?.people).toEqual(["p1"]));
    expect(posts[0]).toMatchObject({ in_time: "09:00", out_time: "17:00", reason: "Device down" });
    expect(await screen.findByText(/1 sent for approval/)).toBeInTheDocument();
  });
});

describe("payroll run check", () => {
  it("lists what to fix before building", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["payroll.view", "payroll.manage"] } };
      if (url.endsWith("/payroll-runs/r1/check"))
        return { body: { ready: false, employees: 2, issues: [{ code: "no_salary", level: "stop", text: "No salary is set, so these people would be left off the run.", people: ["E1"] }] } };
      if (url.endsWith("/payroll-runs/r1"))
        return { body: { id: "r1", year: 2025, month: 1, plant: { id: "pl", name: "Main" }, status: "draft", summary: {}, generated_at: null, payslips: [] } };
      return { status: 404 };
    });
    renderApp("/payroll/r1");
    expect(await screen.findByText("Before you build")).toBeInTheDocument();
    expect(await screen.findByText(/would be left off the run/)).toBeInTheDocument();
    expect(screen.getByText("Fix first")).toBeInTheDocument();
  });
});

describe("hiring board", () => {
  it("shows candidates by stage and moves one on", async () => {
    const patches: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["hiring.view", "hiring.manage"] } };
      if (url.endsWith("/candidates/c1") && init?.method === "PATCH") {
        patches.push(JSON.parse(String(init.body)));
        return { body: {} };
      }
      if (url.endsWith("/candidates"))
        return { body: [{ id: "c1", name: "Meena", phone: "", email: "", stage: "applied", note: "", opening: "o1", opening_title: "Fitter" }] };
      return { body: [] };
    });
    renderApp("/hiring");
    const user = userEvent.setup();
    const select = await screen.findByLabelText("Move Meena");
    await user.selectOptions(select, "interview");
    await waitFor(() => expect(patches[0]).toEqual({ stage: "interview" }));
  });
});

describe("approval time limits", () => {
  it("marks overdue requests and saves a limit", async () => {
    const puts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["people.view", "access.manage"] } };
      if (url.endsWith("/approval-policies/leave") && init?.method === "PUT") {
        puts.push(JSON.parse(String(init.body)));
        return { body: {} };
      }
      if (url.endsWith("/approval-policies"))
        return { body: ["leave", "attendance", "expense", "resignation", "payroll"].map((kind) => ({ kind, sla_days: null })) };
      if (url.endsWith("/approvals"))
        return { body: { count: 1, items: [{ kind: "leave", id: "a1", who: "E1 Asha", summary: "Leave 2025-01-07 to 2025-01-07", link: "/leave", waiting_days: 4, overdue: true }] } };
      return { body: [] };
    });
    renderApp("/approvals");
    const user = userEvent.setup();
    expect(await screen.findByText("Overdue")).toBeInTheDocument();
    expect(screen.getByText(/waiting 4 days/)).toBeInTheDocument();
    const box = await screen.findByLabelText("Leave");
    await user.type(box, "3");
    await user.tab();
    await waitFor(() => expect(puts[0]).toEqual({ sla_days: 3 }));
  });
});

describe("document checking", () => {
  const baseHandler =
    (permissions: string[], extra: Handler = () => ({ status: 404 })): Handler =>
    (url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions } };
      if (url.endsWith("/people/p1") && (init?.method ?? "GET") === "GET") return { body: person() };
      if (url.endsWith("/people/p1/contacts") && (init?.method ?? "GET") === "GET") return { body: [] };
      return extra(url, init);
    };

  it("shows the check status and verifies a paper", async () => {
    const posts: Record<string, unknown>[] = [];
    mockApi(
      baseHandler(["people.view", "people.sensitive.view", "people.sensitive.manage"], (url, init) => {
        if (url.endsWith("/statutory")) return { body: { pan: "", uan: "", pf_number: "", esi_number: "" } };
        if (url.endsWith("/bank-accounts")) return { body: [] };
        if (url.endsWith("/documents/d1/review")) {
          posts.push(JSON.parse(String(init?.body)));
          return { body: {} };
        }
        if (url.endsWith("/documents"))
          return {
            body: [{ id: "d1", doc_type: "id_proof", title: "Aadhaar copy", original_name: "a.pdf", content_type: "application/pdf", size: 1024, expires_on: null, is_expired: false, review_status: "pending", review_note: "", created_at: "2026-01-01T00:00:00Z" }],
          };
        return { status: 404 };
      }),
    );
    renderApp("/employees/p1?tab=documents");
    const user = userEvent.setup();
    expect(await screen.findByText("To check")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Verify Aadhaar copy" }));
    await waitFor(() => expect(posts[0]).toEqual({ decision: "verified" }));
  });
});

describe("device health", () => {
  it("tells reporting, quiet and never-reported devices apart", async () => {
    const { deviceHealth } = await import("./pages/AttendanceSettings");
    const base = { id: "d", code: "g", name: "Gate", plant: "p", plant_name: "P", is_active: true };
    const now = Date.parse("2026-12-28T12:00:00Z");
    expect(deviceHealth({ ...base, last_seen_at: null }, now)).toBe("never");
    expect(deviceHealth({ ...base, last_seen_at: "2026-12-28T08:00:00Z" }, now)).toBe("reporting");
    expect(deviceHealth({ ...base, last_seen_at: "2026-12-26T08:00:00Z" }, now)).toBe("quiet");
  });
});

describe("phone check-in", () => {
  it("sends the phone position to the server and shows the answer", async () => {
    const posts: Record<string, unknown>[] = [];
    Object.defineProperty(navigator, "geolocation", {
      configurable: true,
      value: { getCurrentPosition: (ok: (p: unknown) => void) => ok({ coords: { latitude: 12.9716, longitude: 77.5946 } }) },
    });
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, person_id: "p1", permissions: [] } };
      if (url.endsWith("/me/check-in") && init?.method !== "POST") return { body: { enabled: true } };
      if (url.endsWith("/me/check-in")) {
        posts.push(JSON.parse(String(init?.body)));
        return { status: 201, body: { punched_at: "2026-12-28T09:00:00Z" } };
      }
      return { body: [] };
    });
    renderApp("/");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Check in or out" }));
    await waitFor(() => expect(posts[0]).toEqual({ latitude: "12.971600", longitude: "77.594600" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Punched at");
  });

  it("saves a plant circle from attendance settings", async () => {
    const puts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["attendance.view", "attendance.manage", "org.view"] } };
      if (url.endsWith("/plants/pl1/geofence")) {
        puts.push(JSON.parse(String(init?.body)));
        return { body: {} };
      }
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "MP", name: "Main Plant", state: "KA", latitude: null, longitude: null, geofence_m: null }] };
      if (url.endsWith("/attendance/policy")) return { body: { grace_minutes: 10, half_day_minutes: 240, full_day_minutes: 480, overtime_after_minutes: 30, weekly_hours: 48, daily_hours: 9, days_in_row: 6, rest_hours: 8, quarter_overtime_hours: 75 } };
      return { body: [] };
    });
    renderApp("/settings/attendance");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Check-in methods" }));
    await user.click(await screen.findByLabelText("Allow phone check-in at Main Plant"));
    await user.type(await screen.findByLabelText("Latitude for Main Plant"), "12.9716");
    await user.type(screen.getByLabelText("Longitude for Main Plant"), "77.5946");
    await user.type(screen.getByLabelText("Radius in metres for Main Plant"), "150");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(puts[0]).toEqual({ enabled: true, latitude: "12.9716", longitude: "77.5946", geofence_m: 150 }));
  });
});

describe("phone check-in switched off", () => {
  it("shows no check-in card when the plant has it off", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, person_id: "p1", permissions: [] } };
      if (url.endsWith("/me/check-in")) return { body: { enabled: false } };
      return { body: [] };
    });
    renderApp("/");
    await screen.findByRole("heading", { name: "Dashboard" });
    expect(screen.queryByRole("button", { name: "Check in or out" })).not.toBeInTheDocument();
  });
});

describe("my appraisal", () => {
  it("saves a self-review for an open cycle", async () => {
    const puts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, person_id: "p1", permissions: [] } };
      if (url.endsWith("/me/appraisals/c1") && init?.method === "PUT") {
        puts.push(JSON.parse(String(init.body)));
        return { body: {} };
      }
      if (url.endsWith("/me/appraisals"))
        return { body: [{ cycle: "c1", name: "2026", starts_on: "2026-01-01", ends_on: "2026-12-31", open: true, self_rating: null, self_comments: "", final_rating: null, final_comments: "" }] };
      return { body: [] };
    });
    renderApp("/my-appraisal");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Your rating for 2026 (1 to 5)"), "4");
    await user.type(screen.getByLabelText("Comments for 2026"), "Met targets");
    await user.click(screen.getByRole("button", { name: "Submit self-review" }));
    await waitFor(() => expect(puts[0]).toEqual({ rating: 4, comments: "Met targets" }));
  });
});

describe("department limits", () => {
  const meWith = (permissions: string[]) => ({ ...me, permissions });
  it("limits a user to a chosen department", async () => {
    const calls: unknown[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: meWith(["access.manage", "org.view"]) };
      if (url.endsWith("/users/u2/departments")) {
        calls.push(JSON.parse(String(init?.body)));
        return { body: { departments: ["d1"] } };
      }
      if (url.endsWith("/users")) return { body: [{ id: "u2", username: "asha", email: "", is_active: true, person_id: null, roles: [], plants: [], departments: [] }] };
      if (url.endsWith("/org-units")) return { body: [{ id: "d1", code: "PRD", name: "Production", kind: "department", plant: "p1", parent: null }, { id: "l1", code: "L1", name: "Line 1", kind: "line", plant: "p1", parent: "d1" }] };
      if (url.endsWith("/plants") || url.endsWith("/designations") || url.endsWith("/roles") || url.endsWith("/permissions")) return { body: [] };
      return { status: 404 };
    });
    renderApp("/settings/access");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^Departments\s*for\s*asha$/ }));
    expect(screen.queryByLabelText("Line 1")).not.toBeInTheDocument();
    await user.click(await screen.findByLabelText("Production"));
    await user.click(screen.getByRole("button", { name: "Save departments" }));
    await waitFor(() => expect(calls).toEqual([{ departments: ["d1"] }]));
  });
});

describe("expenses tabs", () => {
  it("shows totals and filters claims by status and search", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["expenses.view"] } };
      if (url.endsWith("/expense-claims")) {
        const base = { spent_on: "2025-01-10", category: "Travel", description: "", requested_by_id: "x" };
        return {
          body: [
            { ...base, id: "c1", person: { id: "p1", employee_code: "E1", name: "Asha" }, amount: "400.00", status: "pending" },
            { ...base, id: "c2", person: { id: "p2", employee_code: "E2", name: "Ravi" }, amount: "600.00", status: "paid" },
          ],
        };
      }
      return { body: [] };
    });
    renderApp("/expenses");
    const user = userEvent.setup();
    expect(await screen.findByText("E1 Asha")).toBeInTheDocument();
    expect(screen.getByText("E2 Ravi")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: /Paid/ }));
    expect(screen.queryByText("E1 Asha")).not.toBeInTheDocument();
    expect(screen.getByText("E2 Ravi")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: /All/ }));
    await user.type(screen.getByLabelText("Search claims"), "asha");
    expect(screen.queryByText("E2 Ravi")).not.toBeInTheDocument();
  });
});

describe("document requests", () => {
  it("lets staff ask and HR mark it ready", async () => {
    const calls: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, person_id: "p1", permissions: ["helpdesk.view", "helpdesk.manage"] } };
      if (init?.method && init.method !== "GET") {
        calls.push({ url, body: JSON.parse(String(init.body)) });
        return { status: 201, body: {} };
      }
      if (url.endsWith("/document-requests"))
        return { body: [{ id: "r1", person: { id: "p2", employee_code: "E2", name: "Ravi" }, kind: "experience_letter", kind_label: "Experience letter", note: "", status: "requested", response: "", created_at: "2026-12-01T00:00:00Z", handled_at: null }] };
      return { body: [] };
    });
    renderApp("/my-documents");
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Which document"), "salary_certificate");
    await user.click(screen.getByRole("button", { name: "Send request" }));
    await waitFor(() => expect(calls[0]).toEqual({ url: expect.stringContaining("/me/document-requests"), body: { kind: "salary_certificate", note: "" } }));
  });

  it("shows HR the queue", async () => {
    const calls: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["helpdesk.view", "helpdesk.manage"] } };
      if (init?.method === "PATCH") {
        calls.push({ url, body: JSON.parse(String(init.body)) });
        return { body: {} };
      }
      if (url.endsWith("/document-requests"))
        return { body: [{ id: "r1", person: { id: "p2", employee_code: "E2", name: "Ravi" }, kind: "experience_letter", kind_label: "Experience letter", note: "", status: "requested", response: "", created_at: "2026-12-01T00:00:00Z", handled_at: null }] };
      return { body: [] };
    });
    renderApp("/document-requests");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Reply to Ravi"), "At the desk");
    await user.click(screen.getByRole("button", { name: /Mark ready/ }));
    await waitFor(() => expect(calls[0].body).toEqual({ status: "ready", response: "At the desk" }));
  });

  it("keeps ID cards in their own tab with a print count and a Mark printed button", async () => {
    const calls: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["helpdesk.view", "helpdesk.manage"] } };
      if (init?.method === "PATCH") {
        calls.push({ url, body: JSON.parse(String(init.body)) });
        return { body: {} };
      }
      if (url.endsWith("/document-requests"))
        return {
          body: [
            { id: "r1", person: { id: "p2", employee_code: "E2", name: "Ravi" }, kind: "experience_letter", kind_label: "Experience letter", note: "", status: "requested", response: "", created_at: "2026-12-01T00:00:00Z", handled_at: null },
            { id: "r2", person: { id: "p3", employee_code: "E3", name: "Meena" }, kind: "id_card_reissue", kind_label: "Replacement ID card", note: "Lost at the gate", status: "requested", response: "", created_at: "2026-12-02T00:00:00Z", handled_at: null },
          ],
        };
      return { body: [] };
    });
    renderApp("/document-requests");
    const user = userEvent.setup();
    expect(await screen.findByLabelText("Reply to Ravi")).toBeInTheDocument();
    expect(screen.queryByLabelText("Reply to Meena")).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: /ID cards/ }));
    await user.type(await screen.findByLabelText("Reply to Meena"), "Gate office");
    await user.click(screen.getByRole("button", { name: /Mark printed/ }));
    await waitFor(() => expect(calls[0]).toEqual({ url: expect.stringContaining("/document-requests/r2"), body: { status: "ready", response: "Gate office" } }));
  });
});

describe("salary structures", () => {
  it("edits a structure's amount and name", async () => {
    const puts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["payroll.view", "payroll.manage"] } };
      if (url.endsWith("/salary-structures/s1") && init?.method === "PUT") {
        puts.push(JSON.parse(String(init.body)));
        return { body: {} };
      }
      if (url.endsWith("/salary-structures"))
        return { body: [{ id: "s1", name: "Operator A", pf_applicable: true, esi_applicable: false, pt_applicable: true, lines: [{ component: { id: "c1", code: "BASIC", name: "Basic" }, amount: "12000.00" }] }] };
      if (url.endsWith("/pay-components")) return { body: [{ id: "c1", code: "BASIC", name: "Basic", kind: "earning", is_active: true }] };
      return { body: [] };
    });
    renderApp("/settings/payroll");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /Edit\s*Operator A/ }));
    const amount = await screen.findByLabelText("Amount 1 (Operator A)");
    await user.clear(amount);
    await user.type(amount, "13000");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() =>
      expect(puts[0]).toEqual({ name: "Operator A", pf_applicable: true, esi_applicable: false, pt_applicable: true, lines: [{ component: "c1", amount: "13000" }] }),
    );
  });
});

describe("check-in methods", () => {
  it("switches a method off from the drawer", async () => {
    const patches: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["attendance.view", "attendance.manage", "org.view"] } };
      if (url.endsWith("/attendance/policy") && init?.method === "PATCH") {
        patches.push(JSON.parse(String(init.body)));
        return { body: {} };
      }
      if (url.endsWith("/attendance/policy"))
        return { body: { grace_minutes: 10, half_day_minutes: 240, full_day_minutes: 480, overtime_after_minutes: 30, weekly_hours: 48, daily_hours: 9, days_in_row: 6, rest_hours: 8, quarter_overtime_hours: 75, allow_biometric: true, allow_rfid: true, allow_qr: true } };
      return { body: [] };
    });
    renderApp("/settings/attendance");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Check-in methods" }));
    await user.click(await screen.findByLabelText("Staff badge QR"));
    await waitFor(() => expect(patches[0]).toEqual({ allow_qr: false }));
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("saving a list as PDF", () => {
  it("offers Save as PDF next to Export CSV and opens the print dialog", async () => {
    const print = vi.spyOn(window, "print").mockImplementation(() => {});
    render(<ExportCsv name="x" header={["A"]} rows={[["1"]]} />);
    expect(screen.getByRole("button", { name: "Export CSV" })).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole("button", { name: "Save as PDF" }));
    expect(print).toHaveBeenCalled();
    print.mockRestore();
  });
});

describe("enrolment", () => {
  it("lists who has no id on file and adds one", async () => {
    const posts: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["attendance.view", "attendance.manage", "org.view"] } };
      if (url.endsWith("/plants")) return { body: [{ id: "pl1", code: "P1", name: "Main Plant", state: "TG" }] };
      if (init?.method === "POST") {
        posts.push({ url, body: JSON.parse(String(init.body)) });
        return { status: 201, body: {} };
      }
      if (url.includes("/attendance/enrolment"))
        return {
          body: {
            plant: { id: "pl1", name: "Main Plant" },
            totals: { staff: 2, enrolled: 1, not_enrolled: 1 },
            rows: [
              { person: { id: "p1", employee_code: "E1", name: "Asha Rao" }, badge_ids: ["B-E1"] },
              { person: { id: "p2", employee_code: "E2", name: "Ravi Kumar" }, badge_ids: [] },
            ],
          },
        };
      return { body: [] };
    });
    renderApp("/attendance/enrolment");
    const user = userEvent.setup();
    expect(await screen.findByText("E2 Ravi Kumar")).toBeInTheDocument();
    expect(screen.queryByText("E1 Asha Rao")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Id for Ravi Kumar"), "CARD-77");
    await user.click(screen.getByRole("button", { name: /Add\s*id for Ravi Kumar/ }));
    await waitFor(() => expect(posts[0]).toEqual({ url: expect.stringContaining("/people/p2/badges"), body: { badge_id: "CARD-77" } }));
    await user.click(screen.getByRole("tab", { name: /Everyone/ }));
    expect(await screen.findByText("E1 Asha Rao")).toBeInTheDocument();
  });
});

describe("dashboard charts", () => {
  it("shows joined and left by month and the biggest departments", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["people.view"] } };
      if (url.endsWith("/analytics"))
        return {
          body: {
            monthly: [
              { month: "2026-11", joined: 4, left: 1 },
              { month: "2026-12", joined: 2, left: 3 },
            ],
            by_department: [
              { name: "Assembly", count: 120 },
              { name: "Stores", count: 30 },
            ],
            open_positions: null,
          },
        };
      return { body: [] };
    });
    renderApp("/");
    expect(await screen.findByRole("img", { name: /2026-12 2 joined 3 left/ })).toBeInTheDocument();
    const dept = screen.getByRole("region", { name: "People by department" });
    expect(dept).toHaveTextContent("Assembly");
    expect(dept).toHaveTextContent("120");
  });
});

describe("percentage salary lines", () => {
  it("saves a line as a percent of another line", async () => {
    const puts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["payroll.view", "payroll.manage"] } };
      if (url.endsWith("/salary-structures/s1") && init?.method === "PUT") {
        puts.push(JSON.parse(String(init.body)));
        return { body: {} };
      }
      if (url.endsWith("/salary-structures"))
        return { body: [{ id: "s1", name: "Staff", pf_applicable: true, esi_applicable: false, pt_applicable: true, lines: [
          { component: { id: "c1", code: "BASIC", name: "Basic" }, amount: "20000.00", percent: null, percent_of: null },
          { component: { id: "c2", code: "HRA", name: "House rent" }, amount: "8000.00", percent: "40.00", percent_of: "c1" },
        ] }] };
      if (url.endsWith("/pay-components"))
        return { body: [
          { id: "c1", code: "BASIC", name: "Basic", kind: "earning", is_active: true },
          { id: "c2", code: "HRA", name: "House rent", kind: "earning", is_active: true },
        ] };
      return { body: [] };
    });
    renderApp("/settings/payroll");
    const user = userEvent.setup();
    expect(await screen.findByText(/House rent 40\.00% \(8000\.00\)/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Edit\s*Staff/ }));
    const percent = await screen.findByLabelText("Percent 2 (Staff)");
    await user.clear(percent);
    await user.type(percent, "50");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(puts).toHaveLength(1));
    expect((puts[0].lines as unknown[])[1]).toEqual({ component: "c2", percent: "50", percent_of: "c1" });
    expect((puts[0].lines as unknown[])[0]).toEqual({ component: "c1", amount: "20000.00" });
  });
});

describe("tax declaration", () => {
  it("lets an employee choose the old regime and declare a section", async () => {
    const puts: Record<string, unknown>[] = [];
    mockApi((url, init) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, person_id: "p1", permissions: [] } };
      if (url.includes("/me/tax-declaration")) {
        if (init?.method === "PUT") {
          puts.push(JSON.parse(String(init.body)));
          return { body: { year: 2024, financial_year: "2024-25", regime: "old", deductions: { "80C": "100000" }, limits: { "80C": "150000" }, old_regime_available: true, counted: "100000.00" } };
        }
        return { body: { year: 2024, financial_year: "2024-25", regime: "new", deductions: {}, limits: { "80C": "150000" }, old_regime_available: true, counted: "0.00" } };
      }
      return { status: 404 };
    });
    renderApp("/my-tax");
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText("Old regime, with deductions"));
    await user.type(await screen.findByLabelText(/80C \(limit/), "100000");
    await user.click(screen.getByRole("button", { name: "Save declaration" }));
    await waitFor(() => expect(puts).toEqual([{ regime: "old", deductions: { "80C": "100000" } }]));
  });
});

describe("letters from document requests", () => {
  it("offers HR a letter download for the person who asked", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["helpdesk.view", "helpdesk.manage", "letters.view"] } };
      if (url.endsWith("/document-requests"))
        return { body: [{ id: "r1", person: { id: "p2", employee_code: "E2", name: "Ravi" }, kind: "experience_letter", kind_label: "Experience letter", note: "", status: "requested", response: "", created_at: "2026-12-01T00:00:00Z", handled_at: null }] };
      if (url.endsWith("/letter-templates")) return { body: [{ id: "t1", name: "Experience letter", body: "x" }] };
      return { body: [] };
    });
    renderApp("/document-requests");
    expect(await screen.findByRole("link", { name: "Download letter" })).toHaveAttribute("href", "/api/v1/people/p2/letters/t1.pdf");
  });
});

describe("leave slip", () => {
  it("links each request card to its printable slip", async () => {
    mockApi((url) => {
      if (url.endsWith("/auth/me")) return { body: { ...me, permissions: ["leave.view", "leave.approve"] } };
      if (url.includes("/leave-requests"))
        return { body: [{ id: "r1", person: { id: "p1", employee_code: "E1", name: "Asha" }, leave_type: { id: "t1", code: "CL", name: "Casual" }, start_date: "2025-01-06", end_date: "2025-01-08", half_day: false, days: "3.0", reason: "", status: "pending", requested_by_id: "other", decision_note: "", created_at: "2025-01-01T00:00:00Z" }] };
      return { status: 404 };
    });
    renderApp("/leave");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: /Approvals/ }));
    expect(await screen.findByRole("link", { name: /Print slip for/ })).toHaveAttribute("href", "/api/v1/leave-requests/r1/pdf");
  });
});
