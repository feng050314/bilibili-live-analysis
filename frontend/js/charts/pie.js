/**
 * 互动数据饼状图
 */
const pieChart = echarts.init(document.getElementById('pieChart'));

const pieChartModule = {
    chart: pieChart,
    option: null,

    getDefaultOption() {
        return {
            tooltip: {
                trigger: 'item',
                confine: true,
                formatter: '{b}: {c} ({d}%)'
            },
            legend: {
                orient: 'vertical',
                right: '5%',
                top: 'center',
                itemWidth: 14,
                itemHeight: 10
            },
            series: [
                {
                    name: '互动方式',
                    type: 'pie',
                    radius: ['40%', '70%'],
                    center: ['40%', '50%'],
                    avoidLabelOverlap: false,
                    label: { show: false },
                    emphasis: {
                        label: { show: true, fontSize: 14, fontWeight: 'bold' }
                    },
                    labelLine: { show: false },
                    data: []
                }
            ]
        };
    },

    colorMap: {
        danmu: '#00a1d6',
        gift: '#ff6b6b',
        like: '#ffd32a',
        enter: '#1e90ff'
    },

    async loadData() {
        const roomId = document.getElementById('interactionRoomSelect')?.value || null;

        try {
            const res = await api.getInteractionStats(roomId);
            if (res.code !== 200 || !res.data) return;
            const d = res.data;

            if (!d.interactions || d.interactions.length === 0) {
                this.showEmpty('暂无互动数据');
                return;
            }

            const pieData = d.interactions.map(item => ({
                name: item.name || item.type,
                value: item.value,
                itemStyle: { color: this.colorMap[item.type] || '#999' }
            }));

            this.option = this.getDefaultOption();
            this.option.series[0].data = pieData;
            this.chart.setOption(this.option, true);
        } catch (e) {
            this.showEmpty('数据加载失败');
            console.error(e);
        }
    },

    showEmpty(msg) {
        this.chart.setOption({
            title: { text: msg, left: 'center', top: 'center', textStyle: { color: '#999', fontSize: 14, fontWeight: 'normal' } },
            legend: { show: false },
            series: [{ data: [] }]
        }, false);
    },

    refresh() {
        this.loadData();
    },

    resize() {
        this.chart.resize();
    }
};

window.addEventListener('resize', () => pieChartModule.resize());
