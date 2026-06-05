/**
 * 分类热度柱状图
 */
const barChartModule = {
    _chart: null,
    option: null,

    init() {
        const el = document.getElementById('barChart');
        if (!el) {
            console.error('[barChart] 找不到 #barChart 元素');
            return;
        }
        this._chart = echarts.init(el);
        this.showHint('暂无分类数据，请先启动采集');
        window.addEventListener('resize', () => this.resize());
    },

    get chart() { return this._chart; },

    getDefaultOption() {
        return {
            tooltip: {
                trigger: 'axis',
                axisPointer: { type: 'shadow' },
                confine: true
            },
            legend: {
                data: ['平均在线', '峰值在线', '房间数'],
                top: 0
            },
            grid: {
                left: '3%',
                right: '4%',
                bottom: '15%',
                top: 40,
                containLabel: true
            },
            xAxis: {
                type: 'category',
                data: [],
                axisLabel: {
                    interval: 0,
                    rotate: 45,
                    fontSize: 11,
                    overflow: 'truncate',
                    width: 80,
                    ellipsis: '...'
                },
                axisTick: { alignWithLabel: true }
            },
            yAxis: [
                {
                    type: 'value',
                    name: '在线人数',
                    axisLabel: { formatter: v => v >= 10000 ? (v / 10000).toFixed(1) + 'w' : v }
                },
                {
                    type: 'value',
                    name: '房间数',
                    axisLabel: { formatter: v => v + '间' }
                }
            ],
            series: [
                {
                    name: '平均在线',
                    type: 'bar',
                    data: [],
                    itemStyle: {
                        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                            { offset: 0, color: '#667eea' },
                            { offset: 1, color: '#764ba2' }
                        ])
                    },
                    barMaxWidth: 40
                },
                {
                    name: '峰值在线',
                    type: 'bar',
                    data: [],
                    itemStyle: {
                        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                            { offset: 0, color: '#f093fb' },
                            { offset: 1, color: '#f5576c' }
                        ])
                    },
                    barMaxWidth: 40
                },
                {
                    name: '房间数',
                    type: 'bar',
                    yAxisIndex: 1,
                    data: [],
                    itemStyle: { color: '#4facfe' },
                    barMaxWidth: 30
                }
            ]
        };
    },

    async loadData() {
        try {
            const res = await api.getCategoryStats();
            if (res.code !== 200 || !res.data) {
                this.showEmpty('数据异常，请检查后端');
                return;
            }
            const d = res.data;

            if (!d.categories || d.categories.length === 0) {
                this.showEmpty('暂无分类数据，请先启动采集');
                return;
            }

            this.option = this.getDefaultOption();
            this.option.xAxis.data = d.categories;
            this.option.series[0].data = d.series.avg_online;
            this.option.series[1].data = d.series.max_online;
            this.option.series[2].data = d.series.room_count;
            this.chart.setOption(this.option, true);
        } catch (e) {
            this.showEmpty('数据加载失败，请检查后端服务');
            console.error('bar loadData error:', e);
        }
    },

    showHint(msg) {
        this.chart.setOption({
            title: {
                text: msg,
                left: 'center',
                top: 'center',
                textStyle: { color: '#999', fontSize: 14, fontWeight: 'normal' }
            },
            legend: { show: false },
            xAxis: { show: false },
            yAxis: { show: false },
            series: [{ data: [] }, { data: [] }, { data: [] }]
        }, false);
    },

    showEmpty(msg) {
        this.chart.setOption({
            title: { text: msg, left: 'center', top: 'center', textStyle: { color: '#999', fontSize: 14, fontWeight: 'normal' } },
            legend: { show: false },
            xAxis: { show: false },
            yAxis: { show: false },
            series: [{ data: [] }, { data: [] }, { data: [] }]
        }, false);
    },

    refresh() {
        this.loadData();
    },

    resize() {
        this.chart.resize();
    }
};

// 由 app.js 统一在 DOMContentLoaded 中调用 init() 和 loadData()
