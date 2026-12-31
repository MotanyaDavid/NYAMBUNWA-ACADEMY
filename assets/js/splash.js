/* ============================================
   Nyambunwa Academy — Splash Screen
   Shows once per browser session on page load.
   ============================================ */
(function () {
    'use strict';

    // ---- CONFIG (edit these) ----
    var LOGO_PATH   = 'assets/images/NYAMBUNWALOGOv2.jpg';  // ← change to your actual crest filename
    var SITE_NAME   = 'Nyambunwa Academy';
    var TAGLINE     = 'Excel for Scholarship';
    var MIN_SHOW_MS = 1600;   // minimum time splash stays visible
    var MAX_SHOW_MS = 3500;   // hard cutoff in case page never finishes loading
    // ----------------------------

    // Testing shortcuts: add ?splash=1 to force show, ?splash=0 to skip
    var params = new URLSearchParams(window.location.search);
    if (params.get('splash') === '0') return;
    var forceShow = params.get('splash') === '1';

    // Skip if already shown this session (unless forced)
    if (!forceShow && sessionStorage.getItem('splashShown') === '1') return;

    // Inject styles once
    if (!document.getElementById('nas-splash-styles')) {
        var css = document.createElement('style');
        css.id = 'nas-splash-styles';
        css.textContent = [
            '#nas-splash{position:fixed;inset:0;z-index:99999;display:flex;align-items:center;justify-content:center;',
            'background:#1e3a5f;color:#fff;font-family:Inter,system-ui,-apple-system,sans-serif;',
            'opacity:1;transition:opacity .45s ease;overflow:hidden}',
            '#nas-splash.is-out{opacity:0;pointer-events:none}',
            '#nas-splash .nas-inner{text-align:center;padding:24px;max-width:560px;width:100%}',
            '#nas-splash .nas-logo{width:clamp(120px,20vw,220px);height:auto;margin:0 auto 20px;display:block;',
            'animation:nasPulse 1.6s ease-in-out infinite;filter:drop-shadow(0 6px 18px rgba(0,0,0,.35))}',
            '#nas-splash .nas-fallback{width:clamp(96px,18vw,160px);height:clamp(96px,18vw,160px);',
            'margin:0 auto 20px;border-radius:50%;background:#f4c542;color:#1e3a5f;display:none;',
            'align-items:center;justify-content:center;font-size:2rem;font-weight:800;letter-spacing:.05em;',
            'animation:nasPulse 1.6s ease-in-out infinite}',
            '#nas-splash .nas-name{font-size:1.5rem;font-weight:700;letter-spacing:.02em;margin:0}',
            '#nas-splash .nas-tag{font-size:.95rem;color:#f4c542;margin-top:8px;letter-spacing:.05em}',
            '@keyframes nasPulse{0%,100%{transform:scale(1);opacity:1}50%{transform:scale(1.04);opacity:.9}}',
            '@media (prefers-reduced-motion:reduce){#nas-splash .nas-logo,#nas-splash .nas-fallback{animation:none}}',
            'html.nas-lock{overflow:hidden}'
        ].join('');
        document.head.appendChild(css);
    }

    // Lock scrolling while splash is up
    document.documentElement.classList.add('nas-lock');

    // Build splash element
    var splash = document.createElement('div');
    splash.id = 'nas-splash';
    splash.setAttribute('role', 'dialog');
    splash.setAttribute('aria-label', SITE_NAME + ' is loading');

    var inner = document.createElement('div');
    inner.className = 'nas-inner';

    var img = document.createElement('img');
    img.className = 'nas-logo';
    img.src = LOGO_PATH;
    img.alt = SITE_NAME;

    var fallback = document.createElement('div');
    fallback.className = 'nas-fallback';
    fallback.textContent = 'NA';

    // If logo file is missing or slow, show the NA badge instead
    img.addEventListener('error', function () {
        img.style.display = 'none';
        fallback.style.display = 'flex';
    });

    var name = document.createElement('div');
    name.className = 'nas-name';
    name.textContent = SITE_NAME;

    var tag = document.createElement('div');
    tag.className = 'nas-tag';
    tag.textContent = TAGLINE;

    inner.appendChild(img);
    inner.appendChild(fallback);
    inner.appendChild(name);
    inner.appendChild(tag);
    splash.appendChild(inner);

    // Insert as the first child of <body> so it covers everything
    function mount() {
        if (!document.body) return;
        document.body.insertBefore(splash, document.body.firstChild);
    }
    if (document.body) mount();
    else document.addEventListener('DOMContentLoaded', mount);

    // Hide logic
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

    // Hide when page is loaded AND min time has passed
    setTimeout(function () {
        if (document.readyState === 'complete') hide();
        else window.addEventListener('load', hide);
    }, MIN_SHOW_MS);

    // Hard cutoff — never block longer than MAX_SHOW_MS
    setTimeout(hide, MAX_SHOW_MS);

    // Click / tap / key dismisses early
    splash.addEventListener('click', hide);
    splash.addEventListener('keydown', hide);
})();