import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { after, test } from 'node:test';
import { buildPages, resolveLink, splitSections } from './sync-docs.mjs';

const readme = (extra = '') => `# skill-eval

Opening paragraph.

## Install

See [the reference](skills/skill-eval/REFERENCE.md#a-pack-outside-the-skill).

\`\`\`
## not a heading [code](skills/missing.md)
\`\`\`

## A first iteration

Run it.

## What an iteration costs

Tokens.

## The eval pack

The cases.

### Letting a run use the shell

Settings.

## The tool on itself

Itself.

## What the numbers are and are not

Numbers.

## Checking the instrument

Calibration.${extra}
`;

const roots = [];
function repoWith(files = {}) {
  const repo = mkdtempSync(join(tmpdir(), 'sync-docs-'));
  roots.push(repo);
  const all = {
    'README.md': readme(),
    'CHANGELOG.md': '# Changelog\n\nEntries.\n',
    'skills/skill-eval/SKILL.md': '---\nname: skill-eval\n---\n\n# skill-eval\n\n## The loop\n\nSee [step 3](WORKFLOW.md#step-3).\n',
    'skills/skill-eval/WORKFLOW.md': '# skill-eval workflow\n\nBack to [the loop](SKILL.md#the-loop).\n',
    'skills/skill-eval/REFERENCE.md': '# skill-eval reference\n\nSee [below](#below) and [the site](https://example.org/x).\n',
    'skills/skill-eval/BEST_PRACTICES.md': '# skill-eval best practices\n\nA [fixture](../../fixtures/case.md) and [results](evals/results/).\n',
    'fixtures/case.md': 'case\n',
    'skills/skill-eval/evals/results/iteration-1.md': 'result\n',
    ...files,
  };
  for (const [path, text] of Object.entries(all)) {
    mkdirSync(join(repo, dirname(path)), { recursive: true });
    writeFileSync(join(repo, path), text);
  }
  return repo;
}

after(() => roots.forEach((r) => rmSync(r, { recursive: true, force: true })));

test('the README splits at level-two headings outside code, and a subsection stays in its section', () => {
  const sections = splitSections(readme());
  assert.deepEqual(Object.keys(sections), [
    'Install',
    'A first iteration',
    'What an iteration costs',
    'The eval pack',
    'The tool on itself',
    'What the numbers are and are not',
    'Checking the instrument',
  ]);
  assert.equal(sections['The eval pack'], '## The eval pack\n\nThe cases.\n\n### Letting a run use the shell\n\nSettings.\n');
});

test('a page of several sections keeps their headings under the given title', () => {
  const page = buildPages(repoWith())['getting-started'];
  assert.match(page, /^---\ntitle: "Getting started"\neditUrl: "https:\/\/github.com\/georgeracu\/skill-eval\/edit\/main\/README.md"\n---\n\n## Install\n/);
  assert.match(page, /\n## A first iteration\n\nRun it.\n$/);
});

test('a page of one section takes its heading as the title, and the heading leaves the body', () => {
  const page = buildPages(repoWith())['eval-pack'];
  assert.equal(page.split('---\n')[1], 'title: "The eval pack"\neditUrl: "https://github.com/georgeracu/skill-eval/edit/main/README.md"\n');
  assert.doesNotMatch(page, /## The eval pack/);
});

test("a file's top heading becomes the title and leaves the body, and its front matter is dropped", () => {
  const pages = buildPages(repoWith());
  assert.equal(
    pages.workflow,
    '---\ntitle: "skill-eval workflow"\neditUrl: "https://github.com/georgeracu/skill-eval/edit/main/skills/skill-eval/WORKFLOW.md"\n---\n\nBack to [the loop](/skill-eval/the-loop/#the-loop).\n',
  );
  assert.match(pages['the-loop'], /^---\ntitle: "The loop and the gates"\n/);
  assert.doesNotMatch(pages['the-loop'], /name: skill-eval|# skill-eval\n/);
  assert.match(pages.changelog, /^---\ntitle: "Changelog"\neditUrl: ".*\/edit\/main\/CHANGELOG.md"\n---\n\nEntries.\n$/);
});

test('a link between two sources becomes a site link', () => {
  const repo = repoWith();
  assert.equal(resolveLink(repo, 'README.md', 'skills/skill-eval/REFERENCE.md#a-pack-outside-the-skill'), '/skill-eval/reference/#a-pack-outside-the-skill');
  assert.equal(resolveLink(repo, 'skills/skill-eval/SKILL.md', 'WORKFLOW.md#step-3'), '/skill-eval/workflow/#step-3');
  assert.equal(resolveLink(repo, 'skills/skill-eval/WORKFLOW.md', 'BEST_PRACTICES.md'), '/skill-eval/best-practices/');
});

test('any other relative link becomes a GitHub link on main', () => {
  const repo = repoWith();
  assert.equal(resolveLink(repo, 'skills/skill-eval/BEST_PRACTICES.md', '../../fixtures/case.md'), 'https://github.com/georgeracu/skill-eval/blob/main/fixtures/case.md');
  assert.equal(resolveLink(repo, 'skills/skill-eval/BEST_PRACTICES.md', 'evals/results/'), 'https://github.com/georgeracu/skill-eval/tree/main/skills/skill-eval/evals/results');
});

test('an absolute link and a link within the page stay as they are, and code is not rewritten', () => {
  const pages = buildPages(repoWith());
  assert.match(pages.reference, /\[below\]\(#below\) and \[the site\]\(https:\/\/example.org\/x\)/);
  assert.match(pages['getting-started'], /## not a heading \[code\]\(skills\/missing.md\)/);
});

test('a missing README section fails with its name', () => {
  const repo = repoWith({ 'README.md': readme().replace('## The tool on itself', '## Dogfooding') });
  assert.throws(() => buildPages(repo), { message: 'README.md has no "## The tool on itself" section' });
});

test('a relative link that matches no page and no file fails with the link', () => {
  const repo = repoWith({ 'README.md': readme('\n\nSee [gone](docs/gone.md).') });
  assert.throws(() => buildPages(repo), { message: 'README.md: the link docs/gone.md matches no page and no file' });
});
