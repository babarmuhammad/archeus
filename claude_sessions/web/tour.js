/* ── the guided tour ──────────────────────────────────────────
   A coach-mark, not a modal. The point of a tour of an application is to be
   IN the application while it is explained, so this navigates to the screen a
   step is about, rings the thing it is pointing at, and puts the card BESIDE
   it. A full-screen dialog explaining a screen you cannot see is a manual with
   extra steps.

   The card used to be docked in the bottom-right corner by CSS, with no
   placement code at all. That made a ring and its explanation two unrelated
   things on opposite sides of the window, thirty-seven times over — the reader
   had to re-find the glowing element after every sentence. `_place` is the
   whole fix and it is deliberately dumb: measure the target, pick the side with
   room, clamp to the viewport.

   The steps are not here. `claude_sessions/tour.py` is the one place the
   narrative is written, because the terminal UI prints the same words and
   `tools/gen_tour.py` writes them into the website — so this fetches them once
   per tour and holds them for the session.

   Two tours: `short` is the first five minutes and ends with a session
   launched; `long` is every function archeus has, what it is for, and the
   thing people miss about it.

   Motion: this obeys `motion:off` and it animates `transform`/`opacity` only —
   the ring is a `box-shadow` that is set, never transitioned to. Anything that
   forces a compositor readback tears the Qt surface (see CLAUDE.md), and a
   feature whose whole job is to draw attention is the last place to risk it. */
