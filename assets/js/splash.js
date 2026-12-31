/* ============================================
   Nyambunwa Academy — New Year 2027 Poster Splash
   Shows once per browser session on page load.
   ============================================ */
(function () {
    'use strict';

    // ---- CONFIG ----
    var POSTER_PATH = '/assets/images/New%20year.jpeg'; // "New year.jpeg" (space encoded)
    var ALT_TEXT    = 'Happy New Year 2027 from Nyambunwa Academy';
    var MIN_SHOW_MS = 12000;   // minimum time visible (click dismisses earlier)
    var MAX_SHOW_MS = 15000;   // hard cutoff in case page never finishes loading
    // ----------------

    // Testing shortcuts: ?splash=1 forces show, ?splash=0 skips
    var params = new URLSearchParams(window.location.search);
    if (params.get('splash') === '0') return;
    var forceShow = params.get('splash') === '1';

    // Only once per browser session (unless forced)
    if (!forceShow && sessionStorage.getItem('splashShown') === '1') return;

    // Inject CSS once
    if (!document.getElementById('nas-splash-styles')) {
        var css = document.createElement('style');
        css.id = 'nas-splash-styles';
        css.textContent = [
            '#nas-splash{position:fixed;inset:0;z-index:99999;display:flex;align-items:center;justify-content:center;',
            'background:radial-gradient(circle at 50% 35%,#0d2b7a 0%,#061747 65%,#030d2b 100%);',
            'padding:16px;box-sizing:border-box;opacity:1;transition:opacity .45s ease;overflow:hidden;cursor:pointer}',
            '#nas-splash.is-out{opacity:0;pointer-events:none}',
            '#nas-splash .nas-poster-wrap{position:relative;display:flex;align-items:center;justify-content:center;',
            'max-width:100%;max-height:100%}',
            '#nas-splash .nas-poster{max-width:min(92vw,520px);max-height:86vh;width:auto;height:auto;',
            'object-fit:contain;border-radius:14px;display:block;',
            'box-shadow:0 20px 60px rgba(0,0,0,.6),0 0 0 2px rgba(244,197,66,.35);',
            'animation:nasFadeIn .45s ease-out}',
            '#nas-splash .nas-hint{position:absolute;bottom:-34px;left:50%;transform:translateX(-50%);',
            'white-space:nowrap;font-family:Inter,system-ui,sans-serif;font-size:.78rem;',
            'color:rgba(255,255,255,.8);letter-spacing:.04em}',
            '#nas-splash .nas-close{position:absolute;top:-14px;right:-14px;width:34px;height:34px;',
            'border-radius:50%;border:none;background:#f4c542;color:#061747;font-size:1.1rem;font-weight:700;',
            'cursor:pointer;display:flex;align-items:center;justify-content:center;',
            'box-shadow:0 4px 14px rgba(0,0,0,.45);line-height:1}',
            '#nas-splash .nas-fallback{display:none;max-width:460px;text-align:center;color:#fff;',
            'font-family:Inter,system-ui,sans-serif;padding:32px 24px;border-radius:16px;',
            'background:rgba(255,255,255,.06);border:1px solid rgba(244,197,66,.4)}',
            '#nas-splash .nas-fallback h2{margin:0 0 8px;font-size:1.6rem;color:#f4c542}',
            '#nas-splash .nas-fallback p{margin:0;font-size:1rem;line-height:1.5}',
            '@keyframes nasFadeIn{from{opacity:0;transform:scale(.96)}to{opacity:1;transform:scale(1)}}',
            '@media (max-width:600px){',
            '#nas-splash{padding:10px}',
            '#nas-splash .nas-poster{max-width:96vw;max-height:82vh;border-radius:10px}',
            '#nas-splash .nas-hint{bottom:-28px;font-size:.72rem}',
            '#nas-splash .nas-close{top:-10px;right:-6px;width:30px;height:30px;font-size:1rem}',
            '}',
            '@media (prefers-reduced-motion:reduce){#nas-splash .nas-poster{animation:none}}',
            'html.nas-lock{overflow:hidden}'
        ].join('');
        document.head.appendChild(css);
    }

    document.documentElement.classList.add('nas-lock');

    // Build splash
    var splash = document.createElement('div');
    splash.id = 'nas-splash';
    splash.setAttribute('role', 'dialog');
    splash.setAttribute('aria-label', ALT_TEXT);

    var wrap = document.createElement('div');
    wrap.className = 'nas-poster-wrap';

    var img = document.createElement('img');
    img.className = 'nas-poster';
    img.src = POSTER_PATH;
    img.alt = ALT_TEXT;

    var closeBtn = document.createElement('button');
    closeBtn.className = 'nas-close';
    closeBtn.type = 'button';
    closeBtn.setAttribute('aria-label', 'Close splash screen');
    closeBtn.innerHTML = '&times;';

    var hint = document.createElement('div');
    hint.className = 'nas-hint';
    hint.textContent = 'Tap anywhere to continue';

    var fallback = document.createElement('div');
    fallback.className = 'nas-fallback';
    fallback.innerHTML = '<h2>Happy New Year 2027</h2><p>Warm wishes from Nyambunwa Academy</p>';

    // If poster fails to load, show text fallback
    img.addEventListener('error', function () {
        img.style.display = 'none';
        closeBtn.style.display = 'none';
        hint.style.display = 'none';
        fallback.style.display = 'block';
        wrap.appendChild(fallback);
    });

    wrap.appendChild(img);
    wrap.appendChild(closeBtn);
    wrap.appendChild(hint);
    splash.appendChild(wrap);

    function mount() {
        if (!document.body) return;
        document.body.insertBefore(splash, document.body.firstChild);
    }
    if (document.body) mount();
    else document.addEventListener('DOMContentLoaded', mount);

    // Dismiss logic
    var hidden = false;
    function hide() {
        if (hidden) return;
        hidden = true;
        splash.classList.add('is-out');
        document.documentElement.classList.remove('nas-lock');
        sessionStorage.setItem('splashShown', '1');
        setTimeout(function () {
            if (splash.parentNode) splash.parentNode.removeChild(splash);
        }, 500);
    }

    // Allow immediate dismissal on click / close button / Escape
    splash.addEventListener('click', hide);
    closeBtn.addEventListener('click', function (e) {
        e.stopPropagation();
        hide();
    });
    document.addEventListener('keydown', function (e) {
        if (e.key === 'Escape') hide();
    });

    // Auto-hide after minimum time + page load
    setTimeout(function () {
        if (document.readyState === 'complete') hide();
        else window.addEventListener('load', hide);
    }, MIN_SHOW_MS);

    // Hard safety cutoff
    setTimeout(hide, MAX_SHOW_MS);
})();