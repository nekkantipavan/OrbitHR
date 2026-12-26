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
  current_job: { designation: "Machine Operator", plant: "Main Plant", department: "Production", default_shift: "MS", valid_from: "2024-01-01" },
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
