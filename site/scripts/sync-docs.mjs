import { existsSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, posix } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const base = '/skill-eval';
const github = 'https://github.com/georgeracu/skill-eval';
const operator = 'skills/skill-eval';
const guide = 'GUIDE.md';

// A page made of one guide section takes that section's heading as its title.
const guidePages = [
  { slug: 'getting-started', title: 'Getting started', sections: ['Install', 'A first iteration'] },
  { slug: 'eval-pack', sections: ['The eval pack'] },
  {
    slug: 'reading-the-numbers',
    title: 'Reading the numbers',
    sections: ['What an iteration costs', 'The tool on itself', 'What the numbers are and are not', 'Checking the instrument'],
  },
];

const filePages = [
  { slug: 'the-loop', source: `${operator}/SKILL.md`, title: 'The loop and the gates' },
  { slug: 'workflow', source: `${operator}/WORKFLOW.md` },
  { slug: 'reference', source: `${operator}/REFERENCE.md` },
  { slug: 'best-practices', source: `${operator}/BEST_PRACTICES.md` },
  { slug: 'changelog', source: 'CHANGELOG.md' },
];

const pageOf = Object.fromEntries(filePages.map((p) => [p.source, p.slug]));

function classify(markdown) {
  let fence = null;
  return markdown.split('\n').map((line) => {
    const marker = line.match(/^\s*(`{3,}|~{3,})/)?.[1];
    if (fence) {
      if (marker && marker[0] === fence[0] && marker.length >= fence.length && line.trim() === marker) fence = null;
      return { line, code: true };
    }
    if (marker) fence = marker;
    return { line, code: Boolean(marker) };
  });
}

export function splitSections(markdown) {
  const sections = {};
  let current = null;
  for (const { line, code } of classify(markdown)) {
    const heading = !code && line.match(/^## (.+)$/)?.[1];
    if (heading) sections[(current = heading)] = [];
    if (current) sections[current].push(line);
  }
  return Object.fromEntries(Object.entries(sections).map(([name, lines]) => [name, `${lines.join('\n').trim()}\n`]));
}

export function resolveLink(repo, from, target) {
  if (/^([a-z]+:|\/|#)/i.test(target)) return target;
  const [path, anchor] = target.split('#');
  const file = posix.normalize(posix.join(posix.dirname(from), path));
  const fragment = anchor ? `#${anchor}` : '';
  if (pageOf[file]) return `${base}/${pageOf[file]}/${fragment}`;
  if (!existsSync(join(repo, file))) throw new Error(`${from}: the link ${target} matches no page and no file`);
  const kind = statSync(join(repo, file)).isDirectory() ? 'tree' : 'blob';
  return `${github}/${kind}/main/${file.replace(/\/$/, '')}${fragment}`;
}

function rewrite(repo, from, markdown) {
  return classify(markdown)
    .map(({ line, code }) => (code ? line : line.replace(/\]\(([^)\s]+)\)/g, (_, target) => `](${resolveLink(repo, from, target)})`)))
    .join('\n');
}

function page(title, source, body) {
  const front = `---\ntitle: ${JSON.stringify(title)}\neditUrl: ${JSON.stringify(`${github}/edit/main/${source}`)}\n---\n\n`;
  return front + body.trim() + '\n';
}

export function buildPages(repo) {
  const pages = {};
  const parts = splitSections(readFileSync(join(repo, guide), 'utf8'));
  for (const { slug, title, sections } of guidePages) {
    const missing = sections.find((name) => !parts[name]);
    if (missing) throw new Error(`${guide} has no "## ${missing}" section`);
    const body = sections.map((name) => parts[name]).join('\n');
    pages[slug] = page(title ?? sections[0], guide, rewrite(repo, guide, title ? body : body.replace(/^## .*\n/, '')));
  }
  for (const { slug, source, title } of filePages) {
    const text = readFileSync(join(repo, source), 'utf8').replace(/^---\n[\s\S]*?\n---\n/, '');
    const heading = text.match(/^\s*# (.+)\n/);
    if (!heading) throw new Error(`${source} has no top heading`);
    pages[slug] = page(title ?? heading[1], source, rewrite(repo, source, text.slice(heading[0].length)));
  }
  return pages;
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const site = join(dirname(fileURLToPath(import.meta.url)), '..');
  const pages = buildPages(join(site, '..'));
  for (const [slug, text] of Object.entries(pages)) writeFileSync(join(site, 'src/content/docs', `${slug}.md`), text);
  console.log(`sync-docs: wrote ${Object.keys(pages).length} pages`);
}
