/**
 * 监控采集页面逻辑
 * - 监控房间管理
 * - 爬虫启停 + 语音采集自动联动
 * - 实时弹幕墙
 * - 全站采集
 */

let danmuEventSource = null;
const MAX_DANMU_VISIBLE = 30;
let voicePollTimer = null;
let currentVoiceSessionId = null;
let currentVoiceRoomId = null;
let currentCrawlMode = null; // 'monitor' | 'ranking'

// ─────────────── 实时弹幕墙 ───────────────

function startDanmuStream() {
    if (danmuEventSource) {
        danmuEventSource.close();
    }
    try {
        danmuEventSource = api.danmuStream();
        danmuEventSource.onmessage = (event) => {
            try {
                const msg = JSON.parse(event.data);
                if (msg && msg.content) {
                    renderDanmu(msg);
                }
            } catch (_) {}
        };
        danmuEventSource.onerror = () => {
            danmuEventSource?.close();
            setTimeout(startDanmuStream, 5000);
        };
    } catch (_) {
        setTimeout(startDanmuStream, 5000);
    }
}

function renderDanmu(msg) {
    const container = document.getElementById('danmuWall');
    if (!container) return;

    const typeColors = {
        danmu: '#00a1d6',
        gift: '#ff6b6b',
        guard: '#ffd700',
        superchat: '#ff4757',
        enter: '#1e90ff'
    };
    const typeLabels = {
        danmu: '弹幕',
        gift: '礼物',
        guard: '舰长',
        superchat: '醒目留言',
        enter: '入场'
    };

    const type = msg.type || 'danmu';
    const color = typeColors[type] || '#00a1d6';
    const label = typeLabels[type] || '';
    const name = escapeHtml(msg.user_name || '游客');
    const content = escapeHtml(msg.content || '');

    const item = document.createElement('div');
    item.className = 'danmu-item';
    item.style.color = color;
    item.innerHTML = `<span class="danmu-label">${label}</span><b>${name}</b>${type === 'danmu' || type === 'enter' ? ':' : ''} ${content}`;

    container.appendChild(item);

    while (container.children.length > MAX_DANMU_VISIBLE) {
        container.removeChild(container.firstChild);
    }

    setTimeout(() => {
        if (item.parentNode) {
            item.style.opacity = '0';
            item.style.transform = 'translateY(-10px)';
            setTimeout(() => item.remove(), 300);
        }
    }, 5000);
}

// ─────────────── 语音采集轮询 ───────────────

async function pollVoiceStatus(sessionId, roomId) {
    if (!sessionId) return;
    try {
        const res = await api.getVoiceStatus(sessionId);
        if (res.code !== 200) return;
        const data = res.data || {};

        const section = document.getElementById('voiceStatusSection');
        const badge = document.getElementById('voiceBadge');
        if (!section) return;

        if (data.is_capturing) {
            section.style.display = 'block';
            badge.innerHTML = '<i class="fas fa-circle"></i> 采集中';
            badge.className = 'live-badge voice-badge';

            // 轮询语音统计数据
            const ov = await api.getVoiceOverview(sessionId);
            if (ov.code === 200 && ov.data) {
                const d = ov.data;
                document.getElementById('voiceTotalSegments').textContent = d.total_segments ?? 0;
                const dur = d.total_duration_sec ?? 0;
                document.getElementById('voiceTotalDuration').textContent = dur > 0 ? `${Math.round(dur)}秒` : '0秒';
                document.getElementById('voiceAvgWpm').textContent = `${Math.round(d.avg_wpm ?? 0)}字/分`;
                document.getElementById('voiceTotalWords').textContent = d.total_words ?? 0;
            }
        } else {
            section.style.display = 'none';
            stopVoicePoll();
        }
    } catch (_) {}
}

function startVoicePoll(sessionId, roomId) {
    currentVoiceSessionId = sessionId;
    currentVoiceRoomId = roomId;
    stopVoicePoll();
    pollVoiceStatus(sessionId, roomId);
    voicePollTimer = setInterval(() => pollVoiceStatus(sessionId, roomId), 5000);
}

