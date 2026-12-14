# Frontend Tooling: npm, Bundlers, Linters and Formatters

## Where we are

Chapter 9 introduced TypeScript, which must be compiled before it runs. Real projects add many more steps: installing hundreds of packages, bundling files, removing unused code, checking style and catching bugs before commit. This chapter explains each tool, what problem it solves and how they fit together, so that the setup in every later project is understandable rather than magic.

Ideas this chapter uses:

- **Module**: a file that imports and exports code (Chapter 5); a bundler follows these imports to find every file the app needs.
- **Dependency**: a package written by someone else that your code uses; each dependency can have its own dependencies.
- **Supply-chain attack**: an attacker publishes or takes over a package so that malicious code runs on every machine that installs it.

## The problem

Real projects use hundreds of libraries, TypeScript that must become JavaScript, modern syntax that older browsers may not support, CSS that should be minified, and images that should be optimized. Doing this by hand is impossible. **Tooling** automates it.

## npm and package.json

**npm** (Node Package Manager) downloads libraries ("packages") from the npm registry. Every JS project has a `package.json`:

```json
{
  "name": "my-shop",
  "version": "1.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc --noEmit && vite build",
    "preview": "vite preview",
    "test": "vitest",
    "lint": "eslint .",
    "format": "prettier --write ."
  },
  "dependencies": {
    "zod": "^3.24.0"
  },
  "devDependencies": {
    "typescript": "^5.7.0",
    "vite": "^6.0.0",
    "vitest": "^3.0.0"
  },
  "engines": { "node": ">=22" }
}
```

- **dependencies**: needed when the app runs.
- **devDependencies**: needed only for development and building (compilers, test tools, linters).
- **scripts**: commands you run with `npm run dev`, `npm run build`, etc.

```bash
npm install            # install everything in package.json
npm install zod        # add a dependency
npm install -D vitest  # add a dev dependency
npm run dev            # run a script
npx some-tool          # run a package's binary without installing globally
npm outdated           # what can be updated?
npm audit              # known security vulnerabilities
```

### Semantic versioning ranges

- `"^3.24.0"` — allow 3.x.x updates (≥3.24.0, <4.0.0). Default.
- `"~3.24.0"` — allow only patch updates (3.24.x).
- `"3.24.0"` — exactly this version.

### The lock file

`package-lock.json` (or `pnpm-lock.yaml`, `bun.lock`) records the **exact** version of every package, including dependencies of dependencies. **Always commit it.** It guarantees that your laptop, your teammate's laptop and the CI server install identical code. In CI, use `npm ci` (strict, installs exactly the lock file).

### node_modules

All packages go into `node_modules/`. It can contain thousands of packages. **Never commit it** (add to `.gitignore`).

### pnpm, Yarn and Bun

- **pnpm**: faster, saves disk space with a shared store, and strict (you can only import what you declared). Very popular for monorepos.
- **Yarn**: an older alternative to npm.
- **Bun**: an all-in-one JavaScript runtime + package manager + bundler + test runner; very fast.

Pick one per project and stay consistent. The lock file tells you which one is used.

!!! danger "Supply-chain risk"
    Every package you install can run code on your machine (install scripts) and in your users' browsers. Attackers publish malicious packages with names similar to popular ones (**typosquatting**) or take over maintainers' accounts. Before adding a dependency: check downloads, maintenance activity and necessity. Keep dependencies few. Use `npm audit`, Dependabot/Renovate, and lock files. (Book 09.)

## Why we need a build step

Browsers can run modern JS and ES modules natively. So why build?

1. **TypeScript and JSX** must be converted to JavaScript.
2. **Bare imports** like `import { z } from "zod"` do not work in browsers without resolution.
3. **Performance**: hundreds of small module files mean many requests; bundling and code splitting group them smartly.
4. **Minification**: remove whitespace, shorten names → smaller files.
5. **Tree shaking**: remove code you imported but never used.
6. **Asset handling**: hash file names for caching (`app.3f9a2c.js`), optimize images, process CSS.
7. **Environment variables** inserted at build time.

## Bundlers and build tools

A **bundler** follows your `import` statements from an entry file, builds a **dependency graph**, and outputs optimized files.

