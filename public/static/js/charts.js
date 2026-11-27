let sparkChart = null;
let quadrantChart = null;
let rubricChart = null;
let funnelChart = null;
let violationChart = null;
let questionTimeChart = null;

export function resizeEvaluatorCharts() {
  [quadrantChart, rubricChart, funnelChart, violationChart, questionTimeChart].forEach((ch) => {
    if (ch) ch.resize();
  });
}

export function renderQuestionTimeChart(questionStats = []) {
  const el = document.getElementById("question-time-chart");
  if (!el || !window.echarts) return;
  if (!questionTimeChart) questionTimeChart = window.echarts.init(el);

  const names = questionStats.map((q) => `${q.difficulty}: ${q.short_title.slice(0, 16)}`);
  questionTimeChart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    legend: { bottom: 0, textStyle: { color: labelColor(), fontSize: 11 } },
    grid: { left: 44, right: 16, top: 20, bottom: 44 },
    xAxis: { type: "category", data: names, axisLabel: { color: labelColor(), fontSize: 10 } },
    yAxis: { type: "value", name: "Avg Sec", axisLabel: { color: labelColor() }, splitLine: { lineStyle: { color: "rgba(136,146,176,0.15)" } } },
    series: [
      { name: "Coding Time (s)", type: "bar", data: questionStats.map((q) => q.avg_coding_seconds), itemStyle: { color: "#3C2CDA", borderRadius: [4, 4, 0, 0] } },
      { name: "Prompting Time (s)", type: "bar", data: questionStats.map((q) => q.avg_prompting_seconds), itemStyle: { color: "#14CBDE", borderRadius: [4, 4, 0, 0] } },
    ],
  });
}

function labelColor() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "#9AA5C6" : "#4B587C";
}

export function renderTokenSparkline(interactions) {
  const el = document.getElementById("token-sparkline");
  if (!el || !window.echarts) return;
  if (!sparkChart) sparkChart = window.echarts.init(el);

  const labels = interactions.map((i) => `T${i.turn_number}`);
  const optVals = interactions.map((i) => i.optimized_tokens);
  const rawVals = interactions.map((i) => i.raw_tokens);

  sparkChart.setOption({
    grid: { left: 6, right: 6, top: 6, bottom: 6 },
    tooltip: { trigger: "axis" },
    xAxis: { type: "category", data: labels.length ? labels : ["T0"], show: false },
    yAxis: { type: "value", show: false },
    series: [
      { name: "Raw", type: "line", data: rawVals.length ? rawVals : [0], smooth: true, lineStyle: { width: 1.5, type: "dashed", color: "#8E98BA" }, symbol: "none" },
      { name: "Optimized", type: "line", data: optVals.length ? optVals : [0], smooth: true, lineStyle: { width: 2.2, color: "#3C2CDA" }, areaStyle: { color: "rgba(60,44,218,0.14)" }, symbol: "circle", symbolSize: 5 },
    ],
  });
}

export function renderQuadrantChart(candidates, onSelect) {
  const el = document.getElementById("quadrant-chart");
  if (!el || !window.echarts) return;
  if (!quadrantChart) quadrantChart = window.echarts.init(el);

  const data = candidates.map((c) => ({
    name: c.candidate_name,
    value: [c.tokens_used, c.total_score, c.token_efficiency_pct, c.flag_count],
    sessionId: c.session_id,
    itemStyle: { color: c.status === "terminated" ? "#E11D48" : c.total_score >= 80 ? "#3C2CDA" : "#1D86FF" },
  }));

  quadrantChart.setOption({
    backgroundColor: "transparent",
    tooltip: {
      trigger: "item",
      formatter: (p) =>
        `<b>${p.data.name}</b><br/>Score: ${p.data.value[1]}/100<br/>Tokens: ${p.data.value[0]}<br/>Flags: ${p.data.value[3]}/15`,
    },
    xAxis: { name: "Tokens Used", nameLocation: "middle", nameGap: 24, axisLabel: { color: labelColor() }, splitLine: { lineStyle: { color: "rgba(136,146,176,0.15)" } } },
    yAxis: { name: "Score /100", min: 0, max: 100, axisLabel: { color: labelColor() }, splitLine: { lineStyle: { color: "rgba(136,146,176,0.15)" } } },
    series: [{ type: "scatter", symbolSize: 15, data }],
  });

  quadrantChart.off("click");
  quadrantChart.on("click", (params) => {
    if (params.data?.sessionId && onSelect) onSelect(params.data.sessionId);
  });
}

