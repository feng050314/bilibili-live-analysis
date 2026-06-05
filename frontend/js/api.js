/**
 * API 请求封装
 */
const API_BASE = '';  // 同源，后端在根路径

const api = {
    async get(endpoint, timeout = 15000) {
        const controller = new AbortController();
        const id = setTimeout(() => controller.abort(), timeout);
        try {
            const res = await fetch(API_BASE + endpoint, { signal: controller.signal });
            clearTimeout(id);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            return res.json();
        } catch (e) {
            clearTimeout(id);
            if (e.name === 'AbortError') throw new Error('请求超时');
            throw e;
        }
    },

    async post(endpoint, body, timeout = 15000) {
        const controller = new AbortController();
        const id = setTimeout(() => controller.abort(), timeout);
        try {
            const res = await fetch(API_BASE + endpoint, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
                signal: controller.signal
            });
            clearTimeout(id);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            return res.json();
        } catch (e) {
            clearTimeout(id);
            if (e.name === 'AbortError') throw new Error('请求超时');
            throw e;
        }
    },

    // 数据概览
    async getSummary() {
        return this.get('/api/stats/summary');
    },

    // 直播列表
    async getLives() {
        return this.get('/api/lives');
    },

    // 有热度数据的直播列表（用于下拉列表）
    async getLivesWithStats() {
        return this.get('/api/lives/with-stats');
    },

    // TOP 热门（按当前在线人数降序）
    async getTopRooms() {
        return this.get('/api/lives/top');
    },

    // 分类热度数据（柱状图）
    async getCategoryStats() {
        return this.get('/api/stats/category');
    },

    // 热度趋势数据（折线图）
    async getTrendData(roomId, points = 20) {
        return this.get(`/api/stats/trend/${roomId}?points=${points}`);
    },

    // 互动数据（饼图）
    async getInteractionStats(roomId = null) {
        const url = roomId
            ? `/api/stats/interaction?room_id=${roomId}`
            : '/api/stats/interaction';
        return this.get(url);
    },

    // 爬虫控制
    async getCrawlStatus() {
        return this.get('/api/crawl/status');
    },

    async triggerCrawl(roomIds = []) {
        return this.post('/api/crawl/trigger', { room_ids: roomIds });
    },

    async stopCrawl() {
        return this.post('/api/crawl/stop', {});
    },

    async startCrawlSession(data = {}) {
        return this.post('/api/crawl/startSession', data);
    },

    async getCrawlRooms() {
        return this.get('/api/crawl/rooms');
    },

    async addCrawlRoom(roomId) {
        return this.post('/api/crawl/rooms', { room_id: roomId });
    },

    async removeCrawlRoom(roomId) {
        return this.delete(`/api/crawl/rooms/${roomId}`);
    },

    async clearCrawlRooms() {
        return this.delete('/api/crawl/rooms');
    },

    async getRoomHistory(limit = 50) {
        return this.get(`/api/crawl/rooms/history?limit=${limit}`);
    },

    // 实时弹幕 SSE 流
    danmuStream() {
        return new EventSource(API_BASE + '/api/crawl/stream');
    },

    // ─────────────── 采集会话管理 ───────────────

    // 获取会话列表
    async getSessions(params = {}) {
        const query = new URLSearchParams(params).toString();
        return this.get('/api/sessions/' + (query ? '?' + query : ''));
    },

    // 创建会话
    async createSession(data = {}) {
        return this.post('/api/sessions/', data);
    },

    // 获取会话详情
    async getSession(sessionId) {
        return this.get(`/api/sessions/${sessionId}`);
    },

    // 结束会话
    async endSession(sessionId, status = 'completed') {
        return this.post(`/api/sessions/${sessionId}/end`, { status });
    },

    // 删除会话
    async deleteSession(sessionId) {
        return this.delete(`/api/sessions/${sessionId}`);
    },

    async delete(url, timeout = 15000) {
        const controller = new AbortController();
        const id = setTimeout(() => controller.abort(), timeout);
        try {
            const res = await fetch(API_BASE + url, { method: 'DELETE', signal: controller.signal });
            clearTimeout(id);
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            return res.json();
        } catch (e) {
            clearTimeout(id);
            if (e.name === 'AbortError') throw new Error('请求超时');
            throw e;
        }
    },

    // ─────────────── 会话分析 ───────────────

    // 获取完整分析报告
    async getFullAnalysis(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}`);
    },

    // 排行榜
    async getRankings(topN = 100) {
        return this.get(`/api/crawl/rankings?top_n=${topN}`);
    },

    async getFullRankings() {
        return this.get('/api/crawl/rankings/full');
    },

    // 获取会话概览
    async getSessionOverview(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/overview`);
    },

    // 获取热度趋势
    async getSessionTrend(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/trend`);
    },

    // 获取互动分析
    async getSessionInteraction(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/interaction`);
    },

    // 获取异常检测
    async getSessionAnomaly(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/anomaly`);
    },

    // 获取情感分析
    async getSessionSentiment(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/sentiment`);
    },

    // 获取情感趋势
    async getSessionSentimentTrend(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/sentiment/trend`);
    },

    // 获取用户画像
    async getSessionUserProfile(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/user-profile`);
    },

    // 获取多维评估雷达图
    async getSessionRadar(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/radar`);
    },

    // ─────────────── 语音采集控制 ───────────────

    // 启动语音采集
    async startVoiceCapture(sessionId, roomId) {
        return this.post('/api/crawl/voice/start', { session_id: sessionId, room_id: roomId });
    },

    // 停止语音采集
    async stopVoiceCapture(sessionId, roomId) {
        return this.post('/api/crawl/voice/stop', { session_id: sessionId, room_id: roomId });
    },

    // ─────────────── 语音-弹幕话题对齐分析 ───────────────

    // 语音采集状态
    async getVoiceStatus(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/voice/status`);
    },

    // 语音转写概览
    async getVoiceOverview(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/voice/overview`);
    },

    // 语音-弹幕话题对齐分析
    async getVoiceAlignment(sessionId) {
        return this.get(`/api/analysis/session/${sessionId}/voice/alignment`);
    },

    // 最近转写文本预览
    async getVoiceRecent(sessionId, limit = 10) {
        return this.get(`/api/analysis/session/${sessionId}/voice/recent?limit=${limit}`);
    }
};