| Tool | Notes (2026) |
|---|---|
| **Vite** | The default for most new projects (React, Vue, Svelte). Very fast dev server using native ES modules; production builds with Rollup/**Rolldown** (Rust). |
| **Webpack** | The long-time standard; very configurable; still in many existing apps. |
| **Turbopack** | Rust-based successor to Webpack, used by Next.js. |
| **Rspack** | Rust-based, Webpack-compatible. |
| **esbuild** | Extremely fast Go-based bundler/transformer; used inside other tools. |
| **SWC / Babel** | Transpilers (convert syntax). SWC is Rust and fast; Babel is the older JS-based one. |

### Start a project with Vite

```bash
npm create vite@latest my-app -- --template react-ts
cd my-app
npm install
npm run dev        # dev server with instant hot module replacement (HMR)
npm run build      # production build into dist/
npm run preview    # serve the production build locally
```

### What a production build outputs

```text
dist/
├── index.html
└── assets/
    ├── index-3f9a2c1b.js       # hashed: content changes → name changes
    ├── vendor-a91be0c4.js      # third-party code split out
    ├── Settings-77d0e1aa.js    # lazily loaded route chunk
    └── index-5c2e9b10.css
```

Because the name changes whenever the content changes, these files can be cached forever (`Cache-Control: max-age=31536000, immutable`). Only `index.html` must be revalidated. This is **cache busting**.

### Environment variables in frontend builds

```bash
# .env
VITE_API_URL=https://api.example.com
```

```typescript
const api = import.meta.env.VITE_API_URL;
```

!!! danger "Frontend env variables are PUBLIC"
    Anything in the frontend bundle can be read by anyone who opens your site. **Never put secrets** (API keys for paid services, database passwords, private AI keys) in frontend env variables. Only variables with the public prefix (`VITE_`, `NEXT_PUBLIC_`) are exposed — on purpose — and they must be safe to publish. Call secret-requiring services from your **backend**.

!!! challenge "Checkpoint: create a production build"
    Create a Vite + TypeScript project, add one dependency, run `npm run build`, and inspect `dist/`. Find the hashed file names and open the generated source map in DevTools. You are ready to continue if you can explain why the file names contain hashes and which files you would deploy.

## Linting: ESLint

A **linter** finds bugs and bad patterns by analyzing code: unused variables, missing `await`, React hook rule violations, accessibility problems.

```bash
npm init @eslint/config@latest
npx eslint .
```

Modern ESLint uses a flat config file `eslint.config.js`. Useful plugin sets: `typescript-eslint`, `eslint-plugin-react-hooks`, `eslint-plugin-jsx-a11y`. **Biome** and **Oxlint** are fast Rust-based alternatives that combine linting and formatting.

## Formatting: Prettier

A **formatter** rewrites code into a consistent style automatically (indentation, quotes, line breaks). It ends all style debates.

```bash
npm install -D prettier
npx prettier --write .
```

Enable "format on save" in your editor. Run lint and format checks in CI so nothing unformatted reaches `main`.

## Git hooks

Run checks before each commit automatically with **Husky** + **lint-staged** (or **lefthook**):

```json
"lint-staged": {
  "*.{ts,tsx}": ["eslint --fix", "prettier --write"],
  "*.{css,md,json}": ["prettier --write"]
}
```

## Testing tools (preview)

| Tool | Type |
|---|---|
| **Vitest** / Jest | Unit and component tests (fast, run in Node) |
| **Testing Library** | Test components the way users use them |
| **Playwright** / Cypress | End-to-end tests in real browsers |
| **MSW** (Mock Service Worker) | Mock API responses in tests and development |
| **Storybook** | Develop and test components in isolation |

Book 02 covers testing in depth.

## Monorepos (preview)

When a company has a web app, a mobile app, a design system and shared libraries, it often keeps them in one repository: a **monorepo**, using **pnpm workspaces** with **Turborepo** or **Nx** to build only what changed and cache results. Book 12 covers this.

## Browser DevTools: your most important tool

Learn every panel:

| Panel | Use |
|---|---|
| **Elements** | Inspect and edit the DOM and CSS live; see the box model; check accessibility tree |
| **Console** | Run JS, see logs and errors |
| **Sources** | Set breakpoints; debug JS with source maps (see your original TS code) |
| **Network** | Every request: headers, payload, timing, size, cache status; throttle to slow 4G |
| **Performance** | Record and analyze what the main thread is doing (long tasks, layout, paint) |
| **Memory** | Heap snapshots to find memory leaks |
| **Application** | Storage, cookies, service workers, cache |
| **Lighthouse** | Automated audits: performance, accessibility, SEO, best practices |

**Source maps** connect minified production code back to your original source, so stack traces and breakpoints make sense. Upload them to your error monitoring tool (like Sentry) rather than serving them publicly if you want to keep source private.

## What comes next

You now have every piece: HTML, CSS, JavaScript, TypeScript and the tools to build them. Chapter 11 combines them in one complete project, a weather dashboard built without a framework, so you experience directly the problems that frameworks solve in Book 02.

!!! summary "Chapter summary"
    - `package.json` declares dependencies and scripts; commit the lock file; never commit node_modules.
    - Use `npm ci` in CI. Keep dependencies few — supply-chain risk is real.
    - Build tools convert TS/JSX, bundle, split, minify, tree-shake and hash files.
    - Vite is the default starter in 2026; Next.js uses Turbopack.
    - Frontend env variables are public — never put secrets in them.
    - ESLint finds bugs; Prettier formats; hooks and CI enforce both.
    - Master DevTools.

!!! exercise "Exercises"
    1. Create a Vite + TypeScript project, build it, and look inside `dist/`. Find the hashed filenames.
    2. Add ESLint and Prettier; add a deliberate unused variable and see the lint error.
    3. Add Husky + lint-staged so formatting runs on every commit.
    4. In DevTools Network, throttle to "Slow 4G" and reload your project. Note the load time.

!!! quiz "Quiz"
    1. `package.json` lists `"lib": "^1.4.2"`. Which versions can be installed? What about `"~1.4.2"`? Why does the lock file still matter?
    2. Why should CI run `npm ci` rather than `npm install`?
    3. Tree shaking removed nothing from a large utility library you import with `import { debounce } from "huge-lib"`. Give two possible reasons.
    4. A developer puts `VITE_STRIPE_SECRET_KEY` in `.env` and reads it in frontend code. What happens to the key?
    5. ESLint and Prettier both "check code". What does each do, and why run them in a pre-commit hook and again in CI?
