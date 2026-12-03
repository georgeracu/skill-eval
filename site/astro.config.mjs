import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import starlightLinksValidator from 'starlight-links-validator';
import lucode from 'lucode-starlight';

export default defineConfig({
  site: 'https://georgeracu.com',
  base: '/skill-eval',
  integrations: [
    starlight({
      title: 'skill-eval',
      description: 'Eval-driven improvement loop for agent skills, with a with-skill/without-skill baseline, a blind judge, and two human gates.',
      locales: { root: { label: 'English', lang: 'en-GB' } },
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/georgeracu/skill-eval' }],
      editLink: { baseUrl: 'https://github.com/georgeracu/skill-eval/edit/main/site/' },
      plugins: [
        lucode({
          footerText:
            'Built with [Starlight](https://starlight.astro.build/) and the [Lucode theme](https://lucas-labs.github.io/lucode-starlight-theme/) by [lucas-labs](https://github.com/lucas-labs), which is based on [starlight-theme-black](https://github.com/adrian-ub/starlight-theme-black) and inspired by the [shadcn/ui](https://ui.shadcn.com/) documentation theme.',
        }),
        starlightLinksValidator(),
      ],
      sidebar: [
        { label: 'Guides', items: [{ slug: 'getting-started' }, { slug: 'eval-pack' }, { slug: 'reading-the-numbers' }] },
        { label: 'Operator guide', items: [{ slug: 'the-loop' }, { slug: 'workflow' }, { slug: 'reference' }, { slug: 'best-practices' }] },
        { label: 'Project', items: [{ slug: 'changelog' }] },
      ],
    }),
  ],
});
