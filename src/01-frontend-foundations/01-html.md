# HTML: The Structure of Every Web Page

## Where we are

Book 00 followed a page load down to the moment the browser receives HTML and builds the DOM (Book 00, Chapter 7). This book teaches you to write what the browser receives: HTML for structure, CSS for appearance, JavaScript for behaviour, and TypeScript to keep JavaScript correct. HTML comes first because CSS and JavaScript both operate on the structure it defines.

How this book is built:

- Chapters 1–3: structure and appearance (HTML, CSS fundamentals, layout).
- Chapters 4–6: the JavaScript language, from values to closures to asynchronous code.
- Chapters 7–8: JavaScript in the browser (the DOM, events and browser APIs).
- Chapters 9–10: TypeScript and the build tools real projects use.
- Chapter 11: a complete project that uses all of it.

Ideas this chapter uses:

- **Browser parsing**: the browser reads HTML text from top to bottom and builds a tree of objects called the DOM (Book 00, Chapter 7).
- **HTTP form submission**: a form sends data to a server as an HTTP request, usually GET (data in the URL) or POST (data in the body) (Book 00, Chapter 6).
- **Screen reader**: software that reads the page aloud for blind users, using the structure HTML provides rather than how the page looks.

## The problem

A browser receives bytes from a server. How does it know which part is a heading, which is a paragraph, which is a button, which is a link? It needs a language that **describes the structure and meaning** of content. That language is **HTML** (HyperText Markup Language).

## First principle: HTML describes meaning, not looks

HTML says *what things are*: "this is a heading", "this is a list", "this is a navigation area", "this is a button". **CSS** says how they look. **JavaScript** says how they behave.

```text
HTML = skeleton (structure and meaning)
CSS  = skin and clothes (presentation)
JS   = muscles (behavior)
```

Keeping these separate is the base of everything in frontend engineering. When HTML is meaningful, three things work automatically: **screen readers** (for blind users), **search engines**, and **browser features** (keyboard navigation, form autofill, reader mode).

## Elements, tags and attributes

```html
<a href="https://example.com" target="_blank">Visit Example</a>
```

- `<a ...>` is the **opening tag**, `</a>` the **closing tag**.
- `href="..."` and `target="..."` are **attributes** (extra information).
- `Visit Example` is the **content**.
- The whole thing is an **element**.

Some elements have no content and no closing tag (**void elements**): `<img>`, `<input>`, `<br>`, `<meta>`, `<link>`.

Elements nest inside each other to form a **tree**. This tree becomes the DOM.

## The minimum valid page

```html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>My First Page</title>
    <meta name="description" content="A short description for search engines.">
    <link rel="stylesheet" href="styles.css">
    <script src="app.js" defer></script>
  </head>
  <body>
    <h1>Hello, world</h1>
    <p>This is my first web page.</p>
  </body>
</html>
```

Line by line:

- `<!doctype html>` — tells the browser "use modern standards mode". Without it, browsers use "quirks mode" and layout behaves strangely.
- `<html lang="en">` — the root element. `lang` tells screen readers which language to pronounce, and helps translation tools.
- `<head>` — information *about* the page (not shown directly).
- `<meta charset="utf-8">` — the text encoding. Always UTF-8 (Book 00).
- `<meta name="viewport" ...>` — on phones, use the real device width instead of pretending to be a desktop. **Without this, your site is not mobile-friendly.**
- `<title>` — shown in the browser tab and search results.
- `<link rel="stylesheet">` — load CSS.
- `<script defer>` — load JS without blocking the page (explained in the JS chapters).
- `<body>` — everything visible.

## Semantic elements

**Semantic** means "has meaning". Use the element that describes your content.

### Page structure

