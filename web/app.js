/* My Eye on GitHub — 前端逻辑（无依赖，直接双击 index.html 也能跑） */
(function () {
  'use strict';

  var LATEST = window.EYE_LATEST || null;
  var HISTORY = window.EYE_HISTORY || null;

  var LISTS = {
    top: {
      title: '⭐ 星标总榜 前 20',
      note: 'GitHub 全站星标数最高的 20 个仓库'
    },
    growth: {
      title: '🚀 增长榜 前 20',
      note: '按「日均新增星标」排序：趋势榜（日/周/月）+ 近 7 天新建高星仓 + 本工具的历史快照增量'
    },
    ai: {
      title: '🤖 AI 专项 前 15',
      note: '近 30 天新建、星标最高的 AI / 大模型 / 智能体仓库'
    },
    wifi: {
      title: '📡 Wi-Fi 与无线专项 前 15',
      note: '近 30 天新建、星标最高的 Wi-Fi / 无线 / 软件无线电 / OpenWrt 仓库'
    }
  };

  var LIST_LABEL = { top: '⭐ 星标总榜', growth: '🚀 增长榜', ai: '🤖 AI 专项', wifi: '📡 WiFi 专项' };

  var CAT_COLORS = {
    wifi: '#0ea5e9', ai: '#8b5cf6', security: '#ef4444', hardware: '#f59e0b',
    network: '#14b8a6', media: '#ec4899', devtools: '#6366f1', data: '#06b6d4',
    backend: '#64748b', frontend: '#f97316', lang: '#22c55e', productivity: '#a855f7',
    docs: '#eab308', misc: '#94a3b8'
  };

  var state = {
    view: 'today',
    cat: null,          // null = 全部类别
    listFilter: 'all',  // all | core | top | growth | ai | wifi
    sort: 'stars',
    q: ''
  };

  var $ = function (id) { return document.getElementById(id); };
  var content = $('content');

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function n(v) { return Number(v || 0).toLocaleString('en-US'); }

  function toast(msg) {
    var t = $('toast');
    t.textContent = msg;
    t.classList.add('show');
    clearTimeout(toast._t);
    toast._t = setTimeout(function () { t.classList.remove('show'); }, 1800);
  }

  function copy(text, okMsg) {
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.select();
      try { document.execCommand('copy'); toast(okMsg || '已复制'); }
      catch (e) { toast('复制失败，请手动选择'); }
      document.body.removeChild(ta);
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { toast(okMsg || '已复制'); }, fallback);
    } else {
      fallback();
    }
  }

  function cloneCmd(repo) { return 'git clone ' + repo.html_url + '.git'; }

  function zipUrl(repo) {
    var branch = repo.default_branch || 'main';
    return 'https://github.com/' + repo.full_name + '/archive/refs/heads/' + branch + '.zip';
  }

  function growthText(item) {
    if (item.delta == null) return '';
    var d = n(item.delta), w = item.window || 1, rate = item.rate;
    if (item.source === 'trending-daily') return '今日 +' + d;
    if (item.source === 'trending-weekly') return '本周 +' + d + '（日均 ' + n(rate) + '）';
    if (item.source === 'trending-monthly') return '本月 +' + d + '（日均 ' + n(rate) + '）';
    if (item.source === 'new-repo') return '新建 ' + w + ' 天 +' + d + '（日均 ' + n(rate) + '）';
    return w + ' 天 +' + d + '（日均 ' + n(rate) + '）';
  }

  function matches(repo, q) {
    if (!q) return true;
    var hay = [repo.full_name, repo.description, repo.zh_desc, repo.zh_summary,
               repo.language, (repo.topics || []).join(' '), repo.category_name]
      .join(' ').toLowerCase();
    return hay.indexOf(q) !== -1;
  }

  // ------------------------------------------------------------------ 卡片
  function monogram(repo) {
    var base = (repo.full_name.split('/')[1] || repo.full_name || '?')
      .replace(/[^A-Za-z0-9\u4e00-\u9fff]/g, '');
    return (base.slice(0, 2) || '?').toUpperCase();
  }

  function logoHtml(repo) {
    var cls = 'logo';
    var src = repo.logo_url || repo.avatar_url || '';
    if (src && !repo.logo_url) cls += ' is-avatar';
    var img = src
      ? '<img src="' + esc(src) + '" alt="" referrerpolicy="no-referrer" onerror="this.remove()">'
      : '';
    return '<div class="' + cls + '">' + img + '<span class="mono">' + esc(monogram(repo)) + '</span></div>';
  }

  // 图片迟迟加载不出来（比如网络不通）时移除，露出下面的字母块
  function armLogoTimeouts(root) {
    Array.prototype.forEach.call((root || document).querySelectorAll('.logo img'), function (img) {
      if (img.dataset.armed) return;
      img.dataset.armed = '1';
      var settled = false;
      img.addEventListener('load', function () { settled = true; });
      img.addEventListener('error', function () { settled = true; });
      setTimeout(function () { if (!settled) img.remove(); }, 20000);
    });
  }

  function cardHtml(repo, opts) {
    opts = opts || {};
    var color = CAT_COLORS[repo.category] || '#94a3b8';
    var parts = [];
    parts.push('<article class="card" style="--cat:' + color + '">');
    parts.push('<div class="card-head">');
    parts.push(logoHtml(repo));
    parts.push('<div class="head-main">');
    parts.push('<div class="title-row">');
    if (repo.rank) {
      var medal = repo.rank <= 3 ? ' r' + repo.rank : '';
      parts.push('<span class="rank' + medal + '">#' + repo.rank + '</span>');
    }
    var short = repo.full_name.split('/')[1] || repo.full_name;
    parts.push('<a class="name" href="' + esc(repo.html_url) + '" target="_blank" rel="noopener" title="' +
               esc(repo.full_name) + '">' + esc(short) + '</a>');
    parts.push('</div>');
    parts.push('<div class="owner">' + esc(repo.owner || repo.full_name.split('/')[0]) + '</div>');
    parts.push('</div>');
    parts.push('<button class="tag" data-cat="' + esc(repo.category) + '" title="查看该类别全部历史仓库">' +
               esc(repo.category_name) + '</button>');
    parts.push('</div>');

    if (repo.zh_summary) {
      parts.push('<p class="summary">' + esc(repo.zh_summary) + '</p>');
    }
    if (repo.zh_desc) {
      parts.push('<p class="desc zh">' + esc(repo.zh_desc) + '</p>');
      if (repo.description && repo.description !== repo.zh_desc) {
        var oid = 'orig-' + repo.full_name.replace(/[^A-Za-z0-9]/g, '-');
        parts.push('<button class="orig-toggle" data-toggle="' + oid + '">查看英文原文</button>');
        parts.push('<p class="desc en" id="' + oid + '" hidden>' + esc(repo.description) + '</p>');
      }
    } else {
      parts.push(repo.description
        ? '<p class="desc">' + esc(repo.description) + '</p>'
        : '<p class="desc empty">（作者没有写简介）</p>');
    }

    var badges = [];
    badges.push('<span class="badge stars">★ ' + n(repo.stars) + '</span>');
    var g = growthText(repo);
    if (g) badges.push('<span class="badge growth">' + esc(g) + '</span>');
    if (repo.language) badges.push('<span class="badge">' + esc(repo.language) + '</span>');
    if (repo.license && repo.license !== 'NOASSERTION') badges.push('<span class="badge">' + esc(repo.license) + '</span>');
    if (repo.forks) badges.push('<span class="badge">⑂ ' + n(repo.forks) + '</span>');
    parts.push('<div class="badges">' + badges.join('') + '</div>');

    var topics = (repo.zh_topics && repo.zh_topics.length) ? repo.zh_topics : (repo.topics || []);
    if (topics.length) {
      parts.push('<div class="topics">' + topics.slice(0, 8).map(function (t) {
        return '<span class="topic">' + esc(t) + '</span>';
      }).join('') + '</div>');
    }

    var actions = [];
    actions.push('<button class="btn primary" data-copy="' + esc(cloneCmd(repo)) + '">复制克隆命令</button>');
    actions.push('<a class="btn" href="' + esc(zipUrl(repo)) + '" target="_blank" rel="noopener">下载压缩包</a>');
    actions.push('<a class="btn" href="' + esc(repo.html_url) + '" target="_blank" rel="noopener">打开 GitHub</a>');
    if (repo.homepage) {
      actions.push('<a class="btn" href="' + esc(repo.homepage) + '" target="_blank" rel="noopener">官网</a>');
    }
    parts.push('<div class="actions">' + actions.join('') + '</div>');

    var foot = [];
    var aps = repo.appearances || [];
    var seen = repo.times_seen || aps.length;
    if (repo.first_seen) foot.push('首次收录 ' + esc(repo.first_seen));
    if (seen > 1) foot.push('共上榜 ' + seen + ' 次');
    if (opts.showHistory && aps.length) {
      var recent = aps.slice(-4).reverse().map(function (a) {
        return (LIST_LABEL[a.list] || a.list) + ' #' + a.rank + ' (' + a.date + ')';
      });
      foot.push('最近上榜：' + esc(recent.join(' · ')));
    }
    if (foot.length) parts.push('<div class="foot">' + foot.map(function (f) { return '<span>' + f + '</span>'; }).join('') + '</div>');

    parts.push('</article>');
    return parts.join('');
  }

  // ------------------------------------------------------------------ 今日榜单
  function statsHtml() {
    if (!LATEST) return '';
    var l = LATEST.lists || {};
    var today = ['top', 'growth', 'ai', 'wifi'].reduce(function (acc, k) {
      return acc + ((l[k] || []).length);
    }, 0);
    var withLogo = (HISTORY ? HISTORY.repos : []).filter(function (r) { return !!r.logo_url; }).length;
    return '<div class="stats">' +
      '<div class="stat"><div class="k">今日上榜</div><div class="v">' + n(today) + '</div>' +
      '<div class="s">四个榜单合计</div></div>' +
      '<div class="stat"><div class="k">累计仓库</div><div class="v">' + n(HISTORY ? HISTORY.total_repos : 0) + '</div>' +
      '<div class="s">历史归档可查</div></div>' +
      '<div class="stat"><div class="k">类别</div><div class="v">' + n(HISTORY ? HISTORY.categories.length : 0) + '</div>' +
      '<div class="s">自动归类</div></div>' +
      '<div class="stat"><div class="k">带标识</div><div class="v">' + n(withLogo) + '</div>' +
      '<div class="s">从说明文档识别</div></div>' +
      '</div>';
  }

  function renderToday() {
    if (!LATEST) return renderNoData();
    var html = [statsHtml()];
    ['top', 'growth', 'ai', 'wifi'].forEach(function (key) {
      var items = (LATEST.lists && LATEST.lists[key]) || [];
      var shown = items.filter(function (r) { return matches(r, state.q); });
      if (!items.length) return;
      html.push('<section class="section">');
      html.push('<div class="section-head"><div class="title"><h2>' + LISTS[key].title + '</h2>' +
                '<span class="pill">' + shown.length + ' / ' + items.length + '</span></div>' +
                '<span class="note">' + esc(LISTS[key].note) + '</span></div>');
      if (!shown.length) {
        html.push('<div class="empty-state">没有匹配 “' + esc(state.q) + '” 的仓库</div>');
      } else {
        html.push('<div class="grid">' + shown.map(function (r) { return cardHtml(r); }).join('') + '</div>');
      }
      html.push('</section>');
    });
    content.innerHTML = html.join('');
  }

  // ------------------------------------------------------------------ 分类归档
  function repoLists(repo) {
    var s = {};
    (repo.appearances || []).forEach(function (a) { s[a.list] = true; });
    return Object.keys(s);
  }

  function archiveRepos() {
    var all = (HISTORY && HISTORY.repos) || [];
    var out = all.filter(function (r) {
      if (state.cat && r.category !== state.cat) return false;
      if (!matches(r, state.q)) return false;
      if (state.listFilter === 'all') return true;
      var ls = repoLists(r);
      if (state.listFilter === 'core') return ls.indexOf('top') !== -1 || ls.indexOf('growth') !== -1;
      return ls.indexOf(state.listFilter) !== -1;
    });
    out.sort(function (a, b) {
      if (state.sort === 'recent') return (b.last_seen || '').localeCompare(a.last_seen || '') || b.stars - a.stars;
      if (state.sort === 'first') return (a.first_seen || '').localeCompare(b.first_seen || '') || b.stars - a.stars;
      if (state.sort === 'times') return (b.appearances || []).length - (a.appearances || []).length || b.stars - a.stars;
      return b.stars - a.stars;
    });
    return out;
  }

  function countFor(listFilter) {
    var saved = state.listFilter;
    state.listFilter = listFilter;
    var c = archiveRepos().length;
    state.listFilter = saved;
    return c;
  }

  function renderArchive() {
    if (!HISTORY) return renderNoData();
    var repos = archiveRepos();
    var catName = state.cat
      ? ((HISTORY.categories.filter(function (c) { return c.key === state.cat; })[0] || {}).name || state.cat)
      : '全部类别';

    var html = [];
    html.push('<section class="section">');
    html.push('<div class="section-head"><div class="title"><h2>📚 ' + esc(catName) + ' · 历史归档</h2>' +
              '<span class="pill">' + repos.length + ' 个仓库</span></div>' +
              '<span class="note">该类别下本工具历史上收录过的所有仓库' +
              '（数据日期 ' + esc(HISTORY.date) + '，累计收录 ' + n(HISTORY.total_repos) + ' 个仓库 / ' +
              n(HISTORY.total_appearances) + ' 条上榜记录）</span></div>');

    html.push('<div class="toolbar">');
    html.push('<div class="group"><label>榜单</label>');
    [['all', '全部'], ['core', '⭐总榜 + 🚀增长榜'], ['top', '⭐ 星标总榜'],
     ['growth', '🚀 增长榜'], ['ai', '🤖 AI 专项'], ['wifi', '📡 WiFi 专项']].forEach(function (p) {
      var cls = 'chip' + (state.listFilter === p[0] ? ' active' : '');
      html.push('<button class="' + cls + '" data-listfilter="' + p[0] + '">' + p[1] +
                ' <span>(' + countFor(p[0]) + ')</span></button>');
    });
    html.push('</div>');

    html.push('<div class="group"><label for="sort">排序</label><select id="sort">' +
      [['stars', '星标数'], ['recent', '最近上榜'], ['first', '首次收录'], ['times', '上榜次数']]
        .map(function (o) {
          return '<option value="' + o[0] + '"' + (state.sort === o[0] ? ' selected' : '') + '>' + o[1] + '</option>';
        }).join('') + '</select></div>');

    html.push('<div class="group"><label>导出</label>' +
      '<button class="btn" data-export="clone">复制全部 clone 命令</button>' +
      '<button class="btn" data-export="md">导出 Markdown</button>' +
      '<button class="btn" data-export="json">下载 JSON</button></div>');
    html.push('</div>');

    if (!repos.length) {
      html.push('<div class="empty-state">这个筛选条件下还没有仓库。换个榜单筛选，或者等明天的采集。</div>');
    } else {
      html.push('<div class="grid">' + repos.map(function (r) {
        return cardHtml(r, { showHistory: true });
      }).join('') + '</div>');
    }
    html.push('</section>');
    content.innerHTML = html.join('');

    var sel = $('sort');
    if (sel) sel.addEventListener('change', function () { state.sort = sel.value; render(); });
  }

  function renderNoData() {
    content.innerHTML = '<div class="empty-state"><p>还没有采集数据。</p>' +
      '<p>在项目目录运行 <code>python3 collect.py</code>（或 <code>./run.sh</code>）后刷新本页。</p></div>';
  }

  // ------------------------------------------------------------------ 导出
  function download(name, text, mime) {
    var blob = new Blob([text], { type: mime || 'text/plain;charset=utf-8' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); document.body.removeChild(a); }, 200);
  }

  function exportArchive(kind) {
    var repos = archiveRepos();
    if (!repos.length) return toast('没有可导出的仓库');
    var stamp = (HISTORY.date || 'archive') + (state.cat ? '-' + state.cat : '');
    if (kind === 'clone') {
      copy(repos.map(cloneCmd).join('\n'), '已复制 ' + repos.length + ' 条 clone 命令');
    } else if (kind === 'json') {
      download('eye-on-github-' + stamp + '.json', JSON.stringify(repos, null, 2), 'application/json');
    } else {
      var title = state.cat ? state.cat : 'all';
      var md = ['# ' + title + ' · GitHub 仓库归档（' + HISTORY.date + '）', ''];
      repos.forEach(function (r) {
        md.push('## [' + r.full_name + '](' + r.html_url + ')  ★ ' + n(r.stars));
        md.push('- 类别：' + r.category_name + (r.language ? '　语言：' + r.language : '') +
                (r.license ? '　协议：' + r.license : ''));
        if (r.zh_summary) md.push('- 摘要：' + r.zh_summary);
        if (r.zh_desc) md.push('- 中文简介：' + r.zh_desc);
        if (r.description) md.push('- 原文简介：' + r.description);
        md.push('- 克隆：`' + cloneCmd(r) + '`');
        md.push('- 压缩包：' + zipUrl(r));
        md.push('');
      });
      download('eye-on-github-' + stamp + '.md', md.join('\n'), 'text/markdown;charset=utf-8');
    }
  }

  // ------------------------------------------------------------------ 侧栏与渲染
  function renderSidebar() {
    var ul = $('catlist');
    if (!HISTORY) { ul.innerHTML = ''; return; }
    var html = [];
    html.push('<li><button data-cat="" class="' + (state.view === 'archive' && !state.cat ? 'active' : '') + '">' +
              '<span class="dot" style="background:#94a3b8"></span><span class="label">全部类别</span>' +
              '<span class="count">' + n(HISTORY.total_repos) + '</span></button></li>');
    HISTORY.categories.forEach(function (c) {
      var active = state.view === 'archive' && state.cat === c.key;
      html.push('<li><button data-cat="' + esc(c.key) + '" class="' + (active ? 'active' : '') + '">' +
                '<span class="dot" style="background:' + (CAT_COLORS[c.key] || '#94a3b8') + '"></span>' +
                '<span class="label">' + esc(c.name) + '</span>' +
                '<span class="count">' + c.count + '</span></button></li>');
    });
    ul.innerHTML = html.join('');
  }

  function renderStamp() {
    var s = $('stamp');
    if (LATEST) {
      s.innerHTML = '数据日期 <b>' + esc(LATEST.date) + '</b><br>更新于 ' + esc(LATEST.generated_at);
    } else {
      s.textContent = '无数据';
    }
  }

  function render() {
    renderSidebar();
    renderStamp();
    Array.prototype.forEach.call(document.querySelectorAll('#tabs .tab[data-view]'), function (b) {
      b.classList.toggle('active', b.getAttribute('data-view') === state.view);
    });
    if (state.view === 'archive') renderArchive();
    else renderToday();
    armLogoTimeouts(content);
  }

  function setCat(key) {
    state.view = 'archive';
    state.cat = key || null;
    render();
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  // ------------------------------------------------------------------ 字号
  function applyFontSize(v) {
    var root = document.documentElement;
    root.classList.remove('fs-s', 'fs-m', 'fs-l', 'fs-xl');
    root.classList.add('fs-' + v);
    try { localStorage.setItem('eye-fs', v); } catch (e) {}
    Array.prototype.forEach.call(document.querySelectorAll('#fs [data-fs]'), function (b) {
      b.classList.toggle('active', b.getAttribute('data-fs') === v);
    });
  }

  // ------------------------------------------------------------------ 事件
  document.addEventListener('click', function (e) {
    var el = e.target.closest('[data-cat],[data-copy],[data-listfilter],[data-export],[data-view],[data-fs],[data-toggle]');
    if (!el) return;
    if (el.hasAttribute('data-fs')) {
      applyFontSize(el.getAttribute('data-fs'));
    } else if (el.hasAttribute('data-toggle')) {
      var target = document.getElementById(el.getAttribute('data-toggle'));
      if (target) {
        target.hidden = !target.hidden;
        el.textContent = target.hidden ? '查看英文原文' : '收起英文原文';
      }
    } else if (el.hasAttribute('data-view')) {
      state.view = el.getAttribute('data-view');
      if (state.view === 'today') state.cat = null;
      render();
    } else if (el.hasAttribute('data-cat')) {
      setCat(el.getAttribute('data-cat'));
    } else if (el.hasAttribute('data-copy')) {
      copy(el.getAttribute('data-copy'), '已复制：' + el.getAttribute('data-copy'));
    } else if (el.hasAttribute('data-listfilter')) {
      state.listFilter = el.getAttribute('data-listfilter');
      render();
    } else if (el.hasAttribute('data-export')) {
      exportArchive(el.getAttribute('data-export'));
    }
  });

  $('search').addEventListener('input', function (e) {
    state.q = e.target.value.trim().toLowerCase();
    render();
  });

  var savedFs = 'l';
  try { savedFs = localStorage.getItem('eye-fs') || 'l'; } catch (e) {}
  applyFontSize(savedFs);

  render();
})();
