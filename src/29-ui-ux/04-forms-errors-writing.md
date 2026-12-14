# Forms, Errors and UX Writing

## The problem

Forms are where users give a product what it needs: sign-ups, checkouts, KYC verification, settings, support requests. They are also where most drop-off happens. The Baymard Institute's checkout research has repeatedly found that a large share of online shoppers abandon purchases because of long or complicated checkout processes, and that typical checkouts ask for far more fields than necessary. Error messages that blame users, labels that disappear while typing, and validation that fires on the first keystroke all turn simple tasks into frustrating ones. Engineers usually implement forms, so form design is largely in their hands.

## First principle: every field costs effort and some users; ask only for what is needed, when it is needed, make the expected input obvious, prevent errors with good input types and defaults, and when errors happen, explain them next to the field in plain language without losing the user's work

## Reduce the form

Before designing fields, question each one:

- Is it needed **now**? Ask for the company size later, when it matters.
- Can it be **derived**? City and state from a PIN code, card type from the card number, country from the locale.
- Can it be **optional**, or removed entirely?
- Can existing data be **reused**? Saved addresses, autofill, single sign-on, "same as billing address" checked by default.

Every field removed improves completion. Combine one "Full name" field instead of first/middle/last, which also handles names across cultures better. Use a single address line with autocomplete where possible.

## Layout and labels

- **One column.** Multi-column forms make users miss fields and zig-zag, except for closely related short fields such as city with PIN code, or expiry with CVV.
- **Labels above inputs**: fastest to scan, work on mobile, and accommodate long translations.
- **Never use placeholders as labels.** Placeholder text disappears when the user types, has low contrast by design, and is not reliably announced as a label. Use placeholders only for format examples, if at all.
- Mark **optional** fields ("(optional)") rather than marking every required field with asterisks, when most fields are required.
- Put **help text** below the label or input, persistently visible, and connect it with `aria-describedby`.
- **Group related fields** with headings or fieldsets ("Delivery address", "Payment").
- **Field width signals expected length**: a PIN code field should be short and a street address field long.

```html
<div class="field">
  <label for="pan">PAN</label>
  <p id="pan-help" class="help">10 characters, e.g. ABCDE1234F. Printed on your PAN card.</p>
  <input id="pan" name="pan" autocomplete="off" inputmode="text" autocapitalize="characters"
         maxlength="10" aria-describedby="pan-help pan-error" aria-invalid="false" />
  <p id="pan-error" class="error" hidden></p>
</div>
```

## Use the right input types and attributes

Correct HTML attributes give users the right keyboard, autofill and validation for free (Book 01, Chapter 5):

| Data | Attributes |
|---|---|
| Email | `type="email" autocomplete="email"` |
| Phone | `type="tel" autocomplete="tel"` (numeric keypad on mobile) |
| One-time code (OTP) | `inputmode="numeric" autocomplete="one-time-code"` (iOS and Android offer the SMS code automatically; WebOTP API on Android) |
| Name | `autocomplete="name"` (or `given-name`, `family-name`) |
| Address | `autocomplete="street-address"`, `address-level2` (city), `postal-code`, `country` |
| Card number | `inputmode="numeric" autocomplete="cc-number"`; expiry `cc-exp`; CVV `cc-csc` |
| New password | `type="password" autocomplete="new-password"`; current password `current-password` |
| Amounts | `inputmode="decimal"` (not `type="number"`, which has awkward scroll and validation behaviours) |
| Search | `type="search"` with `enterkeyhint="search"` |

Further rules:

- **Allow paste** in password and OTP fields. Blocking paste breaks password managers and harms security.
- Offer a **show password** toggle instead of a "confirm password" field.
- **Accept flexible formats and normalize them**: spaces in card numbers, `+91` or leading zeros in phone numbers, upper or lower case. The program should do the formatting work, not the user.

## Validation

### When to validate

| Timing | Use |
|---|---|
| On submit | Always (server-side too — client validation is a convenience, never security) |
| On blur (leaving the field) | Format errors, after the user has finished typing |
| While typing | Only for positive feedback or constraints that help (password requirements ticking off, character counters, username availability with debounce) |
| Never | Error messages appearing on the first keystroke ("Invalid email" after typing "a") |

A practical pattern is "reward early, punish late". Show success as soon as the input is valid. Show errors only after blur or submit. Once a field has shown an error, re-validate it as the user types, so the error disappears as soon as it is fixed.

### Showing errors

