// Package errs 定义全局错误码与错误类型：所有 handler/service 返回 *AppError，
// 由 response.Fail 统一转为 {code,message,data,trace_id} 信封。
package errs

import "fmt"

// 业务错误码（与 agent 侧保持同一编号空间）
const (
	CodeOK           = 200
	CodeInternal     = 50000
	CodeBusiness     = 40000 // 通用业务校验失败
	CodeUnauthorized = 40100
	CodeForbidden    = 40300
	CodeNotFound     = 40400
	CodeRateLimited  = 42900
	CodeDB           = 50001
	CodeInfra        = 50002 // agent / redis 等依赖故障
	CodeLLM          = 50003
)

// AppError 携带稳定错误码，可包装底层 error。
type AppError struct {
	Code       int
	HTTPStatus int
	Message    string
	Err        error
}

func (e *AppError) Error() string {
	if e.Err != nil {
		return fmt.Sprintf("%s: %v", e.Message, e.Err)
	}
	return e.Message
}

func (e *AppError) Unwrap() error { return e.Err }

func New(code, httpStatus int, message string) *AppError {
	return &AppError{Code: code, HTTPStatus: httpStatus, Message: message}
}

func Wrap(code, httpStatus int, message string, err error) *AppError {
	return &AppError{Code: code, HTTPStatus: httpStatus, Message: message, Err: err}
}

func Business(message string) *AppError { return New(CodeBusiness, 400, message) }

func Businessf(format string, args ...any) *AppError {
	return New(CodeBusiness, 400, fmt.Sprintf(format, args...))
}

func Unauthorized(message string) *AppError { return New(CodeUnauthorized, 401, message) }

func Forbidden(message string) *AppError { return New(CodeForbidden, 403, message) }

func NotFound(message string) *AppError { return New(CodeNotFound, 404, message) }

func RateLimited(message string) *AppError { return New(CodeRateLimited, 429, message) }

func DB(message string, err error) *AppError { return Wrap(CodeDB, 500, message, err) }

func Infra(message string, err error) *AppError { return Wrap(CodeInfra, 502, message, err) }

func LLM(message string, err error) *AppError { return Wrap(CodeLLM, 502, message, err) }

func Internal(message string, err error) *AppError { return Wrap(CodeInternal, 500, message, err) }