export function renderRubricChart(candidate, cohort = []) {
  const el = document.getElementById("rubric-chart");
  if (!el || !window.echarts || !candidate) return;
  if (!rubricChart) rubricChart = window.echarts.init(el);
  document.getElementById("radar-title").textContent = `Skill Radar · ${candidate.candidate_name}`;

  const avg = (fn) =>
    cohort.length ? Math.round((cohort.reduce((a, c) => a + fn(c), 0) / cohort.length) * 10) / 10 : 0;

  rubricChart.setOption({
    backgroundColor: "transparent",
    tooltip: {},
    legend: {
      bottom: 0,
      textStyle: { color: labelColor(), fontSize: 11 },
      data: [candidate.candidate_name, "Cohort Avg"],
    },
    radar: {
      radius: "62%",
      indicator: [
        { name: "Prompt Quality (40)", max: 40 },
        { name: "Improvement (10)", max: 10 },
        { name: "Test Cases (30)", max: 30 },
        { name: "Debugging (20)", max: 20 },
      ],
      axisName: { color: labelColor(), fontSize: 10 },
      splitArea: { areaStyle: { color: ["rgba(60,44,218,0.03)", "rgba(29,134,255,0.06)"] } },
    },
    series: [
      {
        type: "radar",
        data: [
          {
            value: [
              candidate.prompt_quality_score,
              candidate.prompt_improvement_score,
              candidate.test_cases_score,
              candidate.debug_tests_score,
            ],
            name: candidate.candidate_name,
            areaStyle: { color: "rgba(60, 44, 218, 0.28)" },
            lineStyle: { color: "#3C2CDA", width: 2.2 },
            itemStyle: { color: "#3C2CDA" },
          },
          {
            value: [
              avg((c) => c.prompt_quality_score),
              avg((c) => c.prompt_improvement_score),
              avg((c) => c.test_cases_score),
              avg((c) => c.debug_tests_score),
            ],
            name: "Cohort Avg",
            lineStyle: { color: "#14CBDE", width: 1.8, type: "dashed" },
            itemStyle: { color: "#14CBDE" },
          },
        ],
      },
    ],
  });
}

export function renderChallengeFunnelChart(funnel = []) {
  const el = document.getElementById("funnel-chart");
  if (!el || !window.echarts) return;
  if (!funnelChart) funnelChart = window.echarts.init(el);

  const names = funnel.map((f) => f.title.slice(0, 20));
  funnelChart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis" },
    legend: { bottom: 0, textStyle: { color: labelColor(), fontSize: 11 } },
    grid: { left: 36, right: 16, top: 20, bottom: 44 },
    xAxis: { type: "category", data: names, axisLabel: { color: labelColor(), fontSize: 10 } },
    yAxis: { type: "value", minInterval: 1, axisLabel: { color: labelColor() }, splitLine: { lineStyle: { color: "rgba(136,146,176,0.15)" } } },
    series: [
      { name: "Submitted", type: "bar", data: funnel.map((f) => f.submitted), itemStyle: { color: "#3C2CDA", borderRadius: [4, 4, 0, 0] } },
      { name: "Locked / Term.", type: "bar", data: funnel.map((f) => f.locked_terminated), itemStyle: { color: "#E11D48", borderRadius: [4, 4, 0, 0] } },
    ],
  });
}

export function renderViolationsChart(violationCounts = {}) {
  const el = document.getElementById("violations-chart");
  if (!el || !window.echarts) return;
  if (!violationChart) violationChart = window.echarts.init(el);

  const entries = Object.entries(violationCounts);
  if (!entries.length) {
    violationChart.setOption({
      title: { text: "No violations recorded", left: "center", top: "middle", textStyle: { color: labelColor(), fontSize: 13, fontWeight: 500 } },
      series: [],
    });
    return;
  }

  violationChart.setOption({
    backgroundColor: "transparent",
    title: { show: false },
    tooltip: { trigger: "item" },
    series: [
      {
        type: "pie",
        radius: ["45%", "72%"],
        label: { color: labelColor(), fontSize: 11 },
        data: entries.map(([k, v]) => ({ name: k.replaceAll("_", " "), value: v })),
      },
    ],
  });
}
