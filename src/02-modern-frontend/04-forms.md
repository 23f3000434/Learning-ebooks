# Forms in React: Validation, Actions and Optimistic UI

## Where we are

Chapter 3 handled reading server data. Forms are how users change it, and they combine almost every hard problem: validation in two places, submission states, server errors, accessibility and the risk of double submission. HTML forms (Book 01, Chapter 1) and server validation (Book 05) are the foundation; this chapter shows the React patterns on top.

Ideas this chapter uses:

- **Controlled vs uncontrolled input**: whether React state holds the value or the DOM does (Chapter 2).
- **Schema**: a description of valid data that can be checked at runtime, such as a Zod schema (Book 01, Chapter 9).
- **Idempotency**: repeating a request has the same effect as doing it once; important when a form is submitted twice (Book 00, Chapter 6).

## Why forms are hard

Forms combine everything difficult in UI: many inputs, validation rules, async submission, server errors, loading states, accessibility, double-submit prevention, and preserving input on errors. Get them right and your app feels professional.

## Three layers of validation

1. **Browser (HTML) validation** — `required`, `type="email"`, `minlength`. Instant and free; limited.
2. **Client validation (JS)** — richer rules, nice messages, as-you-type feedback. For **user experience**.
3. **Server validation** — the only one that matters for **correctness and security**. Always required.

Use **one schema** (Zod) for client and server to keep rules identical.

## Approach 1: React Hook Form + Zod (client-rendered apps)

**React Hook Form** keeps inputs mostly uncontrolled (fast; few re-renders) and integrates with schema validators.

```bash
npm install react-hook-form zod @hookform/resolvers
```

```tsx
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

const SignupSchema = z.object({
  name: z.string().min(2, "Name must be at least 2 characters"),
  email: z.string().email("Enter a valid email"),
  password: z.string().min(12, "Use at least 12 characters"),
  confirm: z.string(),
}).refine(d => d.password === d.confirm, { path: ["confirm"], message: "Passwords do not match" });

type SignupInput = z.infer<typeof SignupSchema>;

export function SignupForm() {
  const { register, handleSubmit, setError, formState: { errors, isSubmitting } } =
    useForm<SignupInput>({ resolver: zodResolver(SignupSchema), mode: "onBlur" });

  async function onSubmit(values: SignupInput) {
    const res = await fetch("/api/signup", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(values),
    });
    if (res.status === 409) {
      setError("email", { message: "This email is already registered" });   // server error → field
      return;
    }
    if (!res.ok) {
      setError("root", { message: "Something went wrong. Please try again." });
      return;
    }
    location.assign("/welcome");
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} noValidate>
      <Field label="Name" error={errors.name?.message}>
        {(id, describedBy) => <input id={id} aria-describedby={describedBy}
          aria-invalid={!!errors.name} autoComplete="name" {...register("name")} />}
      </Field>
      <Field label="Email" error={errors.email?.message}>
        {(id, describedBy) => <input id={id} type="email" aria-describedby={describedBy}
          aria-invalid={!!errors.email} autoComplete="email" {...register("email")} />}
      </Field>
      <Field label="Password" error={errors.password?.message}>
        {(id, describedBy) => <input id={id} type="password" aria-describedby={describedBy}
          aria-invalid={!!errors.password} autoComplete="new-password" {...register("password")} />}
      </Field>
      <Field label="Confirm password" error={errors.confirm?.message}>
        {(id, describedBy) => <input id={id} type="password" aria-describedby={describedBy}
          aria-invalid={!!errors.confirm} autoComplete="new-password" {...register("confirm")} />}
      </Field>
      {errors.root && <p role="alert">{errors.root.message}</p>}
      <button type="submit" disabled={isSubmitting}>
        {isSubmitting ? "Creating account…" : "Create account"}
      </button>
    </form>
  );
}

function Field({ label, error, children }: {
  label: string; error?: string;
  children: (id: string, describedBy?: string) => React.ReactNode;
}) {
  const id = useId();
  const errId = `${id}-error`;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children(id, error ? errId : undefined)}
      {error && <p id={errId} className="field-error">{error}</p>}
    </div>
  );
}
```

Accessibility details that matter:

- Every input has a `<label>` connected by `id` (`useId` gives stable IDs).
- Errors are linked with `aria-describedby` and inputs marked `aria-invalid`, so screen readers announce them.
- After a failed submit, move focus to the first invalid field (React Hook Form does this with `shouldFocusError`, on by default).
- The submit button shows progress and is disabled while submitting (prevents double submit).

## Approach 2: Form Actions (React 19 and frameworks)

React 19 brings back the web's original model: a `<form>` with an **action**. The action is a function that receives `FormData`. React tracks pending state, and in frameworks the action can run **on the server** (Server Functions/Server Actions).