const TOUR = {
  steps: [], i: 0, which: '', on: false, _cache: {}, _gen: 0,

  /* localStorage, wrapped: it throws in a private window and comes back empty
     after cleared site data. Remembering where a tour got to is a per-viewer
     convenience and nothing may depend on it. */
  _seen(v) {
    try {
      if (v === undefined) return localStorage.getItem('archeus.tour') || '';
      localStorage.setItem('archeus.tour', v);
    } catch (e) { /* no store: the tour simply offers itself again */ }
    return '';
  },

  async start(which, from) {
    which = which || 'short';
    const gen = ++this._gen;
    if (!this._cache[which]) {
      try {
        const d = await api('/api/tour?which=' + encodeURIComponent(which));
        if (d && Array.isArray(d.steps) && d.steps.length) this._cache[which] = d.steps;
      } catch (e) { /* not cached: the next start() asks again */ }
    }
    // a later start() owns the tour now: a slower earlier reply must not overwrite it
    if (gen !== this._gen) return;
    this.steps = this._cache[which] || [];
    if (!this.steps.length) { toast('The tour could not be loaded', 'err'); return; }
    this.which = which;
    this.i = Math.max(0, Math.min(this.steps.length - 1, from || 0));
    this.on = true;
    this._seen(which + ':running');
    document.addEventListener('keydown', this._key);
    /* The card is placed against a rect, so anything that moves the rect has to
       re-place it. Both are passive and both are removed in stop() — a listener
       that outlives the tour is a listener nobody will think to look for. */
    addEventListener('resize', this._follow, { passive: true });
    addEventListener('scroll', this._follow, { passive: true, capture: true });
    this.show();
  },

  stop(done) {
    this.on = false;
    this._gen++; // a start() still fetching must not reopen the tour just skipped
    this._ring(null);
    const h = $('#tour'); if (h) { h.hidden = true; h.innerHTML = ''; h.style.transform = ''; }
    document.removeEventListener('keydown', this._key);
    removeEventListener('resize', this._follow, { passive: true });
    removeEventListener('scroll', this._follow, { passive: true, capture: true });
    this._seen(done ? this.which + ':done' : this.which + ':' + this.i);
  },

  next() { if (this.i + 1 >= this.steps.length) return this.stop(true); this.i++; this.show(); },
  back() { if (this.i > 0) { this.i--; this.show(); } },

  _key(e) {
    if (!TOUR.on) return;
    if (e.key === 'Escape') { TOUR.stop(); e.preventDefault(); }
    else if (e.key === 'ArrowRight') { TOUR.next(); e.preventDefault(); }
    else if (e.key === 'ArrowLeft') { TOUR.back(); e.preventDefault(); }
  },

  /* Named, so removeEventListener can find it again. Re-reads the ring rather
     than caching a node: the thing it points at is re-rendered by half the
     screens in this app. */
  _follow() {
    if (TOUR.on) TOUR._place(document.querySelector('.tspot'));
  },

  /* Beside the target, on the side with room. The card is 360px of fixed-
     position box and the target is anything from a 28px sidebar row to a tab,
     so there is no one right side — try right, then left, then below, then take
     whichever the clamp can fit. Written as a transform so the move stays on
     the compositor; see the #tour block in app.css. */
  _place(el) {
    const h = $('#tour'); if (!h || h.hidden) return;
    const GAP = 14, EDGE = 16;
    const vw = innerWidth, vh = innerHeight;
    // narrow windows dock the card in CSS; placing it there fights the rule
    if (vw <= 620) { h.style.transform = ''; return; }
    const c = h.getBoundingClientRect();
    const w = c.width || 360, ht = c.height || 220;
    if (!el) {            // no target on this step: the old corner
      h.style.transform = `translate3d(${Math.round(vw - w - EDGE)}px,${Math.round(vh - ht - EDGE)}px,0)`;
      return;
    }
    const r = el.getBoundingClientRect();
    let x = r.right + GAP;
    if (x + w > vw - EDGE) x = r.left - GAP - w;          // flip to the left
    if (x < EDGE) { x = Math.min(r.left, vw - w - EDGE); } // no room either side
    let y = r.top + r.height / 2 - ht / 2;                 // centred on the target
    if (x <= r.right && x + w >= r.left) y = r.bottom + GAP;  // stacked, not beside
    y = Math.max(EDGE, Math.min(y, vh - ht - EDGE));
    h.style.transform = `translate3d(${Math.round(Math.max(EDGE, x))}px,${Math.round(y)}px,0)`;
  },

  /* The ring is a class on the real element, so it follows the element through
     a re-render only as far as the element survives one — which is why `show()`
     re-resolves the target after navigating rather than holding a node. */
  _ring(el) {
    document.querySelectorAll('.tspot').forEach(n => n.classList.remove('tspot'));
    if (el) el.classList.add('tspot');
  },

  /* Where a step points. A `page` step rings its SECTION row in the sidebar
     (that is what the user would click), a `tab` step rings the tab — and when
     no project is open there is no tab to ring, which is not an error: the card
     still says what it is and where it lives. */
  _target(s) {
    if (s.tab) return document.querySelector('[data-tab="' + s.tab + '"]');
    if (s.page && SEC_OF[s.page]) return document.querySelector('[data-nav="' + SEC_OF[s.page] + '"]');
    if (s.page === 'home') return document.querySelector('#logo') || document.querySelector('#nav');
    return null;
  },

  async show() {
    if (!this.on) return;
    const s = this.steps[this.i];
    if (!s) return this.stop(true);
    /* Navigate first, THEN resolve the target: `go()` rewrites the nav and the
       tab strip, so a node looked up before it is a node no longer in the
       document. */
    if (s.page && s.page !== PAGE_ && !s.tab) {
      if (s.page === 'home') go('home'); else go(s.page);
    } else if (s.tab && PAGE_ === 'project' && TAB !== s.tab) {
      openTab(s.tab);
    }
    await new Promise(r => setTimeout(r, 0));
    if (!this.on) return;
    const el = this._target(s);
    /* PAINT first: the card is placed against its own height, and an unpainted
       card has none. Then ring, then place — and bring the target into view
       first, because a card beside something off screen is a card off screen. */
    this.paint(s);
    this._ring(el);
    if (el) el.scrollIntoView({ block: 'nearest', inline: 'nearest',
      behavior: document.documentElement.classList.contains('mo-off') ? 'auto' : 'smooth' });
    this._place(el);
  },

  paint(s) {
    const h = $('#tour'); if (!h) return;
    const n = this.steps.length, last = this.i + 1 >= n;
    const where = s.tab && PAGE_ !== 'project'
      ? '<div class="twhere">Open a project to see this one — it is a tab inside every project.</div>' : '';
    const key = s.key ? `<span class="tkey" title="The key that reaches this in the terminal UI">${esc(s.key)}</span>` : '';
    h.hidden = false;
    h.innerHTML = `<div class="tcard" role="dialog" aria-label="Guided tour">
      <div class="thead"><span class="tstep">${this.i + 1} / ${n}</span>${key}
        <span class="sp"></span>
        <button class="btn sm" id="tSkip" title="Esc">${ic('close')}</button></div>
      <h4>${esc(s.title)}</h4>
      <p>${esc(s.body)}</p>${where}
      ${s.docs_url ? `<a class="tdoc" href="${esc(s.docs_url)}" target="_blank"
        rel="noopener">Read more in the manual ${ic('ext')}</a>` : ''}
      <div class="tbar"><div class="tprog"><i style="transform:scaleX(${(this.i + 1) / n})"></i></div></div>
      <div class="trow">
        <button class="btn sm" id="tBack" ${this.i ? '' : 'disabled'}>Back</button>
        <button class="btn sm pri" id="tNext">${last ? 'Finish' : 'Next'}</button>
      </div></div>`;
    $('#tSkip').onclick = () => this.stop();
    $('#tBack').onclick = () => this.back();
    $('#tNext').onclick = () => this.next();
  },
};
window.TOUR = TOUR;