- Put each error **next to its field**, with an icon plus text (not colour alone), and link it with `aria-describedby` and `aria-invalid="true"`.
- On submit with errors, show a **summary at the top** listing each error as a link to its field, and move focus to the summary or the first invalid field. Announce it to screen readers (GOV.UK's error summary pattern is a good reference).
- **Never clear the user's input** on error, including passwords and long text. Losing typed content is one of the most frustrating experiences in software.
- Keep the submit button **enabled** and validate on click. A disabled button gives no clue about what is missing. If you do disable it, explain what is required.

### Writing error messages

An error message should say **what happened** and **how to fix it**, in plain language, without blame and without technical jargon.

| Bad | Good |
|---|---|
| Invalid input | Enter a 6-digit PIN code, like 560001 |
| Error 422: validation failed | Card number is too short — check it has 16 digits |
| You entered an invalid date | Enter a date of birth in the past, like 15/08/1990 |
| Password does not meet requirements | Password needs at least 12 characters (you have 9) |
| Something went wrong | We couldn't reach your bank. Your card hasn't been charged. Try again, or use UPI. |
| Unauthorized | Your session has ended. Sign in again to continue — your cart is saved. |

System errors such as timeouts, server failures and declined payments need special care. Say what state the user is in ("You have not been charged"), what they can do (retry, use an alternative, contact support with a reference ID), and make retries safe on the server with idempotency keys (Book 06). For payments, never show "failed" when the real state is unknown. Show "We're confirming your payment" and resolve the state asynchronously.

## Multi-step forms

Long processes such as onboarding, KYC, insurance quotes and loan applications are split into steps:

- Show **progress** ("Step 2 of 4: Address") with meaningful step names.
- **Save progress** automatically, so users can leave and resume, even on another device.
- Allow going back without losing data.
- Put easy questions first to build commitment, but **disclose requirements up front** ("You'll need your PAN and a bank statement").
- End with a **review step** before the final submission for consequential actions.
- After submission, confirm clearly and explain what happens next ("Verification usually takes 2 hours. We'll SMS you at +91 98•••••210.").

## UX writing

Words are the main interface. Good UX writing is:

- **Clear**: plain words, short sentences, active voice ("We sent a code to your phone", not "A code has been sent").
- **Concise**: cut filler ("In order to proceed, please kindly click the button below" → "Continue").
- **Specific**: buttons describe their action and outcome ("Pay ₹2,499", "Create account", "Delete project"), not "Submit", "OK" or "Yes".
- **Consistent**: one term per concept across the product, and the same capitalization style (sentence case is easier to read).
- **Human but not cute**: match the tone to the situation. Playful copy in an error that just lost someone's work reads as mocking.
- **Front-loaded**: the important words come first, because users scan (Chapter 1).

Examples:

```text
Empty state:   No invoices yet
               Invoices appear here after your first payout on the 5th of each month.
               [View payout schedule]

Confirmation:  Delete "Q3 report"?
               This deletes the report and its 4 scheduled emails. You can't undo this.
               [Cancel]  [Delete report]

Toast:         Archived 3 conversations.  [Undo]

Permission:    You need editor access to change this dashboard.
               [Request access from Priya Shah]
```

Write in the user's language, including literally. **Localize** content properly: use professional translation plus review by native speakers, avoid concatenating strings (word order differs between languages), and use ICU message format for plurals and genders:

```text
{count, plural, =0 {No items} one {# item} other {# items}} in your cart
```

India's product context often requires Hindi and regional languages, transliteration support in inputs, and number formatting in the Indian system (₹12,34,567.89 via `Intl.NumberFormat('en-IN')`).

## Authentication and verification flows

These are the most common forms with real security constraints (Book 09):

- Support password managers and passkeys (WebAuthn), and offer **passkeys** as the primary method where possible.
- For OTPs, auto-fill and auto-submit when the code arrives, show a resend timer ("Resend in 0:28"), let users change the phone number without starting over, and rate-limit resends server-side.
- **Do not reveal** whether an account exists in login or reset errors ("If an account exists for this email, we sent a reset link"), to prevent account enumeration. Balance this against usability on sign-up, where you may have to disclose it.
- CAPTCHAs harm accessibility and conversion. Prefer invisible risk-based checks (Cloudflare Turnstile, reCAPTCHA v3) and rate limiting.

!!! summary "Chapter summary"
    - Remove, defer, derive or reuse fields; every field costs completion.
    - Single column, labels above inputs, no placeholder labels, persistent help text, grouping, and widths that hint length.
    - Correct input types and autocomplete attributes give right keyboards and autofill; allow paste; normalize flexible formats.
    - Validate on blur and submit ("reward early, punish late"), always on the server; show errors next to fields with text and icons plus a linked summary; never clear input; keep submit enabled.
    - Error messages state what happened and how to fix it, without blame or jargon; system errors explain state and safe next steps.
    - Multi-step flows show progress, save state and review before submit; UX writing is clear, concise, specific, consistent and localized with ICU plurals and Indian number formats; auth flows support passkeys, OTP autofill and avoid account enumeration.

!!! exercise "Exercises"
    1. Audit a sign-up or checkout form: count fields, mark each as needed now, deferrable, derivable or removable, and redesign it.
    2. Add correct `type`, `inputmode` and `autocomplete` attributes to every field of a form and test autofill on iOS and Android.
    3. Implement "reward early, punish late" validation with an accessible error summary, and test it with a screen reader.
    4. Rewrite ten error messages from a product you use into "what happened + how to fix" form.
    5. Internationalize one screen with ICU plurals and Indian number formatting, and test it in Hindi and in an RTL language.
