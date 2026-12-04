import { headers } from "next/headers";
import { MATHJAX_READY_EVENT } from "@/modules/academy/solution-player/constants";

// MathJax 3 (SVG output), bundled locally in public/academy/vendor. The player starts typesetting, not MathJax.
// Plain script tags with the page's CSP nonce: next/script's beforeInteractive is only honoured in the root layout,
// so it was silently skipped here and the maths never typeset.
const MATHJAX_CONFIG = `window.MathJax = {
  tex: { inlineMath: [['\\\\(', '\\\\)']], displayMath: [['\\\\[', '\\\\]']] },
  svg: { fontCache: 'global' },
  options: { enableMenu: false },
  startup: {
    typeset: false,
    ready() {
      MathJax.startup.defaultReady();
      window.dispatchEvent(new Event('${MATHJAX_READY_EVENT}'));
    }
  }
};`;

export async function MathJaxScripts() {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <>
      <script nonce={nonce} dangerouslySetInnerHTML={{ __html: MATHJAX_CONFIG }} />
      <script nonce={nonce} src="/academy/vendor/mathjax/tex-svg-full.js" />
    </>
  );
}
