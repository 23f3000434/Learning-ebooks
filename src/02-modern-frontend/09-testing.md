# Testing Frontend Applications

## Where we are

Chapters 1–8 built features, forms, state, rendering and accessibility. Each change to that code risks breaking something that worked yesterday. This chapter explains how to test frontend code by its behaviour (what the user sees and does), which tools to use at which level, and how to keep tests fast and trustworthy.

Ideas this chapter uses:

- **Mock**: a fake replacement for a dependency, such as a network API, used in tests.
- **Accessible queries**: finding elements by role and name, the same information screen readers use (Chapter 8).
- **Flaky test**: a test that sometimes passes and sometimes fails without any code change, usually because of timing or shared state.

## Why test?

Tests let you **change code without fear**. Without them, every refactor, dependency upgrade or new feature risks breaking something you will only discover from an angry user. Good tests are a safety net and living documentation of how the code should behave.

## First principle: test behavior, not implementation

A good test checks **what the user (or caller) observes**, not how the code achieves it. If you rename an internal state variable and a test breaks while the app still works, that test was testing implementation — it costs you time and gives no safety.

> "The more your tests resemble the way your software is used, the more confidence they can give you." — Kent C. Dodds (creator of Testing Library)

## The testing trophy

```text
            ▲  End-to-end (E2E)      few: critical user journeys in a real browser
           ███  Integration           MOST: components + hooks + mocked network together
          █████ Unit                  pure functions, reducers, utilities, schemas
         ███████ Static               TypeScript + ESLint: catch typos and type errors for free
```

For frontend, the best return on investment is usually **integration tests**: render a feature (a form, a page section) with its real child components and a mocked network, and interact with it like a user.

## Tools

| Tool | Purpose |
|---|---|
| **Vitest** | Test runner (fast, Vite-native, Jest-compatible API) |
| **React Testing Library** | Render components and query them like a user (by role, label, text) |
| **user-event** | Realistic user interactions (typing, clicking, tabbing) |
| **MSW** (Mock Service Worker) | Mock HTTP APIs at the network level — same mocks in tests, Storybook and dev |
| **Playwright** | E2E tests in real Chromium, Firefox and WebKit; also component and visual tests |
| **axe-core** | Automated accessibility checks |

## Unit tests: pure logic

```typescript
// cartReducer.test.ts
import { describe, it, expect } from "vitest";
import { cartReducer } from "./cartReducer";

describe("cartReducer", () => {
  it("adds a new item with quantity 1", () => {
    const state = cartReducer({ items: [] }, { type: "add", item: { id: "p1", name: "Pen", price: 20 } });
    expect(state.items).toEqual([{ id: "p1", name: "Pen", price: 20, qty: 1 }]);
  });

  it("increments quantity when the item already exists", () => {
    const start = { items: [{ id: "p1", name: "Pen", price: 20, qty: 1 }] };
    const state = cartReducer(start, { type: "add", item: { id: "p1", name: "Pen", price: 20 } });
    expect(state.items[0]?.qty).toBe(2);
  });

  it("never lets quantity go below 1", () => {
    const start = { items: [{ id: "p1", name: "Pen", price: 20, qty: 2 }] };
    expect(cartReducer(start, { type: "setQty", id: "p1", qty: -5 }).items[0]?.qty).toBe(1);
  });
});
```

Structure each test as **Arrange → Act → Assert**. One behavior per test; the name describes it.

## Integration tests: components like a user

```tsx
// SignupForm.test.tsx
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { SignupForm } from "./SignupForm";

const server = setupServer(
  http.post("/api/signup", async ({ request }) => {
    const body = (await request.json()) as { email: string };
    if (body.email === "taken@example.com") return new HttpResponse(null, { status: 409 });
    return HttpResponse.json({ id: "u1" }, { status: 201 });
  }),
);
beforeAll(() => server.listen());
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

it("shows a field error when the email is already registered", async () => {
  const user = userEvent.setup();
  render(<SignupForm />);

  await user.type(screen.getByLabelText("Name"), "Asha");
  await user.type(screen.getByLabelText("Email"), "taken@example.com");
  await user.type(screen.getByLabelText("Password"), "correct-horse-battery");
  await user.type(screen.getByLabelText("Confirm password"), "correct-horse-battery");
  await user.click(screen.getByRole("button", { name: /create account/i }));

  expect(await screen.findByText("This email is already registered")).toBeInTheDocument();
  expect(screen.getByLabelText("Email")).toHaveAttribute("aria-invalid", "true");
});
```

### Query priority (Testing Library)

Query the way users and assistive technology find things:

1. `getByRole("button", { name: "Save" })` — best; also verifies accessibility.
2. `getByLabelText("Email")` — for form fields.
3. `getByPlaceholderText`, `getByText`, `getByDisplayValue`.
4. `getByTestId` — last resort.

If you cannot find an element by role or label, that is often an **accessibility bug** in the component.

