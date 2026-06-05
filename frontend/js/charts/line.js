/**
 * 热度变化折线图
 */
const lineChart = echarts.init(document.getElementById('lineChart'));

const lineChartModule = {
    chart: lineChart,
    option: null,

    getDefaultOption() {
        return {
            tooltip: {
                trigger: 'axis',
                confine: true,
                formatter(params) {
                    const p = params[0];
                    return `${p.name}<br/>${p.seriesName}: ${p.value.toLocaleString()}`;
                }
            },
            legend: {
                data: ['在线人数', '峰值在线'],
                top: 0
            },
            grid: {
                left: '3%',
                right: '4%',
                bottom: '3%',
                top: 40,
                containLabel: true
            },
            xAxis: {
                type: 'category',
                boundaryGap: false,
                data: [],
                axisLabel: { fontSize: 11 }
            },
            yAxis: {
                type: 'value',
                axisLabel: {
                    fontSize: 11,
                    formatter: v => v >= 10000 ? (v / 10000).toFixed(1) + 'w' : v.toLocaleString()
                }
            },
            series: [
                {
                    name: '在线人数',
                    type: 'line',
                    data: [],
                    smooth: true,
                    showSymbol: false,
                    lineStyle: { width: 3 },
                    areaStyle: {
                        color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                            { offset: 0, color: 'rgba(0,161,214,0.4)' },
                            { offset: 1, color: 'rgba(0,161,214,0.02)' }
                        ])
                    }
                },
                {
                    name: '峰值在线',
                    type: 'line',
                    data: [],
                    smooth: true,
                    showSymbol: false,
                    lineStyle: { width: 2, type: 'dashed' }
                }
            ]
        };
    },

    /** 初始提示：引导用户选择直播间 */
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
            series: [{ data: [] }, { data: [] }]
        }, false);
    },

    async loadTrendData() {
        const roomId = document.getElementById('roomSelect')?.value;
        if (!roomId) {
            this.showHint('请从上方下拉列表选择一个直播间');
            return;
        }

        try {
            const res = await api.getTrendData(roomId);
            if (res.code !== 200 || !res.data) return;
            const d = res.data;

            if (!d.times || d.times.length === 0) {
                this.showEmpty('该房间暂无趋势数据');
                return;
            }

            this.chart.setOption({
                tooltip: { trigger: 'axis', confine: true },
                legend: { data: ['在线人数', '峰值在线'], top: 0 },
                grid: { left: '3%', right: '4%', bottom: '3%', top: 40, containLabel: true },
                xAxis: {
                    type: 'category',
                    boundaryGap: false,
                    data: d.times,
                    axisLabel: { fontSize: 11 }
                },
                yAxis: {
                    type: 'value',
                    axisLabel: {
                        fontSize: 11,
                        formatter: v => v >= 10000 ? (v / 10000).toFixed(1) + 'w' : v.toLocaleString()
                    }
                },
                series: [
                    {
                        name: '在线人数',
                        type: 'line',
                        data: d.online_counts,
                        smooth: true,
                        showSymbol: false,
                        lineStyle: { width: 3 },
                        areaStyle: {
                            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                                { offset: 0, color: 'rgba(0,161,214,0.4)' },
                                { offset: 1, color: 'rgba(0,161,214,0.02)' }
                            ])
                        }
                    },
                    {
                        name: '峰值在线',
                        type: 'line',
                        data: d.max_onlines,
                        smooth: true,
                        showSymbol: false,
                        lineStyle: { width: 2, type: 'dashed' }
                    }
                ]
            });
        } catch (e) {
            this.showEmpty('数据加载失败');
            console.error(e);
        }
    },

    showEmpty(msg) {
        this.chart.setOption({
            title: { text: msg, left: 'center', top: 'center', textStyle: { color: '#999', fontSize: 14, fontWeight: 'normal' } },
            xAxis: { show: false },
            yAxis: { show: false },
            series: [{ data: [] }, { data: [] }]
        }, false);
    },

    refresh() {
        this.loadTrendData();
    },

    resize() {
        this.chart.resize();
    }
};

// 初始化时显示引导提示
lineChartModule.showHint('请从上方下拉列表选择一个直播间');

window.addEventListener('resize', () => lineChartModule.resize());