function stopVoicePoll() {
    currentVoiceSessionId = null;
    currentVoiceRoomId = null;
    if (voicePollTimer) {
        clearInterval(voicePollTimer);
        voicePollTimer = null;
    }
    const section = document.getElementById('voiceStatusSection');
    if (section) section.style.display = 'none';
}

// ─────────────── 爬虫状态 ───────────────

async function updateCrawlStatus() {
    try {
        const res = await api.getCrawlStatus();
        if (res.code !== 200 || !res.data) return;
        const status = res.data;

        const indicator = document.getElementById('crawlStatus');
        const btn = document.getElementById('toggleCrawl');

        if (status.running) {
            indicator.className = 'status-indicator running';
            indicator.querySelector('span').textContent = `爬虫状态：采集中 ${status.room_count ? status.room_count + '房间' : ''}`;
            btn.innerHTML = '<i class="fas fa-stop"></i> 停止采集';
            btn.onclick = stopCrawl;

            // 记录采集模式，ranking 模式不显示弹幕墙
            currentCrawlMode = status.mode || 'monitor';
            if (currentCrawlMode === 'monitor') {
                document.getElementById('danmuSection').style.display = 'block';
                startDanmuStream();
            } else {
                document.getElementById('danmuSection').style.display = 'none';
                if (danmuEventSource) {
                    danmuEventSource.close();
                    danmuEventSource = null;
                }
            }

            // 自动启动语音采集轮询
            if (status.session_id && status.voice_room_id) {
                startVoicePoll(status.session_id, status.voice_room_id);
            }
        } else {
            indicator.className = 'status-indicator stopped';
            indicator.querySelector('span').textContent = '爬虫状态：未启动';
            btn.innerHTML = '<i class="fas fa-play"></i> 启动采集';
            btn.onclick = triggerCrawl;
            currentCrawlMode = null;
            document.getElementById('danmuSection').style.display = 'none';
            stopVoicePoll();
            if (danmuEventSource) {
                danmuEventSource.close();
                danmuEventSource = null;
            }
        }
    } catch (e) {
        console.error('Crawl status update error:', e);
    }
}

async function triggerCrawl() {
    try {
        const btn = document.getElementById('toggleCrawl');
        btn.disabled = true;
        btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> 启动中...';

        const roomTags = document.querySelectorAll('[data-room-id]');
        const roomIds = Array.from(roomTags).map(tag => parseInt(tag.dataset.roomId)).filter(id => id > 0);

        const defaultRooms = await api.getCrawlRooms();
        const defaultIds = (defaultRooms?.data?.rooms || []);
        const targetIds = roomIds.length > 0 ? roomIds : defaultIds;
        if (targetIds.length === 0) {
            alert('请先添加要监控的直播间');
            btn.disabled = false;
            btn.innerHTML = '<i class="fas fa-play"></i> 启动采集';
            btn.onclick = triggerCrawl;
            return;
        }
        await api.triggerCrawl(targetIds);
        await updateCrawlStatus();
        await loadMonitorRooms();
    } catch (e) {
        alert('启动采集失败: ' + e.message);
        const btn = document.getElementById('toggleCrawl');
        btn.disabled = false;
        btn.innerHTML = '<i class="fas fa-play"></i> 启动采集';
        btn.onclick = triggerCrawl;
    }
}

async function stopCrawl() {
    try {
        const btn = document.getElementById('toggleCrawl');
        btn.disabled = true;
        btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> 停止中...';
        await api.stopCrawl();
        await updateCrawlStatus();
    } catch (e) {
        alert('停止采集失败: ' + e.message);
        const btn = document.getElementById('toggleCrawl');
        btn.disabled = false;
        btn.innerHTML = '<i class="fas fa-stop"></i> 停止采集';
        btn.onclick = stopCrawl;
    }
}

