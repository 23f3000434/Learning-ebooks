# How People Perceive and Use Interfaces

## The problem

Engineers build interfaces that work, and users still fail to complete tasks. They miss the "Save" button, misread error messages, abandon a checkout at the address step, or call support to ask how to export a report. Usually the code is fine. The interface conflicts with how human perception, attention and memory work. Engineers who understand these limits make better decisions in the many small UI choices that never reach a designer: button placement, error text, loading behaviour and default values.

## First principle: people have limited attention and working memory, scan rather than read, rely on recognition over recall, and act on what they expect — so interfaces should match expectations, make the next action obvious, and minimize what users must remember and decide

## Perception: what people notice

### Visual hierarchy and scanning

People do not read screens line by line. Eye-tracking studies (Nielsen Norman Group) show **F-shaped scanning** on text-heavy pages. Readers take in the first lines and the left edge, and skip most of the rest. On structured pages, they jump between headings, bold text, numbers and buttons.

Consequences:

- Put the most important information **first**, in headings, the first words of labels, and the start of messages ("Payment failed: card expired", not "We're sorry, but unfortunately there seems to have been a problem...").
- Make hierarchy visible with **size, weight, colour and position**. The primary action on a screen should be the most visually prominent element. Secondary actions should be quieter.
- Users ignore content that looks like an advertisement, such as banners or boxes in sidebars, even when it is important. This is **banner blindness**.

### Gestalt principles

The brain groups elements automatically:

| Principle | Meaning | Interface use |
|---|---|---|
| **Proximity** | Things close together belong together | A label must be closer to its own input than to the previous one |
| **Similarity** | Things that look alike are related | All clickable links share one style; non-clickable text must not use it |
| **Common region** | Things inside a boundary are grouped | Cards, panels, fieldsets |
| **Continuity** | Elements on a line or curve are related | Steppers, timelines, aligned columns |
| **Figure–ground** | We separate foreground from background | Modals with dimmed backgrounds |

A common bug is uniform spacing in forms. If a label sits as close to the field above as to its own field, users fill in the wrong field. Spacing communicates structure (Chapter 3).

### Attention and change blindness

People miss changes outside their focus. An error message at the top of a long form, a toast in a corner that disappears after 3 seconds, or an updated total far from the button the user clicked often goes unnoticed. Put feedback **where the user is looking**, next to the field or button involved. Keep it visible long enough to read, and announce it to screen readers (Book 01).

## Memory and cognitive load

**Working memory** holds only a few chunks at a time. Classic estimates are "7 ± 2" (Miller); more recent work suggests about 4.

- **Recognition over recall**: show options instead of requiring users to remember them. Examples are autocomplete, recently used items, visible menus, and pickers instead of typed codes.
- **Keep context visible**: in multi-step flows, show a summary of earlier choices. Do not make users remember an order number from one screen to type it on the next.
- **Chunk information**: present phone numbers and card numbers in groups (`4111 1111 1111 1111`), split long forms into logical sections, and offer progressive disclosure (advanced settings hidden until requested).

**Cognitive load** is the mental effort a task demands:

- **Intrinsic load** comes from the task itself. Doing taxes is complex.
- **Extraneous load** comes from a bad interface: unclear labels, inconsistent layouts, jargon, unnecessary choices.

Design should eliminate extraneous load. It cannot remove the intrinsic load, but it can structure it.

## Decision-making

- **Hick's law**: decision time grows with the logarithm of the number of choices. Long unstructured menus slow users down. Group options, use sensible defaults, and highlight the recommended choice.
- **Defaults are powerful.** Most users never change them, and opt-out organ donation rates are far higher than opt-in rates. Choose defaults that serve users, such as secure settings, the most common plan, or the current date. Do not use defaults to trick users into consenting.
- **Choice overload**: too many pricing tiers or settings can lead to no decision at all. Three to four plans with one marked "most popular" is a common pattern for this reason.

## Motor control: targets and Fitts's law

**Fitts's law**: the time to reach a target depends on the distance to it divided by its size. In practice:

- Make important and frequent targets **large and close** to where the pointer or thumb already is.
- **Touch targets**: at least 44×44 CSS px (Apple's guideline) or 48×48 dp (Material). WCAG 2.2 sets a minimum of 24×24 CSS px for AA (Success Criterion 2.5.8) with spacing exceptions. Small icon buttons crowded together cause mis-taps.
- **Screen edges and corners** are effectively infinite targets for a mouse, which is why macOS puts its menu bar at the top edge.
- **Thumb zones on phones**: primary actions belong in the lower part of the screen. That is why bottom tab bars and bottom sheets work well on large phones.
- Keep **destructive actions away from frequent ones**. "Delete" must not sit next to "Save" with the same styling.

## Mental models and conventions

Users arrive with **mental models** built from every other product they use. Jakob's law: users spend most of their time on other sites, so they expect yours to work the same way. Conventions are free usability:

- The logo links to home, and the cart is at the top right.
- Underlined or coloured text is a link. Blue is still the strongest link convention.
- The magnifying glass means search, and the gear means settings.
- `Ctrl/Cmd+K` opens command palettes, and `Esc` closes dialogs.
- A form's primary button sits at the end of the form, and its position is consistent across the product.

Break conventions only when the benefit is large and tested. "Creative" navigation usually costs more in confusion than it gains in distinctiveness.

## Norman's principles of interaction

Don Norman's *The Design of Everyday Things* gives the vocabulary used throughout UX:

| Concept | Meaning | Example of failure | Fix |
|---|---|---|---|
| **Affordance / signifier** | What an element allows, and the cue that shows it | Flat text that is actually a button; a card that is clickable but looks static | Buttons look pressable; hover/focus states; cursor changes |
| **Feedback** | Immediate response showing an action was received and its result | Clicking "Pay" with no visible response → user clicks again → double charge | Disable and show progress on submit; show result; make the operation idempotent server-side |
| **Mapping** | Relationship between controls and effects | A slider whose left end increases a value | Follow spatial and cultural conventions |
| **Constraints** | Limits that prevent errors | Free-text date field accepting "31/02" | Date picker, input masks, disabled invalid options |
| **Conceptual model** | The user's understanding of how the system works | "Archive" sometimes deletes, sometimes hides | Consistent terminology and behaviour |

**The gulfs**:

- The **gulf of execution** is the user's question "how do I do what I want?". It is bridged by clear signifiers and mapping.
- The **gulf of evaluation** is the user's question "did it work, and what state is the system in now?". It is bridged by feedback and visible state.

Many support tickets come from a wide gulf of evaluation: "Did my payment go through?"

## Errors and how to prevent them

Norman distinguishes **slips** (the right intention carried out wrongly, such as a mis-click or a typo) from **mistakes** (a wrong intention caused by a wrong mental model). Prevent slips with constraints, spacing and confirmation for destructive actions. Prevent mistakes with clear models and previews.

The most effective protection is **undo**. Gmail's "Undo send" and "Item archived — Undo" let users act quickly and recover, and they are better than confirmation dialogs, which users learn to click through without reading. Implementation patterns:

- delay the real operation, for example sending the email 5–30 seconds later;
- use **soft deletes**: mark items deleted and purge them later;
- keep a version history.

Use confirmation dialogs for irreversible, high-impact actions only. Name the consequence in the button text ("Delete 128 files permanently"), not "OK". For the most dangerous actions, require typing the resource name (GitHub's repository deletion does this).

## Speed and perceived performance

Response-time limits from human-factors research (Miller 1968, Card et al.):

| Time | Perception | Design implication |
|---|---|---|
| ~100 ms | Instantaneous | Direct manipulation, typing, hover feedback must be under this |
| ~1 s | Flow of thought uninterrupted, delay noticed | Show subtle progress for operations near 1 s |
| ~10 s | Limit of attention | Beyond this, show progress with estimates and let users do something else |

Perceived performance can be improved even when actual latency cannot (Book 04):

- **Optimistic updates**: show the result immediately and roll back on failure, for example likes and checkbox toggles.
- **Skeleton screens** that match the final layout feel faster than spinners, and avoid layout shift.
- **Progressive loading**: show the first useful content early.
- **Prefetching** on hover or intent.
- **Determinate progress bars** for long tasks. An honest estimate is better than an endless spinner.

## Emotion, trust and dark patterns

Aesthetics affect perceived usability. In the **aesthetic–usability effect**, users rate attractive interfaces as easier to use and tolerate small problems in them. Trust depends on clear pricing, no surprises at checkout, real contact information, security signals and consistent quality.

**Dark patterns** manipulate users against their interests. Examples:

- hidden costs revealed at the last step;
- pre-checked add-ons;
- "confirmshaming" ("No thanks, I don't like saving money");
- subscriptions that are easy to start and hard to cancel;
- fake urgency timers;
- disguised advertisements.

They increase short-term metrics and destroy trust. They are also increasingly illegal:

- The US FTC's actions against subscription traps include its 2023 case against Amazon Prime's cancellation flow.
- The EU Digital Services Act prohibits dark patterns on online platforms.
- India's Guidelines for Prevention and Regulation of Dark Patterns (2023) list 13 specified practices, including false urgency, basket sneaking, confirmshaming, forced action, subscription traps, drip pricing and disguised advertisements.

Engineers implementing these flows share responsibility for them.

!!! summary "Chapter summary"
    - People scan (F-pattern), group by Gestalt principles, and miss changes outside their focus; place key information first and feedback where users look.
    - Working memory is small: prefer recognition over recall, keep context visible, chunk information and remove extraneous load.
    - Hick's law and defaults shape decisions; Fitts's law sets target size and placement (44–48 px touch targets, thumb zones, separated destructive actions).
    - Follow conventions (Jakob's law); use Norman's signifiers, feedback, mapping, constraints and consistent conceptual models to close the gulfs of execution and evaluation.
    - Prevent slips and mistakes with constraints and clear models; prefer undo to confirmation; confirm irreversible actions with explicit consequences.
    - Respect 0.1 s/1 s/10 s response limits and improve perceived performance; build trust and avoid dark patterns, which are increasingly illegal (FTC, EU DSA, India's 2023 guidelines).

!!! exercise "Exercises"
    1. Take a screenshot of a form you built, blur it, and check whether the primary action and the grouping of labels and fields are still clear.
    2. Find three places in a product where feedback appears far from the user's focus, and redesign them.
    3. Measure touch-target sizes of icon buttons in a mobile web page with browser dev tools and fix those below 44×44 px.
    4. Replace a confirmation dialog for a reversible action with an undo pattern backed by soft delete.
    5. Audit a subscription sign-up and cancellation flow (yours or a well-known service) against India's 13 dark-pattern categories.
