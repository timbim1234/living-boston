/**
 * The interface in another language. The engine writes its words in English; a city that ships cities/<id>/locale.ts
 * gets them swapped as they reach the page: whole texts by `words`, texts with a number or a name in them by `rules`.
 * It works on what is shown (text, title, aria-label, placeholder), so the engine code stays as it is and a word that
 * has no translation simply stays English.
 */
export type Rule = [RegExp, string | ((m: string, ...g: string[]) => string)];
export type Locale = {
  /** the language of the page, such as "nl" */
  lang: string;
  /** whole texts, matched without the spaces around them */
  words: Record<string, string>;
  /** tried in order when no whole text matches; the first rule that matches rewrites the text. A rule must not match
   * its own output, or it would rewrite it again. */
  rules?: Rule[];
};

const ATTRS = ['title', 'aria-label', 'placeholder'];

export function translate(loc: Locale) {
  document.documentElement.lang = loc.lang;
  const rules = loc.rules ?? [];
  const tr = (s: string): string => {
    const t = s.trim(); if (!t || !/[A-Za-z]/.test(t)) return s;
    let r: string | undefined = loc.words[t];
    if (r === undefined) for (const [rx, to] of rules) { rx.lastIndex = 0; if (rx.test(t)) { rx.lastIndex = 0; r = t.replace(rx, to as any); break; } }
    return r === undefined || r === t ? s : s.replace(t, r);
  };
  const walk = (n: Node) => {
    if (n.nodeType === 3) { const v = n.nodeValue ?? '', r = tr(v); if (r !== v) n.nodeValue = r; return; }
    if (n.nodeType !== 1) return; const e = n as Element; if (e.tagName === 'SCRIPT' || e.tagName === 'STYLE') return;
    for (const a of ATTRS) { const v = e.getAttribute(a); if (v) { const r = tr(v); if (r !== v) e.setAttribute(a, r); } }
    for (const c of e.childNodes) walk(c);
  };
  walk(document.body);
  new MutationObserver((ms) => {
    for (const m of ms) {
      if (m.type === 'childList') m.addedNodes.forEach(walk);
      else if (m.type === 'characterData') walk(m.target);
      else { const e = m.target as Element, a = m.attributeName!, v = e.getAttribute(a); if (v) { const r = tr(v); if (r !== v) e.setAttribute(a, r); } }
    }
  }).observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS });
}
