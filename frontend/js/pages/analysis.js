/**
 * 分析报告页面逻辑
 */

let lineChart = null;
let pieChart = null;
let wordCloudChart = null;
let sentimentPieChart = null;
let sentimentTrendChart = null;
let userEngagementChart = null;
let userLenChart = null;
let hourlyChart = null;
let radarChart = null;
let currentSessionId = null;

async function refreshSessionSelect() {
    try {
        const res = await api.getSessions({ limit: 200 });
        if (res.code !== 200 || !res.data) return;

        const sessions = res.data.sessions || [];
        const select = document.getElementById('sessionSelect');
        if (!select) return;

        // 保留第一条提示项
        select.innerHTML = '<option value="">-- 请选择采集会话 --</option>';
        sessions.forEach(s => {
            const name = s.session_name || `会话 #${s.id}`;
            const time = s.started_at ? new Date(s.started_at).toLocaleString('zh-CN', {
                month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit'
            }) : '';
            const statusText = { running: '[采集中]', completed: '', stopped: '[已停止]' }[s.status] || '';
            const opt = document.createElement('option');
            opt.value = s.id;
            opt.textContent = `${name} ${time} ${statusText}`;
            select.appendChild(opt);
        });

        // URL 参数优先
        const params = new URLSearchParams(window.location.search);
        const urlSessionId = params.get('session');
        if (urlSessionId) {
            select.value = urlSessionId;
            onSessionSelect();
        }
    } catch (e) {
        console.error('加载会话列表失败:', e);
    }
}

async function onSessionSelect() {
    const select = document.getElementById('sessionSelect');
    if (!select) return;
    const sessionId = parseInt(select.value);

    if (!sessionId) {
        document.getElementById('reportBody').style.display = 'none';
        document.getElementById('sessionSelectorBar').style.display = 'block';
        return;
    }

    currentSessionId = sessionId;
    document.getElementById('reportBody').style.display = 'block';

    await Promise.all([
        loadAnalysisOverview(),
        loadAnalysisTrend(),
        loadAnalysisInteraction(),
        loadWordCloud(),
        loadSentimentPie(),
        loadSentimentTrend(),
        loadAnalysisAnomaly(),
        loadSentimentSamples(),
        loadUserProfile(),
        loadRadarChart(),
        loadVoiceOverview(currentSessionId),
        loadVoiceAlignment(currentSessionId),
    ]);

    window.addEventListener('resize', () => {
        if (lineChart) lineChart.resize();
        if (pieChart) pieChart.resize();
        if (wordCloudChart) wordCloudChart.resize();
        if (sentimentPieChart) sentimentPieChart.resize();
        if (sentimentTrendChart) sentimentTrendChart.resize();
        if (userEngagementChart) userEngagementChart.resize();
        if (userLenChart) userLenChart.resize();
        if (hourlyChart) hourlyChart.resize();
        if (radarChart) radarChart.resize();
        if (voiceAlignmentChart) voiceAlignmentChart.resize();
    });
}

