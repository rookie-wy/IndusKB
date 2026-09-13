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
	c.JSON(status, Envelope{
		Code:    appErr.Code,
		Message: appErr.Error(),
		Data:    nil,
		TraceID: c.GetString("trace_id"),
	})
}