// ─────────────── 监控房间管理 ───────────────

async function loadMonitorRooms() {
    try {
        const res = await api.getCrawlRooms();
        if (res.code !== 200 || !res.data) return;
        const rooms = res.data.rooms || [];
        const container = document.getElementById('monitorRoomsList');

        if (rooms.length === 0) {
            container.innerHTML = '<span class="empty-tip">暂无监控房间</span>';
            return;
        }

        container.innerHTML = rooms.map(r => {
            const liveClass = r.live_status === 1 ? 'live' : (r.live_status === 2 ? 'playlist' : 'offline');
            const liveIcon = r.live_status === 1 ? '●' : (r.live_status === 2 ? '◐' : '○');
            const onlineText = r.online_count > 0 ? ` <span class="online-count">${r.online_count >= 10000 ? (r.online_count/10000).toFixed(1)+'w' : r.online_count}</span>` : '';
            const title = r.title || `房间 ${r.room_id}`;
            const anchor = r.anchor_name ? `<span class="anchor-name">${r.anchor_name}</span>` : '';
            return `<span class="room-tag" data-room-id="${r.room_id}">
                <span class="live-badge ${liveClass}">${liveIcon}</span>
                <span class="room-info">
                    <span class="room-title" title="${title}">${title.length > 12 ? title.substring(0,12) + '…' : title}</span>
                    ${anchor}
                </span>${onlineText}
                <button class="remove-btn" onclick="removeMonitorRoom(this)" title="移除">×</button>
            </span>`;
        }).join('');

        const footer = document.getElementById('monitorRoomsFooter');
        if (footer) {
            footer.style.display = rooms.length > 0 ? 'flex' : 'none';
        }

        const historyBody = document.getElementById('roomHistoryBody');
        if (historyBody && historyBody.style.display !== 'none') {
            loadRoomHistory();
        }
    } catch (e) {
        console.error('Monitor rooms load error:', e);
    }
}

window.addMonitorRoom = async function() {
    const input = document.getElementById('newRoomInput');
    const val = input?.value?.trim();
    if (!val) return;
    const roomId = parseInt(val);
    if (isNaN(roomId) || roomId <= 0) {
        alert('请输入有效的直播间号');
        return;
    }
    try {
        await api.addCrawlRoom(roomId);
        input.value = '';
        await loadMonitorRooms();
        await updateCrawlStatus();
    } catch (e) {
        alert('添加房间失败: ' + e.message);
    }
};

window.removeMonitorRoom = async function(btn) {
    const roomId = parseInt(btn.closest('[data-room-id]')?.dataset.roomId);
    if (!roomId) return;
    try {
        await api.removeCrawlRoom(roomId);
        await loadMonitorRooms();
    } catch (e) {
        alert('移除房间失败: ' + e.message);
    }
};

window.clearAllMonitorRooms = async function() {
    if (!confirm('确定要清空所有监控房间吗？')) return;
    try {
        await api.clearCrawlRooms();
        await loadMonitorRooms();
    } catch (e) {
        alert('清空失败: ' + e.message);
    }
};

// ─────────────── 历史房间 ───────────────

window.toggleRoomHistory = function() {
    const body = document.getElementById('roomHistoryBody');
    const toggle = document.getElementById('roomHistoryToggle');
    if (body.style.display === 'none') {
        body.style.display = 'block';
        toggle.innerHTML = '<i class="fas fa-chevron-up"></i>';
        loadRoomHistory();
    } else {
        body.style.display = 'none';
        toggle.innerHTML = '<i class="fas fa-chevron-down"></i>';
    }
};