```tsx
import { useActionState } from "react";
import { useFormStatus } from "react-dom";

type State = { ok: boolean; errors?: Record<string, string[]>; message?: string };

async function subscribe(prev: State, formData: FormData): Promise<State> {
  const parsed = z.object({ email: z.string().email() })
    .safeParse({ email: formData.get("email") });
  if (!parsed.success) return { ok: false, errors: parsed.error.flatten().fieldErrors };
  const res = await fetch("/api/subscribe", { method: "POST", body: formData });
  return res.ok ? { ok: true, message: "Subscribed!" } : { ok: false, message: "Try again later" };
}

function SubmitButton() {
  const { pending } = useFormStatus();          // reads the parent <form>'s status
  return <button type="submit" disabled={pending}>{pending ? "Subscribing…" : "Subscribe"}</button>;
}

export function NewsletterForm() {
  const [state, formAction] = useActionState(subscribe, { ok: false });
  return (
    <form action={formAction}>
      <label htmlFor="email">Email</label>
      <input id="email" name="email" type="email" required
             aria-describedby={state.errors?.email ? "email-err" : undefined} />
      {state.errors?.email && <p id="email-err">{state.errors.email[0]}</p>}
      <SubmitButton />
      {state.message && <p role="status">{state.message}</p>}
    </form>
  );
}
```

In Next.js, `subscribe` can be marked `"use server"` and run on the server directly — no API route needed — and the form even works **before JavaScript loads** (progressive enhancement).

!!! challenge "Checkpoint: one schema, two places"
    Build a sign-up form with email and password rules defined in one Zod schema, used both by the client form and by a server handler (or mock). You are ready to continue if bypassing the client (for example, sending the request with `curl`) still returns field errors from the server, and those errors appear next to the right fields in the UI.

## Optimistic UI with useOptimistic

```tsx
function Comments({ comments, addComment }: {
  comments: Comment[]; addComment: (text: string) => Promise<void>;
}) {
  const [optimistic, addOptimistic] = useOptimistic(
    comments,
    (current, text: string) => [...current, { id: "temp-" + Date.now(), text, pending: true }],
  );

  async function action(formData: FormData) {
    const text = String(formData.get("text") ?? "").trim();
    if (!text) return;
    addOptimistic(text);          // shows immediately
    await addComment(text);       // when this resolves, real `comments` replace the optimistic list
  }

  return (
    <>
      <ul>{optimistic.map(c => <li key={c.id} style={{ opacity: c.pending ? 0.6 : 1 }}>{c.text}</li>)}</ul>
      <form action={action}><input name="text" aria-label="Comment" /><button>Post</button></form>
    </>
  );
}
```

## Common form patterns and their pitfalls

| Pattern | Advice |
|---|---|
| **Double submit** | Disable submit while pending; send an idempotency key for payments/orders |
| **Preserve input on error** | Never clear the form when the server rejects it |
| **Show errors when?** | Validate on blur or on submit; not on every keystroke of the first try (annoying). After the first error, re-validate on change. |
| **Server errors per field** | Map server responses (409 email taken) to specific fields |
| **Unsaved changes** | Warn on navigation away (`beforeunload` for full page loads; router blockers for in-app) |
| **Multi-step forms (wizards)** | Keep all steps' data in one state/store; validate each step with part of the schema; allow Back without losing data; consider saving drafts on the server |
| **File uploads** | Validate type and size client-side; upload directly to object storage with **pre-signed URLs** (Book 05/08); show progress |
| **Dependent fields** | Country → states list: use derived options, reset dependent value when parent changes |
| **Numbers and money** | Keep as strings in inputs; parse and validate; store money as integers |

## What comes next

Forms, server data, URL state and UI state now live in different places in your application. As apps grow, deciding where each piece of state should live becomes an architecture decision. Chapter 5 gives a method for classifying state and choosing the right home for each kind.

!!! summary "Chapter summary"
    - Validate in the browser for UX, always on the server for correctness. Share one Zod schema.
    - React Hook Form + Zod for rich client forms; Form Actions (`useActionState`, `useFormStatus`) for the modern, progressively enhanced approach.
    - Accessible forms: labels, `aria-describedby` errors, `aria-invalid`, focus the first error.
    - Prevent double submits; preserve input on error; map server errors to fields.
    - `useOptimistic` for instant-feeling updates.

!!! exercise "Exercises"
    1. Build a signup form with React Hook Form + Zod, including a password confirmation rule and server error mapping.
    2. Build the same newsletter form with `useActionState`; disable JS in the browser (in a Next.js app) and see whether it still works.
    3. Build a 3-step checkout wizard (address → shipping → payment) that validates per step and survives a page reload (persist draft).

!!! quiz "Quiz"
    1. A user double-clicks "Pay". Describe two client-side protections and the one server-side protection that actually guarantees a single charge.
    2. Why should validation errors be linked to inputs with `aria-describedby` and `aria-invalid`, and where should focus go after a failed submit?
    3. A price field is validated with `z.number()` but the form submits a string `"499.50"`. What happens and how do you handle money input correctly?
    4. What does "progressive enhancement" mean for a form built with Form Actions, and what happens if JavaScript fails to load?
    5. With optimistic UI, the server rejects the update. What must the UI do, and what does the user see?
