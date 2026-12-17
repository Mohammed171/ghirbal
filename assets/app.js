/* غِرْبال — reads data/index.json and the monthly shards it lists. No framework,
   no build step, no server. */
(function () {
  'use strict';

  var I18N = {
    ar: {
      dir: 'rtl', lang: 'ar', title: 'غِرْبال',
      tagline: 'أخبار البيئة في مصر وأفريقيا، مجموعة ومصنّفة',
      feed: 'الأخبار', sources: 'المصادر',
      search: 'ابحث في العناوين والملخصات',
      allTopics: 'كل الموضوعات', allCountries: 'كل الدول',
      p7: 'آخر ٧ أيام', p30: 'آخر ٣٠ يومًا', pAll: 'كل ما جُمع',
      reset: 'مسح الفلاتر', loading: 'جارٍ التحميل…',
      statusFmt: function (n, s, d) { return n + ' خبرًا من ' + s + ' مصدرًا · آخر تحديث ' + d; },
      empty: 'لا يوجد ما يطابق هذا الاختيار. جرّب توسيع الفترة أو مسح الفلاتر.',
      error: 'تعذّر تحميل البيانات. تحقّق من الاتصال ثم أعد التحميل.',
      viaGoogle: 'عبر أخبار جوجل',
      foot: 'غِرْبال مشروع مفتوح المصدر: يُجمع الأخبار كل ثلاث ساعات عبر GitHub Actions من خلاصات RSS العامة، ويصنّفها بالكلمة المفتاحية. الشيفرة على ',
      sourceName: 'المصدر', state: 'الحالة', seen: 'قرأ', kept: 'حفظ', note: 'ملاحظة',
      okState: 'يعمل', badState: 'متوقف',
      noSummary: '', feed: 'الخلاصة'
    },
    en: {
      dir: 'ltr', lang: 'en', title: 'Ghirbal',
      tagline: 'Environment news from Egypt and Africa, collected and classified',
      feed: 'News', sources: 'Sources',
      search: 'Search headlines and summaries',
      allTopics: 'All topics', allCountries: 'All countries',
      p7: 'Last 7 days', p30: 'Last 30 days', pAll: 'Everything collected',
      reset: 'Clear filters', loading: 'Loading…',
      statusFmt: function (n, s, d) { return n + ' items from ' + s + ' sources · updated ' + d; },
      empty: 'Nothing matches this selection. Try a wider period or clear the filters.',
      error: 'Could not load the data. Check the connection and reload.',
      viaGoogle: 'via Google News',
      foot: 'Ghirbal is open source: GitHub Actions collects the feeds every three hours and classifies them by keyword. Code on ',
      sourceName: 'Source', state: 'Status', seen: 'read', kept: 'kept', note: 'Note',
      okState: 'ok', badState: 'failing'
    }
  };

  var S = { lang: 'ar', view: 'feed', q: '', topics: [], country: '', period: 30 };
  var index = null, items = [], loaded = {}, monthsLoaded = {};

  function $(id) { return document.getElementById(id); }
  function t(key) { return I18N[S.lang][key]; }

  function monthStart(m) { return new Date(m + '-01T00:00:00Z'); }

  function monthsFor(period) {
    if (!index) return [];
    if (!period) return index.months.map(function (m) { return m.month; });
    var cutoff = new Date(Date.now() - period * 864e5);
    var lo = cutoff.toISOString().slice(0, 7);
    return index.months.filter(function (m) { return m.month >= lo; }).map(function (m) { return m.month; });
  }

  function fetchJSON(url) {
    var sep = url.indexOf('?') >= 0 ? '&' : '?';
    return fetch(url + sep + 'v=' + Date.now(), { cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); });
  }

  function loadMonths() {
    var want = monthsFor(S.period);
    var todo = want.filter(function (m) { return !monthsLoaded[m]; });
    if (!todo.length) return Promise.resolve();
    return Promise.all(todo.map(function (m) {
      return fetchJSON('data/items/' + m + '.json').then(function (d) {
        monthsLoaded[m] = true;
        return d.items || [];
      }).catch(function () { monthsLoaded[m] = true; return []; });
    })).then(function (chunks) {
      chunks.forEach(function (rows) { items = items.concat(rows); });
      var seen = {}, out = [];
      items.forEach(function (it) { if (!seen[it.id]) { seen[it.id] = 1; out.push(it); } });
      out.sort(function (a, b) { return a.published < b.published ? 1 : -1; });
      items = out;
    });
  }

  function topicLabel(id) {
    var found = (index.topics || []).filter(function (x) { return x.id === id; })[0];
    return found ? found[S.lang] || found.ar : id;
  }
  function countryLabel(code) {
    var found = (index.countries || []).filter(function (x) { return x.code === code; })[0];
    return found ? found[S.lang] || found.ar : code;
  }

  function fmtDate(iso) {
    var d = new Date(iso);
    try {
      return new Intl.DateTimeFormat(S.lang === 'ar' ? 'ar-EG' : 'en-GB',
        { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(d);
    } catch (e) { return iso.slice(0, 10); }
  }
  function fmtDay(iso) { return iso.slice(0, 10); }
  function fmtClock(iso) {
    var d = new Date(iso);
    try {
      return new Intl.DateTimeFormat('en-GB',
        { hour: '2-digit', minute: '2-digit', timeZone: 'UTC', hour12: false }).format(d) + ' UTC';
    } catch (e) { return iso.slice(11, 16) + ' UTC'; }
  }

  function matches(it) {
    if (S.country && it.countries.indexOf(S.country) < 0) return false;
    if (S.topics.length) {
      var hit = S.topics.some(function (tp) { return it.topics.indexOf(tp) >= 0; });
      if (!hit) return false;
    }
    if (S.q) {
      var q = S.q.toLowerCase();
      if ((it.title + ' ' + (it.summary || '') + ' ' + it.source).toLowerCase().indexOf(q) < 0) return false;
    }
    if (S.period) {
      var cutoff = Date.now() - S.period * 864e5;
      if (new Date(it.published).getTime() < cutoff) return false;
    }
    return true;
  }

  function renderFeed() {
    var host = $('feed');
    var rows = items.filter(matches);
    if (!rows.length) {
      host.innerHTML = '<p class="empty">' + t('empty') + '</p>';
      return;
    }
    var html = '', day = '';
    rows.slice(0, 400).forEach(function (it) {
      var d = fmtDay(it.published);
      if (d !== day) {
        if (day) html += '</div>';
        day = d;
        html += '<div class="daygroup"><div class="day"><h2>' + fmtDate(it.published) + '</h2></div>';
      }
      var badges = it.topics.map(function (tp) {
        return '<span class="badge topic">' + topicLabel(tp) + '</span>';
      }).join('');
      var cs = it.countries.map(function (c) {
        return '<span class="badge">' + countryLabel(c) + '</span>';
      }).join('');
      var g = it.via === 'google-news' ? '<span class="badge gnews">' + t('viaGoogle') + '</span>' : '';
      html += '<article class="item">' +
        '<h3 dir="auto"><a href="' + it.link + '" target="_blank" rel="noopener">' + it.title + '</a></h3>' +
        (it.summary ? '<p class="sum" dir="auto">' + it.summary + '</p>' : '') +
        '<div class="meta"><span class="src">' + it.source + '</span>' +
        '<span>' + fmtClock(it.published) + '</span>' + badges + cs + g + '</div></article>';
    });
    html += '</div>';
    host.innerHTML = html;
  }

  function renderSources() {
    var host = $('sourcesView');
    var rows = (index.sources || []).slice().sort(function (a, b) {
      return (a.status === 'ok' ? 0 : 1) - (b.status === 'ok' ? 0 : 1) || a.name.localeCompare(b.name);
    });
    var h = '<table><thead><tr><th>' + t('sourceName') + '</th><th>' + t('state') +
      '</th><th>' + t('seen') + '</th><th>' + t('kept') + '</th><th>' + t('note') + '</th></tr></thead><tbody>';
    rows.forEach(function (s) {
      h += '<tr><td><a href="' + s.url + '" target="_blank" rel="noopener">' + s.name + '</a></td>' +
        '<td><span class="dot ' + (s.status === 'ok' ? 'ok' : 'bad') + '"></span>' +
        (s.status === 'ok' ? t('okState') : t('badState')) + '</td>' +
        '<td>' + s.seen + '</td><td>' + s.kept + '</td>' +
        '<td>' + (s.error || '') + '</td></tr>';
    });
    host.innerHTML = h + '</tbody></table>';
  }

  function renderStatus() {
    var rows = items.filter(matches).length;
    var srcs = (index.sources || []).length;
    var when = index.generatedAt ? fmtDate(index.generatedAt) + ' · ' + fmtClock(index.generatedAt) : '';
    $('status').textContent = t('statusFmt')(rows, srcs, when);
  }

  function renderTopicChips() {
    var host = $('topics');
    var counts = {};
    items.forEach(function (it) { it.topics.forEach(function (tp) { counts[tp] = (counts[tp] || 0) + 1; }); });
    var h = '<button class="chip' + (S.topics.length ? '' : ' on') + '" data-topic="">' + t('allTopics') + '</button>';
    (index.topics || []).forEach(function (tp) {
      h += '<button class="chip' + (S.topics.indexOf(tp.id) >= 0 ? ' on' : '') + '" data-topic="' + tp.id + '">' +
        (tp[S.lang] || tp.ar) + '<span class="n">' + (counts[tp.id] || 0) + '</span></button>';
    });
    host.innerHTML = h;
    Array.prototype.forEach.call(host.querySelectorAll('.chip'), function (b) {
      b.onclick = function () {
        var id = b.getAttribute('data-topic');
        if (!id) S.topics = [];
        else {
          var i = S.topics.indexOf(id);
          if (i >= 0) S.topics.splice(i, 1); else S.topics.push(id);
        }
        sync(); render();
      };
    });
  }

  function renderCountrySelect() {
    var sel = $('country');
    var h = '<option value="">' + t('allCountries') + '</option>';
    (index.countries || []).forEach(function (c) {
      h += '<option value="' + c.code + '">' + (c[S.lang] || c.ar) + ' (' + c.count + ')</option>';
    });
    sel.innerHTML = h;
    sel.value = S.country;
  }

  function render() {
    $('feed').hidden = S.view !== 'feed';
    $('controls').hidden = S.view !== 'feed';
    $('sourcesView').hidden = S.view !== 'sources';
    if (S.view === 'feed') { renderFeed(); renderStatus(); } else { renderSources(); $('status').textContent = ''; }
  }

  function sync() {
    var parts = [];
    if (S.q) parts.push('q=' + encodeURIComponent(S.q));
    if (S.topics.length) parts.push('t=' + S.topics.join(','));
    if (S.country) parts.push('c=' + S.country);
    if (S.period !== 30) parts.push('p=' + S.period);
    if (S.lang !== 'ar') parts.push('l=' + S.lang);
    if (S.view !== 'feed') parts.push('v=' + S.view);
    history.replaceState(null, '', parts.length ? '#' + parts.join('&') : location.pathname);
  }

  function applyLang() {
    var L = I18N[S.lang];
    document.documentElement.lang = L.lang;
    document.documentElement.dir = L.dir;
    $('title').textContent = L.title;
    $('tagline').textContent = L.tagline;
    $('tabFeed').textContent = L.feed;
    $('tabSources').textContent = L.sources;
    $('q').placeholder = L.search;
    $('reset').textContent = L.reset;
    $('period').options[0].text = L.p7;
    $('period').options[1].text = L.p30;
    $('period').options[2].text = L.pAll;
    $('langBtn').textContent = S.lang === 'ar' ? 'EN' : 'ع';
    $('footNote').innerHTML = L.foot + '<a href="https://github.com/Mohammed171/ghirbal" target="_blank" rel="noopener">GitHub</a>.';
  }

  function boot() {
    var h = location.hash.replace(/^#/, '');
    if (h) {
      h.split('&').forEach(function (kv) {
        var p = kv.split('=');
        if (p[0] === 'q') S.q = decodeURIComponent(p[1] || '');
        if (p[0] === 't') S.topics = decodeURIComponent(p[1] || '').split(',').filter(Boolean);
        if (p[0] === 'c') S.country = p[1] || '';
        if (p[0] === 'p') S.period = parseInt(p[1], 10) || 0;
        if (p[0] === 'l') S.lang = p[1] === 'en' ? 'en' : 'ar';
        if (p[0] === 'v') S.view = p[1] === 'sources' ? 'sources' : 'feed';
      });
    }
    applyLang();

    fetchJSON('data/index.json').then(function (d) {
      index = d;
      return loadMonths();
    }).then(function () {
      renderTopicChips();
      renderCountrySelect();
      $('q').value = S.q;
      $('period').value = String(S.period);
      $('tabFeed').classList.toggle('on', S.view === 'feed');
      $('tabSources').classList.toggle('on', S.view === 'sources');
      render();
    }).catch(function (e) {
      $('status').textContent = t('error');
      console.error(e);
    });

    $('q').oninput = function (e) { S.q = e.target.value.trim(); sync(); renderFeed(); renderStatus(); };
    $('country').onchange = function (e) { S.country = e.target.value; sync(); render(); };
    $('period').onchange = function (e) {
      S.period = parseInt(e.target.value, 10);
      loadMonths().then(function () { sync(); renderTopicChips(); render(); });
    };
    $('reset').onclick = function () {
      S.q = ''; S.topics = []; S.country = ''; S.period = 30;
      $('q').value = ''; $('period').value = '30'; $('country').value = '';
      sync(); renderTopicChips(); render();
    };
    $('langBtn').onclick = function () {
      S.lang = S.lang === 'ar' ? 'en' : 'ar';
      applyLang(); renderTopicChips(); renderCountrySelect(); render(); sync();
    };
    $('tabs').onclick = function (e) {
      var b = e.target.closest('button[data-view]');
      if (!b) return;
      S.view = b.getAttribute('data-view');
      Array.prototype.forEach.call($('tabs').children, function (x) { x.classList.toggle('on', x === b); });
      sync(); render();
    };
  }

  boot();
})();