async function loadRoomHistory() {
    try {
        const res = await api.getRoomHistory();
        if (res.code !== 200 || !res.data) return;
        const rooms = res.data.rooms || [];
        const container = document.getElementById('roomHistoryList');
        const actions = document.getElementById('roomHistoryActions');

        if (rooms.length === 0) {
            container.innerHTML = '<span class="empty-tip">暂无历史记录</span>';
            if (actions) actions.style.display = 'none';
            return;
        }

        container.innerHTML = rooms.map(r => {
            const liveClass = r.live_status === 1 ? 'live' : (r.live_status === 2 ? 'playlist' : 'offline');
            const liveIcon = r.live_status === 1 ? '●' : (r.live_status === 2 ? '◐' : '○');
            const onlineText = r.online_count > 0 ? ` <span class="online-count">${r.online_count >= 10000 ? (r.online_count/10000).toFixed(1)+'w' : r.online_count}</span>` : '';
            const title = r.title || `房间 ${r.room_id}`;
            const anchor = r.anchor_name ? `<span class="anchor-name">${r.anchor_name}</span>` : '';
            const useCount = r.use_count > 1 ? ` <span class="use-count-badge">×${r.use_count}</span>` : '';
            return `<span class="room-tag room-tag-history" data-room-id="${r.room_id}">
                <span class="live-badge ${liveClass}">${liveIcon}</span>
                <span class="room-info">
                    <span class="room-title" title="${title}">${title.length > 12 ? title.substring(0,12) + '…' : title}</span>
                    ${anchor}
                </span>${onlineText}${useCount}
                <button class="add-history-btn" onclick="addRoomFromHistory(${r.room_id})" title="添加">
                    <i class="fas fa-plus"></i>
                </button>
            </span>`;
        }).join('');

        if (actions) {
            actions.style.display = rooms.length > 0 ? 'flex' : 'none';
        }
    } catch (e) {
        console.error('Room history load error:', e);
    }
}

window.addRoomFromHistory = async function(roomId) {
    try {
        await api.addCrawlRoom(roomId);
        await loadMonitorRooms();
        await loadRoomHistory();
    } catch (e) {
        alert('添加房间失败: ' + e.message);
    }
};

window.addAllHistoryRooms = async function() {
    const tags = document.querySelectorAll('.room-tag-history[data-room-id]');
    const roomIds = Array.from(tags).map(tag => parseInt(tag.dataset.roomId));
    if (roomIds.length === 0) return;
    try {
        for (const rid of roomIds) {
            await api.addCrawlRoom(rid);
        }
        await loadMonitorRooms();
        await loadRoomHistory();
    } catch (e) {
        alert('批量添加失败: ' + e.message);
    }
};

// ─────────────── 全站采集 ───────────────

let cachedRankingRooms = [];

async function startRankingSession() {
    const btn = document.getElementById('quickStartBtn');
    const topN = parseInt(document.getElementById('quickTopN').value);
    const sessionName = document.getElementById('quickSessionName')?.value?.trim() || '';

    btn.disabled = true;
    btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> 正在拉取排行榜...';

    try {
        const res = await api.getRankings(topN);
        if (res.code !== 200 || !res.data) {
            throw new Error(res.message || '拉取排行榜失败');
        }

        cachedRankingRooms = res.data.rooms || [];
        if (cachedRankingRooms.length === 0) {
            throw new Error('排行榜数据为空，可能触发了B站限流');
        }

        renderRankingPreview(cachedRankingRooms);

        btn.innerHTML = '<i class="fas fa-rocket"></i> 正在启动采集...';

        const startRes = await api.startCrawlSession({
            mode: 'ranking',
            name: sessionName,
            top_n: topN
        });

        if (startRes.code !== 200) {
            throw new Error(startRes.message || '启动采集会话失败');
        }

        const roomCount = startRes.data?.room_count || cachedRankingRooms.length;
        const titleEl = document.getElementById('rankingPreview')?.querySelector('.preview-title');
        if (titleEl) {
            titleEl.innerHTML = `<i class="fas fa-check-circle" style="color:#52c41a;"></i> 采集已启动！本次采集 ${roomCount} 个房间`;
        }

        btn.innerHTML = '<i class="fas fa-check"></i> 采集已启动！';
        btn.className = 'btn btn-sm';
        setTimeout(() => {
            btn.disabled = false;
            btn.innerHTML = '<i class="fas fa-rocket"></i> 开始全站采集';
            btn.className = 'btn btn-primary btn-lg';
        }, 3000);

        await updateCrawlStatus();

    } catch (e) {
        alert('启动全站采集失败: ' + e.message);
        btn.disabled = false;
        btn.innerHTML = '<i class="fas fa-rocket"></i> 开始全站采集';
    }
}