```html
<body>
  <header>
    <a href="/" class="logo">ShopCo</a>
    <nav aria-label="Main">
      <ul>
        <li><a href="/products">Products</a></li>
        <li><a href="/about">About</a></li>
      </ul>
    </nav>
  </header>

  <main>
    <article>
      <h1>How to choose running shoes</h1>
      <p>Published <time datetime="2026-11-28">28 November 2026</time></p>
      <section>
        <h2>Know your foot type</h2>
        <p>...</p>
      </section>
    </article>
    <aside>
      <h2>Related posts</h2>
      ...
    </aside>
  </main>

  <footer>
    <p>&copy; 2026 ShopCo</p>
  </footer>
</body>
```

| Element | Meaning |
|---|---|
| `<header>` | Introductory content or top bar |
| `<nav>` | A block of navigation links |
| `<main>` | The main content; **only one per page** |
| `<article>` | Self-contained content that could stand alone (blog post, product card, comment) |
| `<section>` | A thematic group, usually with a heading |
| `<aside>` | Related but secondary content (sidebar) |
| `<footer>` | Footer of the page or of a section |
| `<div>` | No meaning — a generic box for styling. Use only when nothing else fits |
| `<span>` | No meaning — a generic inline wrapper |

### Text

```html
<h1>One main title per page</h1>
<h2>Section</h2>
<h3>Sub-section</h3>
<p>A paragraph with <strong>important</strong> and <em>emphasized</em> words,
   some <code>inline code</code>, and a <a href="/help">link</a>.</p>
<ul><li>unordered list item</li></ul>
<ol><li>ordered list item</li></ol>
<blockquote cite="https://...">A quote.</blockquote>
<pre><code>preformatted code block</code></pre>
```

!!! warning "Common mistake: choosing headings by size"
    Do not pick `<h4>` because it "looks smaller". Headings form a nested outline of the page: `h1` → `h2` → `h3`. Never skip levels. Change size with CSS. Screen reader users navigate by headings, so a broken outline makes the page confusing.

### Links vs buttons

This is one of the most important rules in frontend engineering:

- **A link `<a href>` navigates** — it goes to another page or place.
- **A button `<button>` performs an action** — submit, open a menu, delete, like.

```html
<a href="/settings">Settings</a>                  <!-- correct: navigation -->
<button type="button" onclick="openMenu()">Menu</button>  <!-- correct: action -->

<div onclick="openMenu()">Menu</div>              <!-- WRONG -->
```

The `<div>` version cannot be reached with the Tab key, does not respond to Enter/Space, and screen readers do not announce it as a button. Real `<button>` gives you all that for free.

## Images and media

```html
<img src="/images/shoe-800.webp"
     alt="Red running shoe, side view"
     width="800" height="600"
     loading="lazy" decoding="async">
```

- `alt` — text description for screen readers and when the image fails. If the image is purely decorative, use `alt=""` (empty, not missing).
- `width` and `height` — let the browser reserve space **before** the image loads, preventing layout jumps (CLS, Book 04).
- `loading="lazy"` — do not download until it is near the screen. **Do not** lazy-load the main hero image at the top; it delays LCP.

### Responsive images

Different screens need different image sizes. Do not send a 2000px image to a 400px phone.

```html
<picture>
  <source type="image/avif" srcset="hero-800.avif 800w, hero-1600.avif 1600w">
  <source type="image/webp" srcset="hero-800.webp 800w, hero-1600.webp 1600w">
  <img src="hero-800.jpg"
       srcset="hero-800.jpg 800w, hero-1600.jpg 1600w"
       sizes="(max-width: 700px) 100vw, 700px"
       alt="Runner on a mountain trail" width="1600" height="900">
</picture>
```

- `srcset` lists available files and their widths.
- `sizes` tells the browser how wide the image will be displayed. The browser picks the best file.
- `<picture>` with `<source type>` lets the browser choose modern formats (AVIF, WebP) if supported.

Video and audio:

```html
<video controls width="640" poster="preview.jpg" preload="metadata">
  <source src="intro.webm" type="video/webm">
  <source src="intro.mp4" type="video/mp4">
  <track kind="captions" src="intro.en.vtt" srclang="en" label="English">
</video>
```

