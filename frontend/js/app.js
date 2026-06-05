/**
 * 仪表盘主逻辑
 * - 数据概览卡片
 * - 分类热度柱状图
 * - TOP10 热门直播间
 */
const charts = {
    bar: barChartModule
};

function escapeHtml(str) {
    if (str == null) return '';
    const div = document.createElement('div');
    div.textContent = String(str);
    return div.innerHTML;
}

function formatNumber(num) {
    if (num == null) return '0';
    num = Number(num);
    if (num >= 100000000) return (num / 100000000).toFixed(1) + '亿';
    if (num >= 10000) return (num / 10000).toFixed(1) + '万';
    return num.toLocaleString();
}

let refreshInterval = null;
const REFRESH_INTERVAL_MS = 30000;

// ─────────────── 数据加载 ───────────────

async function loadOverview() {
    try {
        const res = await api.getSummary();
        if (res.code !== 200 || !res.data) return;
        const d = res.data;

        document.getElementById('liveRoomsCount').textContent = d.live_rooms_count ?? 0;
        document.getElementById('totalWatchers').textContent = formatNumber(d.total_watchers ?? 0);
        document.getElementById('totalInteractions').textContent = formatNumber(d.total_interactions ?? 0);
        document.getElementById('lastUpdate').textContent = new Date().toLocaleTimeString();
    } catch (e) {
        console.error('Overview load error:', e);
    }
}

async function loadTopRooms() {
    try {
        const res = await api.getTopRooms();
        if (res.code !== 200 || !res.data) return;
        const rooms = res.data.rooms || [];
        const tbody = document.getElementById('topRoomsBody');

        const metaEl = document.getElementById('rankMeta');
        const refreshEl = document.getElementById('rankRefresh');
        const timeEl = document.getElementById('rankTime');
        const ttlEl = document.getElementById('rankTtl');

        if (metaEl) metaEl.style.display = 'flex';

        if (res.data.just_fetched) {
            refreshEl.innerHTML = '<i class="fas fa-check-circle" style="color:#43e97b"></i> 排名已更新';
            setTimeout(() => {
                refreshEl.innerHTML = '<i class="fas fa-sync-alt"></i> 实时排名';
            }, 3000);
        } else {
            refreshEl.innerHTML = '<i class="fas fa-sync-alt"></i> 实时排名';
        }

        if (timeEl) {
            timeEl.textContent = '更新时间：' + (res.data.fetch_time || '--');
        }

        if (ttlEl) {
            const ttl = res.data.cache_ttl;
            if (ttl > 0) {
                ttlEl.textContent = `${Math.floor(ttl / 60)}分${ttl % 60}秒后自动刷新`;
            } else {
                ttlEl.textContent = '即将刷新...';
            }
        }

        if (rooms.length === 0) {
            tbody.innerHTML = `<tr class="empty-row"><td colspan="6"><i class="fas fa-inbox"></i> 暂无数据</td></tr>`;
            return;
        }

        tbody.innerHTML = rooms.map((room, i) => `
            <tr>
                <td>${i + 1}</td>
                <td>${escapeHtml(room.title || '未知标题')}</td>
                <td>${escapeHtml(room.anchor_name || '未知主播')}</td>
                <td>${escapeHtml(room.category || '未分类')}</td>
                <td class="online-count">${formatNumber(room.online || room.online_count || 0)}</td>
            </tr>
        `).join('');
    } catch (e) {
        console.error('Top rooms load error:', e);
    }
}

// ─────────────── 自动刷新 ───────────────

function startAutoRefresh() {
    if (refreshInterval) clearInterval(refreshInterval);
    refreshInterval = setInterval(async () => {
        await Promise.allSettled([
            loadOverview(),
            loadTopRooms(),
        ]);
    }, REFRESH_INTERVAL_MS);
}

document.addEventListener('DOMContentLoaded', async () => {
    const results = await Promise.allSettled([
        loadOverview(),
        loadTopRooms(),
    ]);
    results.forEach((r, i) => {
        if (r.status === 'rejected') {
            console.warn(`初始化任务 ${i} 失败:`, r.reason);
        }
    });

    charts.bar.init();
    charts.bar.loadData();

    startAutoRefresh();
});
