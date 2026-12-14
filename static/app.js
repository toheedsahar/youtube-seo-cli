// ── YouTube SEO Pipeline — Dashboard JS ──────────────────

// ── Tab Navigation ──────────────────────────────────────

document.querySelectorAll('.nav-link').forEach(link => {
    link.addEventListener('click', e => {
        e.preventDefault();
        const tab = link.dataset.tab;

        document.querySelectorAll('.nav-link').forEach(l => l.classList.remove('active'));
        link.classList.add('active');

        document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
        document.getElementById('tab-' + tab).classList.add('active');

        // Auto-load data for some tabs
        if (tab === 'reports') loadReports();
        if (tab === 'keys') loadKeys();
        if (tab === 'performance') loadPerformance();
        if (tab === 'health') runHealthCheck();
    });
});

// ── Niche Dropdowns ─────────────────────────────────────

async function loadNiches() {
    try {
        const res = await fetch('/api/niches');
        const data = await res.json();
        const niches = data.niches || [];

        ['full-niche', 'research-niche', 'opt-niche', 'trends-niche', 'perf-niche', 'perf-filter-niche'].forEach(id => {
            const sel = document.getElementById(id);
            if (!sel) return;
            sel.innerHTML = '<option value="">Any / Custom</option>';
            niches.forEach(n => {
                sel.innerHTML += `<option value="${n}">${n}</option>`;
            });
        });
    } catch (e) {
        console.error('Failed to load niches:', e);
    }
}
loadNiches();

// ── Language Dropdowns ─────────────────────────────────

async function loadLanguages() {
    try {
        const res = await fetch('/api/languages');
        const data = await res.json();
        const langs = data.languages || {};

        ['full-language', 'research-language', 'opt-language'].forEach(id => {
            const sel = document.getElementById(id);
            if (!sel) return;
            sel.innerHTML = '';
            for (const [code, name] of Object.entries(langs)) {
                const opt = document.createElement('option');
                opt.value = code;
                opt.textContent = name;
                if (code === 'en') opt.selected = true;
                sel.appendChild(opt);
            }
        });
    } catch (e) {
        console.error('Failed to load languages:', e);
    }
}
loadLanguages();

// ── Loading Helpers ─────────────────────────────────────

function showLoading(text) {
    document.getElementById('loading-text').textContent = text || 'Processing...';
    document.getElementById('loading').style.display = 'flex';
    document.getElementById('status-text').textContent = 'Working...';
    document.querySelector('.status-dot').style.background = 'var(--yellow)';
}

function hideLoading() {
    document.getElementById('loading').style.display = 'none';
    document.getElementById('status-text').textContent = 'Ready';
    document.querySelector('.status-dot').style.background = 'var(--green)';
}

function showError(container, msg) {
    container.innerHTML = `<div class="result-card" style="border-color:var(--red)">
        <h2 style="color:var(--red)">Error</h2>
        <p>${escapeHtml(msg)}</p>
    </div>`;
}

function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

function copyText(text) {
    navigator.clipboard.writeText(text).then(() => {
        // Quick visual feedback could be added here
    });
}

// ── Score Helpers ───────────────────────────────────────

function scoreGaugeClass(score) {
    if (score >= 80) return 'grade-a';
    if (score >= 70) return 'grade-b';
    if (score >= 60) return 'grade-c';
    if (score >= 50) return 'grade-d';
    return 'grade-f';
}

function barColor(score) {
    if (score >= 80) return 'var(--green)';
    if (score >= 60) return 'var(--blue)';
    if (score >= 40) return 'var(--yellow)';
    if (score >= 20) return 'var(--orange)';
    return 'var(--red)';
}

function diffBadge(score) {
    if (score <= 30) return '<span class="badge badge-easy">Easy</span>';
    if (score <= 50) return '<span class="badge badge-medium">Moderate</span>';
    if (score <= 70) return '<span class="badge badge-hard">Hard</span>';
    return '<span class="badge badge-vhard">Very Hard</span>';
}