!!! challenge "Checkpoint: build a semantic page"
    Write a page by hand with a header, navigation with three links, a main article with two sections, an image with proper `alt`, `width` and `height`, and a footer. Validate it at validator.w3.org. You are ready to continue if the validator reports no errors and you can navigate every link using only the Tab key.

## Forms: how users send data

Forms are where most real bugs and accessibility problems live. Learn them well.

```html
<form action="/signup" method="post">
  <label for="email">Email</label>
  <input id="email" name="email" type="email" required autocomplete="email">

  <label for="password">Password</label>
  <input id="password" name="password" type="password" required minlength="12"
         autocomplete="new-password" aria-describedby="pw-help">
  <p id="pw-help">At least 12 characters.</p>

  <fieldset>
    <legend>Plan</legend>
    <label><input type="radio" name="plan" value="free" checked> Free</label>
    <label><input type="radio" name="plan" value="pro"> Pro</label>
  </fieldset>

  <label>
    <input type="checkbox" name="terms" required> I accept the terms
  </label>

  <label for="country">Country</label>
  <select id="country" name="country">
    <option value="IN">India</option>
    <option value="US">United States</option>
  </select>

  <label for="bio">Bio</label>
  <textarea id="bio" name="bio" rows="4"></textarea>

  <button type="submit">Create account</button>
</form>
```

Key points:

1. **Every input needs a label.** Connect with `for`/`id`, or wrap the input inside `<label>`. Clicking the label focuses the input; screen readers read the label.
2. **`name` is what gets sent.** The server receives `email=...&password=...&plan=pro`. No `name` = not sent.
3. **Use the right `type`**: `email`, `password`, `tel`, `url`, `number`, `date`, `search`. Phones show the right keyboard, browsers validate.
4. **`autocomplete`** values (`email`, `name`, `street-address`, `one-time-code`, `current-password`, `new-password`) let browsers and password managers fill forms correctly.
5. **Built-in validation**: `required`, `minlength`, `maxlength`, `min`, `max`, `pattern`. Good for user feedback. **But always validate again on the server** — anyone can bypass browser validation.
6. **`<fieldset>` + `<legend>`** groups related controls (radio buttons).
7. **Buttons inside forms default to `type="submit"`.** Always write `type="button"` for non-submit buttons, or they will submit the form by accident.

### What happens on submit (without JavaScript)

The browser collects every named field, encodes it, and sends an HTTP request: `GET` puts the data in the URL query string (good for searches); `POST` puts it in the body (for anything that changes data). The server responds with a new page. With JavaScript, we usually intercept this and send `fetch` requests instead (later chapter) — but understanding the native form is important, and modern frameworks (Remix/React Router, Next.js Server Actions) are built on it again.

## Accessibility (a11y) fundamentals

**Accessibility** means people with disabilities can use your site: blind users with screen readers, users who cannot use a mouse, users with low vision, color blindness, hearing loss, motion sensitivity, or cognitive disabilities. About 15% of the world has some disability. In many countries accessibility is a legal requirement. And accessible sites are better for everyone.

The standard is **WCAG** (Web Content Accessibility Guidelines); version 2.2 is current, and most laws require level **AA**.

### The core rules

1. **Use semantic HTML first.** It gives you 80% of accessibility for free.
2. **Everything must work with a keyboard.** Tab to move, Enter/Space to activate, Esc to close. Never remove the focus outline without providing a visible replacement.
3. **Text alternatives** for images (`alt`), captions for video.
4. **Color contrast**: normal text needs at least **4.5:1** contrast with its background; large text 3:1.
5. **Do not use color alone** to convey meaning ("fields in red are wrong" — also add an icon or text).
6. **Labels** for every form control; clear error messages connected with `aria-describedby`.
7. **Respect user settings**: `prefers-reduced-motion`, zoom up to 200%, user font sizes.

### ARIA: use only when HTML is not enough

**ARIA** (Accessible Rich Internet Applications) attributes add accessibility information when you build custom widgets.

