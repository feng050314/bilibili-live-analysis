/**
 * 采集记录页面逻辑
 */

let currentSessions = [];

async function refreshSessions() {
    try {
        const nameFilter = document.getElementById('sessionNameFilter')?.value || '';
        const statusFilter = document.getElementById('statusFilter')?.value || '';
        const res = await api.getSessions({ limit: 200 });
        if (res.code !== 200 || !res.data) return;

        let sessions = res.data.sessions || [];

        if (nameFilter) {
            sessions = sessions.filter(s =>
                (s.session_name || '').includes(nameFilter)
            );
        }
        if (statusFilter) {
            sessions = sessions.filter(s => s.status === statusFilter);
        }

        currentSessions = sessions;
        renderSessions(sessions);
    } catch (e) {
        console.error('刷新会话失败:', e);
    }
}

function renderSessions(sessions) {
    const tbody = document.getElementById('sessionsBody');
    if (!tbody) return;

    if (sessions.length === 0) {
        tbody.innerHTML = `<tr class="empty-row"><td colspan="11"><i class="fas fa-inbox"></i> 暂无采集记录</td></tr>`;
        return;
    }

    tbody.innerHTML = sessions.map(s => {
        const statusClass = s.status === 'running' ? 'status-running' : 'status-stopped';
        const statusText = { running: '采集中', completed: '已完成', stopped: '已停止' }[s.status] || s.status;
        const durationText = s.duration_seconds > 0 ? formatDuration(s.duration_seconds) : '--';
        const startTime = s.started_at ? formatDateTime(s.started_at) : '--';

        const actionBtns = s.status === 'running'
            ? `<button class="btn btn-sm btn-danger" onclick="endSessionById(${s.id})">结束</button>`
            : `<button class="btn btn-sm btn-primary" onclick="openAnalysis(${s.id})">分析</button>
               <button class="btn btn-sm btn-danger-outline" onclick="deleteSessionById(${s.id})">删除</button>`;

        let voiceCell = '--';
        if (s.total_danmu > 0) {
            voiceCell = `<span style="color: #52c41a; font-size: 12px;"><i class="fas fa-check-circle"></i> 已采集</span>`;
        }

        return `<tr>
            <td>${s.id}</td>
            <td class="session-name-cell">${escapeHtml(s.session_name || '未命名')}</td>
            <td><span class="platform-badge">${escapeHtml(s.platform || 'bilibili')}</span></td>
            <td><span class="status-badge ${statusClass}">${statusText}</span></td>
            <td class="time-cell">${startTime}</td>
            <td>${durationText}</td>
            <td class="num-cell">${formatNumber(s.total_danmu || 0)}</td>
            <td class="num-cell">${formatNumber(s.total_gifts || 0)}</td>
            <td class="num-cell peak-cell">${formatNumber(s.peak_online || 0)}</td>
            <td class="action-cell">${voiceCell}</td>
            <td class="action-cell">${actionBtns}</td>
        </tr>`;
    }).join('');
}

// ─────────────── 会话操作 ───────────────

async function endSessionById(sessionId) {
    try {
        await api.endSession(sessionId, 'completed');
        await refreshSessions();
    } catch (e) {
        alert('结束会话失败: ' + e.message);
    }
}

async function deleteSessionById(sessionId) {
    if (!confirm('确定要删除该采集会话吗？所有相关数据将被清除。')) return;
    try {
        await api.deleteSession(sessionId);
        await refreshSessions();
    } catch (e) {
        alert('删除会话失败: ' + e.message);
    }
}

function openAnalysis(sessionId) {
    window.location.href = `analysis.html?session=${sessionId}`;
}

// ─────────────── 工具函数 ───────────────

function formatDuration(seconds) {
    if (!seconds || seconds <= 0) return '--';
    if (seconds < 60) return `${seconds}秒`;
    if (seconds < 3600) {
        const m = Math.floor(seconds / 60);
        const s = seconds % 60;
        return `${m}分${s}秒`;
    }
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = seconds % 60;
    return `${h}时${m}分${s}秒`;
}

function formatDateTime(ts) {
    if (!ts) return '--';
    if (typeof ts === 'string' && ts.indexOf('T') !== -1) {
        const d = new Date(ts);
        return d.toLocaleString('zh-CN', {
            year: 'numeric', month: '2-digit', day: '2-digit',
            hour: '2-digit', minute: '2-digit'
        });
    }
    return ts;
}

function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

function formatNumber(num) {
    if (num >= 100000000) return (num / 100000000).toFixed(1) + '亿';
    if (num >= 10000) return (num / 10000).toFixed(1) + 'w';
    return num.toLocaleString();
}

document.addEventListener('DOMContentLoaded', () => {
    refreshSessions();

    const nameInput = document.getElementById('sessionNameFilter');
    let searchTimer = null;
    nameInput?.addEventListener('input', () => {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(refreshSessions, 400);
    });
});
