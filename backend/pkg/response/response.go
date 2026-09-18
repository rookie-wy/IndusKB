// Package response 统一 HTTP 响应信封：{code, message, data, trace_id}。
package response

import (
	"net/http"

	"github.com/gin-gonic/gin"

	"github.com/induskb/backend/pkg/errs"
)

type Envelope struct {
	Code    int    `json:"code"`
	Message string `json:"message"`
	Data    any    `json:"data"`
	TraceID string `json:"trace_id"`
}

func OK(c *gin.Context, data any) {
	c.JSON(http.StatusOK, Envelope{
		Code:    errs.CodeOK,
		Message: "success",
		Data:    data,
		TraceID: c.GetString("trace_id"),
	})
}

func Fail(c *gin.Context, appErr *errs.AppError) {
	if appErr == nil {
		appErr = errs.Internal("unknown error", nil)
	}
	status := appErr.HTTPStatus
	if status == 0 {
		status = http.StatusInternalServerError
	}
	// 5xx 只回显安全的摘要信息，避免把 SQL / LLM / 依赖栈细节泄露给调用方；
	// 详细原因通过 trace_id 关联服务端日志定位。
	msg := appErr.Error()
	if appErr.Code >= 50000 {
		msg = appErr.Message
	}
	c.JSON(status, Envelope{
		Code:    appErr.Code,
		Message: msg,
		Data:    nil,
		TraceID: c.GetString("trace_id"),
	})
}