```html
<button aria-expanded="false" aria-controls="menu-1">Menu</button>
<ul id="menu-1" hidden>...</ul>

<div role="alert">Payment failed. Please try another card.</div>

<button aria-label="Close dialog">×</button>
```

!!! warning "The first rule of ARIA"
    **No ARIA is better than bad ARIA.** If a native HTML element exists (`<button>`, `<dialog>`, `<details>`, `<select>`), use it. `<div role="button">` needs you to add tabindex, key handlers and states manually — and people usually forget some.

Native elements that save you work:

```html
<details>
  <summary>Shipping information</summary>
  <p>We ship in 2–4 business days.</p>
</details>

<dialog id="confirm">
  <p>Delete this item?</p>
  <form method="dialog">
    <button value="cancel">Cancel</button>
    <button value="ok">Delete</button>
  </form>
</dialog>
```

`<dialog>` opened with `showModal()` traps focus, closes with Esc and adds a backdrop — all built in.

## SEO basics in HTML

**SEO** (Search Engine Optimization) is helping search engines understand and rank your page.

- A unique, descriptive `<title>` and `<meta name="description">` per page.
- One clear `<h1>`; logical headings.
- Real links (`<a href>`) so crawlers can follow them.
- Meaningful URLs (`/shoes/red-runner`, not `/p?id=8812`).
- `<link rel="canonical" href="...">` to say which URL is the main one for duplicate content.
- Social sharing previews with Open Graph tags:

```html
<meta property="og:title" content="Red Runner Shoes">
<meta property="og:description" content="Lightweight shoes for daily runs.">
<meta property="og:image" content="https://shop.example.com/og/red-runner.jpg">
```

- Structured data (JSON-LD) to get rich results (prices, ratings) in search:

```html
<script type="application/ld+json">
{ "@context": "https://schema.org", "@type": "Product",
  "name": "Red Runner", "offers": { "@type": "Offer", "price": "4999", "priceCurrency": "INR" } }
</script>
```

- Content must be in the HTML (or rendered on the server) for reliable indexing. This is a major reason for server-side rendering (Book 03).

## What comes next

You can now describe a page's structure and meaning. It still looks like a plain document, because HTML deliberately says nothing about appearance. Chapter 2 explains CSS: how rules match elements, how conflicts are resolved and how every element becomes a box.

!!! summary "Chapter summary"
    - HTML describes meaning; CSS looks; JS behavior.
    - Always: doctype, `lang`, UTF-8, viewport meta, title.
    - Use semantic elements: header, nav, main, article, section, aside, footer.
    - Links navigate; buttons act. Never make clickable divs.
    - Images need `alt`, `width`/`height`; use `srcset`/`sizes`/`picture` for responsive images.
    - Forms: labels, names, correct types, autocomplete; validate on the server too.
    - Accessibility: semantic HTML, keyboard support, contrast, labels; ARIA only when needed.

!!! exercise "Exercises"
    1. Build a semantic blog post page with header, nav, main, article (with sections), aside and footer.
    2. Build a signup form with email, password, plan (radio), country (select) and terms (checkbox). Navigate it only with the keyboard.
    3. Run Lighthouse (DevTools → Lighthouse) accessibility audit on your page and fix all issues.
    4. Turn on your OS screen reader (VoiceOver on macOS: Cmd+F5) and navigate your page by headings.

!!! quiz "Quiz"
    1. A developer makes a clickable `<div onclick="save()">Save</div>`. List three things a real `<button>` provides that this div does not.
    2. A form has `<input type="email" id="e">` with a `<label>` that has no `for` attribute and does not wrap the input, and the input has no `name`. What two problems happen when the form is submitted and when a screen reader user reaches the field?
    3. An `<img>` with no `width` and `height` loads 1 second after the text. What visible problem does this cause, and which metric measures it?
    4. Why is client-side validation with `required` and `type="email"` not enough for security?
    5. Which is correct for a decorative divider image: no `alt` attribute, `alt=""`, or `alt="divider"`? Explain what a screen reader does in each case.