async function loadAnalysisOverview() {
    try {
        const res = await api.getSessionOverview(currentSessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;

        document.getElementById('metaDuration').textContent = d.duration_text || '--';
        document.getElementById('metaPeak').textContent = formatNumber(d.peak_online || 0);
        document.getElementById('metaDanmu').textContent = formatNumber(d.danmu_count || 0);
        document.getElementById('metaGift').textContent = d.gift_count || 0;
        document.getElementById('metaGuard').textContent = d.guard_count || 0;
        document.getElementById('metaRate').textContent = (d.interaction_rate || 0) + '%';
        document.getElementById('metaInteractionIndex').textContent = d.interaction_index || 0;
        document.getElementById('metaOverallScore').textContent = d.overall_score || 0;
        document.getElementById('metaSentiment').textContent = d.avg_sentiment
            ? d.avg_sentiment.toFixed(2)
            : '--';
        document.getElementById('metaPositiveRatio').textContent = d.positive_ratio
            ? d.positive_ratio.toFixed(1) + '%'
            : '--';
    } catch (e) {
        console.error('加载概览失败:', e);
    }
}

async function loadAnalysisTrend() {
    try {
        const res = await api.getSessionTrend(currentSessionId);
        if (res.code !== 200 || !res.data) {
            console.warn('[loadAnalysisTrend] 接口返回异常:', res);
            return;
        }
        const d = res.data;

        const container = document.getElementById('lineChart');
        if (!container) return;

        // 空数据检查
        const labels = d.labels || [];
        const avgOnline = d.avg_online || [];
        const sessionMax = d.session_max || 0;
        if (labels.length === 0 || avgOnline.length === 0) {
            console.warn('[loadAnalysisTrend] 趋势数据为空，请检查采集是否正常和热度数据是否写入数据库');
            if (lineChart) {
                lineChart.dispose();
            }
            lineChart = echarts.init(container);
            lineChart.setOption({
                title: {
                    text: '暂无热度趋势数据\n请确认采集会话正在运行且热度数据已写入',
                    left: 'center',
                    top: 'center',
                    textStyle: { color: '#999', fontSize: 13, fontWeight: 'normal', lineHeight: 22 }
                },
                series: []
            });
            return;
        }

        if (lineChart) {
            lineChart.dispose();
        }
        lineChart = echarts.init(container);
        lineChart.setOption({
            tooltip: { trigger: 'axis' },
            legend: { data: ['平均在线', '最高在线', '会话峰值'], bottom: 0 },
            grid: { top: 10, right: 70, bottom: 40, left: 80 },
            xAxis: {
                type: 'category',
                data: labels,
                boundaryGap: false,
                axisLabel: { fontSize: 11 }
            },
            yAxis: [
                {
                    type: 'value',
                    name: '平均在线',
                    min: 0,
                    axisLabel: {
                        fontSize: 10,
                        formatter: v => v >= 10000 ? (v / 10000).toFixed(1) + 'w' : v.toLocaleString()
                    }
                },
                {
                    type: 'value',
                    name: '最高/峰值',
                    min: 0,
                    axisLabel: {
                        fontSize: 10,
                        formatter: v => v >= 10000 ? (v / 10000).toFixed(1) + 'w' : v.toLocaleString()
                    }
                }
            ],
            dataZoom: [{ type: 'inside', start: 0, end: 100 }],
            series: [
                {
                    name: '平均在线',
                    type: 'line',
                    data: avgOnline,
                    smooth: true,
                    areaStyle: { opacity: 0.15 },
                    lineStyle: { width: 2 },
                    itemStyle: { color: '#4facfe' },
                    yAxisIndex: 0
                },
                {
                    name: '最高在线',
                    type: 'line',
                    data: d.max_online || [],
                    smooth: true,
                    lineStyle: { width: 1.5, color: '#43e97b', type: 'dashed' },
                    itemStyle: { color: '#43e97b' },
                    yAxisIndex: 1
                },
                {
                    name: '会话峰值',
                    type: 'line',
                    data: labels.map(() => sessionMax),
                    smooth: false,
                    lineStyle: { width: 1, color: '#f5576c', type: 'dotted', opacity: 0.7 },
                    itemStyle: { color: '#f5576c', opacity: 0.7 },
                    symbol: 'none',
                    yAxisIndex: 1,
                    tooltip: { trigger: 'axis', formatter: () => `会话峰值: ${sessionMax.toLocaleString()}` }
                }
            ]
        }, true);
    } catch (e) {
        console.error('加载趋势失败:', e);
    }
}

async function loadAnalysisInteraction() {
    try {
        const res = await api.getSessionInteraction(currentSessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;

        // 饼图
        const pieContainer = document.getElementById('pieChart');
        if (pieChart) pieChart.dispose();
        pieChart = echarts.init(pieContainer);

        const colors = ['#4facfe', '#ff6b6b', '#ffd700', '#f5576c', '#43e97b', '#a855f7'];
        const pieData = (d.pie_chart || []).map((p, i) => ({
            name: p.name,
            value: p.value,
            itemStyle: { color: colors[i % colors.length] }
        }));

        if (pieData.length === 0) {
            pieChart.setOption({
                title: { text: '暂无互动数据', left: 'center', top: 'center', textStyle: { color: '#ccc', fontSize: 14 } },
                series: []
            });
        } else {
            pieChart.setOption({
                tooltip: { trigger: 'item', formatter: '{b}: {c} ({d}%)' },
                legend: { orient: 'vertical', right: 10, top: 'center' },
                series: [{
                    type: 'pie',
                    radius: ['35%', '65%'],
                    center: ['40%', '50%'],
                    data: pieData,
                    label: { formatter: '{b}\n{d}%', fontSize: 11 }
                }]
            });
        }

        // 礼物排行榜（从相同接口获取）
        loadGiftRank(d.gift_rank || []);
    } catch (e) {
        console.error('加载互动分析失败:', e);
    }
}

async function loadWordCloud() {
    try {
        const res = await api.getSessionInteraction(currentSessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;
        const words = d.word_frequency || [];

        // ECharts 词云
        const wcContainer = document.getElementById('wordCloudChart');
        if (!wcContainer) return;
        if (wordCloudChart) wordCloudChart.dispose();
        wordCloudChart = echarts.init(wcContainer);

        if (words.length === 0) {
            wordCloudChart.setOption({
                title: { text: '暂无弹幕数据', left: 'center', top: 'center', textStyle: { color: '#ccc', fontSize: 14 } },
                series: []
            });
            return;
        }

        const wcColors = ['#4facfe', '#00f2fe', '#f5576c', '#ffd700', '#43e97b', '#38f9d7', '#a855f7', '#ff6b6b', '#4facfe', '#43e97b'];
        const wcData = words.map(w => ({
            name: w.word,
            value: w.count,
        }));

        wordCloudChart.setOption({
            tooltip: { show: true, formatter: p => `${p.data.name}: ${p.data.value}次` },
            series: [{
                type: 'wordCloud',
                shape: 'circle',
                left: 'center',
                top: 'center',
                width: '90%',
                height: '90%',
                sizeRange: [14, 52],
                rotationRange: [-30, 30],
                rotationStep: 15,
                gridSize: 8,
                drawOutOfBound: false,
                textStyle: {
                    fontFamily: 'sans-serif',
                    fontWeight: 'bold',
                    color: () => wcColors[Math.floor(Math.random() * wcColors.length)],
                },
                data: wcData,
            }]
        });
    } catch (e) {
        console.error('加载词云失败:', e);
    }
}

function loadGiftRank(gifts) {
    const giftBody = document.getElementById('giftRankBody');
    if (gifts.length === 0) {
        giftBody.innerHTML = '<tr class="empty-row"><td colspan="4">暂无礼物数据</td></tr>';
        return;
    }
    giftBody.innerHTML = gifts.map((g, i) => `
        <tr>
            <td><span class="rank-num">${i + 1}</span></td>
            <td>${escapeHtml(g.user_name || '匿名')}</td>
            <td class="num-cell">${g.gift_count}</td>
            <td class="num-cell">${g.total_value || 0}</td>
        </tr>
    `).join('');
}

async function loadAnalysisAnomaly() {
    try {
        const res = await api.getSessionAnomaly(currentSessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;
        const anomalies = d.anomalies || [];
        const container = document.getElementById('anomalyContent');

        if (anomalies.length === 0) {
            container.innerHTML = `<div class="empty-tip">数据量不足或未检测到异常事件</div>`;
            return;
        }

        const badges = [];
        if (d.heat_anomalies) badges.push(`<span class="anomaly-badge surge">热度异常: ${d.heat_anomalies}次</span>`);
        if (d.density_anomalies) badges.push(`<span class="anomaly-badge density">弹幕暴增: ${d.density_anomalies}次</span>`);
        if (d.sentiment_anomalies) badges.push(`<span class="anomaly-badge sentiment">情感负面: ${d.sentiment_anomalies}次</span>`);

        const iconMap = {
            surge: '<i class="fas fa-arrow-up"></i>',
            drop: '<i class="fas fa-arrow-down"></i>',
            burst: '<i class="fas fa-bolt"></i>',
            negative_surge: '<i class="fas fa-frown"></i>',
        };

        container.innerHTML = `
            ${badges.length > 0 ? `<div class="anomaly-summary">${badges.join('')}</div>` : ''}
            ${anomalies.slice(0, 10).map(a => {
                const icon = iconMap[a.type] || iconMap[a.category] || '<i class="fas fa-exclamation-circle"></i>';
                const valClass = a.type === 'surge' ? 'up' : a.type === 'drop' ? 'down' : 'neutral';
                const pct = a.change_pct !== undefined ? Math.abs(a.change_pct) + '%' : '';
                return `
                <div class="anomaly-event-card">
                    <div class="anomaly-icon ${a.category || a.type}">${icon}</div>
                    <div class="anomaly-details">
                        <div class="anomaly-desc">${escapeHtml(a.description || '')}</div>
                        <div class="anomaly-meta">${a.timestamp || ''}</div>
                    </div>
                    ${pct ? `<div class="anomaly-value ${valClass}">${a.type === 'drop' ? '-' : '+'}${pct}</div>` : ''}
                </div>`;
            }).join('')}
        `;
    } catch (e) {
        console.error('加载异常检测失败:', e);
    }
}

function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

function formatNumber(num) {
    if (!num) return '0';
    if (num >= 100000000) return (num / 100000000).toFixed(1) + '亿';
    if (num >= 10000) return (num / 10000).toFixed(1) + 'w';
    return num.toLocaleString();
}

document.addEventListener('DOMContentLoaded', () => {
    refreshSessionSelect();
});

// ─────────────── 情感分析 ───────────────

async function loadSentimentPie() {
    try {
        const res = await api.getSessionSentiment(currentSessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;
        const dist = d.distribution || {};

        const container = document.getElementById('sentimentPieChart');
        if (!container) return;
        if (sentimentPieChart) sentimentPieChart.dispose();
        sentimentPieChart = echarts.init(container);

        const pieData = [
            { name: '正面', value: dist.positive?.count || 0, itemStyle: { color: '#52c41a' } },
            { name: '中性', value: dist.neutral?.count || 0, itemStyle: { color: '#999' } },
            { name: '负面', value: dist.negative?.count || 0, itemStyle: { color: '#ff4d4f' } },
        ];

        const total = dist.total || 0;
        if (total === 0) {
            sentimentPieChart.setOption({
                title: { text: '暂无弹幕数据', left: 'center', top: 'center', textStyle: { color: '#ccc', fontSize: 14 } },
                series: []
            });
            return;
        }

        sentimentPieChart.setOption({
            tooltip: { trigger: 'item', formatter: '{b}: {c}条 ({d}%)' },
            legend: { orient: 'vertical', right: 10, top: 'center' },
            series: [{
                type: 'pie',
                radius: ['30%', '65%'],
                center: ['40%', '50%'],
                data: pieData,
                label: { formatter: '{b}\n{d}%', fontSize: 11 },
                emphasis: {
                    itemStyle: { shadowBlur: 10, shadowOffsetX: 0, shadowColor: 'rgba(0, 0, 0, 0.5)' }
                }
            }]
        });
    } catch (e) {
        console.error('加载情感分布失败:', e);
    }
}

async function loadSentimentTrend() {
    try {
        const res = await api.getSessionSentimentTrend(currentSessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;

        const container = document.getElementById('sentimentTrendChart');
        if (!container) return;
        if (sentimentTrendChart) sentimentTrendChart.dispose();
        sentimentTrendChart = echarts.init(container);

        if (!d.labels || d.labels.length === 0) {
            sentimentTrendChart.setOption({
                title: { text: '暂无情感趋势数据', left: 'center', top: 'center', textStyle: { color: '#ccc', fontSize: 14 } },
                series: []
            });
            return;
        }

        sentimentTrendChart.setOption({
            tooltip: { trigger: 'axis' },
            legend: { data: ['情感得分', '正面弹幕', '负面弹幕'], bottom: 0 },
            grid: { top: 10, right: 40, bottom: 40, left: 50 },
            xAxis: {
                type: 'category',
                data: d.labels || [],
                boundaryGap: false,
                axisLabel: { fontSize: 11 }
            },
            yAxis: [
                {
                    type: 'value',
                    name: '情感得分',
                    min: 0, max: 1,
                    axisLabel: { fontSize: 10, formatter: v => v.toFixed(1) }
                },
                {
                    type: 'value',
                    name: '弹幕数',
                    axisLabel: { fontSize: 10 }
                }
            ],
            dataZoom: [{ type: 'inside', start: 0, end: 100 }],
            series: [
                {
                    name: '情感得分',
                    type: 'line',
                    yAxisIndex: 0,
                    data: d.avg_scores || [],
                    smooth: true,
                    lineStyle: { width: 2 },
                    itemStyle: { color: '#a855f7' },
                    areaStyle: { opacity: 0.1 },
                    markLine: {
                        silent: true,
                        lineStyle: { color: '#999', type: 'dashed' },
                        data: [{ yAxis: 0.6, name: '正面阈值' }, { yAxis: 0.4, name: '负面阈值' }]
                    }
                },
                {
                    name: '正面弹幕',
                    type: 'bar',
                    yAxisIndex: 1,
                    data: d.positive_counts || [],
                    stack: 'sentiment',
                    itemStyle: { color: 'rgba(82,196,26,0.5)' },
                    barMaxWidth: 30
                },
                {
                    name: '负面弹幕',
                    type: 'bar',
                    yAxisIndex: 1,
                    data: d.negative_counts || [],
                    stack: 'sentiment',
                    itemStyle: { color: 'rgba(255,77,79,0.5)' },
                    barMaxWidth: 30
                }
            ]
        });
    } catch (e) {
        console.error('加载情感趋势失败:', e);
    }
}

async function loadSentimentSamples() {
    try {
        const res = await api.getSessionSentiment(currentSessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;
        const samples = d.samples || {};
        const container = document.getElementById('sentimentSamplesContent');

        const renderCol = (label, items, cls) => {
            if (!items || items.length === 0) return '';
            return `
                <div class="sentiment-sample-col ${cls}">
                    <h4>${label}（${items.length}条）</h4>
                    ${items.map(item => `
                        <div class="sentiment-sample-item">
                            <span style="color:#999;font-size:11px;">(${item.score?.toFixed(2)})</span>
                            ${escapeHtml(item.text || '')}
                        </div>
                    `).join('')}
                </div>
            `;
        };

        container.innerHTML = `
            <div class="sentiment-samples-grid">
                ${renderCol('😀 正面弹幕', samples.positive, 'positive')}
                ${renderCol('😐 中性弹幕', samples.neutral, 'neutral')}
                ${renderCol('😟 负面弹幕', samples.negative, 'negative')}
            </div>
        `;
    } catch (e) {
        console.error('加载情感样例失败:', e);
    }
}

// ─────────────── 多维评估雷达图 ───────────────

async function loadRadarChart() {
    try {
        const res = await api.getSessionRadar(currentSessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;
        const dims = d.dimensions || [];
        const raw = d.raw || {};

        const container = document.getElementById('radarChart');
        if (!container) return;
        if (radarChart) radarChart.dispose();
        radarChart = echarts.init(container);

        const axisData = dims.map(dim => dim.name);
        const values = dims.map(dim => dim.value);

        if (axisData.length === 0 || values.every(v => v === 0)) {
            radarChart.setOption({
                title: { text: '暂无足够数据进行多维评估', left: 'center', top: 'center', textStyle: { color: '#ccc', fontSize: 14 } },
                series: []
            });
            return;
        }

        const dimColors = ['#4facfe', '#43e97b', '#ffd700', '#f5576c', '#a855f7'];

        radarChart.setOption({
            tooltip: {
                trigger: 'item',
                confine: true,
                formatter(params) {
                    if (!params.data) return '';
                    const dim = dims[params.dataIndex];
                    if (!dim) return '';
                    return `<div style="font-size:13px;font-weight:600;margin-bottom:4px;">${dim.name}维度</div>
                        <div style="font-size:12px;color:#555;">${dim.detail}</div>
                        <div style="font-size:16px;font-weight:700;color:${dimColors[params.dataIndex % dimColors.length]};margin-top:4px;">
                            评分: ${dim.value} 分
                        </div>`;
                }
            },
            legend: {
                data: ['各维度评分'],
                bottom: 0,
                textStyle: { fontSize: 12 }
            },
            radar: {
                indicator: axisData.map((name, i) => ({
                    name,
                    max: 100,
                    axisName: {
                        color: dimColors[i % dimColors.length],
                        fontSize: 13,
                        fontWeight: 'bold',
                        formatter: text => text.length > 2 ? text.slice(0, 2) + '\n' + text.slice(2) : text
                    }
                })),
                center: ['50%', '48%'],
                radius: '62%',
                splitNumber: 4,
                axisLine: { lineStyle: { color: '#ddd' } },
                splitLine: { lineStyle: { color: '#eee' } },
                splitArea: {
                    areaStyle: {
                        color: ['#fff', '#fafafa', '#fff', '#fafafa'].map(c =>
                            new echarts.graphic.RadialGradient(0.5, 0.5, 1, [
                                { offset: 0, color: c },
                                { offset: 1, color: c }
                            ])
                        )
                    }
                },
                axisName: { show: true }
            },
            series: [{
                type: 'radar',
                data: [
                    {
                        name: '各维度评分',
                        value: values,
                        lineStyle: { width: 2, color: '#4facfe' },
                        areaStyle: {
                            color: new echarts.graphic.RadialGradient(0.5, 0.5, 1, [
                                { offset: 0, color: 'rgba(79,172,254,0.4)' },
                                { offset: 1, color: 'rgba(79,172,254,0.05)' }
                            ])
                        },
                        symbol: 'circle',
                        symbolSize: 6,
                        itemStyle: {
                            color: '#4facfe',
                            borderColor: '#fff',
                            borderWidth: 2,
                            shadowBlur: 8,
                            shadowColor: 'rgba(79,172,254,0.5)'
                        }
                    }
                ]
            }]
        });

        // 综合评分写入顶部 meta
        const overallScore = raw.overall_score || 0;
        const scoreEl = document.getElementById('metaOverallScore');
        if (scoreEl) scoreEl.textContent = overallScore;
    } catch (e) {
        console.error('加载雷达图失败:', e);
    }
}

// ─────────────── 用户画像分析 ───────────────

async function loadUserProfile() {
    try {
        const res = await api.getSessionUserProfile(currentSessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;

        // 基本统计数字
        document.getElementById('upTotalUsers').textContent = d.total_active_users || 0;
        document.getElementById('upLurkers').textContent = d.lurker_count || 0;
        document.getElementById('upCasual').textContent = d.casual_count || 0;
        document.getElementById('upActive').textContent = d.active_count || 0;
        document.getElementById('upHardcore').textContent = d.hardcore_count || 0;
        document.getElementById('upEngagementRate').textContent = (d.engagement_rate || 0) + '%';
        document.getElementById('upAvgLen').textContent = d.avg_danmu_length || '--';
        document.getElementById('upMaxLen').textContent = d.max_chars || d.user_danmu_distribution?.long || '--';
        document.getElementById('upGuardUsers').textContent = d.guard_users || 0;

        // 用户参与度饼图
        const ueContainer = document.getElementById('userEngagementChart');
        if (userEngagementChart) userEngagementChart.dispose();
        userEngagementChart = echarts.init(ueContainer);

        const lurkers = d.lurker_count || 0;
        const casual = d.casual_count || 0;
        const active = d.active_count || 0;
        const hardcore = d.hardcore_count || 0;

        if (lurkers + casual + active + hardcore === 0) {
            userEngagementChart.setOption({
                title: { text: '暂无用户数据', left: 'center', top: 'center', textStyle: { color: '#ccc', fontSize: 13 } },
                series: []
            });
        } else {
            userEngagementChart.setOption({
                tooltip: { trigger: 'item', formatter: '{b}: {c}人 ({d}%)' },
                legend: { orient: 'vertical', right: 5, top: 'center', textStyle: { fontSize: 11 } },
                series: [{
                    type: 'pie',
                    radius: ['30%', '60%'],
                    center: ['35%', '50%'],
                    data: [
                        { name: '潜水(1条)', value: lurkers, itemStyle: { color: '#999' } },
                        { name: '普通(2-5条)', value: casual, itemStyle: { color: '#4facfe' } },
                        { name: '活跃(6-20条)', value: active, itemStyle: { color: '#43e97b' } },
                        { name: '核心(20+条)', value: hardcore, itemStyle: { color: '#ffd700' } },
                    ],
                    label: { formatter: '{b}\n{d}%', fontSize: 10 }
                }]
            });
        }

        // 发言长度分布柱状图
        const lenContainer = document.getElementById('userLenChart');
        if (userLenChart) userLenChart.dispose();
        userLenChart = echarts.init(lenContainer);
        const dist = d.user_danmu_distribution || {};
        userLenChart.setOption({
            tooltip: { trigger: 'axis' },
            grid: { top: 5, right: 10, bottom: 25, left: 40 },
            xAxis: {
                type: 'category',
                data: ['短(<=5字)', '中(6-20字)', '长(>20字)'],
                axisLabel: { fontSize: 10 }
            },
            yAxis: { type: 'value', axisLabel: { fontSize: 10 } },
            series: [{
                type: 'bar',
                data: [
                    { value: dist.short || 0, itemStyle: { color: '#4facfe' } },
                    { value: dist.medium || 0, itemStyle: { color: '#43e97b' } },
                    { value: dist.long || 0, itemStyle: { color: '#f5576c' } },
                ],
                barMaxWidth: 40
            }]
        });

        // 时段分布图
        const hourlyContainer = document.getElementById('hourlyChart');
        if (hourlyChart) hourlyChart.dispose();
        hourlyChart = echarts.init(hourlyContainer);
        const hourly = d.hourly_distribution || [];
        if (hourly.length === 0) {
            hourlyChart.setOption({
                title: { text: '暂无时段数据', left: 'center', top: 'center', textStyle: { color: '#ccc', fontSize: 13 } },
                series: []
            });
        } else {
            hourlyChart.setOption({
                tooltip: { trigger: 'axis' },
                legend: { data: ['活跃用户数', '弹幕数'], bottom: 0 },
                grid: { top: 5, right: 40, bottom: 30, left: 40 },
                xAxis: {
                    type: 'category',
                    data: hourly.map(h => h.hour ? h.hour + '时' : '--'),
                    axisLabel: { fontSize: 10 }
                },
                yAxis: [
                    { type: 'value', name: '用户数', axisLabel: { fontSize: 10 } },
                    { type: 'value', name: '弹幕数', axisLabel: { fontSize: 10 } }
                ],
                series: [
                    {
                        name: '活跃用户数',
                        type: 'bar',
                        yAxisIndex: 0,
                        data: hourly.map(h => h.active_users || 0),
                        itemStyle: { color: '#4facfe' },
                        barMaxWidth: 30
                    },
                    {
                        name: '弹幕数',
                        type: 'line',
                        yAxisIndex: 1,
                        data: hourly.map(h => h.danmu_count || 0),
                        smooth: true,
                        lineStyle: { width: 2 },
                        itemStyle: { color: '#f5576c' }
                    }
                ]
            });
        }

        // 礼物用户排行榜
        const giftBody = document.getElementById('giftUserRankBody');
        const giftUsers = d.top_gift_users || [];
        if (giftUsers.length === 0) {
            giftBody.innerHTML = '<tr class="empty-row"><td colspan="4">暂无礼物数据</td></tr>';
        } else {
            giftBody.innerHTML = giftUsers.map((u, i) => `
                <tr>
                    <td><span class="rank-num">${i + 1}</span></td>
                    <td>${escapeHtml(u.user_name || '匿名')}</td>
                    <td class="num-cell">${u.gift_count || 0}</td>
                    <td class="num-cell">${u.total_value || 0}</td>
                </tr>
            `).join('');
        }

        // 弹幕活跃用户排行榜
        const danmuBody = document.getElementById('topDanmuUsersBody');
        const topUsers = d.top_danmu_users || [];
        if (topUsers.length === 0) {
            danmuBody.innerHTML = '<tr class="empty-row"><td colspan="4">暂无用户数据</td></tr>';
        } else {
            danmuBody.innerHTML = topUsers.map((u, i) => `
                <tr>
                    <td><span class="rank-num">${i + 1}</span></td>
                    <td>${escapeHtml(u.user_name || '匿名')}</td>
                    <td class="num-cell">${u.danmu_count || 0}</td>
                    <td class="num-cell">${u.avg_len ? Math.round(u.avg_len) : '--'}</td>
                </tr>
            `).join('');
        }
    } catch (e) {
        console.error('加载用户画像失败:', e);
    }
}

// ─────────────── 语音-弹幕话题对齐分析 ───────────────

let voiceAlignmentChart = null;
let voiceAlignmentData = [];

async function loadVoiceOverview(sessionId) {
    try {
        const res = await api.getVoiceOverview(sessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;

        document.getElementById('voTotalSegments').textContent = d.total_segments || 0;
        document.getElementById('voTotalDuration').textContent = d.total_duration_sec || 0;
        document.getElementById('voAvgWpm').textContent = d.avg_wpm || 0;
        document.getElementById('voTotalWords').textContent = d.total_words || 0;
    } catch (e) {
        console.error('加载语音概览失败:', e);
    }
}

async function loadVoiceAlignment(sessionId) {
    try {
        const res = await api.getVoiceAlignment(sessionId);
        if (res.code !== 200 || !res.data) return;
        const d = res.data;

        if (!d.windows || d.windows.length === 0) return;

        voiceAlignmentData = [...d.windows];

        renderAlignmentChart(d.windows);
        renderAlignmentTable(voiceAlignmentData);
        renderTopicBursts(d.topic_bursts || []);
    } catch (e) {
        console.error('加载话题对齐分析失败:', e);
    }
}

function renderAlignmentChart(windows) {
    const container = document.getElementById('voiceAlignmentChart');
    if (!container) return;

    if (voiceAlignmentChart) voiceAlignmentChart.dispose();
    voiceAlignmentChart = echarts.init(container);

    const labels = windows.map(w => w.time_range || '--');
    const overlapRates = windows.map(w => (w.overlap_rate || 0) * 100);
    const spreadRates = windows.map(w => (w.spread_rate || 0) * 100);
    const burstFlags = windows.map(w => w.is_burst ? 1 : 0);

    const markPoints = [];
    windows.forEach((w, i) => {
        if (w.is_burst) {
            markPoints.push({ coord: [i, overlapRates[i]], value: '爆', itemStyle: { color: '#ff4d4f' } });
        }
    });

    voiceAlignmentChart.setOption({
        tooltip: {
            trigger: 'axis',
            formatter(params) {
                const idx = params[0].dataIndex;
                const win = windows[idx];
                if (!win) return '';
                return `<div style="font-size:12px;">
                    <div style="font-weight:600;margin-bottom:4px;">${win.time_range}</div>
                    <div style="color:#4facfe;">重叠率: ${(win.overlap_rate || 0).toFixed(1)}%</div>
                    <div style="color:#43e97b;">扩散率: ${(win.spread_rate || 0).toFixed(1)}%</div>
                    <div style="color:#ffd700;">弹幕数: ${win.danmu_count || 0}</div>
                    <div>情感: ${win.sentiment_correlation || '--'}</div>
                    ${win.is_burst ? '<div style="color:#ff4d4f;font-weight:bold;">话题爆发!</div>' : ''}
                </div>`;
            }
        },
        legend: { data: ['话题重叠率', '话题扩散率'], bottom: 0 },
        grid: { top: 10, right: 40, bottom: 35, left: 50 },
        xAxis: {
            type: 'category',
            data: labels,
            axisLabel: { fontSize: 9, rotate: 30 }
        },
        yAxis: [
            {
                type: 'value',
                name: '比率(%)',
                min: 0,
                max: 100,
                axisLabel: { fontSize: 10, formatter: v => v + '%' }
            }
        ],
        dataZoom: [{ type: 'inside', start: 0, end: 100 }],
        series: [
            {
                name: '话题重叠率',
                type: 'bar',
                data: overlapRates,
                itemStyle: { color: '#4facfe' },
                barMaxWidth: 20,
                markPoint: markPoints.length > 0 ? {
                    data: markPoints,
                    tooltip: { formatter: p => `<div style="font-size:11px;">话题爆发</div>` }
                } : undefined,
            },
            {
                name: '话题扩散率',
                type: 'bar',
                data: spreadRates,
                itemStyle: { color: '#43e97b' },
                barMaxWidth: 20,
            }
        ]
    });
}

function renderAlignmentTable(windows) {
    const tbody = document.getElementById('voiceAlignmentTableBody');
    if (!tbody) return;

    if (!windows || windows.length === 0) {
        tbody.innerHTML = '<tr class="empty-row"><td colspan="8">暂无话题对齐数据</td></tr>';
        return;
    }

    tbody.innerHTML = windows.map(w => {
        const overlapPct = ((w.overlap_rate || 0) * 100).toFixed(1);
        const spreadPct = ((w.spread_rate || 0) * 100).toFixed(1);
        const corrClass = {
            '领先': 'sentiment-lead',
            '滞后': 'sentiment-lag',
            '一致': 'sentiment-consistent',
            '分化': 'sentiment-divided',
        }[w.sentiment_correlation] || '';

        return `<tr>
            <td><span class="time-range">${w.time_range || '--'}</span></td>
            <td><span class="topic-tags">${escapeHtml((w.overlap_keywords || []).slice(0, 5).join(' ')) || '--'}</span></td>
            <td><span class="topic-tags">${escapeHtml((w.danmu_only_keywords || []).slice(0, 5).join(' ')) || '--'}</span></td>
            <td><span class="topic-tags overlap">${escapeHtml((w.overlap_keywords || []).slice(0, 5).join(' ')) || '--'}</span></td>
            <td><span class="rate-cell overlap">${overlapPct}%</span></td>
            <td><span class="rate-cell spread">${spreadPct}%</span></td>
            <td><span class="sentiment-badge ${corrClass}">${w.sentiment_correlation || '--'}</span></td>
            <td>${w.is_burst ? '<span class="burst-badge">爆发</span>' : '<span style="color:#ccc;">--</span>'}</td>
        </tr>`;
    }).join('');
}

function renderTopicBursts(bursts) {
    const container = document.getElementById('topicBurstsContent');
    if (!container) return;

    if (!bursts || bursts.length === 0) {
        container.innerHTML = '<div class="empty-tip">暂无话题爆发数据</div>';
        return;
    }

    container.innerHTML = bursts.map(b => `
        <div class="burst-event-card">
            <div class="burst-time">${escapeHtml(b.timestamp || '--')}</div>
            <div class="burst-content">
                <div class="burst-chain">${escapeHtml(b.propagation_chain || '')}</div>
                <div class="burst-meta">
                    <span class="burst-stat">弹幕数: <strong>${b.danmu_count || 0}</strong></span>
                    <span class="burst-stat">扩散率: <strong>${((b.spread_rate || 0) * 100).toFixed(1)}%</strong></span>
                    <span class="burst-stat burst-score">爆发分数: <strong>${b.burst_score || 0}</strong></span>
                </div>
            </div>
        </div>
    `).join('');
}

function onAlignmentSortChange() {
    const sortBy = document.getElementById('alignmentSortSelect')?.value || 'time';
    let sorted = [...voiceAlignmentData];

    if (sortBy === 'overlap') {
        sorted.sort((a, b) => (b.overlap_rate || 0) - (a.overlap_rate || 0));
    } else if (sortBy === 'spread') {
        sorted.sort((a, b) => (b.spread_rate || 0) - (a.spread_rate || 0));
    }

    renderAlignmentTable(sorted);
}