function volBadge(vol) {
    const v = (vol || '').toLowerCase();
    if (v === 'high') return '<span class="badge badge-easy">High</span>';
    if (v === 'medium') return '<span class="badge badge-medium">Medium</span>';
    return '<span class="badge badge-hard">Low</span>';
}

function numFmt(n) {
    if (n == null) return '?';
    return Number(n).toLocaleString();
}

// ── Full Pipeline ───────────────────────────────────────

async function runFull() {
    const topic = document.getElementById('full-topic').value.trim();
    if (!topic) return alert('Enter a topic');

    const container = document.getElementById('full-results');
    showLoading('Running full pipeline: Research → Compete → Optimize → Score...');

    try {
        const res = await fetch('/api/full', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                topic,
                niche: document.getElementById('full-niche').value,
                channel_name: document.getElementById('full-channel').value,
                transcript: document.getElementById('full-transcript').value,
                language: document.getElementById('full-language').value || 'en',
            }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Request failed');

        const r = data.report;
        container.innerHTML = renderFullReport(r);
    } catch (e) {
        showError(container, e.message);
    } finally {
        hideLoading();
    }
}

function renderFullReport(r) {
    const gc = scoreGaugeClass(r.seo_score);
    const comp = r.competition || {};

    let html = `
    <div class="result-card">
        <div class="result-header">
            <div class="score-gauge ${gc}">${r.seo_score}</div>
            <div class="meta">
                <h2>SEO Score: ${r.seo_score}/100 — Grade ${r.grade}</h2>
                <div class="grade">${r.auto_improved ? 'Auto-improved from initial score' : 'First pass score'} | Primary keyword: <strong>${escapeHtml(r.primary_keyword || '')}</strong></div>
            </div>
        </div>
    </div>`;

    // Best title
    html += `<div class="result-card">
        <h2>Best Title <button class="copy-btn" onclick="copyText('${escapeJs(r.best_title)}')">Copy</button></h2>
        <p style="font-size:16px;font-weight:600">${escapeHtml(r.best_title)}</p>`;
    if (r.titles && r.titles.length > 1) {
        html += `<p style="margin-top:12px;color:var(--text-dim);font-size:13px">Alternative titles:</p>`;
        r.titles.slice(1).forEach(t => {
            html += `<p style="font-size:13px;padding:4px 0">&bull; ${escapeHtml(t)}</p>`;
        });
    }
    html += `</div>`;

    // Description
    html += `<div class="result-card">
        <h2>Description <button class="copy-btn" onclick="copyText(document.getElementById('desc-content').textContent)">Copy</button></h2>
        <div class="desc-preview" id="desc-content">${escapeHtml(r.description || '')}</div>
    </div>`;

    // Tags
    html += `<div class="result-card">
        <h2>Tags (${(r.tags || []).length}) <button class="copy-btn" onclick="copyText('${escapeJs((r.tags || []).join(', '))}')">Copy</button></h2>
        <div class="tag-list">`;
    (r.tags || []).forEach(t => {
        html += `<span class="tag">${escapeHtml(t)}</span>`;
    });
    html += `</div>`;
    if (r.hashtags && r.hashtags.length) {
        html += `<p style="margin-top:12px;font-size:13px;color:var(--text-dim)">Hashtags: ${r.hashtags.map(h => escapeHtml(h)).join(' ')}</p>`;
    }
    html += `</div>`;

    // Score Breakdown
    html += renderBreakdown(r.score_breakdown);

    // Competition
    if (comp.difficulty != null) {
        html += `<div class="result-card">
            <h2>Competition: ${comp.difficulty}/100 — ${escapeHtml(comp.difficulty_label || '')}</h2>
            <p style="font-size:13px;color:var(--text-dim);margin-bottom:12px">${escapeHtml(comp.recommendation || '')}</p>`;
        if (comp.content_gaps && comp.content_gaps.length) {
            html += `<p style="font-size:12px;color:var(--text-dim);margin-bottom:8px">Content Gaps:</p>`;
            comp.content_gaps.forEach(g => {
                html += `<div class="gap-item">${escapeHtml(g)}</div>`;
            });
        }
        html += `</div>`;
    }

    // Keywords
    if (r.keywords && r.keywords.length) {
        html += `<div class="result-card">
            <h2>Top Keywords (${r.keywords.length})</h2>
            ${renderKeywordTable(r.keywords)}
        </div>`;
    }

    // Suggestions
    if (r.suggestions && r.suggestions.length) {
        html += `<div class="result-card">
            <h2>Remaining Suggestions</h2>
            <ul class="suggestion-list">`;
        r.suggestions.forEach(s => {
            html += `<li>${escapeHtml(s)}</li>`;
        });
        html += `</ul></div>`;
    }

    return html;
}