function renderRankingPreview(rooms) {
    const container = document.getElementById('rankingPreview');
    const tbody = document.getElementById('rankingPreviewBody');
    if (!container || !tbody) return;

    rankingPreviewExpanded = false;
    container.style.display = 'block';

    const PREVIEW_LIMIT = 10;
    const visibleRooms = rooms.slice(0, PREVIEW_LIMIT);
    const hasMore = rooms.length > PREVIEW_LIMIT;

    container.querySelector('.preview-title').innerHTML =
        `<i class="fas fa-list-ol"></i> 排行预览（共 ${rooms.length} 个房间）`;

    tbody.innerHTML = visibleRooms.map((r, i) => `
        <tr>
            <td><span class="rank-num">${r.rank || (i + 1)}</span></td>
            <td>${escapeHtml(r.anchor_name || '未知')}</td>
            <td class="session-name-cell">${escapeHtml(r.title || '')}</td>
            <td>${escapeHtml(r.category || '')}</td>
            <td class="num-cell peak-cell">${formatNumber(r.online || 0)}</td>
        </tr>
    `).join('') + (hasMore ? `
        <tr class="expand-toggle-row" onclick="toggleRankingPreview()">
            <td colspan="5">
                <span class="expand-hint">
                    <i class="fas fa-chevron-down"></i>
                    还有 ${rooms.length - PREVIEW_LIMIT} 个房间，点击展开全部
                </span>
            </td>
        </tr>
    ` : '');
}

let rankingPreviewExpanded = false;

function toggleRankingPreview() {
    const tbody = document.getElementById('rankingPreviewBody');
    if (!tbody || cachedRankingRooms.length === 0) return;

    const PREVIEW_LIMIT = 10;
    rankingPreviewExpanded = !rankingPreviewExpanded;

    if (rankingPreviewExpanded) {
        tbody.innerHTML = cachedRankingRooms.map((r, i) => `
            <tr>
                <td><span class="rank-num">${r.rank || (i + 1)}</span></td>
                <td>${escapeHtml(r.anchor_name || '未知')}</td>
                <td class="session-name-cell">${escapeHtml(r.title || '')}</td>
                <td>${escapeHtml(r.category || '')}</td>
                <td class="num-cell peak-cell">${formatNumber(r.online || 0)}</td>
            </tr>
        `).join('') + `
            <tr class="expand-toggle-row" onclick="toggleRankingPreview()">
                <td colspan="5">
                    <span class="expand-hint">
                        <i class="fas fa-chevron-up"></i>
                        点击收起
                    </span>
                </td>
            </tr>
        `;
    } else {
        renderRankingPreview(cachedRankingRooms);
    }
}

// ─────────────── 工具函数 ───────────────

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

// ─────────────── 初始化 ───────────────

document.addEventListener('DOMContentLoaded', async () => {
    await Promise.allSettled([
        loadMonitorRooms(),
        updateCrawlStatus()
    ]);

    // 如果正在采集，自动启动弹幕流（仅 monitor 模式）和语音轮询
    const status = await api.getCrawlStatus();
    if (status.code === 200 && status.data?.running) {
        currentCrawlMode = status.data.mode || 'monitor';
        if (currentCrawlMode === 'monitor') {
            startDanmuStream();
        }
        if (status.data.session_id && status.data.voice_room_id) {
            startVoicePoll(status.data.session_id, status.data.voice_room_id);
        }
    }
});