- `getBy...` — must exist now (throws otherwise).
- `queryBy...` — returns null if missing (for asserting absence).
- `findBy...` — waits (async) until it appears.

### Testing components with providers

Create a helper that wraps components in the providers your app needs (QueryClient with retries off, router, theme), so every test renders realistically:

```tsx
export function renderWithProviders(ui: React.ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}
```

!!! challenge "Checkpoint: an integration test that reads like a user"
    Write a Testing Library test for your sign-up form from Chapter 4 using MSW to mock the API: fill in fields by label, submit, and assert the success message and the server-error case. You are ready to continue if the test uses no CSS selectors or component internals and passes after you rename internal variables and CSS classes.

## End-to-end tests with Playwright

E2E tests run the **real app** in a **real browser**, from the user's point of view. They are slower and more brittle, so cover only **critical journeys**: sign up, log in, search → add to cart → checkout, core create/edit flows.

```typescript
// e2e/checkout.spec.ts
import { test, expect } from "@playwright/test";

test("guest can buy a product", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("searchbox", { name: "Search" }).fill("red runner");
  await page.keyboard.press("Enter");
  await page.getByRole("link", { name: "Red Runner" }).click();
  await page.getByRole("button", { name: "Add to cart" }).click();
  await page.getByRole("link", { name: /cart/i }).click();
  await page.getByRole("button", { name: "Checkout" }).click();
  await page.getByLabel("Email").fill("guest@example.com");
  // ... fill address, use a test payment card in the payment provider's sandbox
  await page.getByRole("button", { name: "Place order" }).click();
  await expect(page.getByRole("heading", { name: "Thank you for your order" })).toBeVisible();
});
```

Playwright **auto-waits** for elements to be actionable, which removes most flakiness. Run E2E tests against a preview deployment in CI, with seeded test data.

## Other kinds of tests

- **Accessibility tests**: run axe in component tests (`vitest-axe`) and in Playwright (`@axe-core/playwright`). Automated tools catch roughly a third of issues; still test manually with keyboard and a screen reader.
- **Visual regression**: screenshot components or pages and compare with approved baselines (Playwright `toHaveScreenshot`, Chromatic).
- **Contract tests**: verify the frontend's assumptions about the API (shared Zod schemas or OpenAPI-generated types help).
- **Performance budgets** in CI: fail the build if bundle size or Lighthouse scores regress (Book 04).

## Making tests trustworthy

| Problem | Fix |
|---|---|
| **Flaky tests** (pass sometimes) | Wait for UI state, never `sleep`; isolate test data; avoid shared global state; control time with fake timers |
| **Over-mocking** | Mock at the network boundary (MSW), not internal modules |
| **Snapshot tests of big components** | They break on every change and get blindly updated. Prefer explicit assertions |
| **Testing implementation** | Do not assert on state variables or call counts of internal functions |
| **Slow suite** | Most tests as fast integration tests; few E2E; run in parallel; shard in CI |

### What coverage means

Code coverage shows which lines ran during tests — **not** whether behavior was checked. 100% coverage with weak assertions is worthless. Use coverage to find **untested areas**, not as a target to game. Aim for strong coverage of business logic and critical flows.

## Testing with AI assistants

AI tools write tests quickly. Review them carefully: AI-written tests often test implementation details, assert what the code *does* instead of what it *should do* (locking in bugs), or mock everything. Ask the AI to write tests **from the requirements**, ideally **before** the implementation (test-driven), and check that each test fails when you break the behavior on purpose.

## What comes next

Tests protect behaviour; they do not tell you whether the app is fast. Chapter 10 covers React performance: how to measure where time goes and how to fix the common causes.

!!! summary "Chapter summary"
    - Test behavior, not implementation. Most value comes from integration tests.
    - Vitest + Testing Library + user-event + MSW for components; Playwright for E2E.
    - Query by role and label first — it doubles as an accessibility check.
    - Cover critical journeys with few E2E tests; add accessibility and visual checks.
    - Avoid flakiness, over-mocking and giant snapshots. Coverage is a guide, not a goal.

!!! exercise "Exercises"
    1. Write unit tests for your cart reducer, including edge cases.
    2. Write an integration test for a search component using MSW: loading, results, empty and error states.
    3. Write one Playwright test for your app's most important journey and run it in three browsers.
    4. Break a feature on purpose and confirm at least one test fails. If none fail, add one.

!!! quiz "Quiz"
    1. A test asserts that `setState` was called with `{ open: true }`. Why is this a poor test, and what should it assert instead?
    2. A test uses `await new Promise(r => setTimeout(r, 500))` before checking for text and fails 1 run in 10 on CI. Why, and what is the fix?
    3. Why mock the network with MSW instead of mocking your `fetchUser` function?
    4. You have 3 hours to add tests to an untested app. Where do you spend them, and why?
    5. 100% line coverage, yet a serious bug shipped. Explain how that is possible.