function escapeJs(str) {
    return (str || '').replace(/\\/g, '\\\\').replace(/'/g, "\\'").replace(/\n/g, '\\n');
}

// ── Keyword Research ────────────────────────────────────

async function runResearch() {
    const topic = document.getElementById('research-topic').value.trim();
    if (!topic) return alert('Enter a topic');

    const container = document.getElementById('research-results');
    showLoading('Researching keywords (Suggest API + Data API + tag mining)...');

    try {
        const res = await fetch('/api/research', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                topic,
                niche: document.getElementById('research-niche').value,
                max_keywords: parseInt(document.getElementById('research-max').value) || 30,
                language: document.getElementById('research-language').value || 'en',
            }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Request failed');

        container.innerHTML = `<div class="result-card">
            <h2>Found ${data.count} keywords for "${escapeHtml(topic)}"</h2>
            ${renderKeywordTable(data.keywords)}
        </div>`;
    } catch (e) {
        showError(container, e.message);
    } finally {
        hideLoading();
    }
}

function renderKeywordTable(keywords) {
    let html = `<table class="kw-table">
        <thead><tr>
            <th>#</th><th>Keyword</th><th>Volume</th><th>Comp</th><th>Opportunity</th>
        </tr></thead><tbody>`;
    keywords.forEach((kw, i) => {
        html += `<tr>
            <td>${i + 1}</td>
            <td>${escapeHtml(kw.keyword)}</td>
            <td>${volBadge(kw.volume_estimate)}</td>
            <td>${kw.competition != null ? diffBadge(kw.competition) : '?'}</td>
            <td><strong>${kw.opportunity != null ? kw.opportunity : '?'}</strong></td>
        </tr>`;
    });
    html += `</tbody></table>`;
    return html;
}

// ── Competition ─────────────────────────────────────────

async function runCompete() {
    const keyword = document.getElementById('compete-keyword').value.trim();
    if (!keyword) return alert('Enter a keyword');

    const container = document.getElementById('compete-results');
    showLoading('Analyzing competition for top 20 results...');

    try {
        const res = await fetch('/api/compete', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ keyword }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Request failed');

        const r = data.report;
        let html = `<div class="result-card">
            <h2>Difficulty: ${r.difficulty}/100 — ${escapeHtml(r.difficulty_label || '')} ${diffBadge(r.difficulty)}</h2>
            <p style="margin:8px 0;font-size:13px;color:var(--text-dim)">${escapeHtml(r.recommendation || '')}</p>
        </div>`;

        // Score breakdown
        if (r.scores) {
            html += `<div class="result-card"><h2>Score Breakdown</h2>`;
            for (const [factor, score] of Object.entries(r.scores)) {
                html += `<div class="breakdown-item">
                    <span class="breakdown-label">${factor}</span>
                    <div class="breakdown-bar-bg"><div class="breakdown-bar" style="width:${score}%;background:${barColor(score)}"></div></div>
                    <span class="breakdown-value">${score}</span>
                </div>`;
            }
            html += `</div>`;
        }

        // Stats
        const stats = r.stats || {};
        html += `<div class="result-card"><h2>Stats</h2>
            <div style="display:flex;gap:32px;font-size:14px">
                <div><span style="color:var(--text-dim)">Avg Views:</span> <strong>${numFmt(stats.avg_views)}</strong></div>
                <div><span style="color:var(--text-dim)">Avg Subs:</span> <strong>${numFmt(stats.avg_subs)}</strong></div>
                <div><span style="color:var(--text-dim)">Avg Age:</span> <strong>${stats.avg_age_days || '?'} days</strong></div>
            </div>
        </div>`;

        // Content Gaps
        if (r.content_gaps && r.content_gaps.length) {
            html += `<div class="result-card"><h2>Content Gaps</h2>`;
            r.content_gaps.forEach(g => {
                html += `<div class="gap-item">${escapeHtml(g)}</div>`;
            });
            html += `</div>`;
        }

        // Top Competitors
        if (r.top_competitors && r.top_competitors.length) {
            html += `<div class="result-card"><h2>Top Competitors</h2>`;
            r.top_competitors.slice(0, 10).forEach(c => {
                html += `<div class="competitor-item">
                    <span class="competitor-title">${escapeHtml(c.title)}</span>
                    <div class="competitor-stats">
                        <span>${numFmt(c.views)} views</span>
                        <span>${numFmt(c.subscribers)} subs</span>
                    </div>
                </div>`;
            });
            html += `</div>`;
        }

        container.innerHTML = html;
    } catch (e) {
        showError(container, e.message);
    } finally {
        hideLoading();
    }
}

// ── Optimize ────────────────────────────────────────────

async function runOptimize() {
    const topic = document.getElementById('opt-topic').value.trim();
    if (!topic) return alert('Enter a topic');

    const container = document.getElementById('optimize-results');
    showLoading('Generating optimized metadata via GPT-4o...');

    try {
        const res = await fetch('/api/optimize', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                topic,
                niche: document.getElementById('opt-niche').value,
                channel_name: document.getElementById('opt-channel').value,
                video_type: document.getElementById('opt-type').value,
                transcript: document.getElementById('opt-transcript').value,
                language: document.getElementById('opt-language').value || 'en',
            }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Request failed');

        container.innerHTML = renderFullReport(data.report);
    } catch (e) {
        showError(container, e.message);
    } finally {
        hideLoading();
    }
}

// ── Score ───────────────────────────────────────────────

async function runScore() {
    const title = document.getElementById('score-title').value.trim();
    if (!title) return alert('Enter a title');

    const container = document.getElementById('score-results');
    showLoading('Scoring metadata...');

    try {
        const tagsRaw = document.getElementById('score-tags').value;
        const tags = tagsRaw ? tagsRaw.split(',').map(t => t.trim()).filter(Boolean) : [];

        const res = await fetch('/api/score', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                title,
                description: document.getElementById('score-desc').value,
                tags,
                primary_keyword: document.getElementById('score-keyword').value,
            }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Request failed');

        const r = data.report;
        const gc = scoreGaugeClass(r.total_score);

        let html = `<div class="result-card">
            <div class="result-header">
                <div class="score-gauge ${gc}">${r.total_score}</div>
                <div class="meta">
                    <h2>SEO Score: ${r.total_score}/100</h2>
                    <div class="grade">Grade: ${r.grade}</div>
                </div>
            </div>
        </div>`;

        html += renderBreakdown(r.breakdown);

        if (r.suggestions && r.suggestions.length) {
            html += `<div class="result-card"><h2>Suggestions</h2>
                <ul class="suggestion-list">`;
            r.suggestions.forEach(s => {
                html += `<li>${escapeHtml(s)}</li>`;
            });
            html += `</ul></div>`;
        }

        container.innerHTML = html;
    } catch (e) {
        showError(container, e.message);
    } finally {
        hideLoading();
    }
}

function renderBreakdown(breakdown) {
    if (!breakdown) return '';
    let html = `<div class="result-card"><h2>Score Breakdown</h2>`;
    for (const [factor, data] of Object.entries(breakdown)) {
        const score = data.score;
        const weight = data.weight;
        html += `<div class="breakdown-item">
            <span class="breakdown-label">${factor} (${Math.round(weight * 100)}%)</span>
            <div class="breakdown-bar-bg"><div class="breakdown-bar" style="width:${score}%;background:${barColor(score)}"></div></div>
            <span class="breakdown-value">${score}</span>
        </div>`;
    }
    html += `</div>`;
    return html;
}

// ── Trends ──────────────────────────────────────────────

async function runTrends() {
    const niche = document.getElementById('trends-niche').value;
    if (!niche) return alert('Select a niche');

    const container = document.getElementById('trends-results');
    showLoading(`Detecting trends in ${niche}...`);

    try {
        const res = await fetch('/api/trends', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                niche,
                days: parseInt(document.getElementById('trends-days').value) || 30,
            }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Request failed');

        const r = data.report;
        let html = `<div class="result-card">
            <h2>Trend Report: ${escapeHtml(niche)}</h2>
            <p style="font-size:13px;color:var(--text-dim)">Analyzed ${r.total_videos_analyzed || 0} videos</p>
        </div>`;

        // Trending Keywords
        if (r.trending_keywords && r.trending_keywords.length) {
            html += `<div class="result-card"><h2>Trending Keywords</h2>
                <table class="kw-table"><thead><tr>
                    <th>#</th><th>Keyword</th><th>Velocity (views/day)</th><th>Videos</th>
                </tr></thead><tbody>`;
            r.trending_keywords.slice(0, 15).forEach((tk, i) => {
                html += `<tr>
                    <td>${i + 1}</td>
                    <td>${escapeHtml(tk.keyword)}</td>
                    <td>${numFmt(tk.avg_view_velocity)}</td>
                    <td>${tk.video_count}</td>
                </tr>`;
            });
            html += `</tbody></table></div>`;
        }

        // Rising Keywords
        if (r.rising_keywords && r.rising_keywords.length) {
            html += `<div class="result-card"><h2>Rising Keywords</h2>`;
            r.rising_keywords.slice(0, 10).forEach(rk => {
                html += `<div class="gap-item">${escapeHtml(rk.keyword)} — <em>${escapeHtml(rk.trend)}</em></div>`;
            });
            html += `</div>`;
        }

        // Top Trending Videos
        if (r.top_trending_videos && r.top_trending_videos.length) {
            html += `<div class="result-card"><h2>Top Trending Videos</h2>`;
            r.top_trending_videos.slice(0, 8).forEach(v => {
                html += `<div class="competitor-item">
                    <span class="competitor-title">${escapeHtml(v.title)}</span>
                    <div class="competitor-stats">
                        <span>${numFmt(v.views)} views</span>
                        <span>${v.days_old}d old</span>
                        <span>${numFmt(v.velocity)}/day</span>
                    </div>
                </div>`;
            });
            html += `</div>`;
        }

        if (r.recommendation) {
            html += `<div class="result-card"><h2>Recommendation</h2>
                <p style="font-size:13px">${escapeHtml(r.recommendation)}</p>
            </div>`;
        }

        container.innerHTML = html;
    } catch (e) {
        showError(container, e.message);
    } finally {
        hideLoading();
    }
}

// ── Reports ─────────────────────────────────────────────

async function loadReports() {
    const container = document.getElementById('reports-results');
    try {
        const res = await fetch('/api/reports?limit=50');
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Failed');

        if (!data.reports || data.reports.length === 0) {
            container.innerHTML = `<div class="result-card"><p style="color:var(--text-dim)">No reports yet. Run the full pipeline to generate one.</p></div>`;
            return;
        }

        let html = '';
        data.reports.forEach(r => {
            const gc = scoreGaugeClass(r.seo_score || 0);
            const scoreColor = r.seo_score >= 80 ? 'var(--green)' : r.seo_score >= 60 ? 'var(--yellow)' : 'var(--red)';
            html += `<div class="report-item" onclick="viewReport(${r.id})">
                <div>
                    <div class="report-topic">${escapeHtml(r.topic)}</div>
                    <div class="report-meta">${r.niche ? escapeHtml(r.niche) + ' · ' : ''}${r.created_at || ''} · ${r.model_used || ''}</div>
                </div>
                <div class="report-score" style="color:${scoreColor}">${r.seo_score || '?'}</div>
            </div>`;
        });
        container.innerHTML = html;
    } catch (e) {
        showError(container, e.message);
    }
}

async function viewReport(id) {
    const container = document.getElementById('reports-results');
    showLoading('Loading report...');
    try {
        const res = await fetch(`/api/reports/${id}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Not found');

        const r = data.report;
        const gc = scoreGaugeClass(r.seo_score || 0);

        let html = `<div style="margin-bottom:12px"><button class="btn btn-secondary" onclick="loadReports()">Back to List</button></div>`;

        html += `<div class="result-card">
            <div class="result-header">
                <div class="score-gauge ${gc}">${r.seo_score || '?'}</div>
                <div class="meta">
                    <h2>${escapeHtml(r.topic)}</h2>
                    <div class="grade">${r.niche ? escapeHtml(r.niche) + ' · ' : ''}${r.created_at || ''}</div>
                </div>
            </div>
        </div>`;

        // Titles
        if (r.titles && r.titles.length) {
            html += `<div class="result-card"><h2>Titles</h2>`;
            r.titles.forEach((t, i) => {
                html += `<p style="font-size:14px;padding:4px 0;${i === 0 ? 'font-weight:700' : ''}">${i === 0 ? 'Best: ' : '&bull; '}${escapeHtml(typeof t === 'string' ? t : t.title || t)}</p>`;
            });
            html += `</div>`;
        }

        // Description
        if (r.optimized_desc) {
            html += `<div class="result-card">
                <h2>Description <button class="copy-btn" onclick="copyText(document.getElementById('report-desc').textContent)">Copy</button></h2>
                <div class="desc-preview" id="report-desc">${escapeHtml(r.optimized_desc)}</div>
            </div>`;
        }

        // Tags
        if (r.optimized_tags && r.optimized_tags.length) {
            html += `<div class="result-card"><h2>Tags (${r.optimized_tags.length})</h2>
                <div class="tag-list">`;
            r.optimized_tags.forEach(t => {
                html += `<span class="tag">${escapeHtml(t)}</span>`;
            });
            html += `</div></div>`;
        }

        // Keywords
        if (r.keywords && r.keywords.length) {
            html += `<div class="result-card"><h2>Keywords (${r.keywords.length})</h2>
                ${renderKeywordTable(r.keywords)}
            </div>`;
        }

        container.innerHTML = html;
    } catch (e) {
        showError(container, e.message);
    } finally {
        hideLoading();
    }
}

// ── API Keys ────────────────────────────────────────────

async function loadKeys() {
    const container = document.getElementById('keys-results');
    try {
        const res = await fetch('/api/keys');
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Failed');

        if (!data.keys || data.keys.length === 0) {
            container.innerHTML = `<div class="result-card"><p style="color:var(--text-dim)">No API keys configured.</p></div>`;
            return;
        }

        let html = `<div class="result-card"><table class="keys-table">
            <thead><tr><th>#</th><th>Key</th><th>Daily Usage</th><th>Status</th></tr></thead>
            <tbody>`;
        data.keys.forEach((k, i) => {
            const pct = Math.min(100, (k.daily_usage / 10000) * 100);
            const color = pct > 90 ? 'var(--red)' : pct > 70 ? 'var(--yellow)' : 'var(--green)';
            html += `<tr>
                <td>${i + 1}</td>
                <td style="font-family:monospace;font-size:12px">${escapeHtml(k.key_masked)}</td>
                <td>
                    ${numFmt(k.daily_usage)} / 10,000
                    <div class="quota-bar"><div class="quota-fill" style="width:${pct}%;background:${color}"></div></div>
                </td>
                <td>${k.enabled ? '<span style="color:var(--green)">Active</span>' : '<span style="color:var(--red)">Disabled</span>'}</td>
            </tr>`;
        });
        html += `</tbody></table></div>`;
        container.innerHTML = html;
    } catch (e) {
        showError(container, e.message);
    }
}

async function addKey() {
    const input = document.getElementById('key-input');
    const key = input.value.trim();
    if (!key) return alert('Enter an API key');

    try {
        const res = await fetch('/api/keys', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ key }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Failed');

        input.value = '';
        loadKeys();
    } catch (e) {
        alert('Error: ' + e.message);
    }
}

// ── Rank Tracker ───────────────────────────────────────

async function runRank() {
    const videoId = document.getElementById('rank-video').value.trim();
    const kwRaw = document.getElementById('rank-keywords').value.trim();
    if (!videoId || !kwRaw) return alert('Enter a video ID and keywords');

    const keywords = kwRaw.split(',').map(k => k.trim()).filter(Boolean);
    const container = document.getElementById('rank-results');
    showLoading('Tracking rankings...');

    try {
        const res = await fetch('/api/rank', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                video_id: videoId,
                keywords,
                search_depth: parseInt(document.getElementById('rank-depth').value) || 50,
            }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Request failed');

        const r = data.report;
        let html = `<div class="result-card">
            <h2>Rank Results: ${r.keywords_found}/${r.keywords_checked} found</h2>
            ${r.average_position ? `<p style="font-size:14px;margin-bottom:12px">Average position: <strong>#${r.average_position}</strong></p>` : ''}
            <table class="kw-table">
                <thead><tr><th>Keyword</th><th>Position</th><th>Trend</th></tr></thead>
                <tbody>`;
        (r.results || []).forEach(item => {
            const trendIcon = {'improving': '&#9650;', 'declining': '&#9660;', 'stable': '&#9644;', 'new': '&#9733;'}[item.trend] || '?';
            const trendColor = {'improving': 'var(--green)', 'declining': 'var(--red)', 'stable': 'var(--text-dim)', 'new': 'var(--yellow)'}[item.trend] || 'var(--text-dim)';
            html += `<tr>
                <td>${escapeHtml(item.keyword)}</td>
                <td>${item.found ? '<strong>#' + item.position + '</strong>' : '<span style="color:var(--text-dim)">Not in top ' + item.search_depth + '</span>'}</td>
                <td style="color:${trendColor}">${trendIcon} ${item.trend}</td>
            </tr>`;
        });
        html += `</tbody></table>`;
        if (r.summary) html += `<p style="margin-top:12px;font-size:13px;color:var(--text-dim)">${escapeHtml(r.summary)}</p>`;
        html += `</div>`;
        container.innerHTML = html;
    } catch (e) {
        showError(container, e.message);
    } finally {
        hideLoading();
    }
}

// ── Performance Log ────────────────────────────────────

async function logPerformance() {
    const videoId = document.getElementById('perf-video').value.trim();
    if (!videoId) return alert('Enter a video ID');

    showLoading('Logging performance...');
    try {
        const res = await fetch('/api/log-performance', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                video_id: videoId,
                niche: document.getElementById('perf-niche').value,
                title_used: document.getElementById('perf-title').value,
                actual_ctr: parseFloat(document.getElementById('perf-ctr').value) || 0,
                actual_views_30d: parseInt(document.getElementById('perf-views').value) || 0,
                seo_score: parseInt(document.getElementById('perf-score').value) || 0,
            }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Failed');

        // Clear form
        document.getElementById('perf-video').value = '';
        document.getElementById('perf-title').value = '';
        document.getElementById('perf-ctr').value = '';
        document.getElementById('perf-views').value = '';
        document.getElementById('perf-score').value = '';

        // Reload history
        loadPerformance();
    } catch (e) {
        alert('Error: ' + e.message);
    } finally {
        hideLoading();
    }
}

async function loadPerformance() {
    const container = document.getElementById('performance-results');
    const niche = document.getElementById('perf-filter-niche').value;

    try {
        const url = niche ? `/api/performance?niche=${encodeURIComponent(niche)}&limit=50` : '/api/performance?limit=50';
        const res = await fetch(url);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.message || 'Failed');

        if (!data.history || data.history.length === 0) {
            container.innerHTML = `<div class="result-card"><p style="color:var(--text-dim)">No performance data logged yet.</p></div>`;
            return;
        }

        let html = `<div class="result-card">
            <h2>Performance History (${data.count} entries)</h2>
            <table class="kw-table">
                <thead><tr><th>Video</th><th>Niche</th><th>CTR</th><th>Views (30d)</th><th>SEO Score</th><th>Logged</th></tr></thead>
                <tbody>`;
        data.history.forEach(h => {
            html += `<tr>
                <td title="${escapeHtml(h.title_used || '')}">${escapeHtml((h.video_id || '').substring(0, 11))}</td>
                <td>${escapeHtml(h.niche || '-')}</td>
                <td>${h.actual_ctr ? h.actual_ctr.toFixed(1) + '%' : '-'}</td>
                <td>${h.actual_views_30d ? numFmt(h.actual_views_30d) : '-'}</td>
                <td>${h.seo_score || '-'}</td>
                <td style="font-size:11px;color:var(--text-dim)">${h.logged_at || ''}</td>
            </tr>`;
        });
        html += `</tbody></table></div>`;
        container.innerHTML = html;
    } catch (e) {
        showError(container, e.message);
    }
}

// ── Health Check ───────────────────────────────────────

async function runHealthCheck() {
    const container = document.getElementById('health-results');
    showLoading('Running health checks...');

    try {
        const res = await fetch('/api/health');
        const data = await res.json();

        let html = `<div class="result-card">
            <h2 style="color:${data.healthy ? 'var(--green)' : 'var(--red)'}">
                ${data.healthy ? 'All Systems Operational' : 'Issues Detected'}
            </h2>
            <p style="font-size:12px;color:var(--text-dim);margin-bottom:16px">Checked at: ${data.timestamp || 'now'}</p>`;

        (data.checks || []).forEach(c => {
            const color = c.ok ? 'var(--green)' : 'var(--red)';
            const icon = c.ok ? '&#10003;' : '&#10007;';
            html += `<div class="breakdown-item">
                <span class="breakdown-label" style="color:${color}">${icon} ${escapeHtml(c.name)}</span>
                <span style="flex:1;font-size:13px;color:var(--text-dim)">${escapeHtml(c.message)}</span>
            </div>`;
        });

        if (data.failures && data.failures.length) {
            html += `<div style="margin-top:16px;padding:12px;background:rgba(255,107,107,0.1);border-radius:6px;border-left:3px solid var(--red)">`;
            data.failures.forEach(f => {
                html += `<p style="font-size:13px;margin-bottom:4px"><strong>${escapeHtml(f.name)}:</strong> ${escapeHtml(f.message)}</p>`;
                html += `<p style="font-size:12px;color:var(--text-dim);margin-bottom:8px">Fix: ${escapeHtml(f.fix || 'Check logs')}</p>`;
            });
            html += `</div>`;
        }

        html += `</div>`;
        container.innerHTML = html;
    } catch (e) {
        showError(container, e.message);
    } finally {
        hideLoading();
    }
}
