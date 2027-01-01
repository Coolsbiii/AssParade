(function () {
  'use strict';
  var app = document.getElementById('app');
  var $ = function (sel, el) { return (el || document).querySelector(sel); };
  var $$ = function (sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); };

  var PER_PAGE = 24;
  var MONTHS_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July',
    'August', 'September', 'October', 'November', 'December'];

  var state = { all: [], models: [], tags: [], loaded: false, menu: '', tagCache: {}, tagLoading: {} };
  var view = { kind: '', slug: '' };
  var currentSources = [];
  var cleanups = [];

  // Views register teardown work here (promo timer, player watchdog) so navigating away
  // never leaves a timer that touches the next page's DOM.
  function onCleanup(fn) { cleanups.push(fn); }
  function runCleanup() {
    while (cleanups.length) {
      var fn = cleanups.pop();
      try { fn(); } catch (err) {}
    }
  }

  // ---------- helpers ----------
  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  // Same rules as server.js slugify (NFKD, ASCII only, dashes, 80 chars) so tag/model
  // keys built in the browser match the keys the server builds.
  function slugify(text) {
    return String(text || '').normalize('NFKD').replace(/[^\x20-\x7e]/g, '')
      .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 80);
  }
  function longDate(iso) {
    var p = String(iso || '').split('-').map(Number);
    if (!p[0] || !p[1] || !p[2]) return '';
    return MONTHS_LONG[p[1] - 1] + ' ' + p[2] + ', ' + p[0];
  }
  function fmtViews(n) {
    n = Number(n) || 0;
    return n >= 1000000 ? (n / 1000000).toFixed(1) + 'M' : n >= 1000 ? (n / 1000).toFixed(1) + 'k' : String(n);
  }
  function bg(url) { return url ? 'background-image:url(&quot;' + esc(url) + '&quot;)' : ''; }
  function qs(name) { return new URLSearchParams(location.search).get(name) || ''; }
  function searchTerms() {
    return qs('q').toLowerCase().split(/\s+/).filter(function (t) { return !!t; });
  }
  function watchHref(s) { return '/video/' + s.id + '/' + encodeURIComponent(s.slug); }
  function modelHref(m) { return '/model/' + encodeURIComponent(m.slug); }
  function tagHref(t) { return '/videos?tag=' + encodeURIComponent(slugify(t)); }
  function tagLabel(key) {
    var hit = state.tags.filter(function (t) { return t.key === key; })[0];
    return hit ? hit.label : key;
  }

  function go(url, replace) {
    state.menu = '';
    if (replace) history.replaceState({}, '', url); else history.pushState({}, '', url);
    render();
    window.scrollTo(0, 0);
  }
  function videosUrl(params) {
    var sp = new URLSearchParams();
    Object.keys(params).forEach(function (k) { if (params[k]) sp.set(k, params[k]); });
    var q = sp.toString();
    return '/videos' + (q ? '?' + q : '');
  }

  // ---------- cards ----------
  function cardHTML(s) {
    var actors = (s.actors || []);
    var shown = actors.slice(0, 3).map(function (a) {
      return '<a href="' + modelHref(a) + '" data-link>' + esc(a.name) + '</a>';
    }).join(', ');
    var extra = actors.length > 3 ? ' <span class="plus">+' + (actors.length - 3) + '</span>' : '';
    var titleAttr = esc(s.title) + ' Porn Photo with ' + esc(actors.map(function (a) { return a.name; }).join(', ')) + ' naked';
    var src = s.thumb || s.art || '';
    return '<article class="card">' +
      '<a class="thumb" href="' + watchHref(s) + '" data-link aria-label="' + titleAttr + '">' +
        (src ? '<img loading="lazy" decoding="async" src="' + esc(src) + '" alt="' + titleAttr + '">' : '') +
        '<span class="dur">' + esc(s.durText) + '</span>' +
      '</a>' +
      '<div class="cinfo">' +
        '<div class="crow1">' +
          '<a class="ctitle" href="' + watchHref(s) + '" data-link title="' + esc(s.title) + '">' + esc(s.title) + '</a>' +
          '<span class="cdate">' + esc(s.dateText || '') + '</span>' +
        '</div>' +
        '<div class="cactors">' + (shown || 'Ass Parade') + extra + '</div>' +
        '<div class="csite">Ass Parade</div>' +
      '</div>' +
    '</article>';
  }

  function gridHTML(list) {
    if (!list.length) return '<p class="empty">No scenes found.</p>';
    return '<div class="grid">' + list.map(cardHTML).join('') + '</div>';
  }

  function railHTML(title, moreLabel, moreHref, list) {
    if (!list.length) return '';
    return '<section class="wrap">' +
      '<div class="secbar"><h2>' + esc(title) + '</h2>' +
        '<a class="more" href="' + moreHref + '" data-link>' + esc(moreLabel) + '</a></div>' +
      '<div class="rail" data-rail>' + list.map(cardHTML).join('') + '</div>' +
    '</section>';
  }

  function adSlotHTML() {
    return '<div class="wrap"><a class="adslot" href="/videos" data-link>' +
      '<div class="adslot-in">' +
        '<span class="adslot-badge">BANG BROS</span>' +
        '<span class="adslot-text">AssParade — every scene, full length, free. <span>No commitments, easy cancel online anytime!</span></span>' +
        '<span class="adslot-btn">WATCH NOW</span>' +
      '</div></a></div>';
  }

  function modelCardHTML(m) {
    return '<a class="gcard" href="' + modelHref(m) + '" data-link data-name="' + esc((m.name || '').toLowerCase()) + '">' +
      '<div class="gimg">' + (m.thumb ? '<img loading="lazy" decoding="async" src="' + esc(m.thumb) + '" alt="' + esc(m.name) + '">' : '') + '</div>' +
      '<div class="gname">' + esc(m.name) + '<span class="gcount">' + m.count + ' videos</span></div>' +
    '</a>';
  }

  function pagerHTML(total, page) {
    var pages = Math.max(1, Math.ceil(total / PER_PAGE));
    if (pages <= 1) return '';
    var from = Math.max(1, Math.min(page - 2, pages - 4));
    var to = Math.min(pages, from + 4);
    var html = '<div class="pager">';
    html += '<button data-pg="1" title="First Page" aria-label="First Page"' + (page === 1 ? ' disabled' : '') + '>«</button>';
    html += '<button class="pgwords" data-pg="' + Math.max(1, page - 1) + '"' + (page === 1 ? ' disabled' : '') + '>Previous Page</button>';
    html += '<button data-pg="' + Math.max(1, page - 1) + '" aria-label="Previous"' + (page === 1 ? ' disabled' : '') + '>‹</button>';
    for (var p = from; p <= to; p++) {
      html += '<button data-pg="' + p + '"' + (p === page ? ' class="on" aria-current="page"' : '') + '>' + p + '</button>';
    }
    html += '<button data-pg="' + Math.min(pages, page + 1) + '" aria-label="Next"' + (page === pages ? ' disabled' : '') + '>›</button>';
    html += '<button class="pgwords" data-pg="' + Math.min(pages, page + 1) + '"' + (page === pages ? ' disabled' : '') + '>Next Page</button>';
    html += '<button data-pg="' + pages + '" title="Last Page" aria-label="Last Page"' + (page === pages ? ' disabled' : '') + '>»</button>';
    html += '</div>';
    return html;
  }

  // ---------- home ----------
  function promoHTML(latest) {
    var slides = [
      { kicker: 'ASS PARADE', title: 'Every Scene. Full Length. Free.', sub: 'No paywall, no signup — every full-length scene free.', cta: 'WATCH NOW', href: '/videos', art: (latest[0] || {}).art || '' },
      { kicker: 'NEW THIS WEEK', title: (latest[0] || {}).title || 'Ass Parade', sub: 'Now playing in full — ' + ((latest[0] || {}).durText || '') + ' complete scene.', cta: 'PLAY FREE', href: latest[0] ? watchHref(latest[0]) : '/videos', art: (latest[1] || latest[0] || {}).art || '' },
      { kicker: 'NO COMMITMENTS', title: 'Easy Cancel Online Anytime!', sub: 'The whole AssParade catalogue in full, free on every device.', cta: 'BROWSE ALL', href: '/videos', art: (latest[2] || latest[0] || {}).art || '' }
    ];
    var track = slides.map(function (s) {
      return '<a class="promo-slide" href="' + s.href + '" data-link style="background-image:linear-gradient(90deg,rgba(0,0,0,.86),rgba(0,0,0,.3)),url(\'' + esc(s.art) + '\')">' +
        '<span class="promo-copy">' +
          '<span class="promo-kicker">' + esc(s.kicker) + '</span>' +
          '<span class="promo-title" style="display:block">' + esc(s.title) + '</span>' +
          '<span class="promo-sub" style="display:block">' + esc(s.sub) + '</span>' +
          '<span class="promo-cta">' + esc(s.cta) + '</span>' +
        '</span>' +
      '</a>';
    }).join('');
    var dots = slides.map(function (_, i) { return '<i' + (i === 0 ? ' class="on"' : '') + '></i>'; }).join('');
    return '<section class="promo" id="promo">' +
      '<div class="promo-track" id="promo-track">' + track + '</div>' +
      '<div class="promo-nav">' +
        '<button id="promo-prev" aria-label="Previous">‹</button>' +
        '<div class="promo-dots" id="promo-dots">' + dots + '</div>' +
        '<button id="promo-next" aria-label="Next">›</button>' +
      '</div>' +
    '</section>';
  }

  function homeView() {
    if (!state.all.length) return '<div class="wrap loading-note">No scenes in the catalogue yet.</div>';
    var latest = state.all.slice(0, 12);
    var viewed = state.all.slice().sort(function (a, b) { return (b.views || 0) - (a.views || 0); }).slice(0, 12);
    return promoHTML(latest) +
      railHTML('Ass Parade Videos', 'View All', '/videos', latest.slice(0, 10)) +
      adSlotHTML() +
      railHTML('Most Viewed', 'More videos', '/videos?sort=views', viewed.slice(0, 10)) +
      '<section class="wrap"><div class="secbar"><h2>Ass Parade Girls</h2>' +
        '<a class="more" href="/girls" data-link>More girls</a></div>' +
        '<div class="girls-rail">' + state.models.slice(0, 12).map(function (m) {
          return '<a class="girl" href="' + modelHref(m) + '" data-link>' +
            '<div class="gimg">' + (m.thumb ? '<img loading="lazy" decoding="async" src="' + esc(m.thumb) + '" alt="' + esc(m.name) + '">' : '') + '</div>' +
            '<div class="gname">' + esc(m.name) + '</div></a>';
        }).join('') + '</div>' +
      '</section>';
  }

  // ---------- videos list ----------
  // Tags in the list API are cut to 12 per scene, so a tag filter asks the server
  // (/api/scenes?tag=, which checks the full tag list on every scene) and caches it.
  function fetchTag(tag) {
    if (state.tagLoading[tag]) return;
    state.tagLoading[tag] = true;
    fetch('/api/scenes?tag=' + encodeURIComponent(tag)).then(function (r) {
      if (!r.ok) throw new Error('tag ' + r.status);
      return r.json();
    }).then(function (data) {
      state.tagCache[tag] = data.scenes || [];
      delete state.tagLoading[tag];
      if (state.loaded && qs('tag') === tag) render();
    }).catch(function () {
      state.tagCache[tag] = [];
      delete state.tagLoading[tag];
      if (state.loaded && qs('tag') === tag) render();
    });
  }

  function matchScene(scene, terms, year) {
    if (year && String(scene.date || '').slice(0, 4) !== year) return false;
    if (!terms.length) return true;
    var hay = (scene.title || '').toLowerCase() + ' '
      + (scene.actors || []).map(function (a) { return (a.name || '').toLowerCase(); }).join(' ') + ' '
      + (scene.tags || []).join(' ').toLowerCase();
    for (var i = 0; i < terms.length; i++) {
      if (hay.indexOf(terms[i]) === -1) return false;
    }
    return true;
  }

  function relevance(scene, terms) {
    var title = (scene.title || '').toLowerCase();
    var score = 0;
    if (terms.length && title.indexOf(terms.join(' ')) !== -1) score += 6;
    terms.forEach(function (t) {
      if (title.indexOf(t) === 0) score += 6;
      else if (title.indexOf(t) !== -1) score += 4;
      if ((scene.actors || []).some(function (a) { return (a.name || '').toLowerCase().indexOf(t) !== -1; })) score += 3;
      if ((scene.tags || []).some(function (x) { return String(x).toLowerCase().indexOf(t) !== -1; })) score += 1;
    });
    score += Math.min(2, (Number(scene.views) || 0) / 500000);
    return score;
  }

  function sorted(list) {
    var hasQ = !!qs('q');
    var sort = qs('sort') || (hasQ ? 'relevance' : 'newest');
    var arr = list.slice();
    if (sort === 'views') arr.sort(function (a, b) { return (b.views || 0) - (a.views || 0); });
    else if (sort === 'longest') arr.sort(function (a, b) { return b.dur - a.dur; });
    else if (sort === 'az') arr.sort(function (a, b) { return a.title.localeCompare(b.title); });
    else if (sort === 'relevance' && hasQ) {
      var terms = searchTerms();
      arr = arr.map(function (s, i) { return { s: s, i: i, score: relevance(s, terms) }; })
        .sort(function (a, b) { return b.score - a.score || a.i - b.i; })
        .map(function (x) { return x.s; });
    }
    return arr;
  }

  function filterRowHTML() {
    var hasQ = !!qs('q');
    var sortLabels = hasQ
      ? { relevance: 'Relevance', newest: 'Newest', views: 'Most Viewed', longest: 'Longest', az: 'Title A–Z' }
      : { newest: 'Newest', views: 'Most Viewed', longest: 'Longest', az: 'Title A–Z' };
    var defaultSort = hasQ ? 'relevance' : 'newest';
    var sort = qs('sort') || defaultSort;
    if (!sortLabels[sort]) sort = defaultSort;
    var tag = qs('tag');
    var year = qs('year');
    var tagLabelText = tag ? tagLabel(tag) : '';
    var years = [];
    state.all.forEach(function (s) {
      var y = String(s.date || '').slice(0, 4);
      if (y && years.indexOf(y) === -1) years.push(y);
    });
    years.sort(function (a, b) { return b.localeCompare(a); });

    var html = '<div class="filterrow">' +
      '<button class="fbtn' + (tag ? ' on' : '') + '" data-menu="tag" aria-expanded="' + (state.menu === 'tag') + '">' + (tagLabelText ? esc(tagLabelText) : 'Filter by') + '</button>' +
      '<button class="fbtn' + (year ? ' on' : '') + '" data-menu="year" aria-expanded="' + (state.menu === 'year') + '">' + (year ? esc(year) : 'Date Range') + '</button>' +
      '<button class="fbtn' + (sort !== defaultSort ? ' on' : '') + '" data-menu="sort" aria-expanded="' + (state.menu === 'sort') + '">Sort by' + (sort !== defaultSort ? ': ' + esc(sortLabels[sort]) : '') + '</button>' +
      (hasQ || tag || year ? '<button class="fbtn fclear" data-clear="1">Clear filters</button>' : '') +
    '</div>';
    if (state.menu === 'tag') {
      html += '<div class="fmenu">' +
        '<button data-set="tag" data-val=""' + (!tag ? ' class="on"' : '') + '>All tags</button>' +
        state.tags.map(function (t) {
          return '<button data-set="tag" data-val="' + esc(t.key) + '"' + (tag === t.key ? ' class="on"' : '') + '>' +
            esc(t.label) + ' (' + t.count + ')</button>';
        }).join('') + '</div>';
    } else if (state.menu === 'year') {
      html += '<div class="fmenu">' +
        '<button data-set="year" data-val=""' + (!year ? ' class="on"' : '') + '>All time</button>' +
        years.map(function (y) {
          return '<button data-set="year" data-val="' + y + '"' + (year === y ? ' class="on"' : '') + '>' + y + '</button>';
        }).join('') + '</div>';
    } else if (state.menu === 'sort') {
      html += '<div class="fmenu">' + Object.keys(sortLabels).map(function (k) {
        return '<button data-set="sort" data-val="' + k + '"' + (sort === k ? ' class="on"' : '') + '>' + sortLabels[k] + '</button>';
      }).join('') + '</div>';
    }
    return html;
  }

  function videosView() {
    var tag = qs('tag');
    var cached = tag && Object.prototype.hasOwnProperty.call(state.tagCache, tag);
    if (tag && !cached) fetchTag(tag);
    var base = tag ? (cached ? state.tagCache[tag] : null) : state.all;
    var terms = searchTerms();
    var year = qs('year');
    var list = base ? sorted(base.filter(function (s) { return matchScene(s, terms, year); })) : [];
    var page = Math.max(1, parseInt(qs('page') || '1', 10) || 1);
    var pages = Math.max(1, Math.ceil(list.length / PER_PAGE));
    if (page > pages) page = pages;
    var slice = list.slice((page - 1) * PER_PAGE, page * PER_PAGE);
    var q = qs('q');
    var title = 'Ass Parade Videos';
    if (q) title = 'Search: “' + q + '”';
    else if (tag) title = tagLabel(tag);
    return '<div class="wrap">' +
      '<div class="pghead">' +
        '<h1 class="pgtitle">' + esc(title) + '</h1>' +
        '<div class="pgcount"><b>' + (base ? list.length : '…') + '</b><span>FULL-LENGTH SCENES · 100% FREE</span></div>' +
      '</div>' +
      '<div class="wrap-f">' + filterRowHTML() + '</div>' +
      (base ? gridHTML(slice) + pagerHTML(list.length, page) : '<div class="loading-note">Loading scenes…</div>') +
    '</div>';
  }

  // ---------- watch ----------
  function findScene(slug) {
    for (var i = 0; i < state.all.length; i++) if (state.all[i].slug === slug) return state.all[i];
    return null;
  }
  function findById(id) {
    for (var i = 0; i < state.all.length; i++) if (String(state.all[i].id) === String(id)) return state.all[i];
    return null;
  }

  function watchView(scene) {
    if (!scene) {
      return '<div class="wrap"><div class="pghead"><h1>Scene not found</h1>' +
        '<p><a href="/videos" data-link>Back to videos</a></p></div></div>';
    }
    var actors = (scene.actors || []).map(function (a) {
      return '<a href="' + modelHref(a) + '" data-link>' + esc(a.name) + '</a>';
    }).join(', ');
    var eagerArt = scene.art || scene.thumb;
    return '<div class="watch" data-watch="' + esc(scene.slug) + '">' +
      '<div class="wrap">' +
        '<div class="player" id="player" data-slug="' + esc(scene.slug) + '">' +
          (eagerArt ? '<img class="poster" src="' + esc(eagerArt) + '" alt="' + esc(scene.title) + '">' : '') +
          '<button class="playbtn" id="playbtn" aria-label="Play">' +
            '<svg viewBox="0 0 24 24" fill="currentColor"><path d="M8 5v14l11-7z"/></svg>' +
          '</button>' +
        '</div>' +
        '<p class="pkeys">Shortcuts: Space play/pause · ← / → seek 5s · F fullscreen · M mute</p>' +
        '<div class="wdet">' +
          '<h2 class="wdate">' + esc(longDate(scene.date)) + '</h2>' +
          '<h1>' + esc(scene.title) + '</h1>' +
          '<h2 class="wactors">' + (actors || 'Ass Parade') + '</h2>' +
          '<div class="wmeta">' +
            '<span class="pill">FULL LENGTH</span>' +
            '<span class="pill dark">' + esc(scene.durText) + '</span>' +
            '<span>' + esc(fmtViews(scene.views)) + ' views</span>' +
            '<span id="wsrc">Free stream via ' + esc((scene.srcNames || []).join(' / ')) + '</span>' +
          '</div>' +
        '</div>' +
        '<div class="wsec" id="wdescbox" hidden><h2>Description</h2><p class="wdesc" id="wdesc"></p></div>' +
        '<div class="wsec">' +
          '<button class="acc-head" id="acchead" aria-expanded="false"><h2>Information</h2><i>▾</i></button>' +
          '<div class="acc-body" id="accbody" hidden>' +
            '<p class="taglabel">Tags</p>' +
            '<div class="chips">' + (scene.tags || []).slice(0, 30).map(function (t) {
              return '<a class="chip" href="' + tagHref(t) + '" data-link>' + esc(t) + '</a>';
            }).join('') + '</div>' +
            '<div class="wmeta" id="wsources" style="margin-top:12px"></div>' +
          '</div>' +
        '</div>' +
        '<div class="joincard"><p>Where applicable, sales tax may be added to your purchase</p>' +
          '<a href="/videos" data-link>JOIN NOW</a></div>' +
      '</div>' +
      '<div class="wrap"><h2 class="wsec-title">Featured Scenes</h2><div id="featured">' + gridHTML(pickSimilar(scene, 12)) + '</div></div>' +
    '</div>';
  }

  function pickSimilar(scene, count) {
    var scored = state.all.filter(function (s) { return s.slug !== scene.slug; }).map(function (s) {
      var score = 0;
      (s.tags || []).forEach(function (t) { if ((scene.tags || []).indexOf(t) !== -1) score += 1; });
      (s.actors || []).forEach(function (a) {
        if ((scene.actors || []).some(function (x) { return x.slug === a.slug; })) score += 2;
      });
      return { s: s, score: score };
    }).sort(function (a, b) { return b.score - a.score || b.s.dur - a.s.dur; });
    return scored.slice(0, count).map(function (x) { return x.s; });
  }

  function sourceLinks(sources) {
    var seen = {};
    return sources.filter(function (s) {
      if (!s || !s.name || seen[s.name]) return false;
      seen[s.name] = true;
      return true;
    }).map(function (s) {
      var href = s.page || s.embed || '';
      return href
        ? '<a href="' + esc(href) + '" target="_blank" rel="noopener">' + esc(s.name) + ' ↗</a>'
        : esc(s.name);
    });
  }

  function loadWatch(slug) {
    fetch('/api/scene/' + encodeURIComponent(slug)).then(function (r) {
      if (!r.ok) throw new Error('scene ' + r.status);
      return r.json();
    }).then(function (data) {
      if (view.kind !== 'watch' || view.slug !== slug) return;
      var scene = data.scene || {};
      currentSources = scene.sources || [];
      var box = $('#wdescbox');
      if (box && scene.desc) { $('#wdesc').textContent = scene.desc; box.hidden = false; }
      var feat = $('#featured');
      if (feat && data.similar && data.similar.length) feat.innerHTML = gridHTML(data.similar);
      var srcBox = $('#wsources');
      if (srcBox && currentSources.length) {
        srcBox.innerHTML = 'Runtime ' + esc(scene.durText) + ' · source: ' + sourceLinks(currentSources).join(' · ');
      }
      var wsrc = $('#wsrc');
      if (wsrc && currentSources.length) {
        wsrc.innerHTML = 'Free stream via ' + sourceLinks(currentSources).join(' / ');
      }
    }).catch(function () {});
  }

  function toggleFullscreen() {
    var player = $('#player');
    if (!player) return;
    if (document.fullscreenElement) {
      if (document.exitFullscreen) document.exitFullscreen();
    } else if (player.requestFullscreen) {
      var p = player.requestFullscreen();
      if (p && p.catch) p.catch(function () {});
    }
  }

  function initPlayer(slug) {
    var player = $('#player');
    var playbtn = $('#playbtn');
    if (!player || !playbtn) return;
    var started = false;
    var watchdog = null;

    function clearWatch() { if (watchdog) { clearTimeout(watchdog); watchdog = null; } }
    onCleanup(function () {
      clearWatch();
      player.setAttribute('data-stale', '1');
    });

    function start() {
      if (started) return;
      started = true;
      var scene = findScene(slug) || {};
      var poster = player.querySelector('.poster');
      if (poster) poster.remove();
      playbtn.remove();
      var video = document.createElement('video');
      video.id = 'player-video';
      video.controls = true;
      video.playsInline = true;
      video.setAttribute('playsinline', '');
      video.autoplay = true;
      video.preload = 'auto';
      video.poster = scene.art || scene.thumb || '';
      var load = document.createElement('div');
      load.className = 'pload';
      load.id = 'pload';
      load.textContent = 'LOADING FULL-LENGTH STREAM…';
      player.appendChild(video);
      player.appendChild(load);
      video.addEventListener('loadeddata', function () { clearWatch(); load.hidden = true; });
      video.addEventListener('playing', function () { clearWatch(); load.hidden = true; });
      video.addEventListener('canplay', function () { clearWatch(); load.hidden = true; });
      video.addEventListener('error', function () {
        clearWatch();
        if (player.getAttribute('data-stale') === '1' || !document.body.contains(player)) return;
        fallback(slug);
      });
      watchdog = setTimeout(function () {
        if (player.getAttribute('data-stale') === '1' || !document.body.contains(player)) return;
        if (video.readyState < 2) fallback(slug);
      }, 20000);
      video.src = '/api/stream/' + encodeURIComponent(slug);
      var p = video.play();
      if (p && p.catch) p.catch(function () {});
    }

    playbtn.addEventListener('click', start);
  }

  function fallback(slug) {
    var player = $('#player');
    if (!player || view.kind !== 'watch' || view.slug !== slug) return;
    if (player.getAttribute('data-fallback') === '1') return;
    player.setAttribute('data-fallback', '1');
    var load = $('#pload');
    if (load) load.textContent = 'OPENING MIRROR PLAYER…';
    fetch('/api/embed/' + encodeURIComponent(slug)).then(function (r) { return r.json(); }).then(function (data) {
      if (view.kind !== 'watch' || view.slug !== slug || !document.body.contains(player)) return;
      var video = $('#player-video');
      if (load) load.remove();
      if (data && data.embed) {
        if (video) video.remove();
        var iframe = document.createElement('iframe');
        iframe.src = data.embed;
        iframe.setAttribute('allowfullscreen', '');
        iframe.setAttribute('referrerpolicy', 'no-referrer');
        iframe.setAttribute('allow', 'autoplay; fullscreen; encrypted-media');
        iframe.setAttribute('title', 'Mirror player');
        player.appendChild(iframe);
        var href = data.page || data.embed;
        if (href) {
          var a = document.createElement('a');
          a.className = 'psrc';
          a.href = href;
          a.target = '_blank';
          a.rel = 'noopener';
          a.textContent = 'Open on source ↗';
          player.appendChild(a);
        }
      } else {
        mirrorMessage(player, video, data && data.page);
      }
    }).catch(function () {
      if (view.kind === 'watch' && view.slug === slug) mirrorMessage(player, $('#player-video'), null);
    });
  }

  function mirrorMessage(player, video, page) {
    if (video) video.remove();
    var load = player.querySelector('.pload');
    if (load) load.remove();
    var links = [];
    if (page) links.push('<a href="' + esc(page) + '" target="_blank" rel="noopener">Watch the full scene on the source site ↗</a>');
    var seen = {};
    currentSources.forEach(function (s) {
      if (links.length >= 5 || !s.page || seen[s.name]) return;
      seen[s.name] = true;
      links.push('<a href="' + esc(s.page) + '" target="_blank" rel="noopener">' + esc(s.name) + ' ↗</a>');
    });
    var msg = document.createElement('div');
    msg.className = 'pmsg';
    msg.innerHTML = 'The stream could not be reached right now.<br>' + links.join('<br>');
    player.appendChild(msg);
  }

  // ---------- girls / models ----------
  function girlsView() {
    return '<div class="wrap">' +
      '<div class="pghead"><h1 class="pgtitle">Ass Parade Girls</h1>' +
      '<div class="pgcount"><b id="girlcount">' + state.models.length + '</b><span>MODELS · FULL-LENGTH SCENES ONLY</span></div></div>' +
      '<div class="gsearch"><input id="girlsearch" type="search" placeholder="Search girls" aria-label="Search girls" autocomplete="off"></div>' +
      '<div class="girls-grid" id="girlsgrid" style="margin-top:10px">' + state.models.map(modelCardHTML).join('') + '</div>' +
      '<p class="empty" id="girlsempty" hidden>No models found.</p>' +
    '</div>';
  }

  function initGirlsSearch() {
    var input = $('#girlsearch');
    if (!input) return;
    input.addEventListener('input', function () {
      var q = input.value.trim().toLowerCase();
      var cards = $$('#girlsgrid .gcard');
      var shown = 0;
      cards.forEach(function (c) {
        var hit = !q || (c.getAttribute('data-name') || '').indexOf(q) !== -1;
        c.hidden = !hit;
        if (hit) shown += 1;
      });
      var count = $('#girlcount');
      if (count) count.textContent = shown;
      var empty = $('#girlsempty');
      if (empty) empty.hidden = shown !== 0;
    });
  }

  // Card links credit every performer, so a male or one-off performer slug must still
  // resolve to a page even when she/he is not in the female models index.
  function findActor(slug) {
    for (var i = 0; i < state.models.length; i++) if (state.models[i].slug === slug) return state.models[i];
    var name = '', count = 0, thumb = '';
    for (var j = 0; j < state.all.length; j++) {
      var acts = state.all[j].actors || [];
      for (var k = 0; k < acts.length; k++) {
        if (acts[k].slug === slug) {
          name = acts[k].name;
          count += 1;
          if (!thumb) thumb = state.all[j].thumb || state.all[j].art || '';
          break;
        }
      }
    }
    return name ? { slug: slug, name: name, count: count, thumb: thumb } : null;
  }

  function modelView(slug) {
    var model = findActor(slug);
    if (!model) {
      return '<div class="wrap"><div class="pghead"><h1>Model not found</h1>' +
        '<p><a href="/girls" data-link>Ass Parade Girls</a></p></div></div>';
    }
    var list = state.all.filter(function (s) {
      return (s.actors || []).some(function (a) { return a.slug === slug; });
    });
    var page = Math.max(1, parseInt(qs('page') || '1', 10) || 1);
    var pages = Math.max(1, Math.ceil(list.length / PER_PAGE));
    if (page > pages) page = pages;
    var slice = list.slice((page - 1) * PER_PAGE, page * PER_PAGE);
    return '<div class="wrap">' +
      '<div class="modelnav"><a href="/girls" data-link>Ass Parade Girls</a> / ' + esc(model.name) + '</div>' +
      '<div class="modelhead"><h1>' + esc(model.name) + '</h1>' +
        '<p>' + list.length + ' full-length AssParade videos · free</p></div>' +
      '<div style="margin-top:10px">' + gridHTML(slice) + '</div>' +
      pagerHTML(list.length, page) +
    '</div>';
  }

  // ---------- router ----------
  function parseWatch(path) {
    var parts = path.split('/').filter(Boolean);
    if (parts[0] !== 'video') return null;
    return { id: parts[1] || '', slug: parts[2] || '' };
  }

  function render() {
    if (!state.loaded) return;
    runCleanup();
    var path;
    try { path = decodeURIComponent(location.pathname); } catch (err) { path = location.pathname; }
    var html, kind = '', slug = '', navPath = path;
    if (path === '/' || path === '') {
      html = homeView();
      kind = 'home';
    } else if (path === '/videos' || path === '/videos/') {
      html = videosView();
      kind = 'videos';
    } else if (path.indexOf('/video/') === 0) {
      var route = parseWatch(path) || { id: '', slug: '' };
      var scene = findScene(route.slug) || (route.id ? findById(route.id) : null);
      if (scene && scene.slug !== route.slug) {
        try { history.replaceState({}, '', watchHref(scene)); } catch (err) {}
      }
      slug = scene ? scene.slug : route.slug;
      currentSources = [];
      html = watchView(scene);
      kind = 'watch';
    } else if (path === '/girls' || path === '/girls/') {
      html = girlsView();
      kind = 'girls';
    } else if (path.indexOf('/model/') === 0) {
      slug = path.slice('/model/'.length).replace(/\/$/, '');
      html = modelView(slug);
      kind = 'model';
    } else if (path.indexOf('/tag/') === 0) {
      slug = slugify(path.slice('/tag/'.length).replace(/\/$/, ''));
      navPath = '/videos';
      try { history.replaceState({}, '', '/videos?tag=' + encodeURIComponent(slug)); } catch (err) {}
      html = videosView();
      kind = 'videos';
    } else {
      html = '<div class="wrap"><div class="pghead"><h1>404</h1><p><a href="/" data-link>Home</a></p></div></div>';
      kind = 'other';
    }
    view = { kind: kind, slug: slug };
    app.innerHTML = html;
    afterRender();
    markNav(navPath);
    setTitle();
  }

  function afterRender() {
    if (view.kind === 'home') initPromo();
    if (view.kind === 'watch') {
      initPlayer(view.slug);
      loadWatch(view.slug);
      var head = $('#acchead');
      if (head) {
        head.addEventListener('click', function () {
          var body = $('#accbody');
          var open = body.hidden;
          body.hidden = !open;
          head.classList.toggle('open', open);
          head.setAttribute('aria-expanded', open ? 'true' : 'false');
        });
      }
    }
    if (view.kind === 'girls') initGirlsSearch();
    document.body.classList.toggle('on-watch', view.kind === 'watch');
  }

  function setTitle() {
    var base = 'AssParade | Exclusive Big Ass Videos';
    var title = base;
    if (view.kind === 'watch') {
      var scene = findScene(view.slug);
      if (scene) title = scene.title + ' — AssParade';
    } else if (view.kind === 'model') {
      var m = findActor(view.slug);
      title = (m ? m.name : 'Model') + ' — AssParade';
    } else if (view.kind === 'girls') {
      title = 'Ass Parade Girls — AssParade';
    } else if (view.kind === 'videos') {
      var q = qs('q');
      var tag = qs('tag');
      if (q) title = 'Search: ' + q + ' — AssParade';
      else if (tag) title = tagLabel(tag) + ' — AssParade';
      else title = 'AssParade Videos | Full-Length HD Scenes';
    }
    document.title = title;
  }

  function markNav(path) {
    $$('.nav a[data-nav]').forEach(function (a) {
      var href = a.getAttribute('href');
      var on = href === '/' ? path === '/' : path.indexOf(href) === 0;
      a.classList.toggle('on', on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
  }

  // ---------- promo slider ----------
  function initPromo() {
    var track = $('#promo-track');
    if (!track) return;
    var slides = track.children.length;
    if (slides < 2) return;
    var index = 0;
    var timer = null;
    var dots = $$('#promo-dots i');
    function show(i) {
      index = (i + slides) % slides;
      track.style.transform = 'translateX(' + (-index * 100) + '%)';
      dots.forEach(function (d, n) { d.classList.toggle('on', n === index); });
    }
    function auto() {
      if (timer) clearInterval(timer);
      timer = setInterval(function () { show(index + 1); }, 6000);
    }
    onCleanup(function () { if (timer) { clearInterval(timer); timer = null; } });
    var prev = $('#promo-prev');
    var next = $('#promo-next');
    if (prev) prev.addEventListener('click', function (e) { e.preventDefault(); show(index - 1); auto(); });
    if (next) next.addEventListener('click', function (e) { e.preventDefault(); show(index + 1); auto(); });
    var dotsWrap = $('#promo-dots');
    if (dotsWrap) dotsWrap.addEventListener('click', function (e) {
      var n = dots.indexOf(e.target);
      if (n !== -1) { show(n); auto(); }
    });
    auto();
  }

  // ---------- global bindings ----------
  document.addEventListener('click', function (e) {
    var a = e.target.closest ? e.target.closest('a[data-link]') : null;
    if (a) {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1) return;
      e.preventDefault();
      closeDrawer();
      go(a.getAttribute('href'));
      return;
    }
    var menuBtn = e.target.closest ? e.target.closest('[data-menu]') : null;
    if (menuBtn) {
      var name = menuBtn.getAttribute('data-menu');
      state.menu = state.menu === name ? '' : name;
      render();
      return;
    }
    var clearBtn = e.target.closest ? e.target.closest('[data-clear]') : null;
    if (clearBtn) {
      state.menu = '';
      var si = $('#searchinput');
      if (si) si.value = '';
      go('/videos');
      return;
    }
    var setBtn = e.target.closest ? e.target.closest('[data-set]') : null;
    if (setBtn) {
      var key = setBtn.getAttribute('data-set');
      var val = setBtn.getAttribute('data-val');
      var params = { q: qs('q'), tag: qs('tag'), year: qs('year'), sort: qs('sort') };
      params[key] = val;
      if (key === 'sort' && ((val === 'newest' && !qs('q')) || (val === 'relevance' && qs('q')))) params.sort = '';
      state.menu = '';
      go(videosUrl(params));
      return;
    }
    var pg = e.target.closest ? e.target.closest('[data-pg]') : null;
    if (pg) {
      var params2 = { q: qs('q'), tag: qs('tag'), year: qs('year'), sort: qs('sort') };
      params2.page = pg.getAttribute('data-pg');
      if (location.pathname.indexOf('/model/') === 0) {
        go(location.pathname + '?page=' + encodeURIComponent(params2.page));
      } else {
        go(videosUrl(params2));
      }
      return;
    }
    if (state.menu && !e.target.closest('.fmenu') && !e.target.closest('[data-menu]')) {
      state.menu = '';
      render();
    }
  });

  // Image load failures (CDN hotlink misses) hide the broken icon and leave the dark
  // card/player backdrop with its duration badge.
  document.addEventListener('error', function (e) {
    var t = e.target;
    if (t && t.tagName === 'IMG') t.classList.add('imgfail');
  }, true);

  // Keyboard: Escape closes menus/drawer/search; on the watch page Space/K, arrows,
  // F and M drive the player when focus is not on a control.
  document.addEventListener('keydown', function (e) {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === 'Escape') {
      closeDrawer();
      if (searchRow && !searchRow.hidden) searchRow.hidden = true;
      if (state.menu) { state.menu = ''; render(); }
      return;
    }
    if (view.kind !== 'watch') return;
    var t = e.target || {};
    var tagName = (t.tagName || '').toLowerCase();
    if (tagName === 'input' || tagName === 'textarea' || tagName === 'select' || t.isContentEditable) return;
    if (tagName === 'button' || tagName === 'a' || tagName === 'video') return;
    var video = document.getElementById('player-video');
    if (!video) return;
    var k = e.key;
    if (k === ' ' || k === 'k' || k === 'K') {
      e.preventDefault();
      if (video.paused) { var p = video.play(); if (p && p.catch) p.catch(function () {}); }
      else video.pause();
    } else if (k === 'ArrowLeft') {
      e.preventDefault();
      video.currentTime = Math.max(0, video.currentTime - 5);
    } else if (k === 'ArrowRight') {
      e.preventDefault();
      video.currentTime = Math.min(video.duration || Infinity, video.currentTime + 5);
    } else if (k === 'ArrowUp') {
      e.preventDefault();
      video.volume = Math.min(1, Math.round((video.volume + 0.1) * 10) / 10);
    } else if (k === 'ArrowDown') {
      e.preventDefault();
      video.muted = false;
      video.volume = Math.max(0, Math.round((video.volume - 0.1) * 10) / 10);
    } else if (k === 'm' || k === 'M') {
      video.muted = !video.muted;
    } else if (k === 'f' || k === 'F') {
      toggleFullscreen();
    }
  });

  window.addEventListener('popstate', function () { state.menu = ''; render(); });

  // header search
  var searchRow = $('#searchrow');
  var hsearch = $('#hsearch');
  if (hsearch && searchRow) {
    hsearch.addEventListener('click', function () {
      searchRow.hidden = !searchRow.hidden;
      if (!searchRow.hidden) {
        var inp = $('#searchinput');
        if (inp) { inp.value = qs('q'); inp.focus(); }
      }
    });
  }
  var searchForm = $('#searchform');
  if (searchForm) {
    searchForm.addEventListener('submit', function (e) {
      e.preventDefault();
      var q = ($('#searchinput').value || '').trim();
      if (searchRow) searchRow.hidden = true;
      go(videosUrl({ q: q }));
    });
  }
  var searchClose = $('#searchclose');
  if (searchClose && searchRow) searchClose.addEventListener('click', function () { searchRow.hidden = true; });

  // drawer
  var drawer = $('#drawer');
  var scrim = $('#scrim');
  var burger = $('#burger');
  function closeDrawer() {
    if (drawer) drawer.hidden = true;
    if (scrim) scrim.hidden = true;
    if (burger) burger.setAttribute('aria-expanded', 'false');
  }
  if (burger && drawer && scrim) {
    burger.addEventListener('click', function () {
      drawer.hidden = false; scrim.hidden = false;
      burger.setAttribute('aria-expanded', 'true');
    });
    scrim.addEventListener('click', closeDrawer);
  }

  // back to top
  var totop = $('#totop');
  if (totop) {
    window.addEventListener('scroll', function () {
      totop.hidden = window.scrollY < 600;
    }, { passive: true });
    totop.addEventListener('click', function () { window.scrollTo({ top: 0, behavior: 'smooth' }); });
  }

  // age gate
  var gate = $('#gate');
  function initGate() {
    if (!gate) return;
    var ok = false;
    try { ok = localStorage.getItem('ap_age_ok') === '1'; } catch (err) { ok = false; }
    if (ok) return;
    gate.hidden = false;
    var enter = $('#gate-enter');
    if (enter) {
      enter.focus();
      enter.addEventListener('click', function () {
        try { localStorage.setItem('ap_age_ok', '1'); } catch (err) {}
        gate.hidden = true;
      });
    }
  }

  // boot
  function boot() {
    initGate();
    fetch('/api/scenes').then(function (r) {
      if (!r.ok) throw new Error('catalogue ' + r.status);
      return r.json();
    }).then(function (data) {
      state.all = data.scenes || [];
      state.models = data.models || [];
      state.tags = data.tags || [];
      state.loaded = true;
      document.body.classList.remove('booting');
      render();
    }).catch(function (err) {
      document.body.classList.remove('booting');
      app.innerHTML = '<div class="wrap loading-note">Could not load the catalogue: ' + esc(err.message) + '</div>';
    });
  }

  boot();
})();
