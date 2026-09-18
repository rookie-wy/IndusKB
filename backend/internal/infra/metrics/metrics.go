// Package metrics 注册网关的业务指标并暴露 /metrics 端点。
//
// 背景：ARCHITECTURE §8 声明 /metrics 应提供「http 请求计数/时延直方图、
// agent 调用计数/失败、熔断状态」，但此前只挂了 promhttp 默认 handler，
// 实际仅有 Go runtime 指标——文档承诺的业务可观测性从未实现。
//
// 设计要点：使用独立 Registry（而非 DefaultRegisterer），避免与第三方库
// 隐式注册冲突；HTTP 指标的 path 标签取 **路由模板**（c.FullPath()）而非原始 URL，
// 否则 /documents/{uuid} 这类路径会让标签基数无限膨胀。
package metrics

import (
	"strconv"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/collectors"
)

// Registry 独立的指标注册表。
var Registry = prometheus.NewRegistry()

var (
	// HTTPRequestsTotal 按方法/路由模板/状态码统计请求数。
	HTTPRequestsTotal = prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "induskb_http_requests_total",
		Help: "HTTP 请求总数（按方法、路由、状态码）",
	}, []string{"method", "path", "status"})

	// HTTPRequestDuration HTTP 处理耗时分布。
	HTTPRequestDuration = prometheus.NewHistogramVec(prometheus.HistogramOpts{
		Name:    "induskb_http_request_duration_seconds",
		Help:    "HTTP 请求处理耗时（秒）",
		Buckets: []float64{0.005, 0.02, 0.05, 0.1, 0.3, 0.5, 1, 3, 10, 30, 60, 120},
	}, []string{"method", "path"})

	// AgentCallsTotal agent 内部接口调用次数（result=success|failure）。
	AgentCallsTotal = prometheus.NewCounterVec(prometheus.CounterOpts{
		Name: "induskb_agent_calls_total",
		Help: "调用 agent 内部接口的次数（按操作与结果）",
	}, []string{"op", "result"})

	// AgentCallDuration agent 调用耗时分布。
	AgentCallDuration = prometheus.NewHistogramVec(prometheus.HistogramOpts{
		Name:    "induskb_agent_call_duration_seconds",
		Help:    "agent 调用耗时（秒）",
		Buckets: []float64{0.05, 0.1, 0.5, 1, 3, 5, 10, 30, 60, 120},
	}, []string{"op"})
)

// BreakerStateValue 由 agentclient 注入：返回熔断器当前状态（0=closed 1=half-open 2=open）。
// 用 GaugeFunc 而非周期性 Set，读 /metrics 时即时取值，无需后台 goroutine。
var BreakerStateValue = func() float64 { return 0 }

var agentBreakerState = prometheus.NewGaugeFunc(prometheus.GaugeOpts{
	Name: "induskb_agent_breaker_state",
	Help: "agent 熔断器状态：0=closed, 1=half-open, 2=open",
}, func() float64 { return BreakerStateValue() })

// agentOps 已知的 agent 内部操作。CounterVec 未观测到任何样本时不会导出指标族，
// 会让引用该指标的看板/告警在冷启动阶段报“无数据”，故预注册零值子指标。
var agentOps = []string{
	"/internal/diagnose",
	"/internal/documents/ingest",
	"/internal/cases/quick-share",
	"/internal/cases/view",
	"/internal/health",
}

func init() {
	Registry.MustRegister(
		collectors.NewGoCollector(),
		collectors.NewProcessCollector(collectors.ProcessCollectorOpts{}),
		HTTPRequestsTotal, HTTPRequestDuration,
		AgentCallsTotal, AgentCallDuration,
		agentBreakerState,
	)

	for _, op := range agentOps {
		AgentCallsTotal.WithLabelValues(op, "success")
		AgentCallsTotal.WithLabelValues(op, "failure")
		AgentCallDuration.WithLabelValues(op)
	}
}

// ObserveHTTP 记录一次 HTTP 请求。path 必须是路由模板（低基数）。
func ObserveHTTP(method, path string, status int, seconds float64) {
	HTTPRequestsTotal.WithLabelValues(method, path, strconv.Itoa(status)).Inc()
	HTTPRequestDuration.WithLabelValues(method, path).Observe(seconds)
}

// ObserveAgentCall 记录一次 agent 调用。
func ObserveAgentCall(op string, seconds float64, err error) {
	result := "success"
	if err != nil {
		result = "failure"
	}
	AgentCallsTotal.WithLabelValues(op, result).Inc()
	AgentCallDuration.WithLabelValues(op).Observe(seconds)
}
